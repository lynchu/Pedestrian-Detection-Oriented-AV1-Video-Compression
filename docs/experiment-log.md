# 實驗紀錄

這份紀錄依時間順序記下每個實驗的指令、關鍵數字，以及根據結果做出的下一步決定。第一輪的偵測排程實驗（區塊 ROI，CRF 36／44）見 [detector-method.md](detector-method.md) 與 [latency.md](latency.md)，結果在 `results/schedules/`。

本紀錄的實驗機器：AMD Ryzen 9 8945HS、32 GB、Windows 11，只用 CPU。Python 3.12.16、FFmpeg 8.0.1、SVT-AV1 v4.0.1（conda-forge）、numpy 2.2.6、opencv 4.12.0、onnxruntime 1.23.2。

| 實驗 | 程式 | 結果目錄 |
|---|---|---|
| 碼率–偵測曲線 | `experiments/rate_curve.py` | `results/rate_curve/` |
| 區塊 ROI 上限 | `experiments/roi_offsets.py ceiling` | `results/roi_ceiling/` |
| 區塊 ROI 偏移掃描 | `experiments/roi_offsets.py sweep [--aq0]` | `results/roi_offsets/`、`results/roi_offsets_aq0/` |
| 更細的保護範圍與背景模糊 | `experiments/roi_refinement.py` | `results/roi_refinement/` |
| 補框方法 | `experiments/box_propagation.py` | `results/box_propagation/`、`results/box_propagation_blur/` |
| 非同步推論延遲 | `experiments/async_latency.py` | `results/async_latency/` |
| 泛化到 9 段影片 | `experiments/generalization.py` | `results/generalization/` |

## 1. 碼率–偵測曲線（2026-12-17）

指令：`python experiments/rate_curve.py --resize`（約 6 分鐘）
結果：[points.csv](../results/rate_curve/points.csv)、[summary.md](../results/rate_curve/summary.md)、[selected.json](../results/rate_curve/selected.json)

| | 原片 AP50 | 開始下降的 CRF | CRF 60 | CRF 63 |
|---|---:|---|---|---|
| TUD（行人大，無 < 64 px 的框） | 0.868 | 只有 63 | 83.6 kbps，AP50 0.873（無損失） | 46.9 kbps，0.837（−3.1 pp） |
| PETS（遠處小行人） | 0.861 | 55 | 29.5 kbps，0.810（−5.1 pp） | 15.5 kbps，0.717（−14.4 pp） |

發現：

1. **排程實驗使用的 CRF 36／44 完全落在飽和區。** TUD 從 389 kbps 降到 84 kbps（約 1/4.6），AP50 都沒有下降，所以排程實驗裡 ±0.5 pp 的差異只是雜訊。
2. 相鄰 CRF 之間的 AP50 會上下跳動約 ±0.5 pp。因此 BD 計算改成先用最小平方法擬合 2 次曲線，再積分，主要指標改為 **BD-AP50**（相同碼率下平均多得的 AP50）。
3. **PETS 的小行人是瓶頸。** 小框（< 64 px）的 AP50 在 CRF 36 只有 0.33，CRF 60 降到 0.21，CRF 63 降到 0.16；大框則維持在 0.82–0.91。
4. **意外收穫（和 ROI 無關）：** 用 AV1 參考幀縮放（`--resize-mode 1 --resize-denom 16`，解碼尺寸不變）時，PETS 在相同碼率下平均多得 **+3.94 pp AP50**，相當於同樣 AP50 省 **35.7%** 碼率。TUD 只有 +0.21 pp（雜訊等級）。代價是人工框內 PSNR 下降 0.77 dB，也就是 PSNR 變差，偵測卻變好。列為後續實驗的對照組。

決定：之後的 CRF 範圍取「開始下降的 CRF − 6」到 63，每段 6 點，TUD 為 57–63，PETS 為 49–63。

## 2. 區塊 ROI 的上限：人工框 ROI（2026-12-17）

