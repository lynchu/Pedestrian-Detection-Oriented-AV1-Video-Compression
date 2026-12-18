# 行人偵測、ROI 產生與任務評分

## 模型與軟體

使用 Megvii YOLOX-Tiny 的官方 COCO 預訓練 ONNX 權重。模型輸入是 416 × 416 的 BGR float32 像素，維持原比例縮放並在右側、下側以 114 補滿；解碼網格步長為 8、16、32。執行環境是 ONNX Runtime 1.23.2、CPUExecutionProvider、2 個 intra-op threads、1 個 inter-op thread、OpenCV 4.12.0.88、NumPy 2.2.6。測試目錄含模型，重新下載後可比對 SHA-256 `427cc366d34e27ff7a03e2899b5e3671425c262ea2291f88bb942bc1cc70b0f7`。[YOLOX-Tiny 官方權重](https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_tiny.onnx) · [作者的 ONNX 推論範例](https://github.com/Megvii-BaseDetection/YOLOX/blob/main/demo/ONNXRuntime/onnx_inference.py)

接收端固定以同一個模型逐幀辨識 person。FFmpeg 將所有參考與編碼片以相同的 limited-range BT.601 輝度矩陣轉為 BGR24。將 objectness 與 COCO person 分數相乘，保留分數 ≥ 0.01 的候選，再做單類別 NMS（IoU 0.45）。發送端產生 ROI 另要求分數 ≥ 0.25。只要偵測框與某個 64×64 區塊相交，該區塊的 SVT 量化偏移為 −24，其餘為 0。未呼叫模型的影格沿用上次的原座標。

## 三種排程

- **逐幀**每幀都呼叫模型。
- **固定間隔**在 0、4、8 等零起算幀號呼叫模型。
- **自適應**每四幀最多一個名額，首幀強制偵測。逐幀把畫面做面積縮小成 64×48 灰階，計算其與前一幀灰階差異大於 12 的像素比例 m。只用過去影格維護 m 的指數移動平均值及絕對偏差，更新率 1/8。從每個四幀窗口選擇第一個 m 大於最近平均值加上 1/4 倍偏差的時刻，否則在窗口最後一幀偵測；相鄰呼叫最少隔兩幀。以上參數在主實驗前固定。兩段各 179 幀的實際呼叫數都是逐幀 179、固定 45、自適應 45。一個未滿四幀的片尾窗口可能省略呼叫。

生成離線品質實驗的 map 時，每段來源先逐幀計算候選，按排程取用候選以保持可重現。記錄中的呼叫數指排程實際選取的幀數。離線步驟的牆上時間不適合估計省下的運算或低延遲效益。線上實驗另用相同 Scheduler/Detector 在選定影格才進行即時推論。

## 指標

MOT15 的逐幀人工框（valid > 0）只用於評分。將原始左上角減 1、保持浮點寬高，裁到畫面內。接收端每幀按信心排序，每個預測只配對到 IoU 最大且尚未配對的人工框，IoU ≥ 0.5 才算 TP。各片段分別匯集所有影格的預測，依信心排序，將插值精確率包絡線對召回率積分為單一行人類別 AP50，候選最低分數為 0.01。在信心 0.25 下另報 precision、recall、TP、FP。「首次偵測延後」指從某個軌跡在片段中首次出現標註，到首次成功配對有信心預測的影格差。全部漏掉的軌跡獨立計數，不納入平均延後。包含起始影格已出現的行人與片尾截斷的軌跡；此量測反映特定標註與模型。接收端仍每幀做推論。

`results/schedules/runs/<clip>/*.boxes.jsonl` 保存各片段的偵測；`*.trace.jsonl` 保存發送端排程決策與生效偵測框。幀號為零起算，座標為半開的 x0、y0、x1、y1，最後一項是信心分數。`entry_delays.csv` 的 first_gt_frame1 與 first_match_frame1 保留 MOT 的一起算幀號。

## 重跑

在 av1-final 目錄執行。先產生 maps，再執行專題的編碼程式產生所有 IVF，之後用另兩條指令推論與評分。`pets` 換成 `tud` 即可重跑另一段。

```sh
uv run --script pipeline/detect_run.py pets source
uv run --script pipeline/detect_run.py pets base-36 full-36 fixed4-36 adaptive-36 base-44 full-44 fixed4-44 adaptive-44
uv run --script pipeline/task_score.py pets source base-36 full-36 fixed4-36 adaptive-36 base-44 full-44 fixed4-44 adaptive-44
```

以 `--artifact-dir results/schedules/latency` 指定低延遲版本的 IVF 與結果目錄，以 `tud` 指定使用對應的參考幀與人工框。
