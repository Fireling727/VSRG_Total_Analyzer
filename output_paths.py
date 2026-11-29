"""Helpers for organizing analysis output files."""

import itertools
import re
from pathlib import Path


def sanitize_output_name(name):
    """Replace characters that are invalid in Windows filenames."""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(name))
    cleaned = cleaned.strip().rstrip(".")
    if cleaned.upper() in {"CON", "PRN", "AUX", "NUL"} or re.fullmatch(
        r"(?i)(COM|LPT)[1-9]", cleaned
    ):
        cleaned += "_"
    return cleaned or "unknown"


def create_analysis_run_dir(output_parent=None):
    """Create the next numbered run directory under an analysis folder."""
    parent = Path(output_parent).expanduser() if output_parent else Path.cwd()
    analysis_root = parent / "analysis"
    analysis_root.mkdir(parents=True, exist_ok=True)

    for number in itertools.count(1):
        run_dir = analysis_root / f"analysis{number:02d}"
        try:
            run_dir.mkdir()
        except FileExistsError:
            continue
        return run_dir


def create_replay_output_dirs(run_dir, replay_paths):
    """Create per-replay folders when a run contains multiple replays."""
    run_dir = Path(run_dir)
    if len(replay_paths) == 1:
        return [run_dir]

    output_dirs = []
    used_names = set()
    for replay_path in replay_paths:
        base_name = sanitize_output_name(Path(replay_path).stem)
        name = base_name
        suffix = 2
        while name.casefold() in used_names:
            name = f"{base_name}_{suffix}"
            suffix += 1
        used_names.add(name.casefold())

        output_dir = run_dir / name
        output_dir.mkdir()
        output_dirs.append(output_dir)
    return output_dirs


def numbered_graph_path(output_dir, name):
    """Return the next available '<name>_graphNN.png' path."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    safe_name = sanitize_output_name(name)
    for number in itertools.count(1):
        output_path = output_dir / f"{safe_name}_graph{number:02d}.png"
        if not output_path.exists():
            return output_path