指令：`python experiments/roi_offsets.py ceiling`（約 15 分鐘），以及 `python experiments/bootstrap.py roi_ceiling <clip> <family> <anchor> --reps 500`
結果：[summary.md](../results/roi_ceiling/summary.md)、[points.csv](../results/roi_ceiling/points.csv)、[bootstrap.csv](../results/roi_ceiling/bootstrap.csv)

CRF 範圍：TUD 57–63，PETS 49–63，每組 6 點。BD-AP50 為相同碼率下平均多得的 AP50。CI 為以 15 幀為一個區塊、配對重抽 500 次的 95% 信賴區間。

| 片段 | 設定（vs 基準） | BD-AP50 (pp) | 95% CI | BD-rate AP50 | BD-PSNR 人工框 |
|---|---|---:|---|---:|---:|
| PETS | 人工框 −24／背景 0（排程實驗的偏移） vs base | +0.00 | [−0.63, +0.72] | +1.3% | −0.19 dB |
| PETS | 人工框 −24／背景 +24 vs base | +0.88 | [−0.24, +1.98] | −11.6% | +0.32 dB |
| PETS | 人工框 −48／背景 +16 vs base | +0.48 | — | −7.0% | −0.17 dB |
| PETS | **無 ROI、`--aq-mode 0`** vs base | **+3.83** | **[+1.64, +5.39]** | **−38.6%** | **+1.76 dB** |
| PETS | 人工框 −24／0 + aq0 vs base aq0 | −1.12 | [−1.82, −0.43] | +16.9% | −0.43 dB |
| TUD | 人工框 −24／0 vs base | −0.11 | [−0.63, +0.38] | +6.6% | −0.43 dB |
| TUD | 人工框 −24／+24 vs base | +0.05 | [−0.50, +0.55] | +1.1% | −0.16 dB |
| TUD | 無 ROI、aq0 vs base | −0.01 | [−0.89, +0.79] | −3.9% | +0.71 dB |

發現：

1. **區塊 ROI 即使用完美的人工框，等碼率下也沒有收益**（PETS +0.00 pp、TUD −0.11 pp）。排程實驗看不到收益的根本原因在 SVT 區塊 ROI 機制本身，換更好的偵測器或排程都不會改變這個結果。
2. 只降行人區 QP 時，人工框 PSNR 雖然上升，但 64×64 區塊含有大量背景，碼率增加更多，所以 BD 為負。改成行人降、背景升（−24／+24）可以抵銷這部分成本，PETS 變成 +0.88 pp，但信賴區間包含 0。
3. **SVT 預設的 AQ（aq-mode 2，依 TPL 調整 delta-q）是最大的影響因素。** 關閉後，PETS 在相同碼率下 AP50 +3.8 pp（顯著），人工框 PSNR +1.8 dB；在相同 CRF 下碼率約降 35%。推測 TPL 把位元分配給時間上被大量參考的靜態背景，對偵測幫助不大。TUD 的 AP50 沒有變化，但 PSNR 的 BD-rate 有 −12%。
4. 在 aq0 上再加 −24／0 的區塊 ROI，會**顯著變差**（−1.1 pp）。

決定：
- 判斷標準是「人工框 ROI 的 BD-rate 需 < 0」。−24／0 未通過，雙向偏移在 PETS 上邊緣通過，所以仍做偏移掃描，看 YOLO 框搭配雙向偏移的表現。
- 偏移掃描增加一組以 aq0 為基準的掃描（行人 −8／−16／−24 × 背景 0／+8／+16），確認在 aq0 上是否有任何 ROI 設定有正收益。
- **新的候選方法：`--aq-mode 0`（以及參考幀縮放）。** 這兩個都是標準 AV1 編碼器參數，傳送端不需要跑偵測，之後當成比較基準。

## 3. 區塊 ROI 偏移掃描：YOLO 自適應框（2026-12-17）

指令：`python experiments/roi_offsets.py sweep --fgs -8 -16 -24 -40 -63 --bgs 0 8 16 24`（預設 AQ，20 組），以及 `... sweep --aq0 --fgs -8 -16 -24 --bgs 0 8 16`（aq0，9 組），共約 1 小時
結果：[roi_offsets/summary.md](../results/roi_offsets/summary.md)、[roi_offsets_aq0/summary.md](../results/roi_offsets_aq0/summary.md)、[roi_offsets/bootstrap.csv](../results/roi_offsets/bootstrap.csv)

