"""Build the project report (Word) in Chinese or English from results/ and report/figures*/.

    python report/make_figures.py [--lang en]
    python report/build_report.py [--lang en]       # -> deliverables/*.docx
    powershell -File report/export_pdf.ps1 -Docx <docx>   # Word: update TOC, save, export PDF
"""
import argparse
import csv
import json
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / "experiments"), str(ROOT / "pipeline")]
from docx_kit import CENTER, INK2, Report  # noqa: E402
from harness import clip_info  # noqa: E402

ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("--lang", choices=("zh", "en"), default="zh")
LANG = ap.parse_args().lang
ZH = LANG == "zh"
RES = ROOT / "results"
FIG = HERE / ("figures" if ZH else "figures_en")
OUT = ROOT / "deliverables" / ("行人偵測導向AV1影片壓縮_報告.docx" if ZH else "Pedestrian-Detection-Oriented_AV1_Compression_Report.docx")


def L(zh, en):
    return zh if ZH else en


def rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def fmt(v, d=2):
    return f"{float(v):+.{d}f}"


R = Report(LANG, FIG)
P, H, bullets, table, figure = R.P, R.H, R.bullets, R.table, R.figure
W = R.text_w

# ------------------------------------------------------------------ data
boot = {(r["clip"], r["family"], r["anchor"]): r for r in rows(RES / "generalization/bootstrap.csv")}
bd = {(r["clip"], r["family"], r["anchor"]): r for r in rows(RES / "generalization/bd.csv")}
ladders = json.loads((RES / "generalization/ladders.json").read_text())
meta = json.loads((FIG / "meta.json").read_text())
CLIPS = ["tud", "pets", "tud-campus", "eth-bahnhof", "eth-sunnyday", "eth-pedcross2", "kitti-17", "adl-rundle-6",
         "venice-2"]
NAMES = {"tud": "TUD-Stadtmitte", "pets": "PETS09-S2L1", "tud-campus": "TUD-Campus", "eth-bahnhof": "ETH-Bahnhof",
         "eth-sunnyday": "ETH-Sunnyday", "eth-pedcross2": "ETH-Pedcross2", "kitti-17": "KITTI-17",
         "adl-rundle-6": "ADL-Rundle-6", "venice-2": "Venice-2"}
op = rows(RES / "schedules/operating-points.csv")
lat = {r["mode"]: r for r in rows(RES / "schedules/latency-summary.csv")}
cov = rows(RES / "schedules/coverage.csv")


def ci(clip, fam, anchor):
    r = boot[(clip, fam, anchor)]
    s = f"{fmt(r['bd_ap50_pp'])} [{fmt(r['ci95_lo'], 1)}, {fmt(r['ci95_hi'], 1)}]"
    return f"**{s}**" if float(r["ci95_lo"]) > 0 or float(r["ci95_hi"]) < 0 else s


def summary(fam, anchor):
    v = [float(boot[(c, fam, anchor)]["bd_ap50_pp"]) for c in CLIPS]
    pos = sum(float(boot[(c, fam, anchor)]["ci95_lo"]) > 0 for c in CLIPS)
    neg = sum(float(boot[(c, fam, anchor)]["ci95_hi"]) < 0 for c in CLIPS)
    return (f"{statistics.mean(v):+.2f}", f"{statistics.median(v):+.2f}", f"{sum(x > 0 for x in v)}/9", str(pos), str(neg))


