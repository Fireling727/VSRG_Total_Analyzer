# VSRG_Total_Analyzer

osu!mania `.osr` replay analyzer and graph generator.

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Usage

Place `.osr` replay files in the `osr files` folder and run:

```bash
python main.py
```

Graphs will be generated in `graph results <mode>/`.

## Desktop GUI

Run the graphical interface:

```bash
python gui.py
```

The GUI supports Traditional Chinese, Simplified Chinese, and English; Traditional Chinese is the default for new settings, and the selected language is saved between runs. It lets you select one or more replay files, choose the analysis mode and chart styles, and cancel between analysis tasks. **Configure numeric parameters...** opens controls for the graph duration limit, rolling KPS window, smoothing thresholds, and PNG resolution. Values are validated and saved with the input/output folder preferences. It remembers the last input and output folders. Summary CSV export is enabled by default; comparison requires at least two replays of the same beatmap. Use **Open output folder** to view the most recently generated report.

Numeric parameter defaults:

| Parameter | Default | Effect |
| --- | ---: | --- |
| Graph duration limit | 160 ms | Histogram range and maximum displayed press duration |
| Rolling KPS window | 1000 ms | Time window used for KPS calculation |
| Peak search radius | 2 points | Local-peak range used by smoothing |
| PNG resolution | 300 DPI | Export image quality and file size |
| Early-period cutoff | 100 ms | Smoothing's early peak handling threshold |
| Smoothing fallback threshold | 20 | Threshold for switching smoothing fallback behavior |
| Minimum peak position | 5 ms | Ignore peaks earlier than this position during smoothing |

The summary CSV contains per-lane press/release sample counts, median press and release durations, 90th-percentile press duration, mean absolute deviation of press duration, and peak rolling KPS. It is saved in the selected output folder, or beside the input replays when no output folder is selected.

**Compare selected** creates a chart of median press duration by lane for the selected replays. The legend identifies the player and mods; each point's `n` label is the number of press samples used for that lane's median. Files must have the same beatmap hash.

## Build a Windows executable

Install the build dependencies and create a single-file GUI executable:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\build_exe.bat
```

The executable is created at `dist\VSRG_Total_Analyzer.exe`.
The build command includes the `osrparse` package metadata required by the bundled application.

### Options

```bash
python main.py --mode 0 --input-dir "./osr files"
python main.py --mode all
python main.py --mode 3 --realtime-style both
python main.py --mode 4 --kps-style both
python main.py --mode 4 --output-dir "./custom_output"
python main.py --mode all --summary-csv
python main.py --mode 0 --compare-replays
```

Modes:
- `0`: Pressing duration distribution (ms)
- `1`: Release interval distribution (ms)
- `2`: Pressing duration over play time (s) — generates both classic line (`*.png`) and per-key scatter (`*_scatter.png`) by default
- `3`: Release interval over play time (s) — generates both classic line (`*.png`) and per-key scatter (`*_scatter.png`) by default
- `4`: Rolling KPS (keys per second) over play time (s) — generates both classic line (`*.png`) and per-key + total subplots (`*_split.png`) by default
- `5`: Scatter plot of zero `time_delta` frame counts by play time (s), with total count, share of analyzed frames, and count per replay minute
- `6`: Smoothed pressing duration distribution