| 片段 | 設定 | BD-AP50 (pp) | 95% CI | BD-rate AP50 |
|---|---|---:|---|---:|
| PETS | YOLO −8／+24 vs base（20 組中最佳） | +0.88 | [−0.06, +1.90] | −10.8% |
| PETS | YOLO −16／+24 vs base | +0.72 | [−0.15, +1.60] | −10.3% |
| PETS | YOLO −24／0 vs base | −0.42 | [−1.00, +0.30] | +6.4% |
| TUD | YOLO −16／+24 vs base（最佳） | +0.25 | [−0.28, +0.85] | −6.8% |
| PETS | YOLO −24／+16 aq0 vs base aq0（aq0 中最佳） | −0.17 | [−0.97, +0.78] | +3.5% |

發現：

1. **背景必須升 QP。** 所有正收益的設定，背景偏移都是 +16 或 +24。背景 0 的設定在 YOLO 框下為 −0.42 pp。
2. YOLO 框的最佳結果（PETS +0.88 pp）和人工框上限（+0.88 pp）幾乎相同，表示偵測和排程誤差不是瓶頸，區塊 ROI 機制能帶來的收益就這麼多。不過這是 20 組中挑出的最佳值，有多重比較的偏差，而且 CI 仍包含 0。
3. **在 aq0 上，9 組 ROI 設定全部 ≤ 0。** 關閉 AQ 後，再用 64×64 區塊 ROI 重新分配位元沒有幫助。
4. 綜合比較：在 PETS 上，最佳 ROI（+0.88 pp，需要傳送端跑偵測）明顯不如**單純關閉 AQ（+3.83 pp，不需要偵測）**。TUD 上所有方法都在雜訊範圍內。

決定：下一步使用 −16／+24（兩段影片都排在前段的設定），所有 ROI 與背景模糊組加上 `--aq-mode 0`，並以 base aq0 為主要比較基準。重點是看像素級背景模糊能否在 aq0 之上再提升。

## 4. 更細的保護範圍與背景模糊（2026-12-17）

指令：`python experiments/roi_refinement.py --aq0 --oracle --fg -16 --bg 24`（約 40 分鐘）
結果：[summary.md](../results/roi_refinement/summary.md)、[points.csv](../results/roi_refinement/points.csv)、[bootstrap.csv](../results/roi_refinement/bootstrap.csv)

| 片段 | 設定 | vs | BD-AP50 (pp) | 95% CI | BD-rate AP50 |
|---|---|---|---:|---|---:|
| PETS | **YOLO 自適應框 + 背景模糊 σ=2 + aq0** | base aq0 | **+2.48** | **[+0.67, +4.49]** | −31.2% |
| PETS | 同上 | 一般 AV1 | **+6.54** | **[+3.06, +9.27]** | −57.7% |
| PETS | YOLO 框 + 模糊 σ=4 + aq0 | base aq0 | +1.58 | [−0.22, +3.57] | −24.6% |
| TUD | **YOLO 自適應框 + 背景模糊 σ=4 + aq0** | base aq0 | **+1.79** | **[+1.23, +2.56]** | −27.8% |
| TUD | 同上 | 一般 AV1 | **+1.55** | **[+0.71, +2.56]** | −30.9% |
| TUD | YOLO 框 + 模糊 σ=2 + aq0 | base aq0 | +0.90 | [+0.35, +1.70] | −9.2% |
| PETS | 人工框 + 模糊 σ=4 + aq0（上限） | base aq0 | +7.61 | [+4.28, +11.34] | −62.8% |
| TUD | 人工框 + 模糊 σ=4 + aq0（上限） | base aq0 | +2.32 | [+1.44, +3.38] | −32.5% |
| PETS | ROI 重疊 ≥25% + aq0 | base aq0 | −0.12 | [−1.04, +0.82] | +2.0% |
| PETS／TUD | ROI 小框加強（−48） + aq0 | base aq0 | −0.69／−0.16 | — | +11%／+7% |
| PETS | 參考幀縮放（half） | base | +5.22 | — | −32.3% |
| PETS | 參考幀縮放（half） | base aq0 | −1.17 | — | +8.8% |