S_FINAL = summary("final", "base")
rates = sorted(float(bd[(c, "final", "base")]["bd_rate_ap50_pct"]) for c in CLIPS)
MEDIAN_RATE = rates[len(rates) // 2]
SCHED = {"base": L("一般 AV1", "Plain AV1"), "full": L("逐幀 ROI", "Every-frame ROI"),
         "fixed4": L("固定每 4 幀", "Fixed, every 4th"), "adaptive": L("自適應", "Adaptive")}

# ------------------------------------------------------------------ cover
for _ in range(4):
    R.doc.add_paragraph()
P(L("行人偵測導向的低碼率 AV1 影片壓縮", "Pedestrian-Detection-Oriented AV1 Video Compression"), "Title", CENTER)
P(L("從 64×64 區塊 ROI 到像素級背景模糊：觀察、診斷與優化",
    "From 64×64 block ROI to pixel-level background blur: observations, diagnosis and optimization"),
  align=CENTER, size=14, color=INK2)
R.doc.add_paragraph()
P(L("視訊壓縮　期末專題", "Video Compression · Final Project"), align=CENTER, size=11, color=INK2)
P(L("2026 年 12 月", "December 2026"), align=CENTER, size=11, color=INK2)
for _ in range(3):
    R.doc.add_paragraph()
R.callout(L("一段話結論", "Summary in one paragraph"), [L(
    "傳送端先偵測行人、再讓 AV1 把位元留給行人，接收端能否在相同碼率下找到更多人？我們先用 SVT-AV1 的 64×64 區塊 ROI 搭配三種偵測排程實作，"
    "結果在任何排程下都看不出收益。逐步診斷後發現原因有三：操作點沒有壓縮損失、區塊 ROI 機制本身在等碼率下無效（連人工標註框也一樣），"
    "以及 64×64 區塊太粗。據此改成「關閉 AQ＋行人框外的像素級背景模糊＋每 12 幀非同步偵測與光流補框」後，"
    f"9 段 MOT15 影片的接收端 AP50 在相同碼率下平均提高 {S_FINAL[0]} pp，{S_FINAL[3]} 段顯著、0 段顯著變差，"
    f"達到相同 AP50 所需碼率的中位數變化約 {MEDIAN_RATE:.0f}%；每幀處理時間 P95 維持在 40 ms 以內。",
    "Can a sender that detects pedestrians and steers AV1's bits towards them help a remote detector find more people at "
    "the same bitrate? A first implementation with SVT-AV1's 64×64 block ROI and three detection schedules showed no gain "
    "under any schedule. Step-by-step diagnosis found three causes: the operating points had no compression loss, the block "
    "ROI mechanism itself does not help at equal bitrate (even with human-annotated boxes), and 64×64 blocks are too coarse. "
    "Switching to \"AQ off + pixel-level blur outside the pedestrian boxes + asynchronous detection every 12th frame with "
    f"optical-flow box updates\" raises receiver AP50 at equal bitrate by {S_FINAL[0]} pp on average over 9 MOT15 clips, "
    f"significantly on {S_FINAL[3]} and significantly worse on none; the median bitrate change at equal AP50 is about "
    f"{MEDIAN_RATE:.0f}%, and the per-frame P95 stays under 40 ms.")])
R.page_break()

R.toc(L("目錄", "Contents"))
R.page_break()

# ------------------------------------------------------------------ abstract
H(L("摘要", "Abstract"), 1)
P(L("本專題研究「為機器偵測而壓縮」的 AV1 編碼：攝影機端（傳送端）先用 YOLOX-Tiny 找出行人，再讓編碼器優先保留行人區域；遠端（接收端）"
    "解碼後以同一個偵測器找人，用 MOT15 的人工標註計算 AP50。目標是在相同碼率下提高接收端的偵測準確度，同時控制傳送端的運算與延遲。",
    "This project studies AV1 encoding for machine detection. A camera-side sender finds pedestrians with YOLOX-Tiny and "
    "lets the encoder favour those regions; a remote receiver decodes the stream, runs the same detector and is scored with "
    "AP50 against MOT15 human annotations. The aim is higher receiver accuracy at the same bitrate, at a bounded sender "
    "compute and latency cost."))
P(L("第一輪實作以 SVT-AV1 的 ROI 地圖把行人所在的 64×64 區塊 qindex 降 24，並比較逐幀、固定每 4 幀與自適應三種偵測排程。"
    "稀疏排程省下 74.9% 的偵測呼叫，AP50 與逐幀相差不到 0.25 pp；但三種 ROI 相對一般 AV1 都只有 ±0.7 pp 的差異，同步偵測還讓逐幀模式的"
    "P95 延遲達 398 ms。這些觀察引出三個疑問：操作點是否真的有壓縮損失？區塊 ROI 機制能否在等碼率下帶來收益？64×64 的保護範圍是否太粗？",
    "The first implementation lowers the qindex of the 64×64 blocks around pedestrians by 24 through an SVT-AV1 ROI map and "
    "compares three detection schedules: every frame, every 4th frame and adaptive. The sparse schedules save 74.9% of the "
    "detector calls and stay within 0.25 pp AP50 of every-frame detection, yet all three ROI versions are within ±0.7 pp of "
    "plain AV1, and synchronous every-frame detection pushes the P95 latency to 398 ms. These observations raise three "
    "questions: do the operating points lose anything to compression, can block ROI help at equal bitrate at all, and is "
    "64×64 protection too coarse?"))
P(L("後續實驗逐一回答：(1) CRF 36／44 的 AP50 與未壓縮原片相同，比較必須移到 CRF 49–63 的低碼率區；(2) 即使用人工標註框當 ROI，區塊 ROI 的 "
    "BD-AP50 仍為 +0.00 pp，反而是關閉 SVT-AV1 預設的 AQ（`--aq-mode 0`）在 PETS 上帶來 +3.83 pp；(3) 改在像素層級把行人框外的背景模糊，"
    "在 aq0 之上再提高 0.9–2.5 pp。最後以每 12 幀非同步偵測加 LK 光流補框，把推論量降到 8.4%、超過 40 ms 的影格從 44% 降到 0%。",
    "Further experiments answer them in turn: (1) at CRF 36 / 44 AP50 equals the uncompressed source, so comparisons must "
    "move to CRF 49–63; (2) even with human-annotated boxes block ROI gives a BD-AP50 of +0.00 pp, whereas turning off "
    "SVT-AV1's default adaptive quantization (`--aq-mode 0`) gives +3.83 pp on PETS; (3) blurring the background outside "
    "the pedestrian boxes at the pixel level adds 0.9–2.5 pp on top of aq0. Finally, asynchronous detection every 12th "
    "frame with LK optical-flow box updates cuts inference to 8.4% of frames and the share of frames over 40 ms from 44% "
    "to 0%."))
P(L(f"在 9 段 MOT15 影片上，最終系統相對一般 AV1 的 BD-AP50 平均 **{S_FINAL[0]} pp**（中位數 {S_FINAL[1]}），{S_FINAL[3]} 段顯著為正、"
    f"{S_FINAL[4]} 段顯著為負；區塊 ROI 在 9 段上都沒有顯著差異。收益和「壓縮對偵測造成多少損失」高度相關（Spearman ρ = "
    f"{meta['spearman_headroom']:.2f}）。輸出仍是標準 AV1 碼流，接收端不需修改；代價是背景畫質下降，因此適合以機器偵測為主的應用。",
    f"Over 9 MOT15 clips the final pipeline reaches a mean BD-AP50 of **{S_FINAL[0]} pp** against plain AV1 (median "
    f"{S_FINAL[1]}), significantly positive on {S_FINAL[3]} clips and significantly negative on {S_FINAL[4]}; block ROI "
    f"shows no significant difference on any clip. The gain tracks how much compression hurts detection (Spearman ρ = "
    f"{meta['spearman_headroom']:.2f}). The output is a standard AV1 stream and the receiver is unchanged; the price is a "
    "degraded background, so the method suits machine-oriented applications."))

# ------------------------------------------------------------------ 1 intro
H(L("1　前言", "1　Introduction"), 1)
H(L("1.1　問題情境", "1.1　Problem"), 2)
P(L("街景監視或交通分析常把影片壓縮後傳到遠端，再由伺服器跑行人偵測。頻寬有限時，一般編碼器會把位元平均分給整個畫面，"
    "但遠處的行人可能只有幾十個像素，最先被壓壞。如果傳送端知道行人在哪裡，就有機會把位元集中到這些區域，讓接收端在相同碼率下找回更多人。",
    "Street surveillance and traffic analytics often compress video and run pedestrian detection on a remote server. With "
    "limited bandwidth a general-purpose encoder spreads bits over the whole frame, while distant pedestrians, only a few "
    "dozen pixels tall, are the first to be destroyed. A sender that knows where the pedestrians are could concentrate bits "
    "there, so the receiver finds more people at the same bitrate."))
P(L("這個想法有兩個成本：傳送端要跑偵測器（運算與延遲），而且省下的位元必須真的轉移到行人身上。本專題同時衡量這兩件事：",
    "The idea has two costs: the sender must run a detector (compute and latency), and the saved bits must actually move to "
    "the pedestrians. The project measures both:"))
bullets([
    L("**偵測收益**：接收端 AP50 在相同碼率下是否提高（以整條碼率–AP50 曲線的 BD 指標比較）。",
      "**Detection gain**: does receiver AP50 rise at equal bitrate (compared with BD metrics over full rate–AP50 curves)?"),
    L("**傳送端成本**：偵測呼叫次數、每幀處理時間 P95，以及超過 25 fps 幀期（40 ms）的影格比例。",
      "**Sender cost**: detector calls, per-frame P95 processing time and the share of frames over the 25 fps frame period (40 ms)."),
])
H(L("1.2　研究路線：每一步的觀察如何決定下一步", "1.2　Research path: how each observation shaped the next step"), 2)
P(L("專題不是一次設計完成，而是「實作 → 觀察 → 診斷 → 優化」的循環。表 1 整理每一步的動機與結論，後續各章依此順序展開。",
    "The project was not designed in one go but grew through cycles of implementation, observation, diagnosis and "
    "optimization. Table 1 lists the motivation and outcome of each step; the following chapters follow the same order."))
table([L("步驟", "Step"), L("動機（前一步的觀察）", "Motivation (previous observation)"), L("做法", "What we did"),
       L("結果與啟發", "Outcome and what it suggested")],
      [[L("① 偵測排程", "① Detection schedules"), L("傳送端要偵測多頻繁才夠？", "How often must the sender detect?"),
        L("區塊 ROI（−24）＋逐幀／每 4 幀／自適應，CRF 36、44 碼率配對", "Block ROI (−24) with every-frame / every-4th / adaptive schedules, rate-matched at CRF 36, 44"),
        L("稀疏排程省 75% 呼叫且不掉 AP；但所有 ROI 和一般 AV1 只差 ±0.7 pp，同步偵測延遲過高", "Sparse schedules save 75% of calls at no AP cost, but every ROI is within ±0.7 pp of plain AV1 and synchronous detection is too slow")],
       [L("② 碼率–偵測曲線", "② Rate–detection curve"), L("壓縮後 AP50 ≈ 原片：操作點也許沒有損失", "Compressed AP50 ≈ source: maybe no loss to recover"),
        L("一般 AV1 從 CRF 36 掃到 63", "Plain AV1 swept from CRF 36 to 63"),
        L("CRF 36／44 位於飽和區 → 改在 CRF 49–63 用 BD 指標比較", "CRF 36 / 44 are saturated → compare at CRF 49–63 with BD metrics")],
       [L("③ 區塊 ROI 上限", "③ Block-ROI ceiling"), L("人工框前導中 ROI 區 PSNR 反而較低", "In a human-box pilot the ROI PSNR was even lower"),
        L("人工框 ROI、29 組偏移、關閉 AQ", "Human-box ROI, 29 offset pairs, AQ off"),
        L("人工框也 +0.00 pp；關 AQ +3.83 pp；aq0 上 ROI 全 ≤ 0 → 改用像素級方法", "+0.00 pp even with human boxes; AQ off +3.83 pp; any ROI on aq0 ≤ 0 → go pixel-level")],
       [L("④ 背景模糊", "④ Background blur"), L("64×64 保護區只有 18% 在行人框內", "Only 18% of the protected 64×64 area lies on pedestrians"),
        L("框外 Gaussian 模糊後再編碼", "Gaussian-blur outside the boxes before encoding"),
        L("兩段都顯著：PETS +2.48、TUD +0.90～1.79 pp（vs aq0）", "Significant on both: PETS +2.48, TUD +0.90 to +1.79 pp (vs aq0)")],
       [L("⑤ 稀疏非同步偵測", "⑤ Sparse asynchronous detection"), L("同步偵測讓 25–44% 影格超過 40 ms", "Synchronous detection puts 25–44% of frames over 40 ms"),
        L("每 12 幀偵測＋光流補框；偵測移到背景執行緒", "Detect every 12th frame + flow box updates; detection on a worker thread"),
        L("AP 與逐幀相同；超時 0%", "Same AP as every-frame detection; 0% over the frame period")],
       [L("⑥ 泛化", "⑥ Generalization"), L("目前只驗證兩段影片", "Only two clips tested so far"),
        L("9 段 MOT15、5 種方法", "9 MOT15 clips, 5 methods"),
        L(f"平均 {S_FINAL[0]} pp，{S_FINAL[3]}/9 顯著；收益集中在壓縮會傷害偵測的影片", f"Mean {S_FINAL[0]} pp, {S_FINAL[3]}/9 significant; gains where compression hurts detection")]],
      [2.4, 4.2, 4.6, 5.2], L("研究路線", "Research path"), size=8.5)
H(L("1.3　主要貢獻", "1.3　Contributions"), 2)
bullets([
    L("一套可重現的評估框架：碼率–AP50 曲線、BD-AP50／BD-rate，以及配對區塊 bootstrap 信賴區間，取代容易被雜訊左右的單點比較。",
      "A reproducible evaluation framework: rate–AP50 curves, BD-AP50 / BD-rate and paired block-bootstrap confidence "
      "intervals instead of single rate-matched points that noise can dominate."),
    L("證明 SVT-AV1 的 64×64 區塊 ROI 在等碼率下沒有偵測收益（人工框上限 +0.00 pp），以及預設 AQ 會把位元分給對偵測無益的靜態背景。",
      "Evidence that SVT-AV1's 64×64 block ROI gives no detection gain at equal bitrate (human-box ceiling +0.00 pp) and that "
      "the default AQ spends bits on static background that does not help detection."),
    L("一個只改編碼前像素、輸出標準 AV1 的方法（背景模糊），在 9 段影片上平均提高 " + S_FINAL[0] + " pp、BD-rate 中位數約 "
      f"{MEDIAN_RATE:.0f}%。", "A method that changes only the pixels before encoding and keeps a standard AV1 stream (background "
      f"blur), with a mean gain of {S_FINAL[0]} pp and a median BD-rate of about {MEDIAN_RATE:.0f}% over 9 clips."),
    L("每 12 幀非同步偵測＋光流補框，在 8.4% 的推論量下維持逐幀偵測的準確度，並讓每幀延遲維持在 40 ms 內。",
      "Asynchronous detection every 12th frame with optical-flow box updates keeps every-frame accuracy at 8.4% of the "
      "inference and every frame within 40 ms."),
])
P(L("圖 1 以 PETS09-S2L1 的一幀，逐步呈現最終系統對影像做的處理（下一頁）。",
    "Figure 1 shows, step by step on one PETS09-S2L1 frame, what the final pipeline does to the image (next page)."))
R.orientation(True)
figure("fig01_pipeline.png", L(
    "最終系統的處理流程。上排為整張影格，下排放大白色虛線框內的區域。傳送端每 12 幀偵測一次（②），以光流把框帶到目前影格（③），"
    "框外擴並柔化成保護遮罩（④），把遮罩外的背景模糊（⑤）後以 `--aq-mode 0` 編碼；接收端照常解碼與偵測（⑥⑦）。"
    "此幀在約 15 kbps 下，最終系統命中 8/8 人，一般 AV1 只有 3/8。",
    "The final pipeline. Top: whole frame; bottom: the white dashed box enlarged. The sender detects every 12th frame (②), "
    "moves the boxes to the current frame with optical flow (③), dilates and softens them into a protection mask (④), "
    "blurs the background outside it (⑤) and encodes with `--aq-mode 0`; the receiver decodes and detects as usual (⑥⑦). "
    "At about 15 kbps the final pipeline finds 8/8 people in this frame, plain AV1 3/8."), width=26.1)
R.orientation(False)

# ------------------------------------------------------------------ 2 glossary
H(L("2　專有名詞簡介", "2　Terms"), 1)
P(L("以下整理本報告會用到的術語。熟悉影像壓縮與物件偵測的讀者可以跳過。",
    "Terms used in this report; readers familiar with video coding and object detection can skip this chapter."))
gl = [
    ("AV1", L("AOMedia 制定的開放、免授權金的影像編碼標準，壓縮效率高於 H.264／HEVC。",
              "Open, royalty-free video coding standard from AOMedia, more efficient than H.264 / HEVC.")),
    ("SVT-AV1", L("開源的 AV1 編碼器，速度快、適合即時應用。本報告使用 4.0.1 版、preset 8。",
                  "Open-source AV1 encoder, fast enough for real-time use. Version 4.0.1, preset 8 throughout.")),
    (L("CRF（Constant Rate Factor）", "CRF (Constant Rate Factor)"),
     L("固定品質模式的參數。SVT-AV1 的範圍是 1–63，數值越大量化越粗、碼率越低。碼率由畫面內容決定，因此比較不同方法要在多個 CRF 下畫出整條曲線。",
       "Constant-quality parameter; 1–63 in SVT-AV1, higher means coarser quantization and lower bitrate. The bitrate depends "
       "on content, so methods are compared over whole curves of several CRFs.")),
    (L("量化與 qindex", "Quantization and qindex"),
     L("量化把轉換後的係數除以步長再取整數，是失真的主要來源。AV1 用 0–255 的 qindex 表示量化步長，CRF 的 1 單位約等於 4 個 qindex。",
       "Quantization divides transform coefficients by a step size and rounds them; it is the main source of distortion. AV1 "
       "expresses the step as a qindex from 0 to 255; one CRF unit is about 4 qindex.")),
    (L("超級區塊（superblock）", "Superblock"), L("AV1 的最大編碼單位，本報告為 64×64 像素。SVT-AV1 的 ROI 以這個尺寸為單位。",
                                                "AV1's largest coding unit, 64×64 pixels here; SVT-AV1's ROI works at this granularity.")),
    (L("ROI 與 segment", "ROI and segments"),
     L("ROI（Region of Interest）對重要區塊給較細的量化。SVT-AV1 的 `--roi-map-file` 為每個 64×64 區塊指定 qindex 偏移，每幀最多 8 種偏移（AV1 的 segment 上限）。本報告稱之為「區塊 ROI」。",
       "ROI (region of interest) coding quantizes important blocks more finely. SVT-AV1's `--roi-map-file` gives every 64×64 "
       "block a qindex offset, at most 8 different offsets per frame (AV1's segment limit). This report calls it block ROI.")),
    (L("AQ 與 TPL", "AQ and TPL"),
     L("AQ（adaptive quantization）是編碼器自動調整各區塊量化的機制。SVT-AV1 預設 `--aq-mode 2`，依 TPL（temporal dependency model）估計區塊被後續影格參考的程度，常被參考的區塊（通常是靜態背景）給較細的量化。`--aq-mode 0` 關閉這個調整。",
       "AQ (adaptive quantization) lets the encoder adjust quantization per block. SVT-AV1 defaults to `--aq-mode 2`, which "
       "uses TPL (temporal dependency model) to give finer quantization to blocks that later frames reference often (usually "
       "static background). `--aq-mode 0` turns this off.")),
    ("kbps", L("每秒千位元，碼率單位。本報告以實際 AV1 視訊封包大小計算。", "Kilobits per second; computed from the actual AV1 video packet sizes.")),
    ("PSNR", L("峰值訊噪比（dB），衡量重建畫面和原圖的差距，越高越好。本報告分別計算人工框內、背景與全畫面的亮度 PSNR。",
               "Peak signal-to-noise ratio (dB) between reconstruction and source, higher is better; reported for luma inside the "
               "human boxes, in the background and over the full frame.")),
    ("YOLOX-Tiny", L("輕量的單階段物件偵測模型，COCO 預訓練、不重新訓練。傳送端和接收端都用它（ONNX Runtime、CPU），輸入 416×416。",
                     "Light one-stage object detector, COCO-pretrained and not retrained, used at sender and receiver (ONNX "
                     "Runtime, CPU, 416×416 input).")),
    ("IoU", L("兩個框交集面積除以聯集面積。偵測框與標註框 IoU ≥ 0.5 才算偵測正確。",
              "Intersection over union of two boxes; a detection is correct when IoU with a ground-truth box is ≥ 0.5.")),
    ("AP50", L("IoU 門檻 0.5 下的平均精確度（Average Precision），綜合召回率與精確度，介於 0–1，越高越好。",
               "Average precision at IoU 0.5; combines recall and precision, 0–1, higher is better.")),
    (L("Recall／Precision／FP", "Recall / precision / FP"),
     L("召回率＝找到的行人比例；精確度＝偵測框中真的是行人的比例；FP＝誤報數。以分數 ≥ 0.25 的框計算。",
       "Recall = share of pedestrians found; precision = share of detections that are pedestrians; FP = false positives. "
       "Computed on boxes with score ≥ 0.25.")),
    (L("BD-rate／BD-AP50", "BD-rate / BD-AP50"),
     L("Bjøntegaard Delta：把兩種方法的品質–碼率曲線各自擬合後，在共同範圍內積分比較。BD-AP50（pp）是相同碼率下平均多得的 AP50；BD-rate（%）是達到相同 AP50 所需碼率的變化，負值代表省碼率。",
       "Bjøntegaard delta: fit each method's quality–rate curve and integrate the difference over the shared range. BD-AP50 "
       "(pp) is the mean AP50 gained at equal bitrate; BD-rate (%) is the bitrate change at equal AP50, negative = saving.")),
    (L("pp（百分點）", "pp (percentage points)"), L("AP50 從 0.80 變 0.83 稱為 +3 pp。", "AP50 going from 0.80 to 0.83 is +3 pp.")),
    (L("區塊 bootstrap 信賴區間", "Block-bootstrap confidence interval"),
     L("把影片切成每 15 幀一塊，有放回地重抽區塊、重算 BD-AP50，重複 300–1000 次取 2.5%／97.5% 分位數。用區塊是因為相鄰影格高度相關。信賴區間不含 0 即視為顯著。",
       "Cut the clip into 15-frame blocks, resample blocks with replacement, recompute BD-AP50 300–1000 times and take the "
       "2.5 / 97.5% percentiles. Blocks keep the strong correlation between neighbouring frames. An interval excluding 0 is "
       "called significant.")),
    (L("Gaussian 模糊與 σ", "Gaussian blur and σ"), L("以高斯核平滑影像，σ（像素）越大越模糊。模糊移除高頻細節，讓編碼器在該區域花的位元變少。",
                                                   "Smoothing with a Gaussian kernel; larger σ (pixels) blurs more. Blur removes "
                                                   "high-frequency detail, so the encoder spends fewer bits there.")),
    (L("光流（Lucas–Kanade, LK）", "Optical flow (Lucas–Kanade, LK)"),
     L("估計像素在相鄰影格間移動量的方法。本報告用它把最近一次偵測的框移到目前影格的位置。",
       "Estimates how pixels move between frames; used here to move the latest detected boxes to the current frame.")),
    (L("同步／非同步偵測", "Synchronous / asynchronous detection"),
     L("同步：偵測完成才編碼這一幀，偵測時間直接加到延遲上。非同步：偵測在背景執行緒進行，編碼器使用最新可用的框。",
       "Synchronous: a frame is encoded only after detection finishes, adding the detection time to the latency. "
       "Asynchronous: detection runs on a worker thread and the encoder uses the newest boxes available.")),
    (L("P95 延遲與 40 ms", "P95 latency and 40 ms"), L("95% 的影格處理時間低於此值。25 fps 時每幀只有 40 ms，超過就會延誤後續影格。",
                                                   "95% of frames are processed faster than this. At 25 fps a frame has 40 ms; "
                                                   "slower frames delay the following ones.")),
    ("MOT15", L("MOTChallenge 2015 多目標追蹤資料集，提供逐幀的行人人工標註框。", "MOTChallenge 2015 multi-object tracking dataset with per-frame human pedestrian annotations.")),
]
table([L("名詞", "Term"), L("說明", "Meaning")], [[f"**{a}**", b] for a, b in gl], [4.2, W - 4.2], L("專有名詞", "Terms"), size=9.5)

# ------------------------------------------------------------------ 3 setup
H(L("3　實驗設定", "3　Experimental setup"), 1)
H(L("3.1　資料", "3.1　Data"), 2)
P(L("所有影片取自 MOT15 公開訓練序列，依資料集幀序讀取 JPEG，轉成 8-bit limited-range YUV420 的 Y4M，作為編碼輸入與畫質參考。"
    "人工標註只用於評分（以及第 6 章的人工框上限實驗），不會進入正式的傳送端流程。前兩段（TUD-Stadtmitte、PETS09-S2L1）用於第 4–8 章的設計與診斷，"
    "第 9 章再加入 7 段驗證泛化。",
    "All clips are public MOT15 training sequences. The JPEG frames are read in dataset order and converted to 8-bit "
    "limited-range YUV420 Y4M, which is both the encoder input and the quality reference. Human annotations are used only "
    "for scoring (and for the human-box ceiling in Chapter 6), never in the sender pipeline. The first two clips "
    "(TUD-Stadtmitte, PETS09-S2L1) drive the design and diagnosis in Chapters 4–8; Chapter 9 adds 7 more to test "
    "generalization."))
info = {c: clip_info(c) for c in CLIPS}
table([L("片段", "Clip"), L("解析度", "Resolution"), "fps", L("幀數", "Frames"), L("特性", "Character"), L("用途", "Used in")],
      [[NAMES[c], f"{info[c][0]}×{info[c][1]}", f"{float(info[c][3]):g}", str(info[c][2]), d, u] for c, d, u in (
          ("tud", L("靜止攝影機、行人較大", "static camera, large pedestrians"), L("第 4–9 章", "Ch. 4–9")),
          ("pets", L("高處俯視、遠處小行人", "elevated view, small distant pedestrians"), L("第 4–9 章", "Ch. 4–9")),
          ("tud-campus", L("近距離、短片段", "close range, short"), L("第 9 章", "Ch. 9")),
          ("eth-bahnhof", L("移動攝影機、人群", "moving camera, crowd"), L("第 9 章", "Ch. 9")),
          ("eth-sunnyday", L("移動攝影機、強光", "moving camera, bright light"), L("第 9 章", "Ch. 9")),
          ("eth-pedcross2", L("移動攝影機、遮擋多", "moving camera, heavy occlusion"), L("第 9 章", "Ch. 9")),
          ("kitti-17", L("車載、低幀率", "vehicle-mounted, low frame rate"), L("第 9 章", "Ch. 9")),
          ("adl-rundle-6", L("高解析度、密集行人", "high resolution, dense"), L("第 9 章", "Ch. 9")),
          ("venice-2", L("高解析度、廣場遠景", "high resolution, wide square"), L("第 9 章", "Ch. 9")))],
      [2.8, 2.2, 1.1, 1.3, 5.6, 2.4], L("使用的 MOT15 片段（前 179 幀，短於 179 幀者取全部）",
                                         "MOT15 clips used (first 179 frames, or the whole clip if shorter)"), size=9)
H(L("3.2　偵測模型與編碼器", "3.2　Detector and encoder"), 2)
bullets([
    L("**偵測器**：官方 COCO 預訓練 YOLOX-Tiny ONNX 權重，輸入 416×416、只保留 person。物件分數乘類別分數排序，NMS IoU 0.45。"
      "傳送端採分數 ≥ 0.25 的框；接收端保留 ≥ 0.01 的候選來計算 AP50。",
      "**Detector**: official COCO-pretrained YOLOX-Tiny ONNX weights, 416×416 input, person class only, ranked by objectness × "
      "class score, NMS IoU 0.45. The sender keeps boxes with score ≥ 0.25; the receiver keeps candidates ≥ 0.01 for AP50."),
    L("**編碼器**：SVT-AV1 4.0.1，preset 8、lp 2、keyint 100、random access；CRF 以 0.25 為單位。延遲實驗改用低延遲模式"
      "（pred-struct 1、lookahead 0），透過原生 C API 逐幀送入 ROI 或模糊後的影格。",
      "**Encoder**: SVT-AV1 4.0.1, preset 8, lp 2, keyint 100, random access; CRF in quarter steps. Latency runs use "
      "low-delay mode (pred-struct 1, lookahead 0) through the native C API, feeding the ROI map or blurred frame per frame."),
    L("**接收端**：解碼後每一幀都跑同一個 YOLOX-Tiny，不做任何修改。", "**Receiver**: the same unmodified YOLOX-Tiny on every decoded frame."),
])
H(L("3.3　評估方法", "3.3　Evaluation"), 2)
bullets([
    L("**AP50**：每一幀的偵測依分數排序，與尚未配對的人工框以 IoU ≥ 0.5 配對；整段影片匯集後計算精確率包絡線下面積。另報召回率、FP、"
      "小框（高 < 64 px）AP50 與人工框內 PSNR-Y。",
      "**AP50**: per frame, detections in score order are matched to unmatched annotations at IoU ≥ 0.5; the area under the "
      "precision envelope is computed over the whole clip. Recall, FP, AP50 on small boxes (< 64 px tall) and PSNR-Y inside "
      "the human boxes are also reported."),
    L("**第一輪（第 4 章）**：每個 ROI 版本以 CRF 搜尋配對一般 AV1 在 CRF 36／44 的實際碼率（誤差 ≤ 1.1%），比較單點 ΔAP50。",
      "**First round (Chapter 4)**: each ROI version is CRF-searched to the actual bitrate of plain AV1 at CRF 36 / 44 "
      "(within 1.1%) and compared by single-point ΔAP50."),
    L("**CRF 階梯（第 5 章起）**：每段先粗掃 CRF 48／54／58／61／63，取 AP50 比原片低 ≥ 2 pp 的最小 CRF 再減 6 為起點"
      "（若都沒有則從 57 開始），到 63 之間取 6 個點。所有方法用同一組 CRF。",
      "**CRF ladder (from Chapter 5)**: a coarse sweep of CRF 48 / 54 / 58 / 61 / 63; the smallest CRF that loses ≥ 2 pp "
      "AP50 against the source, minus 6, starts the ladder (57 if none), with 6 points up to 63. All methods share it."),
    L("**BD 指標**：相鄰 CRF 的 AP50 會上下跳動約 ±0.5 pp，因此以最小平方法對 AP50–log(kbps) 擬合二次曲線再積分；主要指標是 BD-AP50，BD-rate 為輔。",
      "**BD metrics**: AP50 jumps by about ±0.5 pp between neighbouring CRFs, so a least-squares quadratic of AP50 over "
      "log(kbps) is fitted and integrated; BD-AP50 is primary, BD-rate secondary."),
    L("**信賴區間**：配對的 15 幀區塊 bootstrap（第 6–8 章 500 次、第 9 章 300 次），兩個方法使用同一組重抽樣本。",
      "**Confidence intervals**: paired 15-frame block bootstrap (500 resamples in Chapters 6–8, 300 in Chapter 9), with the "
      "same resampled frames for both methods."),
])
H(L("3.4　執行環境", "3.4　Environment"), 2)
P(L("第一輪排程與延遲實驗在 Apple M4 Max（macOS 26.2、uv、Python 3.12）執行；診斷、優化與泛化實驗在 AMD Ryzen 9 8945HS、32 GB RAM"
    "（Windows 11、micromamba 環境 `environment.yml`）執行。兩者都使用 SVT-AV1 4.0.1、FFmpeg 8.0.1、ONNX Runtime 1.23.2（CPU）。"
    "兩台機器的 FFmpeg 解出的 JPEG 有像素級差異，因此 Windows 端以 `prepare_inputs.py --local` 重建 Y4M、核對人工標註一致，並重跑傳送端偵測。"
    "交叉檢查：一般 AV1 CRF 36 在兩邊分別為 388.4／389.0 kbps、AP50 0.869／0.872；低延遲 base 的 P95 為 18.3／18.6 ms，結果可以互相比較。",
    "The first-round schedule and latency experiments ran on an Apple M4 Max (macOS 26.2, uv, Python 3.12); diagnosis, "
    "optimization and generalization ran on an AMD Ryzen 9 8945HS with 32 GB RAM (Windows 11, micromamba environment "
    "`environment.yml`). Both used SVT-AV1 4.0.1, FFmpeg 8.0.1 and ONNX Runtime 1.23.2 (CPU). The two FFmpeg builds decode "
    "the JPEGs with pixel-level differences, so on Windows `prepare_inputs.py --local` rebuilds the Y4M, checks that the "
    "annotations match and the sender detection is rerun. Cross-check: plain AV1 at CRF 36 gives 388.4 / 389.0 kbps and "
    "AP50 0.869 / 0.872 on the two machines, and the low-delay base P95 is 18.3 / 18.6 ms, so results are comparable."))

# ------------------------------------------------------------------ 4 first round
H(L("4　第一輪：區塊 ROI 與偵測排程", "4　First round: block ROI and detection schedules"), 1)
H(L("4.1　設計", "4.1　Design"), 2)
P(L("最直接的做法是利用編碼器現成的 ROI 介面：傳送端偵測到行人後，把與任一框相交的 64×64 區塊在 SVT-AV1 ROI 地圖中設為 qindex −24（約細 6 個 QP），"
    "其餘為 0。問題是偵測本身很貴，因此第一輪的重點放在「多久偵測一次」：",
    "The most direct approach uses the encoder's ROI interface: every 64×64 block touched by a detected pedestrian gets "
    "qindex −24 (about 6 QP finer) in the SVT-AV1 ROI map, the rest 0. Detection is expensive, so the first round focused on "
    "how often to detect:"))
table([L("策略", "Strategy"), L("何時產生新的行人框", "When new boxes are produced")],
      [[SCHED["base"], L("不偵測，使用 SVT-AV1 原有的碼率與畫質分配。", "No detection; SVT-AV1's own rate and quality allocation.")],
       [SCHED["full"], L("每幀跑 YOLOX-Tiny，使用當幀的框。", "YOLOX-Tiny on every frame, using that frame's boxes.")],
       [SCHED["fixed4"], L("第 0、4、8… 幀偵測，中間沿用最近一次的框。", "Detect on frames 0, 4, 8, …; reuse the latest boxes in between.")],
       [SCHED["adaptive"], L("每 4 幀一個名額，依畫面變動選幀：64×48 灰階相鄰幀差 > 12 的像素比例高於指數平均＋0.25 倍平均絕對偏差時觸發（更新權重 1/8），兩次呼叫至少隔兩幀，窗末有額度便執行。",
                             "One call per 4-frame window, placed by scene change: the share of 64×48 grey pixels changing by "
                             "> 12 must exceed its exponential mean + 0.25 × mean absolute deviation (update weight 1/8); calls "
                             "are at least two frames apart, and an unused call is spent at the window end.")]],
      [3.0, W - 3.0], L("第一輪的四種傳送端策略", "The four sender strategies of the first round"))
H(L("4.2　結果：偵測收益", "4.2　Results: detection gain"), 2)
figure("fig02_schedules.png", L("第一輪結果。(a) 三種排程在兩段影片、兩個碼率下相對一般 AV1 的 AP50 差異；(b) 同步偵測的每幀延遲。",
                                "First-round results. (a) AP50 difference of the three schedules against plain AV1 for two clips at "
                                "two bitrates; (b) per-frame latency with synchronous detection."))
data = []
for clip in ("tud", "pets"):
    for lvl in (36, 44):
        rr = {r["method"]: r for r in op if r["clip"] == clip and int(r["level"]) == lvl}
        b = rr["base"]
        data.append([("TUD" if clip == "tud" else "PETS") + f" / {lvl}", f"{float(b['kbps']):.1f}", f"{float(b['ap50']):.3f}",
                     *[fmt(rr[m]["delta_ap50_pp"]) for m in ("full", "fixed4", "adaptive")],
                     f"{float(b['roi_psnr_y_db']):.2f} / {float(rr['adaptive']['roi_psnr_y_db']):.2f}"])
table([L("片段 / CRF", "Clip / CRF"), "kbps", L("一般 AV1 AP50", "Plain AP50"), L("逐幀 ΔAP", "Every ΔAP"),
       L("每 4 幀 ΔAP", "4th ΔAP"), L("自適應 ΔAP", "Adapt. ΔAP"), L("ROI 區 PSNR 一般／自適應 (dB)", "ROI PSNR plain / adapt. (dB)")],
      data, [2.4, 1.6, 2.0, 1.9, 1.9, 2.0, 4.6], L("近似碼率下的 AP50 差異（pp，相對一般 AV1）", "AP50 difference at matched bitrate (pp vs plain AV1)"),
      align_right=(1, 2, 3, 4, 5))
bullets([
    L("稀疏排程只需 45 次呼叫（省 74.9%），相對逐幀 ROI 的 AP50 差距介於 −0.20 至 +0.24 pp：**偵測頻率不是瓶頸**。",
      "The sparse schedules need 45 calls (74.9% fewer) and stay within −0.20 to +0.24 pp of every-frame ROI: **detection "
      "frequency is not the bottleneck**."),
    L("三種 ROI 在較高碼率小幅高於一般 AV1、較低碼率略低，差異都在 ±0.7 pp 內，和雜訊同一個量級。",
      "All three ROI versions are slightly above plain AV1 at the higher rate and slightly below at the lower one, always "
      "within ±0.7 pp, the size of noise."),
    L("**ROI 區的 PSNR 反而比一般 AV1 低 0.2–0.4 dB**：為了配對碼率，ROI 版本整體 CRF 要調高，行人區也跟著變差。",
      "**The ROI region's PSNR is 0.2–0.4 dB lower than plain AV1**: to match the bitrate the ROI versions need a higher "
      "overall CRF, which also degrades the pedestrians."),
])
H(L("4.3　保護範圍", "4.3　What is protected"), 2)
table([L("片段", "Clip"), L("策略", "Strategy"), L("呼叫數", "Calls"), L("保護面積", "Protected area"),
       L("覆蓋行人", "Pedestrians covered"), L("保護區內屬行人框", "Protected area on pedestrians")],
      [[("TUD" if r["clip"] == "tud" else "PETS"), SCHED[r["mode"]], r["calls"], f"{float(r['protected_pct']):.1f}%",
        f"{float(r['gt_covered_pct']):.1f}%", f"{float(r['protected_inside_gt_pct']):.1f}%"] for r in cov],
      [1.6, 3.0, 1.6, 2.6, 3.4, 4.2], L("區塊 ROI 實際保護的像素", "Pixels the block ROI actually protects"), align_right=(2, 3, 4, 5))
P(L("PETS 的行人框只占畫面 2.86%，但 ROI 保護了約 15% 的畫面，其中只有約 18% 真的在行人框內；TUD 行人較大，約 41%。"
    "也就是說，**大部分「多給的位元」其實花在背景上**。",
    "Pedestrian boxes cover only 2.86% of the PETS frame, yet the ROI protects about 15% of it, and only about 18% of that "
    "lies inside a pedestrian box (41% on TUD, with larger people). **Most of the extra bits go to background.**"))
H(L("4.4　延遲", "4.4　Latency"), 2)
table([L("策略", "Strategy"), L("呼叫數／179 幀", "Calls / 179"), "P50 (ms)", "P95 (ms)", L("平均前處理 (ms)", "Mean prep (ms)"),
       L("不限速 fps", "Unpaced fps")],
      [[SCHED[m], lat[m]["calls_per_trial"], f"{float(lat[m]['p50_ms']):.1f}", f"{float(lat[m]['p95_ms']):.1f}",
        f"{float(lat[m]['mean_preproc_ms']):.2f}", f"{float(lat[m]['unpaced_fps']):.1f}"] for m in ("base", "full", "fixed4", "adaptive")],
      [3.2, 2.6, 2.2, 2.2, 3.0, 2.6], L("同步偵測的每幀延遲（TUD，25 fps 節流，3 輪合併）", "Per-frame latency with synchronous detection (TUD, paced at 25 fps, 3 runs pooled)"),
      align_right=(1, 2, 3, 4, 5))
P(L("逐幀偵測平均光前處理就要 41.5 ms，超過 40 ms 的幀期，影格開始排隊，P95 達 398 ms。稀疏排程把 P95 降到 55–60 ms，但仍有 25.1% 的影格超過 40 ms："
    "偵測和編碼在同一執行緒，偵測那一幀就會延誤。",
    "Every-frame detection alone costs 41.5 ms of preprocessing per frame, more than the 40 ms period, so frames queue up "
    "and the P95 reaches 398 ms. Sparse schedules bring the P95 down to 55–60 ms, but 25.1% of frames still exceed 40 ms: "
    "detection runs on the encoding thread, so every detection frame is late."))
H(L("4.5　人工框前導實驗", "4.5　Human-box pilot"), 2)
P(L("為了排除「偵測不準」的因素，我們在 TUD 直接用人工標註框做 ROI。相同 CRF 36 時，框內 PSNR-Y 只提高 0.26 dB，碼率卻增加 11.7%，"
    "而且背景 PSNR 也一起上升，代表位元並沒有集中在行人身上；把碼率調回與一般 AV1 相同（−0.84%）後，框內 PSNR 為 37.41 dB，反而比一般 AV1 的 37.78 dB 低。",
    "To rule out detection errors, the TUD ROI was built directly from the human annotations. At the same CRF 36 the "
    "in-box PSNR-Y rose by only 0.26 dB while the bitrate rose by 11.7%, and the background PSNR rose too, so the bits did "
    "not concentrate on the pedestrians. Matched to plain AV1's bitrate (−0.84%), the in-box PSNR was 37.41 dB, below plain "
    "AV1's 37.78 dB."))
R.callout(L("觀察與啟發", "Observations and what they suggest"), [
    L("- **偵測頻率不是瓶頸**：每 4 幀偵測一次就夠，之後可以再拉長間隔。", "- **Detection frequency is not the bottleneck**: every 4th frame suffices; the interval could grow further."),
    L("- **壓縮後的 AP50 幾乎等於未壓縮原片**（TUD 0.874 vs 0.868）→ 這些操作點也許根本沒有「壓縮造成的偵測損失」可以挽回（第 5 章）。",
      "- **Compressed AP50 almost equals the uncompressed source** (TUD 0.874 vs 0.868) → these operating points may have no "
      "detection loss to recover (Chapter 5)."),
    L("- **連人工框 ROI 的行人區畫質都比較差** → 問題可能在區塊 ROI 機制本身，而不是偵測準不準（第 6 章）。",
      "- **Even human-box ROI degrades the pedestrian region** → the problem may be the block-ROI mechanism itself, not "
      "detection accuracy (Chapter 6)."),
    L("- **保護區只有 18% 在行人身上** → 需要比 64×64 更精細的保護方式（第 7 章）。", "- **Only 18% of the protected area is on pedestrians** → protection must be finer than 64×64 (Chapter 7)."),
    L("- **同步偵測會讓影格超時** → 偵測不應該擋在編碼路徑上（第 8 章）。", "- **Synchronous detection makes frames late** → detection should not block the encoding path (Chapter 8)."),
])

# ------------------------------------------------------------------ 5 rate curve
H(L("5　診斷一：操作點是否有壓縮損失", "5　Diagnosis 1: is there any compression loss?"), 1)
P(L("如果壓縮本身沒有傷害偵測，任何把位元移給行人的方法都不可能顯示收益。我們只跑一般 AV1，把 CRF 從 36 拉到 63，畫出接收端 AP50 對碼率的曲線（圖 3）。",
    "If compression does not hurt detection, no method that moves bits to pedestrians can show a gain. We ran plain AV1 only, "
    "from CRF 36 to 63, and plotted receiver AP50 against bitrate (Figure 3)."))
figure("fig03_rate_curve.png", L("一般 AV1 的碼率–偵測曲線。灰底為第一輪使用的 CRF 36／44，虛線為未壓縮原片的 AP50。",
                                 "Rate–detection curve of plain AV1. The grey band marks CRF 36 / 44 of the first round; the dotted "
                                 "line is the AP50 of the uncompressed source."))
bullets([
    L("**TUD**：碼率從 389 kbps 降到 84 kbps（約 1/4.6），AP50 完全沒有下降，一直到 CRF 63（47 kbps）才掉 3.1 pp。",
      "**TUD**: from 389 down to 84 kbps (about 1/4.6) AP50 does not drop at all; only CRF 63 (47 kbps) loses 3.1 pp."),
    L("**PETS**：從 CRF 55 開始下降，CRF 63（15.5 kbps）掉了 14.4 pp；小行人（框高 < 64 px）的 AP50 從 0.33 降到 0.16，是主要瓶頸。",
      "**PETS**: AP50 starts falling at CRF 55 and loses 14.4 pp at CRF 63 (15.5 kbps); small pedestrians (< 64 px) drop from "
      "0.33 to 0.16 AP50 and are the main bottleneck."),
    L("另外測試 AV1 的參考幀縮放（`--resize-mode 1`），在 PETS 上有 +3.94 pp，但後來證實它的效果來自讓 SVT 忽略 AQ 設定，不如直接關閉 AQ，因此沒有採用。",
      "AV1 reference scaling (`--resize-mode 1`) gave +3.94 pp on PETS, but its effect turned out to come from SVT ignoring the "
      "AQ setting, and turning AQ off directly works better, so it was not adopted."),
])
R.callout(L("觀察與啟發", "Observation and what it suggests"), [
    L("第一輪的兩個操作點都落在曲線平坦處，±0.5 pp 的差異只是雜訊。之後所有比較都改在 AP 開始下降的區間（TUD CRF 57–63、PETS 49–63），"
      "每種方法 6 個 CRF，並以 BD-AP50 與 bootstrap 信賴區間判斷顯著性。",
      "Both first-round operating points sit on the flat part of the curve, so the ±0.5 pp differences were noise. From here "
      "on every comparison uses the range where AP starts to fall (TUD CRF 57–63, PETS 49–63), six CRFs per method, judged by "
      "BD-AP50 with bootstrap confidence intervals."),
])

# ------------------------------------------------------------------ 6 ROI ceiling
H(L("6　診斷二：區塊 ROI 的上限", "6　Diagnosis 2: the ceiling of block ROI"), 1)
P(L("在會損失的碼率區間，區塊 ROI 能不能贏？為了得到上限，我們先用**人工標註框**當 ROI（完美偵測），再對 YOLO 框掃描 29 組「行人偏移 × 背景偏移」"
    "（行人 −8～−63、背景 0～+24，讓平均 QP 不變），並加入只關閉 AQ 的對照。",
    "Can block ROI win where compression does hurt? For a ceiling we first used the **human annotations** as the ROI "
    "(perfect detection), then swept 29 foreground × background offset pairs on the YOLO boxes (foreground −8 to −63, "
    "background 0 to +24, keeping the mean QP), plus a control that only turns AQ off."))
table([L("片段", "Clip"), L("設定（比較基準）", "Setting (anchor)"), "BD-AP50 (pp)", "95% CI", "BD-rate"],
      [["PETS", L("人工框 −24／背景 0 vs base", "Human boxes −24 / bg 0 vs base"), "+0.00", "[−0.63, +0.72]", "+1.3%"],
       ["PETS", L("人工框 −24／背景 +24 vs base", "Human boxes −24 / bg +24 vs base"), "+0.88", "[−0.24, +1.98]", "−11.6%"],
       ["PETS", L("YOLO −8／+24 vs base（20 組中最佳）", "YOLO −8 / +24 vs base (best of 20)"), "+0.88", "[−0.06, +1.90]", "−10.8%"],
       ["PETS", L("YOLO −24／0 vs base", "YOLO −24 / 0 vs base"), "−0.42", "[−1.00, +0.30]", "+6.4%"],
       ["PETS", L("**只關 AQ（aq0）vs base**", "**AQ off only (aq0) vs base**"), "**+3.83**", "**[+1.64, +5.39]**", "**−38.6%**"],
       ["PETS", L("人工框 −24／0 + aq0 vs base aq0", "Human boxes −24 / 0 + aq0 vs base aq0"), "−1.12", "[−1.82, −0.43]", "+16.9%"],
       ["PETS", L("YOLO −24／+16 aq0 vs base aq0（aq0 中最佳）", "YOLO −24 / +16 aq0 vs base aq0 (best with aq0)"), "−0.17", "[−0.97, +0.78]", "+3.5%"],
       ["TUD", L("人工框 −24／0 vs base", "Human boxes −24 / 0 vs base"), "−0.11", "[−0.63, +0.38]", "+6.6%"],
       ["TUD", L("YOLO −16／+24 vs base（最佳）", "YOLO −16 / +24 vs base (best)"), "+0.25", "[−0.28, +0.85]", "−6.8%"],
       ["TUD", L("只關 AQ vs base", "AQ off only vs base"), "−0.01", "[−0.89, +0.79]", "−3.9%"]],
      [1.4, 7.6, 2.3, 3.0, 2.1], L("區塊 ROI 與 AQ 的比較", "Block ROI and AQ compared"), align_right=(2, 4))
figure("fig04_method_ladder.png", L("各方法相對一般 AV1 的 BD-AP50。區塊 ROI（上三列）的信賴區間都包含 0；關閉 AQ 與背景模糊逐步帶來顯著收益。",
                                    "BD-AP50 of each method against plain AV1. Every block-ROI interval (top three rows) contains 0; "
                                    "turning AQ off and background blur add significant gains step by step."))
bullets([
    L("**即使 ROI 完美對準行人，區塊 ROI 在相同碼率下也沒有收益**（+0.00 pp）。換更好的偵測器或排程都無法改善，瓶頸在機制本身。",
      "**Even a perfectly placed block ROI gives no gain at equal bitrate** (+0.00 pp). A better detector or schedule cannot "
      "help; the bottleneck is the mechanism."),
    L("背景必須「升 QP」才有一點收益：所有正值的設定背景偏移都是 +16 或 +24，最佳只有 +0.88 pp 且不顯著。YOLO 框的最佳值和人工框一樣，偵測誤差不是瓶頸。",
      "Only raising the background QP helps a little: every positive setting has a background offset of +16 or +24, the best "
      "is +0.88 pp and not significant. YOLO boxes reach the same value as human boxes, so detection error is not the limit."),
    L("**影響最大的是 SVT-AV1 預設的 AQ**。關閉後 PETS 在相同碼率下多 3.83 pp，人工框 PSNR 也多 1.76 dB；推測 TPL 把位元花在常被參考的靜態背景。",
      "**The biggest lever is SVT-AV1's default AQ.** Turning it off adds 3.83 pp on PETS at equal bitrate and 1.76 dB of "
      "in-box PSNR; TPL apparently spends bits on often-referenced static background."),
    L("在 aq0 上再加任何區塊 ROI 都 ≤ 0，人工框 ROI 甚至顯著變差（−1.12 pp）。", "Any block ROI on top of aq0 is ≤ 0; the human-box ROI is even significantly worse (−1.12 pp)."),
])
R.callout(L("觀察與啟發", "Observation and what it suggests"), [
    L("區塊 ROI 是「告訴編碼器怎麼分配位元」，會和 AQ／TPL 與碼率控制互相抵銷，而且 64×64 的粒度讓大部分額外位元落在背景。"
      "與其調整編碼器的分配，不如**直接改變內容**：在像素層級去掉背景細節，讓任何編碼器自然把位元留給行人。另外，`--aq-mode 0` 從此成為所有實驗的基準。",
      "Block ROI tells the encoder how to allocate bits; it is cancelled out by AQ / TPL and rate control, and its 64×64 "
      "granularity sends most extra bits to background. Rather than steering the encoder's allocation, **change the content "
      "itself**: remove background detail at the pixel level, so any encoder naturally leaves its bits to the pedestrians. "
      "From here on `--aq-mode 0` is part of every configuration."),
])

# ------------------------------------------------------------------ 7 blur
H(L("7　優化一：像素級背景模糊", "7　Optimization 1: pixel-level background blur"), 1)
P(L("做法：傳送端的行人框外擴 8 px，框外的 Y／U／V 平面做 Gaussian 模糊（色度 σ 減半），再以 8 px 的柔邊與原圖混合，避免明顯接縫。"
    "碼流仍是標準 AV1。所有組都加上 aq0，以 base aq0 為主要比較基準；同時測試區塊 ROI 的其他改良（重疊門檻、小框加強）作為對照。",
    "Method: the sender's boxes are dilated by 8 px; outside them the Y / U / V planes are Gaussian-blurred (half σ for "
    "chroma) and blended back with an 8 px soft edge to avoid seams. The stream stays standard AV1. Every configuration uses "
    "aq0 and is compared mainly against base aq0; other block-ROI refinements (overlap threshold, small-box boost) serve as "
    "controls."))
figure("fig05_roi_vs_blur.png", L("同一幀的保護範圍。(b) 區塊 ROI 保護所有碰到框的 64×64 區塊，大部分是背景；(c) 背景模糊只影響框外（外擴 8 px）的像素。",
                                  "Protection on one frame. (b) Block ROI protects every 64×64 block a box touches, mostly "
                                  "background; (c) background blur affects only pixels outside the boxes (dilated by 8 px)."))
table([L("片段", "Clip"), L("設定", "Setting"), L("基準", "Anchor"), "BD-AP50 (pp)", "95% CI", "BD-rate"],
      [["PETS", L("**YOLO 框＋模糊 σ=2＋aq0**", "**YOLO boxes + blur σ=2 + aq0**"), "base aq0", "**+2.48**", "**[+0.67, +4.49]**", "−31.2%"],
       ["PETS", L("同上", "same"), L("一般 AV1", "plain AV1"), "**+6.54**", "**[+3.06, +9.27]**", "−57.7%"],
       ["PETS", L("YOLO 框＋模糊 σ=4＋aq0", "YOLO boxes + blur σ=4 + aq0"), "base aq0", "+1.58", "[−0.22, +3.57]", "−24.6%"],
       ["TUD", L("**YOLO 框＋模糊 σ=4＋aq0**", "**YOLO boxes + blur σ=4 + aq0**"), "base aq0", "**+1.79**", "**[+1.23, +2.56]**", "−27.8%"],
       ["TUD", L("YOLO 框＋模糊 σ=2＋aq0", "YOLO boxes + blur σ=2 + aq0"), "base aq0", "**+0.90**", "**[+0.35, +1.70]**", "−9.2%"],
       ["PETS", L("區塊 ROI，重疊 ≥ 25% 才保護＋aq0", "Block ROI, protect only if ≥ 25% overlap + aq0"), "base aq0", "−0.12", "[−1.04, +0.82]", "+2.0%"],
       [L("PETS／TUD", "PETS / TUD"), L("區塊 ROI，小框加強（−48）＋aq0", "Block ROI, small-box boost (−48) + aq0"), "base aq0", "−0.69／−0.16", "—", "+11%／+7%"],
       ["PETS", L("人工框＋模糊 σ=4（上限，含標註洩漏）", "Human boxes + blur σ=4 (ceiling, leaks labels)"), "base aq0", "+7.61", "[+4.28, +11.34]", "−62.8%"]],
      [1.9, 5.6, 2.0, 2.4, 3.0, 1.5], L("背景模糊與區塊 ROI 改良", "Background blur and block-ROI refinements"), align_right=(3, 5))
bullets([
    L("**背景模糊是第一個在兩段影片都顯著有效的方法**，在 aq0 之上還能再省 9–31% 碼率。",
      "**Background blur is the first method that is significant on both clips**, saving another 9–31% bitrate on top of aq0."),
    L("收益來源不同：TUD（σ=4，CRF 60.5）的誤報從 224 降到 112、召回率不變，靠的是**減少背景誤報**；PETS（σ=2）則同時提高召回率"
      "（0.831 → 0.853）和小框 AP（0.189 → 0.295），省下的位元讓行人細節保留得更好。",
      "The gains differ: on TUD (σ=4, CRF 60.5) false positives fall from 224 to 112 at unchanged recall, i.e. **fewer "
      "background false alarms**; on PETS (σ=2) recall (0.831 → 0.853) and small-box AP (0.189 → 0.295) both rise, because "
      "the saved bits keep pedestrian detail."),
    L("區塊 ROI 的各種改良在 aq0 上仍然全部 ≤ 0。", "Every block-ROI refinement is still ≤ 0 on top of aq0."),
    L("人工框版本的上限偏高，因為框外全被模糊，等於告訴接收端哪裡沒有人；它只說明傳送端的框越準，收益越大。",
      "The human-box ceiling is inflated because everything outside the boxes is blurred, which tells the receiver where "
      "nobody is; it only shows that better sender boxes give larger gains."),
    L("兩段的最佳 σ 不同（PETS 2、TUD 4），為了一致，之後統一使用 σ=2。", "The best σ differs (PETS 2, TUD 4); σ=2 is used from here on for consistency."),
])
R.callout(L("觀察與啟發", "Observation and what it suggests"), [
    L("像素級方法突破了 64×64 的限制。但模糊需要每一幀都有行人框：若只在部分影格偵測，中間幀的框會落後於移動中的行人，"
      "被模糊的反而是行人。下一步是在降低偵測頻率的同時，讓框跟得上行人。",
      "The pixel-level method breaks the 64×64 limit. But blur needs boxes on every frame: with sparse detection the boxes "
      "lag behind moving pedestrians between detections, and the pedestrians themselves get blurred. The next step is to "
      "detect less often while keeping the boxes on the people."),
])

# ------------------------------------------------------------------ 8 sparse async
H(L("8　優化二：稀疏偵測、光流補框與非同步推論", "8　Optimization 2: sparse detection, optical-flow updates and asynchronous inference"), 1)
H(L("8.1　補框方法", "8.1　Box propagation"), 2)
P(L("固定偵測間隔 N（第 0、N、2N… 幀），比較三種中間幀的補框方式：沿用上次的框、依前兩次偵測的等速外推，以及框內特徵點的 LK 光流中位位移。",
    "With a fixed detection interval N (frames 0, N, 2N, …) we compared three ways to fill the frames in between: hold the "
    "last boxes, constant-velocity extrapolation from the last two detections, and the median LK optical-flow displacement "
    "of feature points inside each box."))
figure("fig06_coverage.png", L("不同偵測間隔與補框方法下，人工框像素被保護（不被模糊）的比例。", "Share of annotated pedestrian pixels that stay protected (not blurred) for each interval and propagation rule."))
P(L("在 PETS 上，間隔 12 幀時沿用舊框只剩 87% 的行人像素被保護，光流能維持 97%，和每 4 幀沿用舊框相當；等速外推沒有幫助。TUD 的行人較大、移動相對慢，各方法差異很小。",
    "On PETS, holding the boxes over a 12-frame interval keeps only 87% of the pedestrian pixels protected, optical flow "
    "keeps 97%, as good as holding over 4 frames; constant velocity does not help. On TUD, with larger and slower people, "
    "the rules barely differ."))
table([L("片段", "Clip"), L("比較（σ=2＋aq0）", "Comparison (σ=2 + aq0)"), "BD-AP50 (pp)", "95% CI"],
      [["PETS", L("每 12 幀＋光流 vs base aq0", "Every 12th + flow vs base aq0"), "**+3.19**", "**[+1.46, +5.08]**"],
       ["TUD", L("每 12 幀＋光流 vs base aq0", "Every 12th + flow vs base aq0"), "**+1.00**", "**[+0.32, +1.87]**"],
       ["PETS", L("每 12 幀＋光流 vs 每幀偵測", "Every 12th + flow vs every frame"), "−0.05", "[−0.78, +0.60]"],
       ["TUD", L("每 12 幀＋光流 vs 每幀偵測", "Every 12th + flow vs every frame"), "+0.04", "[−0.32, +0.53]"],
       ["PETS", L("間隔 12：光流 vs 沿用上次的框", "Interval 12: flow vs hold"), "+0.54", "[−0.74, +1.69]"]],
      [1.6, 7.6, 3.0, 4.2], L("補框方法對 AP 的影響", "Effect of box propagation on AP"), align_right=(2,))
P(L("**每 12 幀偵測一次（只用 8.4% 的推論量）加光流，AP 和每幀偵測沒有可測得的差異**。光流對 AP 的提升本身不顯著，但能讓行人區的 PSNR 不下降"
    "（PETS 間隔 12：沿用舊框 −0.77 dB，光流 +0.08 dB）。",
    "**Detecting every 12th frame (8.4% of the inference) with optical flow is indistinguishable from every-frame detection "
    "in AP.** Flow's own AP gain is not significant, but it keeps the pedestrian PSNR from falling (PETS, interval 12: hold "
    "−0.77 dB, flow +0.08 dB)."))
H(L("8.2　非同步推論與延遲", "8.2　Asynchronous inference and latency"), 2)
P(L("第 4.4 節顯示同步偵測會讓影格超時。我們把低延遲 C 介面擴充為可設定 CRF、AQ 與背景模糊的版本，並把偵測移到背景執行緒：編碼器從不等待，"
    "使用最新完成的框；新增的光流在亮度平面上批次追蹤，不需要色彩轉換。在 TUD 上以 25 fps 節流，各模式跑 3 輪 × 179 幀。",
    "Section 4.4 showed that synchronous detection makes frames late. We extended the low-delay C bridge to set CRF, AQ and "
    "background blur, and moved detection to a worker thread: the encoder never waits and uses the newest finished boxes; "
    "optical flow tracks in batch on the luma plane without colour conversion. Each mode ran 3 × 179 frames on TUD, paced "
    "at 25 fps."))
figure("fig07_latency.png", L("各排程模式的每幀處理時間 P95 與超過 40 ms 的比例。", "Per-frame P95 processing time and share of frames over 40 ms for each mode."))
table([L("模式", "Mode"), L("偵測次數", "Calls"), L("P50／P95 (ms)", "P50 / P95 (ms)"), L("超過 40 ms", "Over 40 ms"),
       L("前處理平均", "Mean prep"), L("框平均落後（幀）", "Box lag (frames)"), L("AP50（CRF 60）", "AP50 (CRF 60)")],
      [[L("base（無偵測）", "base (no detection)"), "0", "6.9／18.6", "0.0%", "0.0 ms", "—", "0.866"],
       [L("同步・每 4 幀（fixed4）", "sync, every 4th (fixed4)"), "45", "30.2／89.1", "44.3%", "21.4 ms", "1.5", "0.869"],
       [L("同步・每 12 幀", "sync, every 12th"), "15", "13.2／80.7", "14.3%", "10.9 ms", "5.5", "0.859"],
       [L("非同步・每 4 幀", "async, every 4th"), "45", "13.1／31.0", "0.0%", "6.7 ms", "3.5", "0.861"],
       [L("非同步・每 12 幀", "async, every 12th"), "15", "12.5／26.5", "0.0%", "5.8 ms", "7.4", "0.862"],
       [L("**非同步・每 12 幀＋光流（最終）**", "**async, every 12th + flow (final)**"), "15", "14.4／29.0", "0.0%", "7.7 ms", "7.4", "0.861"]],
      [4.6, 1.6, 2.4, 1.8, 2.0, 2.2, 1.8], L("延遲測試（TUD，CRF 60，aq0，σ=2）", "Latency test (TUD, CRF 60, aq0, σ=2)"), align_right=(1, 3, 4, 5, 6))
bullets([
    L("**偵測移到背景執行緒後，超過 40 ms 的影格從 44% 降到 0%**，P95 從 89 ms 降到 29 ms。剩下的前處理主要是背景模糊本身（約 5–6 ms）。",
      "**Moving detection to a worker thread brings frames over 40 ms from 44% to 0%**, and the P95 from 89 to 29 ms. The "
      "remaining preprocessing is mostly the blur itself (about 5–6 ms)."),
    L("光流第一版每幀對每個框重新找特徵點，多花約 10 ms；改成每次偵測只找一次、之後批次追蹤後降到約 2 ms。",
      "The first flow version re-detected feature points for every box on every frame (about 10 ms extra); finding them once "
      "per detection and tracking in batch cut this to about 2 ms."),
    L("單一 CRF 下各模式的 AP50 差異在 ±0.5 pp 內，屬於雜訊。", "At a single CRF the modes differ by at most ±0.5 pp AP50, i.e. noise."),
])
R.callout(L("觀察與啟發", "Observation and what it suggests"), [
    L("每 12 幀非同步偵測加光流，同時解決了第一輪的兩個問題：推論量（8.4%）與延遲（0% 超時），且準確度不變。至此得到完整的最終系統（第 9 章），"
      "但所有結論只來自兩段影片，必須在更多場景驗證。",
      "Asynchronous detection every 12th frame with optical flow solves both first-round problems, inference load (8.4%) and "
      "latency (0% late), at unchanged accuracy. This completes the final pipeline (Chapter 9), but every conclusion so far "
      "rests on two clips and must be tested on more scenes."),
])

# ------------------------------------------------------------------ 9 final + generalization
H(L("9　最終系統與泛化驗證", "9　Final pipeline and generalization"), 1)
H(L("9.1　最終系統", "9.1　Final pipeline"), 2)
table([L("元件", "Component"), L("做法", "How"), L("解決的問題", "Problem solved"), L("證據", "Evidence")],
      [[L("關閉 AQ", "AQ off"), L("SVT-AV1 加上 `--aq-mode 0`", "`--aq-mode 0` in SVT-AV1"),
        L("TPL 把位元給常被參考的靜態背景", "TPL spends bits on often-referenced static background"), L("第 6 章：PETS +3.83 pp", "Ch. 6: PETS +3.83 pp")],
       [L("背景模糊", "Background blur"), L("框外擴 8 px、柔邊 8 px，框外 Y σ=2、U/V σ=1", "Boxes dilated 8 px, 8 px soft edge; outside: Y σ=2, U/V σ=1"),
        L("64×64 太粗；背景細節吃掉位元、造成誤報", "64×64 too coarse; background detail costs bits and causes false alarms"),
        L("第 7 章：aq0 之上 +0.9～2.5 pp", "Ch. 7: +0.9 to +2.5 pp over aq0")],
       [L("稀疏非同步偵測", "Sparse async detection"), L("YOLO 每 12 幀一次，在背景執行緒執行", "YOLO every 12th frame on a worker thread"),
        L("同步偵測使影格超時", "Synchronous detection makes frames late"), L("第 8 章：P95 89 → 29 ms，超時 0%", "Ch. 8: P95 89 → 29 ms, 0% late")],
       [L("光流補框", "Optical-flow updates"), L("每次偵測找一次特徵點，之後每幀批次 LK 光流，以中位位移移動框", "Feature points once per detection, batch LK flow every frame, boxes moved by the median shift"),
        L("間隔變大時舊框跟不上行人", "Stale boxes miss moving people at long intervals"), L("第 8 章：PETS 覆蓋 87% → 97%", "Ch. 8: PETS coverage 87% → 97%")]],
      [2.6, 5.0, 4.6, 4.2], L("最終系統的組成（流程見圖 1）", "Components of the final pipeline (see Figure 1)"))
P(L("所有改動都在編碼前完成，輸出仍是標準 AV1 碼流，任何 AV1 解碼器都能播放，接收端的偵測流程完全不用改。",
    "Everything happens before encoding; the output is a standard AV1 stream any decoder can play, and the receiver's "
    "detection is unchanged."))
H(L("9.2　九段影片的結果", "9.2　Results on nine clips"), 2)
P(L("我們把方案放到 9 段 MOT15 影片上，涵蓋 640×480 到 1920×1080、7–30 fps、靜止與移動攝影機，以及遠近不同的行人。每段依第 3.3 節的規則選 CRF 階梯，"
    "比較五種方法：一般 AV1（base）、只關 AQ（base aq0）、區塊 ROI（自適應排程、−24／0）、背景模糊（每 4 幀偵測、σ=2、aq0），以及最終系統。",
    "The pipeline was run on 9 MOT15 clips covering 640×480 to 1920×1080, 7–30 fps, static and moving cameras, and near and "
    "far pedestrians. Each clip gets its CRF ladder by the rule of Section 3.3, and five methods are compared: plain AV1 "
    "(base), AQ off only (base aq0), block ROI (adaptive schedule, −24 / 0), background blur (detection every 4th frame, "
    "σ=2, aq0) and the final pipeline."))
figure("fig08_rd_curves.png", L("四段代表性影片的碼率–AP50 曲線。藍線（最終系統）越往左上，代表用越少的碼率達到越高的 AP50。",
                                "Rate–AP50 curves of four representative clips. The further the blue line (final pipeline) is to "
                                "the upper left, the less bitrate it needs for a given AP50."), width=14)
data = []
for c in CLIPS:
    lad = ladders[c]["ladder"]
    data.append([NAMES[c], f"{ladders[c]['source_ap50']:.3f}", f"{lad[0]:g}–{lad[-1]:g}", ci(c, "final", "base"),
                 f"{float(bd[(c, 'final', 'base')]['bd_rate_ap50_pct']):+.0f}%", ci(c, "block roi", "base"), ci(c, "base aq0", "base")])
table([L("片段", "Clip"), L("原片 AP50", "Source AP50"), "CRF", L("最終系統 vs base", "Final vs base"), "BD-rate",
       L("區塊 ROI vs base", "Block ROI vs base"), L("aq0 vs base", "aq0 vs base")],
      data, [2.6, 1.7, 1.4, 3.1, 1.5, 3.0, 3.1], L("各片段的 BD-AP50（pp，括號為 95% CI；粗體表示顯著）",
                                                   "BD-AP50 per clip (pp, 95% CI in brackets; bold = significant)"), size=8.5, align_right=(1, 4))
srows = []
for fam, anchor, lab in (("final", "base", L("**最終系統 vs 一般 AV1**", "**Final vs plain AV1**")),
                         ("final", "base aq0", L("最終系統 vs 只關 AQ", "Final vs AQ off only")),
                         ("blur adaptive", "base aq0", L("背景模糊（每 4 幀）vs 只關 AQ", "Blur (every 4th) vs AQ off only")),
                         ("block roi", "base", L("區塊 ROI vs 一般 AV1", "Block ROI vs plain AV1")),
                         ("base aq0", "base", L("只關 AQ vs 一般 AV1", "AQ off only vs plain AV1"))):
    srows.append([lab, *summary(fam, anchor)])
table([L("比較", "Comparison"), L("平均", "Mean"), L("中位數", "Median"), L("為正", "Positive"), L("顯著為正", "Sig. +"),
       L("顯著為負", "Sig. −")], srows, [6.4, 1.8, 1.8, 1.8, 2.2, 2.2], L("9 段影片的彙整（BD-AP50, pp）", "Summary over 9 clips (BD-AP50, pp)"),
      align_right=(1, 2, 3, 4, 5))
figure("fig09_forest.png", L("各片段最終系統與區塊 ROI 相對一般 AV1 的 BD-AP50 與 95% 信賴區間。",
                             "BD-AP50 with 95% intervals of the final pipeline and block ROI against plain AV1, per clip."), width=13.5)
bullets([
    L("**區塊 ROI 在 9 段上都沒有顯著差異**（−0.40 到 +0.32 pp），和第一輪及第 6 章的結論一致，也說明問題不在挑選的測試影片。",
      "**Block ROI shows no significant difference on any of the 9 clips** (−0.40 to +0.32 pp), consistent with the first "
      "round and Chapter 6, and showing the result is not an artefact of the two test clips."),
    L(f"**最終系統在 {S_FINAL[3]} 段顯著優於一般 AV1，沒有任何一段顯著變差**。BD-rate 中位數約 {MEDIAN_RATE:.0f}%，PETS 與 Venice-2 達到相同 AP50 只需要約 1/3 的碼率。",
      f"**The final pipeline is significantly better than plain AV1 on {S_FINAL[3]} clips and significantly worse on none.** "
      f"The median BD-rate is about {MEDIAN_RATE:.0f}%; PETS and Venice-2 reach the same AP50 with about a third of the bitrate."),
    L("收益可以拆成兩部分：只關 AQ 平均 +0.90 pp（3 段顯著）；背景模糊加稀疏偵測在 aq0 之上再加 +1.92 pp（6 段顯著）。每 12 幀偵測的最終系統甚至略優於每 4 幀的版本，與第 8 章一致。",
      "The gain splits into two parts: AQ off alone gives +0.90 pp on average (3 clips significant); blur with sparse "
      "detection adds +1.92 pp on top of aq0 (6 significant). Detection every 12th frame is even slightly better than every "
      "4th, in line with Chapter 8."),
    L("人工框內的 PSNR 在 9 段中有 8 段上升（BD-PSNR −0.22 到 +1.55 dB），位元確實轉移到行人身上，而不只是偵測器的偏好。",
      "PSNR inside the human boxes rises on 8 of 9 clips (BD-PSNR −0.22 to +1.55 dB): bits really move to the pedestrians, "
      "not merely to the detector's liking."),
])
H(L("9.3　什麼時候有效", "9.3　When it helps"), 2)
figure("fig10_headroom.png", L("收益大小與「壓縮造成的偵測損失」的關係。橫軸為一般 AV1 從 CRF 48 到 63 的 AP50 降幅。",
                               "Gain against the detection loss caused by compression; x is plain AV1's AP50 drop from CRF 48 to 63."), width=12)
P(L(f"收益和壓縮損失空間高度相關（Spearman ρ = {meta['spearman_headroom']:.2f}）。沒有收益的三段（TUD-Campus、ETH-Pedcross2、ADL-Rundle-6）"
    "在 CRF 48 到 63 之間 AP50 只掉 2–7 pp，壓縮不是偵測的瓶頸。其中 ETH-Pedcross2 與 ADL-Rundle-6 的原片 AP50 只有 0.63–0.66，錯誤主要來自偵測器本身"
    "（遮擋、極小或密集的人群）；傳送端漏偵的行人會被模糊，這可能是兩段略為負向的原因。ADL-Rundle-6 上每 4 幀的模糊版本（−0.70 pp）是所有比較中唯一顯著為負的結果。",
    f"The gain tracks the headroom (Spearman ρ = {meta['spearman_headroom']:.2f}). The three clips without gain "
    "(TUD-Campus, ETH-Pedcross2, ADL-Rundle-6) lose only 2–7 pp AP50 between CRF 48 and 63, so compression is not their "
    "bottleneck. ETH-Pedcross2 and ADL-Rundle-6 reach only 0.63–0.66 AP50 even uncompressed; their errors come from the "
    "detector itself (occlusion, tiny or crowded people), and pedestrians the sender misses get blurred, which may explain "
    "their slightly negative values. The every-4th blur version on ADL-Rundle-6 (−0.70 pp) is the only significantly "
    "negative result of all comparisons."))
figure("fig11_matched_frames.png", L("PETS 在約 15 kbps 下的同一幀。左：一般 AV1（CRF 63）；右：最終系統（CRF 60）。背景被模糊，但行人保留了足夠的輪廓讓接收端偵測到。",
                                     "The same PETS frame at about 15 kbps. Left: plain AV1 (CRF 63); right: final pipeline (CRF 60). "
                                     "The background is blurred, but the pedestrians keep enough shape for the receiver."))
P(L("圖 11 也呈現了代價：在接近的碼率下（15.5 vs 14.8 kbps），行人區 PSNR 從 20.3 dB 升到 22.1 dB，但背景 PSNR 從 33.8 dB 降到 27.6 dB。背景對人眼來說明顯變糊，這是刻意的取捨。",
    "Figure 11 also shows the price: at similar bitrates (15.5 vs 14.8 kbps) pedestrian PSNR rises from 20.3 to 22.1 dB "
    "while background PSNR falls from 33.8 to 27.6 dB. The background is visibly blurred for a human viewer; this is a "
    "deliberate trade-off."))

# ------------------------------------------------------------------ 10 discussion
H(L("10　討論", "10　Discussion"), 1)
H(L("10.1　為什麼區塊 ROI 無效、背景模糊有效", "10.1　Why block ROI fails and background blur works"), 2)
bullets([
    L("**粒度**：64×64 區塊的保護範圍大部分是背景，降 QP 帶來的碼率增加遠大於行人區的品質提升。模糊是像素級的，只影響真正的背景。",
      "**Granularity**: most of a 64×64 protected area is background, so lowering its QP costs far more bitrate than it "
      "gives the pedestrians. Blur is per pixel and touches only real background."),
    L("**和編碼器的互動**：ROI 偏移是「告訴編碼器怎麼分配」，會和 AQ／TPL、碼率控制互相抵銷；模糊則是改變內容本身，編碼器在背景找不到值得花位元的細節，任何碼率控制方式都會得到相同效果。",
      "**Interaction with the encoder**: ROI offsets tell the encoder how to allocate and are cancelled out by AQ / TPL and "
      "rate control; blur changes the content, so the encoder finds nothing in the background worth bits, under any rate "
      "control."),
    L("**對偵測器的影響**：背景模糊同時移除了容易造成誤報的紋理（TUD 的 FP 減半），這是區塊 ROI 做不到的。",
      "**Effect on the detector**: blur also removes textures that cause false alarms (TUD's FP halves), which block ROI "
      "cannot do."),
])
H(L("10.2　偵測排程的啟示", "10.2　Lessons on detection scheduling"), 2)
P(L("第一輪發現稀疏排程不會降低準確度，這個結論在最終系統中延伸到每 12 幀；自適應排程依畫面變動挑選偵測時機，在四個場景／碼率組合中只贏固定間隔一次，"
    "代表對這類影片而言，「何時偵測」遠不如「偵測與編碼是否互相阻塞」重要。真正改善延遲的是把偵測移出編碼路徑。",
    "The first round found that sparse schedules cost no accuracy; the final pipeline extends this to every 12th frame. "
    "The adaptive schedule, which picks detection frames by scene change, beat the fixed interval in only one of four "
    "clip / bitrate combinations: for such footage, when to detect matters far less than whether detection blocks "
    "encoding. What fixed the latency was taking detection off the encoding path."))
H(L("10.3　限制與風險", "10.3　Limitations and risks"), 2)
bullets([
    L("**背景畫質下降**：背景 PSNR 大幅下降，不適合需要人眼觀看完整畫面的應用（例如事後鑑識）。",
      "**Degraded background**: background PSNR falls sharply; unsuitable where people must inspect the whole frame (e.g. "
      "forensics)."),
    L("**漏偵的代價**：傳送端沒偵測到的行人會被模糊，接收端更難找到。可以降低模糊強度，或把分數 0.1–0.25 的低信心框也保留下來。",
      "**Cost of misses**: pedestrians the sender misses get blurred and are harder to find. Weaker blur or keeping low-"
      "confidence boxes (score 0.1–0.25) would mitigate this."),
    L("**同一個偵測模型**：傳送端與接收端都是 YOLOX-Tiny，背景模糊可能剛好去掉這個模型容易誤判的紋理；換成不同的接收端模型時，收益需要重新驗證。",
      "**Same detector at both ends**: blur may remove exactly the textures YOLOX-Tiny misreads; a different receiver model "
      "needs its own validation."),
    L("**離線模擬與即時系統**：9 段影片的 BD 以離線方式模擬「每 12 幀＋光流」，沒有包含非同步造成的 3.5–7.4 幀框延遲；即時版本只在 TUD 的單一 CRF 上確認 AP 沒有下降。",
      "**Offline simulation vs live system**: the 9-clip BD simulates every-12th + flow offline, without the 3.5–7.4 frame "
      "box lag of asynchronous detection; the live version was only checked on TUD at one CRF."),
    L("**統計與資料**：每段只有 71–179 幀；信賴區間依賴區塊 bootstrap 的假設；偏移掃描的最佳值是從 20 組中挑出，有多重比較的偏差。不同機器的延遲數字只能在同一台機器內比較。",
      "**Statistics and data**: 71–179 frames per clip; the intervals rely on the block-bootstrap assumptions; the best "
      "offset was picked from 20 pairs (multiple comparisons). Latency numbers compare only within one machine."),
])

# ------------------------------------------------------------------ 11 conclusion
H(L("11　結論與未來工作", "11　Conclusions and future work"), 1)
bullets([
    L("第一輪的區塊 ROI 看不到收益，有兩個原因：CRF 36／44 沒有壓縮損失，以及 SVT-AV1 的 64×64 區塊 ROI 在相同碼率下本來就沒有收益（人工框上限 +0.00 pp）。",
      "Block ROI showed no gain for two reasons: CRF 36 / 44 have no compression loss, and SVT-AV1's 64×64 block ROI gives no "
      "gain at equal bitrate in the first place (human-box ceiling +0.00 pp)."),
    L("影響最大的單一參數是 `--aq-mode 0`；在它之上，像素級背景模糊是唯一持續有效的空間位元分配方法。",
      "The single most influential parameter is `--aq-mode 0`; on top of it, pixel-level background blur is the only "
      "consistently effective spatial bit allocation."),
    L("每 12 幀非同步偵測加光流補框，把推論量降到 8.4%，精度和每幀偵測相同，並讓每幀延遲維持在 40 ms 以內。",
      "Asynchronous detection every 12th frame with optical-flow updates cuts inference to 8.4% at every-frame accuracy and "
      "keeps every frame within 40 ms."),
    L(f"最終系統在 9 段影片上平均 {S_FINAL[0]} pp、{S_FINAL[3]} 段顯著、0 段顯著變差，收益集中在壓縮會明顯傷害偵測的情境：低碼率、遠處小行人、複雜背景。",
      f"The final pipeline averages {S_FINAL[0]} pp over 9 clips, significant on {S_FINAL[3]} and worse on none, with gains "
      "where compression clearly hurts detection: low bitrate, small distant pedestrians, busy background."),
], numbered=True)
P(L("未來可以嘗試：依偵測信心調整模糊強度、讓傳送端也保留低分框；以不同架構的接收端偵測器驗證；在目標碼率（CBR/VBR）模式下做即時比較；以及在更長的影片上評估非同步延遲對 AP 的影響。",
    "Next steps: blur strength by detection confidence and keeping low-score boxes at the sender; validation with a "
    "receiver detector of a different architecture; live comparisons in target-bitrate (CBR / VBR) mode; and longer clips "
    "to measure how asynchronous box lag affects AP."))

# ------------------------------------------------------------------ appendix
H(L("附錄　重現步驟與檔案位置", "Appendix　Reproduction and file layout"), 1)
P(L("所有指令都在專案根目錄執行。Windows／Git Bash 先設定：`export PATH=\"$PWD/.venv/Library/bin:$PWD/.venv:$PATH\" PYTHONIOENCODING=utf-8`。",
    "Run every command from the repository root. On Windows / Git Bash first set "
    "`export PATH=\"$PWD/.venv/Library/bin:$PWD/.venv:$PATH\" PYTHONIOENCODING=utf-8`."))
table([L("步驟", "Step"), L("指令", "Command"), L("輸出", "Output")],
      [[L("環境", "Environment"), "`micromamba create -p ./.venv -f environment.yml`", "`.venv/`"],
       [L("資料", "Data"), "`python scripts/prepare_inputs.py --local <clip>`", "`inputs/<clip>/`"],
       [L("偵測排程", "Schedules"), "`sh reproduce.sh`", "`results/schedules/`"],
       [L("碼率曲線", "Rate curve"), "`python experiments/rate_curve.py --resize`", "`results/rate_curve/`"],
       [L("ROI 上限", "ROI ceiling"), "`python experiments/roi_offsets.py ceiling`", "`results/roi_ceiling/`"],
       [L("偏移掃描", "Offset sweep"), "`python experiments/roi_offsets.py sweep [--aq0] --fgs … --bgs …`", "`results/roi_offsets*/`"],
       [L("背景模糊", "Blur"), "`python experiments/roi_refinement.py --aq0 --oracle --fg -16 --bg 24`", "`results/roi_refinement/`"],
       [L("補框", "Propagation"), "`python experiments/box_propagation.py [--coverage-only | --blur 2 --rules hold flow]`", "`results/box_propagation*/`"],
       [L("非同步延遲", "Async latency"), "`python experiments/async_latency.py --clip tud --crf 60 --aq 0 --blur 2 --modes …`", "`results/async_latency/`"],
       [L("泛化", "Generalization"), "`python experiments/generalization.py --reps 300`", "`results/generalization/`"],
       ["CI", "`python experiments/bootstrap.py <experiment> <clip> <family> <anchor>`", "`results/<experiment>/bootstrap.csv`"],
       [L("報告", "Report"), "`python report/make_figures.py`、`python report/build_report.py`", "`deliverables/`"]],
      [2.4, 10.4, 3.6], L("重現指令", "Reproduction commands"), size=8.5)
P(L("每個實驗的詳細紀錄（指令、表格、發現與決定）在 `docs/experiment-log.md`；資料夾結構與環境說明見 `README.md`。",
    "A detailed log of every experiment (commands, tables, findings, decisions) is in `docs/experiment-log.md`; the "
    "repository layout and environment are described in `README.md`."))

R.save(OUT)
