# 行人偵測導向的 AV1 影片壓縮

以 TUD-Stadtmitte 和 PETS09-S2L1 的 358 幀比較一般 AV1、逐幀 YOLOX-Tiny、每四幀偵測及固定預算自適應偵測。書面報告、可編輯簡報與可播放的對照影片都在 deliverables 目錄。團隊可直接用報告和影片說明方法、結果及限制。

## 成品

- **report.pdf** 為繁體中文期末報告，**report.html** 為含內嵌圖片的可編輯來源。
- **presentation.pptx** 為口頭報告投影片。
- **demo.mp4** 依序播放 TUD 和 PETS 的較低碼率組。左欄青色為傳送端決定保護的 AV1 區塊，中、右欄橘色為解碼後的一般與自適應版本在接收端偵測出的行人。標題顯示本幀是否重新執行 YOLO。示範影片為方便播放另轉 H.264，所有正式評分直接使用 AV1。
- **results/operating-points.csv** 整合 16 個離線操作點的實際碼率、PSNR-Y、AP50、召回率與相對基準的百分點差。
- **results/latency-summary.csv** 為 TUD 低延遲實驗。每種模式保留三輪 paced 量測及一輪不限速試驗，原始逐幀數據、實際碼流、接收端評分在 results/latency。
- **results/coverage.csv** 記錄各排程的呼叫數、舊框年齡與行人區塊利用率；runs 中每個片段的 entry_delays.csv 可查個別行人何時第一次被接收端模型偵測。

## 重跑

在 macOS 上使用 uv、Python 3.12、FFmpeg / FFprobe 8.0.1、SvtAv1EncApp 4.0.1、C 編譯器與 pkg-config。原生計時工具還需透過 pkg-config 找到 SvtAv1Enc、libswscale 和 libavutil。使用 Apple M4 Max 的 CPU 執行 ONNX Runtime，實測未使用 GPU。執行環境與模型的 hash 保存在程式及素材說明中。

在此目錄執行以下指令。會重建同名實驗輸出，若要比較另一台機器的結果，可先將專案複製到另一個資料夾。本機已有物件偵測模型及參考 Y4M；在僅解壓專案程式包的新環境，指令會從作者及 MOTChallenge 下載並核對所需素材。完整重跑產生新的測量表與影片，定稿報告保留本次實測值。

```sh
sh reproduce.sh
```

1. `scripts/check_assets.py` 檢查輸入與權重；`scripts/prepare_inputs.py` 依官方資料檔的 byte range 重建兩段 Y4M。
2. `detector.py` 實作模型、三種排程及 64×64 ROI 區塊圖；`detect_run.py` 產生 0-based 的 trace 和 ROI map。離線實驗快取所有原始影格的模型輸出供各排程選用，原生測時僅在排程觸發時呼叫模型。
3. `scripts/encode.py` 依每個片段的兩個基準碼率尋找最接近的 ROI 操作點。runs 裡每個 IVF 都有同名 JSON 記錄實際試過的 CRF 和封包大小。`scripts/score_pixels.py` 核對每個輸出的亮度誤差、畫格數及時間軸。
4. `task_score.py` 讀取每個接收端實際解碼的逐幀偵測框，按 MOT 人工標註配對，產生 AP50、precision、recall、首次偵測延遲。偵測與排程細節見 detector-method.md。
5. `scripts/latency.py` 現場編譯 `scripts/live_svt.c`，以 PTS 將輸入幀和可取得的輸出封包配對。發布與接收使用同一單調時鐘，內容包含真正的推論與封包等候。執行測時期間請單獨執行此實驗。
6. `scripts/summarize.py` 整合碼率與任務測量表；`scripts/demo.py` 使用實際碼流與原始逐幀決策輸出示範影片。

## 來源及解讀

資料取自 [MOT15](https://motchallenge.net/data/2D_MOT_2015/)，模型為 [YOLOX-Tiny](https://github.com/Megvii-BaseDetection/YOLOX)，編碼使用 [SVT-AV1](https://github.com/AOMediaCodec/SVT-AV1)。ROI 編碼策略只使用來源影像。GT 只用於正式評分與另列的人工框前導實驗。兩段來源都是公開訓練序列，本專題直接使用凍結模型。每個片段的 AP 按本片全部預測計算，不同幀率的片段分別呈現。離線近似碼率和即時共同 CRF 回答不同問題，請依據報告對應表格引用數據。

## 人工框前導實驗

results/pilot-human-boxes.csv 保存先前 TUD 四個編碼版本的測量。可用同一個 inputs/tud/reference.y4m 與 gt.txt，以 `uv run --script scripts/measure_y.py map inputs/tud/reference.y4m inputs/tud/gt.txt human.map` 建立人工框 ROI，再用 `scripts/encode.py` 中相同的 SVT 參數編碼。一般版 CRF 36，ROI 三版的 CRF 分別為 36、38 與 37.75。

專案 ZIP 內收錄定稿、程式、編碼成品、逐幀記錄及量測結果，省略可由上游重新取得的兩份 Y4M 與模型權重。已解壓或位於本機的完整素材均由 SHA-256 核對，原圖下載來源列在 inputs 各片段的 source.json。