發現：

1. **背景模糊是第一個在兩段影片上都顯著有效的方法。** 它是像素級的，而且不依賴 SVT 的 64×64 segment，輸出仍是標準 AV1 碼流，接收端不需要任何修改。對 aq0 的 BD-rate 為 −9% 到 −31%。
2. 在 aq0 之上，64×64 區塊 ROI 的各種改良（重疊門檻、小框加強）仍然全部 ≤ 0。**區塊 ROI 這條路可以結束了。**
3. 收益來源（逐點比較）：
   - TUD σ=4 在 CRF 60.5 時，FP 從 224 降到 112，召回率不變，主要靠減少背景誤報。
   - PETS σ=2 則同時提高召回率（0.831 → 0.853）和小框 AP（0.189 → 0.295）：碼率降低後，同一個 CRF 下位元集中到行人身上。
4. **人工框上限有標註洩漏的問題，不能當成公平上限。** 人工框以外全部被模糊，等於直接告訴接收端哪裡沒有人，所以 FP 掉到約一半。它只能說明「傳送端的框越準，收益越大」。
5. **風險**：傳送端漏掉的行人會被模糊，接收端就更難偵測。PETS 中 YOLO 版和人工框版的差距，大部分來自小行人被漏掉。這也讓補框方法（覆蓋率）直接影響 AP。
6. 參考幀縮放相對一般 AV1 有 +5.2 pp，但比 aq0 差，因為縮放模式下 SVT 會忽略 AQ 設定（兩組輸出的碼率完全相同）。不再列入。

決定：補框實驗改用「背景模糊 σ=2 + aq0」來評估，基準為 base aq0。這是 PETS 的最佳 σ；TUD 的最佳值是 4，但為了兩段一致，統一使用 2。

## 5. 稀疏偵測的補框與非同步推論（2026-12-17）

### 5.1 補框方法的覆蓋率（離線）

指令：`python experiments/box_propagation.py --coverage-only`
結果：[coverage.csv](../results/box_propagation/coverage.csv)

| 片段 | 間隔 | 偵測次數 | 沿用上次的框 | 等速外推 | 光流 |
|---|---:|---:|---:|---:|---:|
| PETS | 1 | 179 | 99.51%（每幀偵測） | | |
| PETS | 4 | 45 | 97.95% | 98.12% | 99.58% |
| PETS | 8 | 23 | 93.40% | 93.34% | 97.87% |
| PETS | 12 | 15 | 87.16% | 86.27% | **96.77%** |
| TUD | 12 | 15 | 97.99% | 97.74% | 98.98% |

（數值為人工框像素中被保護的比例。）光流讓 PETS 在間隔 12 幀時的覆蓋率從 87% 提高到 97%；間隔 8 幀加光流的覆蓋率和每 4 幀沿用上次的框相同。等速外推沒有幫助。

### 5.2 搭配背景模糊的 AP（離線）

指令：`python experiments/box_propagation.py --blur 2 --rules hold flow`（σ=2 + aq0，基準 base aq0）
結果：[summary.md](../results/box_propagation_blur/summary.md)、[bootstrap.csv](../results/box_propagation_blur/bootstrap.csv)

| 片段 | 比較 | BD-AP50 (pp) | 95% CI |
|---|---|---:|---|
| PETS | 間隔 12＋光流 vs base aq0 | +3.19 | [+1.46, +5.08] |
| TUD | 間隔 12＋光流 vs base aq0 | +1.00 | [+0.32, +1.87] |
| PETS | 間隔 12＋光流 vs 每幀偵測 | −0.05 | [−0.78, +0.60] |
| TUD | 間隔 12＋光流 vs 每幀偵測 | +0.04 | [−0.32, +0.53] |
| PETS | 間隔 12：光流 vs 沿用上次的框 | +0.54 | [−0.74, +1.69] |
| TUD | 間隔 8：光流 vs 沿用上次的框 | +0.33 | [−0.05, +0.72] |

