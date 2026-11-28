"""Tkinter interface for batch-analyzing osu!mania replay files."""

import json
import os
from dataclasses import asdict
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

try:
    from .base import AnalyzerSettings, DEFAULT_SETTINGS
    from .main import (
        VALID_MODES,
        VALID_KPS_STYLES,
        VALID_REALTIME_STYLES,
        compare_replays,
        presssaver,
        summarize_replay,
        write_summary_csv,
    )
except ImportError:
    from base import AnalyzerSettings, DEFAULT_SETTINGS
    from main import (
        VALID_MODES,
        VALID_KPS_STYLES,
        VALID_REALTIME_STYLES,
        compare_replays,
        presssaver,
        summarize_replay,
        write_summary_csv,
    )


MODE_OPTIONS = {
    "All (0-6)": None,
    "0 - Press duration distribution": 0,
    "1 - Release interval distribution": 1,
    "2 - Press duration over time": 2,
    "3 - Release interval over time": 3,
    "4 - Rolling KPS": 4,
    "5 - Zero time-delta frames": 5,
    "6 - Smoothed press duration distribution": 6,
}

PARAMETER_FIELDS = (
    ("max_showtime", "Graph duration limit (ms)"),
    ("kps_interval", "Rolling KPS window (ms)"),
    ("check_interval", "Peak search radius (points)"),
    ("dpi", "PNG resolution (DPI)"),
    ("interval_criteria", "Early-period cutoff (ms)"),
    ("error_criteria", "Smoothing fallback threshold"),
    ("min_local_max_x", "Minimum peak position (ms)"),
)


def _selected_modes(mode_label):
    """Translate the GUI mode label into the analyzer's mode list."""
    mode = MODE_OPTIONS[mode_label]
    return list(VALID_MODES) if mode is None else [mode]


def _settings_from_mapping(values):
    """Build validated analyzer settings from persisted or edited GUI values."""
    defaults = asdict(DEFAULT_SETTINGS)
    parsed = {}
    for name, _label in PARAMETER_FIELDS:
        raw_value = values.get(name, defaults[name])
        if isinstance(raw_value, bool) or (
            isinstance(raw_value, float) and not raw_value.is_integer()
        ):
            raise ValueError(f"{name} must be a whole number")
        try:
            parsed[name] = int(raw_value)
        except (OverflowError, TypeError, ValueError) as exc:
            raise ValueError(f"{name} must be a whole number") from exc
    return AnalyzerSettings(**parsed)


