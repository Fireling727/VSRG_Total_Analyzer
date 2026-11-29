# VSRG Total Analyzer

English | [繁體中文](README.zh-TW.md)

osu!mania `.osr` replay analysis and charting tool.

## About

VSRG Total Analyzer reads osu!mania `.osr` replay files, analyzes key inputs frame by frame, and visualizes press durations, release intervals, KPS, and other data in charts and CSV summaries. Use the command line for batch analysis, or the desktop GUI to select replays, adjust analysis settings, and compare multiple plays on the same beatmap.

This tool reports data recorded in replay files; it does not directly measure hardware input latency or in-game judgment accuracy. In particular, Mode 5's `time_delta = 0` indicates only that zero-time-delta records exist in the replay. This alone cannot establish stuttering or input latency.

## Features

- Seven replay analysis modes for press/release timing distributions, timelines, KPS, and zero-time-delta records.
- GUI available in Traditional Chinese, Simplified Chinese, and English. New settings default to Traditional Chinese, and the language choice is saved for the next launch.
- Batch-select `.osr` files, cancel pending analysis, choose an output folder, and adjust chart time range, KPS window, smoothing parameters, and PNG resolution in the GUI.
- Export per-lane press/release summary statistics to CSV.
- Compare multiple replays of the same beatmap by the median press duration for each lane.

## Installation and Usage

Create a Python environment and install dependencies in Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### Command Line

Place `.osr` replay files in the `osr files` folder, then run:

```powershell
.\.venv\Scripts\python.exe main.py
```

Each run is saved to a new numbered folder under `analysis`:

```text
analysis/
  analysis01/
    replay-name_graph01.png
    analysis_summary.csv
  analysis02/
    replay-name_graph01.png
```

When multiple replays are analyzed in one run, each replay's charts are placed in a subfolder named after its filename (without the `.osr` extension). For example, `first.osr` charts go in `analysis01/first/first_graph01.png`. Graphs are numbered in the order they are generated. Summary CSVs and replay comparison charts are saved in the run folder. Use `--output-dir` to choose the parent folder that contains `analysis`.

### Desktop GUI

```powershell
.\.venv\Scripts\python.exe gui.py
```

Choose a UI language from the menu at the top of the GUI. Select **Configure numeric parameters...** to adjust the following values. Inputs are validated and saved along with the GUI folder settings.

| Parameter | Default | Description |
| --- | ---: | --- |
| Chart time limit | 160 ms | Distribution range and maximum press duration shown in timeline charts |
| KPS window | 1000 ms | Time window used for rolling KPS |
| Peak search radius | 2 points | Range used to find local peaks during smoothing |
| PNG resolution | 300 DPI | Image output quality and file size |
| Early-cycle threshold | 100 ms | Early-peak threshold used during smoothing |
| Smoothing fallback threshold | 20 | Threshold for switching to the fallback smoothing method |
| Minimum peak position | 5 ms | Ignore peaks that occur too early during smoothing |

### Summary CSV

The GUI exports a summary for each replay and lane by default. It includes press/release sample counts, median and 90th-percentile press duration, mean absolute deviation of press duration, and maximum rolling KPS. The CSV is saved in that run's `analysisNN` folder.

### Replay Comparison

Select at least two replays in the GUI and click **Compare Selected Replays** to generate a per-lane comparison chart of median press durations. The legend includes player names and mods; `n` beside a data point indicates the number of press samples used to calculate the median for that lane. Replays can only be compared when they have the same `beatmap_hash`.

## Analysis Modes

- `0`: Press-duration distribution (milliseconds).
- `1`: Release-interval distribution (milliseconds).
- `2`: Press duration over play time; outputs a line chart and per-lane scatter plots by default.
- `3`: Release interval over play time; outputs a line chart and per-lane scatter plots by default.
- `4`: Rolling KPS (keystrokes per second) over play time; outputs a line chart and per-lane/total KPS charts by default.
- `5`: Number of zero-`time_delta` records over play time, with the total count, proportion of analyzed records, and records per minute. These values are not proof of stuttering or latency.
- `6`: Distribution of smoothed press durations.

## Command-Line Options

```powershell
.\.venv\Scripts\python.exe main.py --mode 0 --input-dir ".\osr files"
.\.venv\Scripts\python.exe main.py --mode all
.\.venv\Scripts\python.exe main.py --mode 3 --realtime-style both
.\.venv\Scripts\python.exe main.py --mode 4 --kps-style both
.\.venv\Scripts\python.exe main.py --mode 4 --output-dir ".\custom_output"
.\.venv\Scripts\python.exe main.py --mode all --summary-csv
.\.venv\Scripts\python.exe main.py --mode 0 --compare-replays
```

## Build a Windows EXE

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\build_exe.bat
```

The executable is created at `dist\VSRG_Total_Analyzer.exe`. The build process also bundles the `osrparse` package metadata required by the application.
