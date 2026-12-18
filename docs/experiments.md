# 實驗框架與 Windows 環境

`experiments/` 中的實驗回答排程實驗留下的問題：操作點是否有壓縮損失、區塊 ROI 機制能否在等碼率下帶來收益、如何做更精細的保護，以及如何在不增加延遲的前提下減少偵測。每一步的數字與決定記錄在 [experiment-log.md](experiment-log.md)。

所有比較都使用 BD 指標，每組 6 個 CRF 點，先以最小平方法擬合再積分：

- **BD-AP50**（主要）：相同碼率下平均多得的 AP50（pp），正值較好。
- **BD-rate**：相同 AP50 所需的碼率，負值較好。

信賴區間用 `experiments/bootstrap.py` 計算：以 15 幀為一個區塊，所有操作點配對重抽。單點的 ΔAP（±0.5 pp）屬於雜訊等級，不作為主要結論。

## 環境（Windows，Git Bash）

在專案根目錄執行，只需一次：

```sh
mkdir -p .tools && curl -fsSL -o .tools/micromamba.exe https://github.com/mamba-org/micromamba-releases/releases/latest/download/micromamba-win-64
MAMBA_ROOT_PREFIX="$PWD/.tools/mamba" .tools/micromamba.exe create -y -p ./.venv -f environment.yml
# micromamba 在 Windows 上跑 pip 那一步會找錯 prefix，改用環境內的 pip：
./.venv/python.exe -m pip install numpy==2.2.6 opencv-python-headless==4.12.0.88 onnxruntime==1.23.2 pillow==12.1.1
export PATH="$PWD/.venv/Library/bin:$PWD/.venv:$PATH" PYTHONIOENCODING=utf-8
python scripts/check_assets.py || true                       # 下載並核對 YOLOX-Tiny 權重
python scripts/prepare_inputs.py --local tud pets            # 從 MOT15 重建 Y4M 與 gt.txt（見下方說明）
for c in tud pets; do python pipeline/detect_run.py $c source --artifact-dir work/sender/$c; done
```

之後每個 shell 都要先執行 `export PATH=...` 那一行（FFmpeg、SvtAv1EncApp 位於 `.venv/Library/bin`）。

**跨平台差異**：conda-forge 的 FFmpeg 8.0.1 解 MOT15 JPEG 的結果和 macOS 版有像素級差異，因此 Y4M 的 SHA-256 不同，人工標註 gt.txt 則完全一致。`--local` 會接受這個差異，並把本機 hash 寫到 `inputs/<clip>/local.json`。傳送端偵測也因此在本機重跑，結果放在 `work/sender/`。和 `results/schedules/runs/` 的 trace 相比，排程呼叫只差 0–4 幀，ROI 圖有 2–17% 的行數不同。本機 base-36 為 389.0 kbps、AP50 0.8715，macOS 為 388.4 kbps、0.8691。

## 共用框架

`experiments/harness.py`：

- 編碼參數與 `scripts/encode.py` 相同（preset 8、lp 2、keyint 100、random access）。
- 接收端使用未修改的 YOLOX-Tiny，對每一幀解碼結果做偵測，評分用 `pipeline/task_score.evaluate`。
- 另外記錄實際 kbps、人工框內 PSNR-Y、背景 PSNR-Y、AP50（全部、小框 < 64 px、大框）。
- `block_grid` 是 `pipeline/detector.grid_for` 的擴充版，支援背景正偏移、guard 環、重疊門檻與小框加強。
- 編碼結果、接收端偵測、ROI 圖與模糊後的 Y4M 快取在 `work/`（不進 git，約 6 GB），結果表放在 `results/<experiment>/`。

## 指令

| 實驗 | 指令 | 問題 |
|---|---|---|
| 碼率曲線 | `python experiments/rate_curve.py --resize` | 哪些 CRF 會讓偵測明顯下降？ |
| ROI 上限 | `python experiments/roi_offsets.py ceiling` | 用人工框（完美框）時，SVT 區塊 ROI 有沒有收益？ |
| 偏移掃描 | `python experiments/roi_offsets.py sweep --fgs -8 -16 -24 -40 -63 --bgs 0 8 16 24`，以及 `sweep --aq0 --fgs -8 -16 -24 --bgs 0 8 16` | YOLO 框的最佳偏移是？ |
| 更細的保護 | `python experiments/roi_refinement.py --aq0 --oracle --fg -16 --bg 24` | 像素級背景模糊能否突破 64×64 的限制？ |
| 補框 | `python experiments/box_propagation.py --coverage-only`，以及 `--blur 2 --rules hold flow` | 偵測間隔拉長時，補框能否維持效果？ |
| 非同步延遲 | `python experiments/async_latency.py --clip tud --crf 60 --aq 0 --blur 2 --modes base sync4 async4 async4-flow sync12 async12 async12-flow` | 非同步推論的延遲是多少？ |
| 泛化 | `python scripts/prepare_inputs.py --local <7 段>`，然後 `python experiments/generalization.py` | 結論能否推廣到 9 段影片？ |
| 信賴區間 | `python experiments/bootstrap.py <experiment> <clip> <family> <anchor> --reps 500` | — |

非同步延遲需要 C 編譯器：`./.venv/python.exe -m pip install ziglang`，`async_latency.py` 會自動用 zig 編譯 [live_svt_multi.c](../experiments/live_svt_multi.c)。

## 報告與簡報

```sh
./.venv/python.exe -m pip install matplotlib python-docx python-pptx pymupdf   # 只有產生報告需要
python report/make_figures.py && python report/make_figures.py --lang en
python report/build_report.py && python report/build_report.py --lang en      # deliverables/*.docx
python report/build_slides.py                                                 # deliverables/*.pptx
powershell -File report/export_pdf.ps1 -Docx deliverables/<報告>.docx          # 需要 Word：更新目錄並匯出 PDF
```