所有排程在 PETS 的 BD-AP 都落在 +3.0 到 +3.8 pp，TUD 落在 +0.8 到 +1.2 pp。**每 12 幀偵測一次（8.4% 的推論）加光流，和每幀偵測沒有可測得的差異。** 光流對 AP 的提升不顯著，但能讓人工框 PSNR 不下降：PETS 在間隔 12 時，沿用上次的框為 −0.77 dB，光流為 +0.08 dB。

### 5.3 非同步推論的延遲（TUD，25 fps）

指令：`python experiments/async_latency.py --clip tud --crf 60 --aq 0 --blur 2 --modes base sync4 async4 async4-flow sync12 async12 async12-flow`
實作：[live_svt_multi.c](../experiments/live_svt_multi.c) 擴充自 `scripts/live_svt.c`，支援任意偏移（最多 8 個 segment）、可設定 CRF 與 AQ，並可在 Windows 上用 zig 0.17.1 編譯；[async_latency.py](../experiments/async_latency.py) 為測試主程式。
結果：[async_latency/](../results/async_latency/)。每種模式 3 輪 × 179 幀，有節流（25 fps）。

| 模式 | 偵測 | P50／P95 (ms) | 超過 40 ms | 前處理平均 | 框平均落後 | AP50（單點 CRF 60） | kbps |
|---|---:|---:|---:|---:|---:|---:|---:|
| base（aq0，無模糊） | 0 | 6.9／18.6 | 0.0% | 0.0 ms | — | 0.866 | 78.0 |
| sync4（fixed4 排程） | 45 | 30.2／89.1 | 44.3% | 21.4 ms | 1.5 | 0.869 | 71.5 |
| async4 | 45 | 13.1／31.0 | 0.0% | 6.7 ms | 3.5 | 0.861 | 70.3 |
| async4-flow | 45 | 16.9／32.9 | 0.7% | 9.3 ms | 3.5 | 0.865 | 70.4 |
| sync12 | 15 | 13.2／80.7 | 14.3% | 10.9 ms | 5.5 | 0.859 | 71.2 |
| **async12** | **15** | 12.5／**26.5** | **0.0%** | 5.8 ms | 7.4 | 0.862 | 69.7 |
| async12-flow | 15 | 14.4／29.0 | 0.0% | 7.7 ms | 7.4 | 0.861 | 69.8 |

發現：

1. 這台機器的 base P95 為 18.6 ms，和排程實驗在 Apple M4 Max 上的 18.3 ms 幾乎相同，量測方式可以互相比較。
2. **把偵測移到背景執行緒後，超過 40 ms 的影格從 44% 降到 0%**，P95 從 89 ms 降到 26–31 ms。剩下的前處理成本主要是背景模糊本身（約 5–6 ms，三個平面各做一次 Gaussian）。
3. 第一版光流對每個框、每一幀都重新找特徵點，每幀多花約 10 ms；改成每次偵測只找一次、之後每幀做一次批次 LK 後，降到約 2 ms。
4. 單一 CRF 下各模式的 AP50 差異在 ±0.5 pp 內，屬於雜訊等級；精度比較以上面的 BD 結果為準。非同步的框平均落後 3.5–7.4 幀，但模糊範圍本身有 8 px 的邊界緩衝，加上背景模糊造成的損失不大，所以 AP 沒有明顯下降。

決定：最終系統為 **YOLO 每 12 幀非同步偵測 + 光流補框 + 背景模糊 σ=2 + `--aq-mode 0`**。下一步把它和一般 AV1、aq0、區塊 ROI 放到更多片段上比較。

## 6. 泛化到 9 段 MOT15 片段

指令：
1. `python scripts/prepare_inputs.py --local eth-bahnhof eth-sunnyday eth-pedcross2 kitti-17 adl-rundle-6 venice-2 tud-campus`
2. `python experiments/generalization.py --reps 300`（約 1.5–2 小時，兩段 1080p 佔大部分時間）