class AnalyzerApp:
    """Desktop interface for selecting replay files and analyzer options."""

    def __init__(self, root):
        self.root = root
        self.root.title("VSRG Total Analyzer")
        self.root.minsize(720, 680)
        self.events = queue.Queue()
        self.replay_files = []
        self.loaded_input_dir = None
        self.worker_active = False
        self.cancel_event = None
        self.last_output_dir = None
        self.settings_path = (
            Path(os.environ.get("APPDATA", Path.home()))
            / "VSRG_Total_Analyzer"
            / "settings.json"
        )
        settings = self._load_settings()
        self.settings_warning = settings.pop("_warning", None)
        try:
            self.analysis_settings = _settings_from_mapping(settings)
        except ValueError as exc:
            self.analysis_settings = DEFAULT_SETTINGS
            warning = f"Saved analysis parameters are invalid; defaults were loaded: {exc}"
            self.settings_warning = (
                f"{self.settings_warning}; {warning}"
                if self.settings_warning
                else warning
            )

        self.input_dir = tk.StringVar(
            value=settings.get("input_dir", str(Path.cwd() / "osr files"))
        )
        self.output_dir = tk.StringVar(value=settings.get("output_dir", ""))
        self.mode = tk.StringVar(value="All (0-6)")
        self.realtime_style = tk.StringVar(value="both")
        self.kps_style = tk.StringVar(value="both")
        self.include_summary = tk.BooleanVar(value=True)
        self.status = tk.StringVar(value="Ready")

        self._build_ui()
        if self.settings_warning:
            self._append_log(f"Could not read saved settings: {self.settings_warning}")
        self._refresh_files()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(100, self._process_events)

    def _load_settings(self):
        try:
            with self.settings_path.open("r", encoding="utf-8") as settings_file:
                settings = json.load(settings_file)
            if not isinstance(settings, dict):
                raise ValueError("settings file must contain a JSON object")
            return settings
        except FileNotFoundError:
            return {}
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            return {"_warning": str(exc)}

    def _save_settings(self):
        self.settings_path.parent.mkdir(parents=True, exist_ok=True)
        with self.settings_path.open("w", encoding="utf-8") as settings_file:
            json.dump(
                {
                    "input_dir": self.input_dir.get(),
                    "output_dir": self.output_dir.get(),
                    **asdict(self.analysis_settings),
                },
                settings_file,
                indent=2,
            )

    def _build_ui(self):
        frame = ttk.Frame(self.root, padding=16)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(1, weight=1)
        frame.rowconfigure(3, weight=1)
        frame.rowconfigure(6, weight=1)

        ttk.Label(frame, text="Replay input folder").grid(row=0, column=0, sticky="w", pady=5)
        input_entry = ttk.Entry(frame, textvariable=self.input_dir)
        input_entry.grid(row=0, column=1, sticky="ew", padx=8, pady=5)
        input_entry.bind("<Return>", lambda _event: self._refresh_files())
        ttk.Button(frame, text="Browse...", command=self._browse_input).grid(row=0, column=2)

        ttk.Label(frame, text="Output folder").grid(row=1, column=0, sticky="w", pady=5)
        ttk.Entry(frame, textvariable=self.output_dir).grid(
            row=1, column=1, sticky="ew", padx=8, pady=5
        )
        ttk.Button(frame, text="Browse...", command=self._browse_output).grid(row=1, column=2)
        ttk.Label(
            frame,
            text="Leave blank to use the default graph folders; summary CSV is saved beside the input files.",
            wraplength=560,
        ).grid(row=2, column=1, sticky="w", padx=8, pady=(0, 8))

        files_frame = ttk.LabelFrame(frame, text="Replay files (Ctrl/Shift to select multiple)")
        files_frame.grid(row=3, column=0, columnspan=3, sticky="nsew", pady=8)
        files_frame.columnconfigure(0, weight=1)
        files_frame.rowconfigure(0, weight=1)
        self.file_list = tk.Listbox(
            files_frame,
            selectmode=tk.EXTENDED,
            exportselection=False,
            height=8,
        )
        self.file_list.grid(row=0, column=0, sticky="nsew", padx=(8, 0), pady=8)
        files_scrollbar = ttk.Scrollbar(
            files_frame, orient="vertical", command=self.file_list.yview
        )
        files_scrollbar.grid(row=0, column=1, sticky="ns", padx=(0, 8), pady=8)
        self.file_list.configure(yscrollcommand=files_scrollbar.set)
        file_actions = ttk.Frame(files_frame)
        file_actions.grid(row=0, column=2, sticky="ns", padx=8)
        ttk.Button(file_actions, text="Refresh", command=self._refresh_files).pack(
            fill="x", pady=(0, 4)
        )
        ttk.Button(file_actions, text="Select all", command=self._select_all).pack(
            fill="x", pady=4
        )
        ttk.Button(file_actions, text="Clear", command=self._clear_selection).pack(
            fill="x", pady=4
        )

        options = ttk.LabelFrame(frame, text="Analysis parameters", padding=10)
        options.grid(row=4, column=0, columnspan=3, sticky="ew", pady=8)
        options.columnconfigure(1, weight=1)

        ttk.Label(options, text="Mode").grid(row=0, column=0, sticky="w", pady=4)
        ttk.Combobox(
            options,
            textvariable=self.mode,
            values=tuple(MODE_OPTIONS),
            state="readonly",
        ).grid(row=0, column=1, sticky="ew", padx=8, pady=4)

        ttk.Label(options, text="Modes 2-3 chart style").grid(row=1, column=0, sticky="w", pady=4)
        ttk.Combobox(
            options,
            textvariable=self.realtime_style,
            values=VALID_REALTIME_STYLES,
            state="readonly",
        ).grid(row=1, column=1, sticky="ew", padx=8, pady=4)

        ttk.Label(options, text="Mode 4 chart style").grid(row=2, column=0, sticky="w", pady=4)
        ttk.Combobox(
            options,
            textvariable=self.kps_style,
            values=VALID_KPS_STYLES,
            state="readonly",
        ).grid(row=2, column=1, sticky="ew", padx=8, pady=4)
        ttk.Checkbutton(
            options,
            text="Export per-lane summary CSV",
            variable=self.include_summary,
        ).grid(row=3, column=1, sticky="w", padx=8, pady=4)
        self.parameters_button = ttk.Button(
            options,
            text="Configure numeric parameters...",
            command=self._open_parameter_dialog,
        )
        self.parameters_button.grid(
            row=4, column=0, columnspan=2, sticky="ew", pady=(8, 2)
        )

        actions = ttk.Frame(frame)
        actions.grid(row=5, column=0, columnspan=3, sticky="ew", pady=8)
        self.run_button = ttk.Button(actions, text="Analyze", command=self._start_analysis)
        self.run_button.pack(side="left")
        self.cancel_button = ttk.Button(
            actions, text="Cancel", command=self._cancel, state="disabled"
        )
        self.cancel_button.pack(side="left", padx=(6, 0))
        self.compare_button = ttk.Button(
            actions, text="Compare selected", command=self._start_comparison
        )
        self.compare_button.pack(side="left", padx=(6, 0))
        ttk.Button(actions, text="Open output folder", command=self._open_output_folder).pack(
            side="left", padx=(6, 0)
        )
        self.progress = ttk.Progressbar(actions, mode="determinate")
        self.progress.pack(side="left", fill="x", expand=True, padx=12)
        ttk.Label(actions, textvariable=self.status).pack(side="right")

        self.log = tk.Text(frame, height=10, wrap="word", state="disabled")
        self.log.grid(row=6, column=0, columnspan=3, sticky="nsew", pady=(8, 0))
        log_scrollbar = ttk.Scrollbar(frame, orient="vertical", command=self.log.yview)
        log_scrollbar.grid(row=6, column=3, sticky="ns", pady=(8, 0))
        self.log.configure(yscrollcommand=log_scrollbar.set)

    def _browse_input(self):
        selected = filedialog.askdirectory(initialdir=self.input_dir.get() or Path.cwd())
        if selected:
            self.input_dir.set(selected)
            self._refresh_files()

    def _browse_output(self):
        selected = filedialog.askdirectory(initialdir=self.output_dir.get() or Path.cwd())
        if selected:
            self.output_dir.set(selected)

    def _refresh_files(self):
        input_path = Path(self.input_dir.get()).expanduser()
        self.loaded_input_dir = input_path.resolve()
        self.replay_files = []
        self.file_list.delete(0, "end")
        if not input_path.is_dir():
            self.status.set("Input folder not found")
            return

        self.replay_files = sorted(
            (
                path
                for path in input_path.iterdir()
                if path.is_file() and path.suffix.lower() == ".osr"
            ),
            key=lambda path: path.name.casefold(),
        )
        for replay_path in self.replay_files:
            self.file_list.insert("end", replay_path.name)
        if self.replay_files:
            self.file_list.selection_set(0, "end")
            self.status.set(f"{len(self.replay_files)} replay(s) found")
        else:
            self.status.set("No replay files found")

    def _selected_replays(self):
        return [self.replay_files[index] for index in self.file_list.curselection()]

    def _select_all(self):
        if self.replay_files:
            self.file_list.selection_set(0, "end")

    def _clear_selection(self):
        self.file_list.selection_clear(0, "end")

    def _append_log(self, text):
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _set_worker_state(self, active):
        self.worker_active = active
        self.run_button.configure(state="disabled" if active else "normal")
        self.compare_button.configure(state="disabled" if active else "normal")
        self.parameters_button.configure(state="disabled" if active else "normal")
        self.cancel_button.configure(state="normal" if active else "disabled")

    def _open_parameter_dialog(self):
        if self.worker_active:
            return

        dialog = tk.Toplevel(self.root)
        dialog.title("Analysis parameters")
        dialog.transient(self.root)
        dialog.resizable(False, False)
        frame = ttk.Frame(dialog, padding=16)
        frame.grid(sticky="nsew")
        variables = {}
        values = asdict(self.analysis_settings)

        for row, (name, label) in enumerate(PARAMETER_FIELDS):
            ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", pady=4)
            variables[name] = tk.StringVar(value=str(values[name]))
            ttk.Entry(frame, textvariable=variables[name], width=12).grid(
                row=row, column=1, sticky="ew", padx=(12, 0), pady=4
            )

        actions = ttk.Frame(frame)
        actions.grid(
            row=len(PARAMETER_FIELDS), column=0, columnspan=2, sticky="ew", pady=(12, 0)
        )

        def use_defaults():
            for name, _label in PARAMETER_FIELDS:
                variables[name].set(str(getattr(DEFAULT_SETTINGS, name)))

        def apply_settings():
            try:
                selected_settings = _settings_from_mapping(
                    {name: variable.get().strip() for name, variable in variables.items()}
                )
            except ValueError as exc:
                messagebox.showerror("Invalid parameters", str(exc), parent=dialog)
                return
            self.analysis_settings = selected_settings
            self._append_log("Analysis parameters updated.")
            dialog.destroy()

        ttk.Button(actions, text="Use defaults", command=use_defaults).pack(side="left")
        ttk.Button(actions, text="Cancel", command=dialog.destroy).pack(
            side="right", padx=(8, 0)
        )
        ttk.Button(actions, text="Apply", command=apply_settings).pack(side="right")
        dialog.bind("<Return>", lambda _event: apply_settings())
        dialog.grab_set()
        dialog.focus_set()

    def _start_analysis(self):
        if self.worker_active:
            return
        if Path(self.input_dir.get()).expanduser().resolve() != self.loaded_input_dir:
            self._refresh_files()
        selected_files = self._selected_replays()
        if not selected_files:
            messagebox.showinfo("No replay selected", "Select one or more replay files first.")
            return

        modes = _selected_modes(self.mode.get())
        output_dir = self.output_dir.get().strip() or None
        include_summary = self.include_summary.get()
        total_jobs = len(selected_files) * len(modes)
        if include_summary:
            total_jobs += len(selected_files)
        self.progress.configure(maximum=total_jobs, value=0)
        self._set_worker_state(True)
        self.cancel_event = threading.Event()
        self.status.set("Analyzing...")
        self._append_log(
            f"Starting {len(selected_files)} replay(s) in {len(modes)} mode(s)"
        )
        threading.Thread(
            target=self._run_analysis,
            args=(
                selected_files,
                modes,
                output_dir,
                self.input_dir.get(),
                self.realtime_style.get(),
                self.kps_style.get(),
                include_summary,
                self.analysis_settings,
                self.cancel_event,
            ),
            daemon=True,
        ).start()

    def _run_analysis(
        self,
        replay_files,
        modes,
        output_dir,
        input_dir,
        realtime_style,
        kps_style,
        include_summary,
        settings,
        cancel_event,
    ):
        completed = 0
        succeeded = 0
        failures = []
        summary_rows = []
        cancelled = False

        for replay_path in replay_files:
            for mode in modes:
                if cancel_event.is_set():
                    cancelled = True
                    break
                try:
                    output_path = presssaver(
                        replay_path,
                        mode_1=mode,
                        output_dir=output_dir,
                        realtime_style=realtime_style,
                        kps_style=kps_style,
                        settings=settings,
                    )
                    succeeded += 1
                    self.events.put(("output", output_path))
                    self.events.put(("log", f"Created: {output_path}"))
                except Exception as exc:
                    failures.append(f"{replay_path} (mode {mode}): {exc}")
                    self.events.put(
                        ("log", f"Failed (mode {mode}): {replay_path}\n  {exc}")
                    )
                completed += 1
                self.events.put(("progress", completed))
            if cancelled:
                break

        if include_summary and not cancelled:
            for replay_path in replay_files:
                if cancel_event.is_set():
                    cancelled = True
                    break
                try:
                    rows, _ = summarize_replay(replay_path, settings)
                    summary_rows.extend(rows)
                except Exception as exc:
                    failures.append(f"{replay_path} (summary): {exc}")
                    self.events.put(("log", f"Failed to summarize: {replay_path}\n  {exc}"))
                completed += 1
                self.events.put(("progress", completed))

            if not cancelled:
                summary_dir = Path(output_dir) if output_dir else Path(input_dir)
                try:
                    summary_path = write_summary_csv(
                        summary_rows, summary_dir / "analysis_summary.csv"
                    )
                    self.events.put(("output", summary_path))
                    self.events.put(("log", f"Created summary CSV: {summary_path}"))
                except Exception as exc:
                    failures.append(f"Summary CSV: {exc}")
                    self.events.put(("log", f"Failed to write summary CSV: {exc}"))

        if cancel_event.is_set():
            cancelled = True
        self.events.put(("analysis_done", (succeeded, failures, cancelled)))

    def _start_comparison(self):
        if self.worker_active:
            return
        selected_files = self._selected_replays()
        if len(selected_files) < 2:
            messagebox.showinfo(
                "Not enough replays", "Select at least two replays to compare."
            )
            return

        output_dir = self.output_dir.get().strip() or self.input_dir.get()
        self._set_worker_state(True)
        self.cancel_event = threading.Event()
        self.status.set("Comparing...")
        self._append_log(f"Comparing {len(selected_files)} replay(s)")
        threading.Thread(
            target=self._run_comparison,
            args=(selected_files, output_dir, self.analysis_settings),
            daemon=True,
        ).start()

    def _run_comparison(self, replay_files, output_dir, settings):
        try:
            output_path = compare_replays(
                replay_files,
                output_dir=output_dir,
                cancel_event=self.cancel_event,
                settings=settings,
            )
            self.events.put(("comparison_done", (output_path, None, False)))
        except InterruptedError:
            self.events.put(("comparison_done", (None, None, True)))
        except Exception as exc:
            self.events.put(("comparison_done", (None, str(exc), False)))

    def _cancel(self):
        if self.cancel_event is not None:
            self.cancel_event.set()
            self.status.set("Cancelling after current task...")

    def _open_output_folder(self):
        if self.last_output_dir is not None:
            output_path = self.last_output_dir
        elif self.output_dir.get().strip():
            output_path = Path(self.output_dir.get()).expanduser()
        else:
            output_path = Path.cwd()
        if not output_path.is_dir():
            messagebox.showerror("Folder not found", f"Output folder not found:\n{output_path}")
            return
        try:
            os.startfile(str(output_path))
        except (AttributeError, OSError) as exc:
            messagebox.showerror("Could not open folder", str(exc))

    def _on_close(self):
        if self.cancel_event is not None:
            self.cancel_event.set()
        try:
            self._save_settings()
        except OSError as exc:
            messagebox.showerror("Could not save settings", str(exc))
        self.root.destroy()

    def _process_events(self):
        try:
            while True:
                event, payload = self.events.get_nowait()
                if event == "log":
                    self._append_log(payload)
                elif event == "output":
                    self.last_output_dir = Path(payload).parent
                elif event == "progress":
                    self.progress.configure(value=payload)
                elif event == "analysis_done":
                    succeeded, failures, cancelled = payload
                    self._set_worker_state(False)
                    status = "Cancelled" if cancelled else "Complete"
                    self.status.set(status)
                    summary = (
                        f"{status}: {succeeded} analysis task(s) succeeded; "
                        f"{len(failures)} failure(s)."
                    )
                    self._append_log(summary)
                    if failures:
                        messagebox.showwarning("Analysis finished", summary)
                    elif not cancelled:
                        messagebox.showinfo("Analysis finished", summary)
                elif event == "comparison_done":
                    output_path, error, cancelled = payload
                    self._set_worker_state(False)
                    if cancelled:
                        self.status.set("Cancelled")
                        self._append_log("Comparison cancelled.")
                    elif error:
                        self.status.set("Comparison failed")
                        self._append_log(f"Comparison failed: {error}")
                        messagebox.showerror("Comparison failed", error)
                    else:
                        self.last_output_dir = Path(output_path).parent
                        self.status.set("Comparison complete")
                        self._append_log(f"Created comparison: {output_path}")
        except queue.Empty:
            pass
        self.root.after(100, self._process_events)


def main():
    root = tk.Tk()
    AnalyzerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
