# VSRG Total Analyzer

[English](README.md) | 繁體中文

osu!mania `.osr` Replay 分析與圖表工具

## 專案介紹

VSRG Total Analyzer 會讀取 osu!mania 的 `.osr` replay，分析逐幀按鍵輸入，並將按壓時間、放開間隔、KPS 等資料整理成圖表與 CSV 摘要。你可以用命令列批次分析，也可以使用桌面 GUI 選擇 replay、調整分析參數、比較同一張譜的多次遊玩結果。

本工具呈現的是 replay 檔案所記錄的資料，不是硬體輸入延遲或遊戲判定精度的直接測量。尤其 Mode 5 的 `time_delta = 0` 只代表 replay 中存在零時間差記錄，不能單憑此結果判定遊戲卡頓或輸入延遲。

## 主要功能

- 提供七種 replay 分析模式，產生按壓/放開時間分布、時間序列、KPS 與零時間差記錄圖表。
- GUI 支援繁體中文、簡體中文與英文；新設定預設使用繁體中文，語言選擇會保存至下次啟動。
- GUI 可批次選取 `.osr`、取消後續分析工作、選擇輸出資料夾，以及調整圖表時間範圍、KPS 視窗、平滑參數和 PNG 解析度。
- 匯出每條 lane 的按壓/放開統計 CSV。
- 比較同一張 beatmap 的多個 replay，觀察各 lane 的按壓時間中位數差異。

## 安裝與執行

在 Windows PowerShell 建立環境並安裝套件：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 命令列

將 `.osr` replay 放入 `osr files` 資料夾，執行：

```powershell
.\.venv\Scripts\python.exe main.py
```

每次執行會在 `analysis` 資料夾中建立新的編號資料夾：

```text
analysis/
  analysis01/
    replay-name_graph01.png
    analysis_summary.csv
  analysis02/
    replay-name_graph01.png
```

同一次分析多個 replay 時，各 replay 的圖表會放在以檔名（不含 `.osr` 副檔名）命名的子資料夾中。例如 `first.osr` 的圖表會放在 `analysis01/first/first_graph01.png`。圖檔會依產生順序編號；摘要 CSV 與 replay 比較圖則放在該次的 `analysisNN` 資料夾。可用 `--output-dir` 指定 `analysis` 資料夾的上層位置。

### 桌面 GUI

```powershell
.\.venv\Scripts\python.exe gui.py
```

GUI 可在上方的語言選單切換介面語言。使用「設定數值參數...」可調整以下項目；輸入值會驗證並與 GUI 的資料夾設定一併保存。

| 參數 | 預設值 | 用途 |
| --- | ---: | --- |
| 圖表時間上限 | 160 ms | 分布圖範圍及時間序列圖的按壓時間顯示上限 |
| KPS 計算視窗 | 1000 ms | 滾動 KPS 使用的時間視窗 |
| 峰值搜尋半徑 | 2 點 | 平滑處理時尋找局部峰值的範圍 |
| PNG 解析度 | 300 DPI | 圖片輸出品質及檔案大小 |
| 早期週期判定門檻 | 100 ms | 平滑處理的早期峰值判定參數 |
| 平滑 fallback 門檻 | 20 | 決定是否改用備用平滑方式的門檻 |
| 最小峰值位置 | 5 ms | 平滑處理時忽略過早出現的峰值 |

### 摘要 CSV

GUI 預設會匯出每個 replay、每條 lane 的摘要，包含按壓/放開樣本數、按壓時間中位數與第 90 百分位數、按壓時間平均絕對偏差，以及最高滾動 KPS。CSV 會存入該次的 `analysisNN` 資料夾。

### Replay 比較

在 GUI 選取至少兩個 replay 並按「比較所選 replay」，會產生各 lane 的按壓時間中位數比較圖。圖例包含玩家與 mods，資料點旁的 `n` 表示該 lane 用來計算中位數的按壓樣本數。只有 `beatmap_hash` 相同的 replay 才能比較。

## 分析模式

- `0`：按壓時間分布（毫秒）。
- `1`：放開間隔分布（毫秒）。
- `2`：按壓時間隨遊玩時間變化；預設輸出折線圖與每條 lane 的散佈圖。
- `3`：放開間隔隨遊玩時間變化；預設輸出折線圖與每條 lane 的散佈圖。
- `4`：滾動 KPS（每秒按鍵數）隨遊玩時間變化；預設輸出折線圖與分 lane/總 KPS 圖。
- `5`：依遊玩時間繪製零 `time_delta` 記錄數，並標示記錄總數、佔分析記錄的比例及每分鐘記錄數。這些數值不等同於卡頓或延遲證據。
- `6`：平滑後的按壓時間分布。

## 命令列選項

```powershell
.\.venv\Scripts\python.exe main.py --mode 0 --input-dir ".\osr files"
.\.venv\Scripts\python.exe main.py --mode all
.\.venv\Scripts\python.exe main.py --mode 3 --realtime-style both
.\.venv\Scripts\python.exe main.py --mode 4 --kps-style both
.\.venv\Scripts\python.exe main.py --mode 4 --output-dir ".\custom_output"
.\.venv\Scripts\python.exe main.py --mode all --summary-csv
.\.venv\Scripts\python.exe main.py --mode 0 --compare-replays
```

## 建置 Windows EXE

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\build_exe.bat
```

EXE 會建立在 `dist\VSRG_Total_Analyzer.exe`。建置流程會一併複製應用程式所需的 `osrparse` 套件中繼資料。