步驟：每段先跑傳送端偵測，再做 base CRF 粗掃（48／54／58／61／63）。依規則選 6 點 CRF 階梯：取 AP 比原片低 ≥2 pp 的最小 CRF 再減 6，若沒有這樣的點就從 57 開始，一路到 63（見 [ladders.json](../results/generalization/ladders.json)）。在階梯上跑 5 個家族：`base`、`base aq0`、`block roi`（自適應排程 −24/0）、`blur adaptive`（每 4 幀偵測、模糊 σ=2、aq0）、`final`（每 12 幀偵測＋光流、模糊 σ=2、aq0）。BD 以二次擬合計算，CI 為 15 幀區塊 bootstrap（300 次）。

結果：[summary.md](../results/generalization/summary.md)（逐段表格）、[bd.csv](../results/generalization/bd.csv)（含 BD-rate 與人工框 PSNR）、[bootstrap.csv](../results/generalization/bootstrap.csv)。

| 比較（BD-AP50, pp） | 平均 | 中位數 | 為正 | 顯著為正 | 顯著為負 |
|---|---:|---:|---:|---:|---:|
| **final vs base** | **+2.84** | **+2.61** | 7/9 | **5** | 0 |
| final vs base aq0 | +1.92 | +1.57 | 7/9 | 6 | 0 |
| blur adaptive vs base aq0 | +1.58 | +0.98 | 7/9 | 6 | 1 |
| block roi vs base | −0.14 | −0.19 | 3/9 | 0 | 0 |
| base aq0 vs base | +0.90 | +0.42 | 6/9 | 3 | 0 |

final vs base 的 BD-rate（相同 AP50 下的碼率變化）：PETS −69%、venice-2 −64%、kitti-17 −42%、eth-sunnyday −32%、eth-bahnhof −30%、TUD −19%、tud-campus −6%、adl-rundle-6 +3%、eth-pedcross2 +33%；中位數 −30%。曲線平坦的片段 BD-rate 外插不穩定，以 BD-AP 為主。

發現：

1. **區塊 ROI（YOLO −24/0）在 9 段上都沒有顯著差異**（−0.40 到 +0.32 pp），和排程實驗「看不到收益」的觀察一致，也證實問題出在 segment ROI 機制本身，不在測試片段。
2. **最終系統在 9 段中有 5 段顯著優於一般 AV1，沒有一段顯著變差。** 收益最大的是 base AP 隨碼率快速下降的片段（PETS、ETH-Bahnhof、ETH-Sunnyday、KITTI-17、Venice-2）。
3. 沒有收益的三段（tud-campus、eth-pedcross2、adl-rundle-6）的共同點是 **base 的 AP–碼率曲線幾乎平坦**：CRF 48→63 只掉 2–7 pp，壓縮不是偵測的瓶頸，前處理沒有發揮空間。eth-pedcross2 與 adl-rundle-6 的原片 AP 也只有 0.63–0.66，錯誤主要來自偵測器本身（遮擋、極小或密集人群），傳送端漏掉的人會被模糊，這是模糊方案在這兩段略為負向的可能原因。adl-rundle-6 的 blur adaptive 是唯一顯著為負的結果（−0.70 pp）。
4. 收益可以拆成兩部分：`--aq-mode 0` 本身平均 +0.90 pp（3 段顯著），背景模糊＋稀疏偵測再多 +1.92 pp（6 段顯著）。每 12 幀偵測的 final 甚至略優於每 4 幀的 blur adaptive，和補框實驗的結論一致：稀疏偵測加光流不會損失精度。
5. 人工框 PSNR 在 9 段中有 8 段上升（final vs base BD-PSNR −0.22 到 +1.55 dB），代表位元確實轉移到行人身上，不只是偵測器的偏好。

注意事項：
- 接收端偵測器和傳送端是同一個 YOLOX-Tiny，背景模糊可能剛好去掉這個模型容易誤判的紋理；換成不同的接收端模型時，收益大小需要重新驗證。
- 傳送端漏偵的行人會被模糊，對「所有行人都必須保留」的應用有風險；可以把模糊強度降到 σ=1–2，或對低分框（0.1–0.25）也保留。
- 每段只有 71–179 幀，CI 依賴區塊 bootstrap 的假設；人工框結果含標註洩漏，只作為上限參考。
