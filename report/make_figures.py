"""Draw every figure of the report and slides from results/ (and a few decoded frames in work/).

    python report/make_figures.py              # Chinese labels  -> report/figures/
    python report/make_figures.py --lang en    # English labels  -> report/figures_en/
"""
import argparse
import csv
import json
import subprocess
import sys
from pathlib import Path

import cv2
import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.patches import FancyArrowPatch, Rectangle  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT / "experiments"), str(ROOT / "pipeline")]
from harness import WORK, block_grid, clip_info, gt_boxes, reference  # noqa: E402
from roi_refinement import blur_frame, read_y4m  # noqa: E402
from box_propagation import detections, propagate  # noqa: E402

RES = ROOT / "results"
_args = argparse.ArgumentParser(description=__doc__)
_args.add_argument("--lang", choices=("zh", "en"), default="zh")
LANG = _args.parse_args().lang
OUT = HERE / ("figures" if LANG == "zh" else "figures_en")
OUT.mkdir(exist_ok=True)


def L(zh, en):
    return zh if LANG == "zh" else en


# Reference palette (dataviz skill, light mode), slots in fixed order.
BLUE, ORANGE, AQUA, YELLOW, VIOLET = "#257de0", "#f47230", "#00b894", "#f2a600", "#6a4ce2"
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
BASE_GRAY = "#8c8c8c"
# Entity -> colour, identical in every figure.
FAMILY = {
    "base": (BASE_GRAY, L("一般 AV1（base）", "Plain AV1 (base)"), "o", "--"),
    "base aq0": (ORANGE, L("只關 AQ（aq0）", "AQ off only (aq0)"), "s", "-"),
    "block roi": (AQUA, L("區塊 ROI（−24/0）", "Block ROI (−24/0)"), "^", "-"),
    "final": (BLUE, L("最終系統", "Final pipeline"), "o", "-"),
}
SCHEDULE = {"full": (VIOLET, L("逐幀 ROI", "Every-frame ROI")), "fixed4": (YELLOW, L("固定每 4 幀", "Fixed, every 4th")),
            "adaptive": (AQUA, L("自適應", "Adaptive"))}

for _f in ("msjh.ttc", "msjhbd.ttc"):
    if Path("C:/Windows/Fonts", _f).exists():
        font_manager.fontManager.addfont(f"C:/Windows/Fonts/{_f}")
plt.rcParams.update({
    "font.family": ["Microsoft JhengHei", "sans-serif"] if LANG == "zh" else ["Segoe UI", "DejaVu Sans"],
    "font.size": 10, "axes.edgecolor": AXIS, "axes.labelcolor": INK2,
    "axes.titlesize": 11, "axes.titlecolor": INK, "axes.titleweight": "bold",
    "xtick.color": INK2, "ytick.color": INK2, "axes.grid": True, "grid.color": GRID,
    "grid.linewidth": 0.8, "axes.axisbelow": True, "axes.spines.top": False,
    "axes.spines.right": False, "legend.frameon": False, "legend.labelcolor": INK2,
    "savefig.dpi": 200, "savefig.bbox": "tight", "axes.unicode_minus": False,
})


def rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def save(fig, name, **kw):
    fig.savefig(OUT / name, facecolor="white", **kw)
    plt.close(fig)
    print("wrote", OUT.name + "/" + name)


def bare(ax):
    ax.grid(False); ax.set_xticks([]); ax.set_yticks([])
    for s in ax.spines.values():
        s.set_visible(False)


# ------------------------------------------------------------------ frames
def i420_to_rgb(data, w, h):
    return cv2.cvtColor(np.frombuffer(data, np.uint8).reshape(h * 3 // 2, w), cv2.COLOR_YUV2RGB_I420)


def decode_frame(ivf, k, w, h):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(ivf), "-vf", f"select=eq(n\\,{k})",
                          "-vframes", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         check=True, capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(h, w, 3)


def receiver_boxes(path, thr=0.25):
    out = []
    for line in Path(path).read_text().splitlines():
        r = json.loads(line)
        out.append([b[:4] for b in r["boxes"] if b[4] >= thr])
    return out


def iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0])); iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - ix * iy
    return ix * iy / u if u > 0 else 0


def hits(dets, truth):
    """Greedy TP count at IoU 0.5."""
    used, tp = set(), 0
    for d in dets:
        best = max(((iou(d, g), j) for j, g in enumerate(truth) if j not in used), default=(0, None))
        if best[0] >= 0.5:
            used.add(best[1]); tp += 1
    return tp


def example_frame():
    """PETS frame where the final pipeline (CRF 60) finds the most people more than plain AV1 at CRF 63
    (both about 15 kbps)."""
    truth = gt_boxes("pets")
    d = WORK / "generalization" / "pets"
    rec_b = receiver_boxes(d / "base@63.boxes.jsonl")
    rec_f = receiver_boxes(d / "final@60.boxes.jsonl")
    gain = [hits(f, g) - hits(b, g) for b, f, g in zip(rec_b, rec_f, truth)]
    return int(np.argmax(gain))


# ------------------------------------------------------------------ fig 1: pipeline as a strip of real frames
def keep_mask(boxes, w, h, margin=8):
    """The soft protection mask used by blur_frame (1 = keep, 0 = blurred)."""
    keep = np.zeros((h, w), np.float32)
    for x0, y0, x1, y1 in boxes:
        keep[max(0, int(y0) - margin):min(h, int(np.ceil(y1)) + margin),
             max(0, int(x0) - margin):min(w, int(np.ceil(x1)) + margin)] = 1
    return cv2.GaussianBlur(keep, (0, 0), margin / 2 + 1e-3)


def crop_window(truth, w, h, cw=176, ch=132):
    """A 4:3 window holding the most whole GT pedestrians (ties: most background around them)."""
    best = None
    for y in range(0, h - ch + 1, 8):
        for x in range(0, w - cw + 1, 8):
            inside = sum(x <= b[0] and y <= b[1] and b[2] <= x + cw and b[3] <= y + ch for b in truth)
            touched = sum(not (b[2] < x or b[0] > x + cw or b[3] < y or b[1] > y + ch) for b in truth)
            score = (inside, -(touched - inside))
            if best is None or score > best[0]:
                best = (score, (x, y, cw, ch))
    return best[1]


def fig_pipeline(k):
    clip = "pets"
    w, h, _, _ = clip_info(clip)
    _, _, _, frames = read_y4m(reference(clip))
    k0 = (k // 12) * 12
    sender = detections(clip)
    flow = propagate(clip, 12, "flow")
    truth = gt_boxes(clip)[k]
    d = WORK / "generalization" / clip
    pts = {(r["family"], float(r["crf"])): r for r in rows(RES / "generalization/points.csv") if r["clip"] == clip}
    kbps_f, kbps_b = float(pts[("final", 60.0)]["kbps"]), float(pts[("base", 63.0)]["kbps"])
    rec = receiver_boxes(d / "final@60.boxes.jsonl")[k]
    rec_base = receiver_boxes(d / "base@63.boxes.jsonl")[k]

    src_t, src_k0 = i420_to_rgb(frames[k], w, h), i420_to_rgb(frames[k0], w, h)
    boxes_t = flow[k]
    keep = keep_mask(boxes_t, w, h)
    tinted = (src_t * keep[..., None] + (0.35 * src_t + 0.65 * np.array([38, 46, 64])) * (1 - keep[..., None]))
    blurred = i420_to_rgb(np.frombuffer(blur_frame(frames[k], w, h, boxes_t, 2), np.uint8), w, h)
    decoded = decode_frame(d / "final@60.ivf", k, w, h)
    protected = 100 * float((keep > 0.5).mean())
    cx, cy, cw, ch = crop_window(truth, w, h)

    steps = [
        (src_t, L("輸入影格", "Input frame"), L(f"PETS09-S2L1 第 {k} 幀\n768×576、7 fps", f"PETS09-S2L1, frame {k}\n768×576, 7 fps"),
         L("原始細節：行人與背景紋理", "Original detail: people and background texture")),
        (src_k0, L("稀疏 YOLO 偵測", "Sparse YOLO detection"),
         L(f"YOLOX-Tiny 只在第 {k0} 幀執行\n每 12 幀一次、背景執行緒", f"YOLOX-Tiny runs on frame {k0} only\nevery 12th frame, worker thread"),
         L("只有 8.4% 的影格需要推論", "Inference on only 8.4% of frames")),
        (src_t, L("光流補框", "Optical-flow box update"),
         L(f"LK 光流把框從第 {k0} 幀\n帶到第 {k} 幀（{k - k0} 幀）", f"LK flow carries the boxes from\nframe {k0} to frame {k} ({k - k0} frames)"),
         L("灰虛線＝沿用舊框，藍框＝光流後", "Grey dashed = stale box, blue = after flow")),
        (tinted, L("保護遮罩", "Protection mask"),
         L(f"框外擴 8 px＋8 px 柔邊\n保護 {protected:.0f}% 的畫面", f"Boxes dilated 8 px + 8 px soft edge\n{protected:.0f}% of the frame kept"),
         L("暗色區域將被模糊", "Dark area will be blurred")),
        (blurred, L("背景模糊", "Background blur"),
         L("遮罩外 Gaussian 模糊\nY σ=2、U/V σ=1", "Gaussian blur outside the mask\nY σ=2, U/V σ=1"),
         L("背景高頻細節被移除，行人不變", "Background detail removed, people untouched")),
        (decoded, L("AV1 編碼與解碼", "AV1 encode / decode"),
         L(f"SVT-AV1 preset 8、--aq-mode 0\nCRF 60 → {kbps_f:.1f} kbps", f"SVT-AV1 preset 8, --aq-mode 0\nCRF 60 → {kbps_f:.1f} kbps"),
         L("標準 AV1 碼流，接收端不需修改", "Standard AV1 stream, receiver unchanged")),
        (decoded, L("接收端偵測", "Receiver detection"),
         L(f"YOLOX-Tiny 每幀偵測\n命中 {hits(rec, truth)}/{len(truth)} 人", f"YOLOX-Tiny on every frame\n{hits(rec, truth)}/{len(truth)} people found"),
         L(f"一般 AV1 同碼率（{kbps_b:.1f} kbps）只命中 {hits(rec_base, truth)}/{len(truth)}",
           f"Plain AV1 at {kbps_b:.1f} kbps finds {hits(rec_base, truth)}/{len(truth)}")),
    ]
    n = len(steps)
    W, H = 3.05 * n, 6.1                       # inches
    pw, gap, left = 1 / n * 0.86, 1 / n * 0.14, 1 / n * 0.07
    fh = pw * W * 0.75 / H                     # 4:3 panel height as a figure fraction
    y_crop = 0.38 / H
    y_frame = y_crop + fh + 0.22 / H
    y_top = y_frame + fh
    fig = plt.figure(figsize=(W, H))
    for i, (img, title, sub, note) in enumerate(steps):
        x = left + i * (pw + gap) - gap / 2
        ax = fig.add_axes([x, y_frame, pw, fh])
        ax.imshow(img.astype(np.uint8)); bare(ax)
        az = fig.add_axes([x, y_crop, pw, fh])
        az.imshow(img.astype(np.uint8)[cy:cy + ch, cx:cx + cw], interpolation="nearest"); bare(az)
        for a in (ax, az):
            for s in a.spines.values():
                s.set_visible(True); s.set_color(AXIS); s.set_linewidth(0.8)
        ax.add_patch(Rectangle((cx, cy), cw, ch, fill=False, ec="white", lw=1.4, ls=(0, (3, 2))))
        fig.text(x, y_crop + fh + 0.04 / H, L("▼ 虛線框放大", "▼ dashed box, enlarged"), fontsize=7.5, color=INK2, va="bottom")

        def draw(boxes, a, off=(0, 0), **kw):
            for x0, y0, x1, y1 in boxes:
                a.add_patch(Rectangle((x0 - off[0], y0 - off[1]), x1 - x0, y1 - y0, fill=False, **kw))
        for a, off in ((ax, (0, 0)), (az, (cx, cy))):
            if i == 1:
                draw(sender[k0], a, off, ec=YELLOW, lw=1.6)
            elif i == 2:
                draw(sender[k0], a, off, ec="#d9d9d9", lw=1.1, ls=(0, (3, 2)))
                draw(boxes_t, a, off, ec=BLUE, lw=1.6)
                for j in range(len(flow[k])):
                    tr = [((flow[t][j][0] + flow[t][j][2]) / 2 - off[0], (flow[t][j][1] + flow[t][j][3]) / 2 - off[1])
                          for t in range(k0, k + 1) if j < len(flow[t])]
                    a.plot(*zip(*tr), color=BLUE, lw=1, alpha=0.9)
                a.set_xlim(-0.5, (w if a is ax else cw) - 0.5); a.set_ylim((h if a is ax else ch) - 0.5, -0.5)
            elif i == 6:
                draw(truth, a, off, ec="white", lw=1, ls=(0, (3, 2)))
                draw(rec, a, off, ec=YELLOW, lw=1.6)
        # step badge, title and details
        ty = y_top + 1.05 / H
        fig.text(x, ty, f"{i + 1}", ha="left", va="top", fontsize=12, color="white", fontweight="bold",
                 bbox=dict(boxstyle="circle,pad=0.3", fc=BLUE if i else INK2, ec="none"))
        fig.text(x + 0.022, ty, title, ha="left", va="top", fontsize=12.5, color=INK, fontweight="bold")
        fig.text(x, ty - 0.42 / H, sub, ha="left", va="top", fontsize=9.3, color=INK2, linespacing=1.45)
        fig.text(x, y_crop - 0.08 / H, note, ha="left", va="top", fontsize=9, color=INK)
        if i < n - 1:
            ym = y_frame + fh / 2
            fig.add_artist(FancyArrowPatch((x + pw + 0.004, ym), (x + pw + gap - 0.004, ym),
                                           transform=fig.transFigure, arrowstyle="-|>", mutation_scale=16,
                                           color=INK2, lw=1.4))
    # sender / receiver brackets
    def bracket(i0, i1, text, col):
        x0 = left + i0 * (pw + gap) - gap / 2
        x1 = left + i1 * (pw + gap) - gap / 2 + pw
        yb = y_top + 1.35 / H
        fig.add_artist(plt.Line2D([x0, x1], [yb, yb], transform=fig.transFigure, color=col, lw=3))
        fig.text((x0 + x1) / 2, yb + 0.06 / H, text, ha="center", va="bottom", fontsize=11, color=col, fontweight="bold")
    bracket(0, 4, L("傳送端：編碼前的像素級前處理（輸出仍是標準 AV1）", "Sender: pixel-level pre-processing before encoding (output stays standard AV1)"), BLUE)
    bracket(5, 6, L("傳輸與接收端", "Channel and receiver"), INK2)
    save(fig, "fig01_pipeline.png", dpi=170)


# ------------------------------------------------------------------ fig 2: detection schedules (first round)
def fig_schedules():
    op = rows(RES / "schedules/operating-points.csv")
    lat = {r["mode"]: r for r in rows(RES / "schedules/latency-summary.csv")}
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.6), gridspec_kw=dict(width_ratios=[1.25, 1]))
    ax = axes[0]
    groups = [("tud", 36), ("tud", 44), ("pets", 36), ("pets", 44)]
    ax.axhspan(-0.5, 0.5, color="#f0f0f0", zorder=0)
    ax.text(1.22, -0.47, L("±0.5 pp 雜訊範圍", "±0.5 pp noise band"), fontsize=8, color=INK2, va="bottom", ha="left")
    for gi, (clip, lvl) in enumerate(groups):
        for si, (mode, (col, lab)) in enumerate(SCHEDULE.items()):
            r = next(r for r in op if r["clip"] == clip and r["method"] == mode and int(r["level"]) == lvl)
            ax.plot(gi + (si - 1) * 0.18, float(r["delta_ap50_pp"]), "o", color=col, ms=8, mec="white", mew=1.3,
                    label=lab if gi == 0 else None, zorder=3)
    ax.axhline(0, color=AXIS, lw=1)
    ax.set_xticks(range(4)); ax.set_xlim(-0.5, 3.5)
    ax.set_xticklabels([f"{'TUD' if c == 'tud' else 'PETS'}\nCRF {lv}" for c, lv in groups])
    ax.set_ylim(-1.2, 1.2); ax.grid(axis="x", visible=False)
    ax.set_ylabel(L("AP50 相對一般 AV1（pp）", "AP50 vs plain AV1 (pp)"))
    ax.set_title(L("(a) 近似碼率下的偵測差異", "(a) Detection difference at matched bitrate"), loc="left")
    ax.legend(loc="lower left", ncol=3, fontsize=8.5)
    ax = axes[1]
    order = ["base", "full", "fixed4", "adaptive"]
    names = {"base": L("一般 AV1", "Plain AV1"), **{m: SCHEDULE[m][1] for m in SCHEDULE}}
    cols = [BASE_GRAY] + [SCHEDULE[m][0] for m in order[1:]]
    y = np.arange(len(order))[::-1]
    vals = [float(lat[m]["p95_ms"]) for m in order]
    ax.barh(y, vals, color=cols, height=0.6)
    for yi, v, m in zip(y, vals, order):
        ax.text(v + 6, yi, f"{v:.1f} ms" + L(f"（{lat[m]['calls_per_trial']} 次偵測）", f" ({lat[m]['calls_per_trial']} calls)"),
                va="center", fontsize=8.5, color=INK)
    ax.axvline(40, color=INK2, ls=":", lw=1)
    ax.text(44, -0.45, L("40 ms（25 fps）", "40 ms (25 fps)"), fontsize=8, color=INK2, va="center")
    ax.set_yticks(y); ax.set_yticklabels([names[m] for m in order]); ax.set_xlim(0, 560); ax.set_ylim(-0.7, 3.5)
    ax.set_xlabel(L("每幀延遲 P95（ms）", "Per-frame latency, P95 (ms)")); ax.grid(axis="y", visible=False)
    ax.set_title(L("(b) 同步偵測的延遲（TUD，179 幀）", "(b) Latency with synchronous detection (TUD)"), loc="left")
    fig.text(0.01, -0.05, L("(a) 每個 ROI 版本以 CRF 搜尋配對一般 AV1 在 CRF 36／44 的碼率（誤差 ≤ 1.1%）。"
                            "(b) Apple M4 Max，低延遲模式 CRF 36，3 輪 × 179 幀，以 25 fps 節流。",
                            "(a) Each ROI version is CRF-searched to the bitrate of plain AV1 at CRF 36 / 44 (within 1.1%). "
                            "(b) Apple M4 Max, low-delay CRF 36, 3 runs × 179 frames paced at 25 fps."),
             fontsize=8.5, color=INK2)
    fig.tight_layout()
    save(fig, "fig02_schedules.png")


# ------------------------------------------------------------------ fig 3: rate curve
def fig_rate_curve():
    pts = rows(RES / "rate_curve/points.csv")
    src = {"tud": 0.868, "pets": 0.861}
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.6), sharey=True)
    titles = (L("TUD-Stadtmitte（行人較大）", "TUD-Stadtmitte (large pedestrians)"),
              L("PETS09-S2L1（遠處小行人）", "PETS09-S2L1 (small, distant pedestrians)"))
    for ax, clip, title in zip(axes, ("tud", "pets"), titles):
        p = sorted((r for r in pts if r["clip"] == clip and r["family"] == "base"), key=lambda r: float(r["kbps"]))
        k = [float(r["kbps"]) for r in p]; a = [float(r["ap50"]) for r in p]; c = [float(r["crf"]) for r in p]
        orig = [x for x, cc in zip(k, c) if cc in (36, 44)]
        ax.axvspan(min(orig) * 0.9, max(orig) * 1.1, color="#f0f0f0", zorder=0)
        ax.axhline(src[clip], color=INK2, lw=1, ls=":")
        ax.text(21, src[clip] + 0.004, L(f"未壓縮原片 {src[clip]:.3f}", f"uncompressed source {src[clip]:.3f}"),
                ha="left", va="bottom", fontsize=8, color=INK2)
        ax.plot(k, a, color=BLUE, lw=2, marker="o", ms=6, mec="white", mew=1.5)
        for x, y, cc in zip(k, a, c):
            if cc in (36, 44, 55, 60, 63):
                ax.annotate(f"CRF {cc:g}", (x, y), textcoords="offset points", xytext=(0, -14),
                            ha="center", fontsize=7.5, color=INK2)
        ax.text(np.sqrt(min(orig) * max(orig)), 0.665, L("排程實驗的\n操作點", "schedule\nstudy\npoints"),
                ha="center", fontsize=8, color=INK2)
        ax.set_xscale("log"); ax.set_title(title, loc="left")
        ax.set_xlabel(L("碼率 (kbps，對數尺度)", "Bitrate (kbps, log scale)"))
        ax.set_xticks([20, 50, 100, 200, 400]); ax.set_xticklabels(["20", "50", "100", "200", "400"])
        ax.minorticks_off()
    axes[0].set_ylabel(L("接收端 AP50", "Receiver AP50"))
    axes[0].set_ylim(0.65, 0.9)
    save(fig, "fig03_rate_curve.png")


# ------------------------------------------------------------------ fig 4: block ROI vs blur
def fig_roi_vs_blur(k):
    clip = "pets"
    w, h, _, _ = clip_info(clip)
    _, _, _, frames = read_y4m(reference(clip))
    boxes = detections(clip)[k]
    rgb = i420_to_rgb(frames[k], w, h)
    blurred = i420_to_rgb(np.frombuffer(blur_frame(frames[k], w, h, boxes, 2), np.uint8), w, h)
    grid = block_grid(boxes, w, h, fg=-24, bg=0)
    mask = np.zeros((h, w), bool)
    for x0, y0, x1, y1 in boxes:
        mask[int(y0):int(np.ceil(y1)), int(x0):int(np.ceil(x1))] = True
    prot = np.kron(grid != 0, np.ones((64, 64), bool))[:h, :w]
    inside = (prot & mask).sum() / prot.sum() * 100

    fig, axes = plt.subplots(1, 3, figsize=(12, 3.5))
    for ax in axes:
        bare(ax)
    axes[0].imshow(rgb)
    for x0, y0, x1, y1 in boxes:
        axes[0].add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fill=False, ec=YELLOW, lw=1.2))
    axes[0].set_title(L("(a) 原始影格與傳送端 YOLO 框", "(a) Source frame and sender YOLO boxes"), loc="left", fontsize=10)
    axes[1].imshow(rgb)
    for r, c in zip(*np.nonzero(grid)):
        axes[1].add_patch(Rectangle((c * 64, r * 64), 64, 64, fc=ORANGE, alpha=0.35, ec=ORANGE, lw=0.8))
    axes[1].set_title(L(f"(b) 區塊 ROI：64×64 保護區塊（框內只佔 {inside:.0f}%）",
                        f"(b) Block ROI: 64×64 protected blocks ({inside:.0f}% inside boxes)"), loc="left", fontsize=10)
    axes[2].imshow(blurred)
    axes[2].set_title(L("(c) 像素級：框外背景模糊 σ=2", "(c) Pixel level: background blur σ=2"), loc="left", fontsize=10)
    fig.tight_layout()
    save(fig, "fig05_roi_vs_blur.png")


# ------------------------------------------------------------------ fig 5: method ladder (PETS / TUD)
LADDER_LABELS = [
    L("人工框區塊 ROI −24/0", "GT-box block ROI −24/0"),
    L("人工框區塊 ROI −24/+24（雙向偏移）", "GT-box block ROI −24/+24 (two-sided)"),
    L("YOLO 區塊 ROI 雙向偏移（掃描最佳）", "YOLO block ROI, best two-sided offset"),
    L("只關 AQ（--aq-mode 0）", "AQ off only (--aq-mode 0)"),
    L("aq0＋YOLO 背景模糊（每 4 幀）", "aq0 + YOLO background blur (every 4th)"),
    L("最終系統（每 12 幀＋光流）", "Final (every 12th + flow)"),
]


def fig_ladder():
    pets = [(0.00, -0.63, 0.72), (0.88, -0.24, 1.98), (0.88, -0.06, 1.90), (3.83, 1.64, 5.39), (6.54, 3.06, 9.27),
            (7.60, 4.6, 10.1)]
    tud = [(-0.11, -0.63, 0.38), (0.05, -0.50, 0.55), (0.25, -0.28, 0.85), (-0.01, -0.89, 0.79), (1.06, None, None),
           (0.83, -0.3, 2.1)]
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.8), sharey=True)
    for ax, data, title in zip(axes, (pets, tud), ("PETS09-S2L1", "TUD-Stadtmitte")):
        y = np.arange(len(data))[::-1]
        for yi, (v, lo, hi) in zip(y, data):
            col = BLUE if lo is not None and lo > 0 else BASE_GRAY
            if lo is not None:
                ax.plot([lo, hi], [yi, yi], color=col, lw=2, solid_capstyle="round")
            ax.plot(v, yi, "o", color=col, ms=8, mec="white", mew=1.5, zorder=3)
            ax.annotate(f"{v:+.2f}", (v, yi), textcoords="offset points", xytext=(0, 7), ha="center",
                        fontsize=8, color=INK)
        ax.axvline(0, color=AXIS, lw=1)
        ax.set_yticks(y); ax.set_yticklabels(LADDER_LABELS)
        ax.set_title(title, loc="left"); ax.set_xlabel(L("BD-AP50 vs 一般 AV1（pp）", "BD-AP50 vs plain AV1 (pp)"))
        ax.grid(axis="y", visible=False)
    fig.text(0.01, -0.08, L("點為估計值，橫線為 95% 區塊 bootstrap 信賴區間；藍色＝信賴區間不含 0（顯著）。"
                            "雙向偏移最佳值：PETS −8/+24、TUD −16/+24。\nTUD 的「背景模糊（每 4 幀）」只有 σ=2 對 base 的點估計"
                            "（該實驗只對 aq0 計算 CI）。",
                            "Dots are estimates, bars are 95% block-bootstrap confidence intervals; blue = interval excludes 0 "
                            "(significant). Best two-sided offsets: PETS −8/+24, TUD −16/+24.\nFor TUD, the "
                            "background-blur (every 4th) row is a point estimate only (that experiment computed its CI against aq0)."),
             fontsize=8.5, color=INK2)
    fig.tight_layout()
    save(fig, "fig04_method_ladder.png")


# ------------------------------------------------------------------ fig 6: coverage
def fig_coverage():
    cov = rows(RES / "box_propagation/coverage.csv")
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.4), sharey=True)
    for ax, clip, title in zip(axes, ("pets", "tud"), ("PETS09-S2L1", "TUD-Stadtmitte")):
        every = next(float(r["gt_covered_pct"]) for r in cov if r["clip"] == clip and r["rule"] == "every-frame")
        for rule, col, lab in (("hold", BASE_GRAY, L("沿用上次的框", "Hold last boxes")),
                               ("velocity", ORANGE, L("等速外推", "Constant velocity")),
                               ("flow", BLUE, L("光流（LK）", "Optical flow (LK)"))):
            p = sorted((r for r in cov if r["clip"] == clip and r["rule"] == rule), key=lambda r: int(r["interval"]))
            x = [1] + [int(r["interval"]) for r in p]; y = [every] + [float(r["gt_covered_pct"]) for r in p]
            ax.plot(x, y, color=col, lw=2, marker="o", ms=6, mec="white", mew=1.2, label=lab)
            ax.annotate(f"{y[-1]:.1f}%", (x[-1], y[-1]), textcoords="offset points",
                        xytext=(6, {"hold": 4, "velocity": -5, "flow": 0}[rule]), va="center", fontsize=8, color=INK)
        ax.set_xticks([1, 4, 8, 12]); ax.set_xlim(0, 14.5)
        ax.set_xlabel(L("偵測間隔（幀）", "Detection interval (frames)")); ax.set_title(title, loc="left")
    axes[0].set_ylabel(L("人工框像素被保護的比例 (%)", "GT-box pixels protected (%)"))
    axes[0].legend(loc="lower left")
    fig.tight_layout()
    save(fig, "fig06_coverage.png")


# ------------------------------------------------------------------ fig 7: latency
def fig_latency():
    s = rows(RES / "async_latency/tud-crf60-aq0-blur2.summary.csv")
    names = {"base": L("base（無偵測）", "base (no detection)"),
             "sync4": L("同步・每 4 幀（fixed4）", "sync, every 4th (fixed4)"),
             "async4": L("非同步・每 4 幀", "async, every 4th"),
             "async4-flow": L("非同步・每 4 幀＋光流", "async, every 4th + flow"),
             "sync12": L("同步・每 12 幀", "sync, every 12th"),
             "async12": L("非同步・每 12 幀", "async, every 12th"),
             "async12-flow": L("非同步・每 12 幀＋光流（最終）", "async, every 12th + flow (final)")}
    order = ["base", "sync4", "sync12", "async4", "async4-flow", "async12", "async12-flow"]
    by = {r["mode"]: r for r in s}
    y = np.arange(len(order))[::-1]
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.4), sharey=True)
    for ax, key, xlabel, ref in ((axes[0], "p95_ms", L("每幀處理時間 P95（ms）", "Per-frame time, P95 (ms)"), 40),
                                 (axes[1], "over_period_pct", L("超過 40 ms 幀期的比例（%）", "Frames over the 40 ms period (%)"),
                                  None)):
        vals = [float(by[m][key]) for m in order]
        cols = [ORANGE if m.startswith("sync") else (BLUE if m.startswith("async") else BASE_GRAY) for m in order]
        ax.barh(y, vals, color=cols, height=0.6)
        for yi, v in zip(y, vals):
            ax.text(v + max(vals) * 0.015, yi, f"{v:.1f}", va="center", fontsize=8, color=INK)
        if ref:
            ax.axvline(ref, color=INK2, ls=":", lw=1)
            ax.text(ref, len(order) - 0.45, L(" 40 ms（25 fps）", " 40 ms (25 fps)"), fontsize=8, color=INK2)
        ax.set_xlabel(xlabel); ax.grid(axis="y", visible=False)
    axes[0].set_yticks(y); axes[0].set_yticklabels([names[m] for m in order])
    fig.text(0.01, -0.04, L("TUD，CRF 60、aq0、背景模糊 σ=2，每種模式 3 輪 × 179 幀，以 25 fps 節流（AMD Ryzen 9 8945HS）。"
                            "橘色＝偵測和編碼在同一執行緒；藍色＝偵測在背景執行緒。",
                            "TUD, CRF 60, aq0, background blur σ=2; 3 runs × 179 frames per mode, paced at 25 fps (AMD Ryzen 9 8945HS). "
                            "Orange = detection on the encoding thread; blue = detection on a worker thread."),
             fontsize=8.5, color=INK2)
    fig.tight_layout()
    save(fig, "fig07_latency.png")


# ------------------------------------------------------------------ fig 8: RD curves
def fig_rd_curves():
    pts = rows(RES / "generalization/points.csv")
    clips = [("pets", "PETS09-S2L1"), ("eth-sunnyday", "ETH-Sunnyday"), ("kitti-17", "KITTI-17"),
             ("tud-campus", L("TUD-Campus（無收益）", "TUD-Campus (no gain)"))]
    fig, axes = plt.subplots(2, 2, figsize=(10, 7))
    for ax, (clip, title) in zip(axes.flat, clips):
        for fam, (col, lab, mk, ls) in FAMILY.items():
            p = sorted((r for r in pts if r["clip"] == clip and r["family"] == fam), key=lambda r: float(r["kbps"]))
            ax.plot([float(r["kbps"]) for r in p], [float(r["ap50"]) for r in p], color=col, ls=ls, lw=2,
                    marker=mk, ms=5.5, mec="white", mew=1, label=lab, zorder=3 if fam == "final" else 2)
        ax.set_xscale("log"); ax.set_title(title, loc="left"); ax.set_xlabel(L("kbps（對數）", "kbps (log)"))
        ax.minorticks_off()
        lo, hi = ax.get_xlim()
        ticks = [t for t in (10, 20, 30, 50, 100, 200, 300, 500) if lo <= t <= hi]
        ax.set_xticks(ticks); ax.set_xticklabels([str(t) for t in ticks])
    for a in (axes[0, 0], axes[1, 0]):
        a.set_ylabel(L("接收端 AP50", "Receiver AP50"))
    h, lab = axes[0, 0].get_legend_handles_labels()
    fig.legend(h, lab, loc="upper center", ncol=4, bbox_to_anchor=(0.5, 1.04))
    fig.tight_layout()
    save(fig, "fig08_rd_curves.png")


# ------------------------------------------------------------------ fig 9-10: per clip
CLIP_NAMES = {"tud": "TUD-Stadtmitte", "pets": "PETS09-S2L1", "tud-campus": "TUD-Campus",
              "eth-bahnhof": "ETH-Bahnhof", "eth-sunnyday": "ETH-Sunnyday", "eth-pedcross2": "ETH-Pedcross2",
              "kitti-17": "KITTI-17", "adl-rundle-6": "ADL-Rundle-6", "venice-2": "Venice-2"}


def fig_forest():
    get = {(r["clip"], r["family"], r["anchor"]): r for r in rows(RES / "generalization/bootstrap.csv")}
    clips = sorted(CLIP_NAMES, key=lambda c: float(get[(c, "final", "base")]["bd_ap50_pp"]))
    y = np.arange(len(clips))
    fig, ax = plt.subplots(figsize=(8, 4.6))
    for off, fam, col, lab in ((0.17, "final", BLUE, L("最終系統 vs 一般 AV1", "Final pipeline vs plain AV1")),
                               (-0.17, "block roi", AQUA, L("區塊 ROI vs 一般 AV1", "Block ROI vs plain AV1"))):
        for i, c in enumerate(clips):
            r = get[(c, fam, "base")]
            v, lo, hi = float(r["bd_ap50_pp"]), float(r["ci95_lo"]), float(r["ci95_hi"])
            ax.plot([lo, hi], [i + off] * 2, color=col, lw=2, solid_capstyle="round", alpha=0.9)
            ax.plot(v, i + off, "o", color=col, ms=7, mec="white", mew=1.2, label=lab if i == 0 else None, zorder=3)
            if fam == "final":
                ax.text(hi + 0.25, i + off, f"{v:+.2f}" + (" *" if lo > 0 else ""), va="center", fontsize=8, color=INK)
    ax.axvline(0, color=AXIS, lw=1)
    ax.set_yticks(y); ax.set_yticklabels([CLIP_NAMES[c] for c in clips])
    ax.set_xlabel(L("BD-AP50（pp），相同碼率下 AP50 的平均差", "BD-AP50 (pp): mean AP50 difference at equal bitrate"))
    ax.grid(axis="y", visible=False)
    ax.legend(loc="lower right")
    fig.text(0.01, -0.03, L("橫線為 95% 區塊 bootstrap 信賴區間（300 次）；* 表示信賴區間不含 0。",
                            "Bars are 95% block-bootstrap confidence intervals (300 resamples); * = interval excludes 0."),
             fontsize=8.5, color=INK2)
    save(fig, "fig09_forest.png")


def fig_headroom():
    lad = json.loads((RES / "generalization/ladders.json").read_text())
    boot = {(r["clip"], r["family"], r["anchor"]): r for r in rows(RES / "generalization/bootstrap.csv")}
    fig, ax = plt.subplots(figsize=(7, 4.2))
    xs, ys = [], []
    for c, name in CLIP_NAMES.items():
        x = (lad[c]["sweep"]["48"] - lad[c]["sweep"]["63"]) * 100
        r = boot[(c, "final", "base")]
        v = float(r["bd_ap50_pp"]); sig = float(r["ci95_lo"]) > 0
        ax.plot(x, v, "o", color=BLUE if sig else BASE_GRAY, ms=9, mec="white", mew=1.5, zorder=3)
        ax.annotate(name, (x, v), textcoords="offset points",
                    xytext={"adl-rundle-6": (7, -12), "tud-campus": (7, 4)}.get(c, (7, -3)), fontsize=8, color=INK)
        xs.append(x); ys.append(v)
    ax.axhline(0, color=AXIS, lw=1)
    rho = np.corrcoef(np.argsort(np.argsort(xs)), np.argsort(np.argsort(ys)))[0, 1]
    ax.set_xlabel(L("一般 AV1 從 CRF 48 到 63 的 AP50 降幅（pp）＝壓縮造成的損失空間",
                    "AP50 drop of plain AV1 from CRF 48 to 63 (pp) = headroom lost to compression"))
    ax.set_ylabel(L("最終系統 BD-AP50 vs 一般 AV1（pp）", "Final pipeline BD-AP50 vs plain AV1 (pp)"))
    ax.set_xlim(0, max(xs) * 1.3)
    ax.text(0.97, 0.05, L(f"Spearman ρ = {rho:.2f}（9 段）\n藍色＝顯著為正；灰色＝不顯著",
                          f"Spearman ρ = {rho:.2f} (9 clips)\nblue = significantly positive; grey = not significant"),
            transform=ax.transAxes, va="bottom", ha="right", fontsize=8.5, color=INK2)
    save(fig, "fig10_headroom.png")
    return rho


# ------------------------------------------------------------------ fig 11: matched-rate frames
def fig_matched_frames(k):
    """PETS at ~15 kbps: base CRF 63 vs final CRF 60, receiver detections vs GT."""
    clip = "pets"
    w, h, _, _ = clip_info(clip)
    truth = gt_boxes(clip)
    d = WORK / "generalization" / clip
    rec_b = receiver_boxes(d / "base@63.boxes.jsonl")
    rec_f = receiver_boxes(d / "final@60.boxes.jsonl")
    pts = {(r["family"], float(r["crf"])): r for r in rows(RES / "generalization/points.csv") if r["clip"] == clip}
    imgs = [decode_frame(d / "base@63.ivf", k, w, h), decode_frame(d / "final@60.ivf", k, w, h)]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.3))
    names = (L("一般 AV1（CRF 63）", "Plain AV1 (CRF 63)"), L("最終系統（CRF 60）", "Final pipeline (CRF 60)"))
    for ax, img, dets, key, name in zip(axes, imgs, (rec_b[k], rec_f[k]), (("base", 63.0), ("final", 60.0)), names):
        ax.imshow(img); bare(ax)
        for x0, y0, x1, y1 in truth[k]:
            ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fill=False, ec="white", lw=1, ls="--"))
        for x0, y0, x1, y1 in dets:
            ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fill=False, ec=YELLOW, lw=1.6))
        r = pts[key]
        n_hit, n_gt = hits(dets, truth[k]), len(truth[k])
        ax.set_title(L(f"{name}：{float(r['kbps']):.1f} kbps，整段 AP50 {float(r['ap50']):.3f}\n這一幀命中 {n_hit}/{n_gt} 人",
                       f"{name}: {float(r['kbps']):.1f} kbps, clip AP50 {float(r['ap50']):.3f}\n"
                       f"this frame: {n_hit}/{n_gt} people found"), loc="left", fontsize=10)
    fig.text(0.01, -0.02, L("白色虛線：人工標註；黃色實線：接收端 YOLOX-Tiny 偵測（分數 ≥ 0.25）。"
                            f"第 {k} 幀，挑選兩者差異明顯的一幀作為示意。",
                            "White dashed: ground truth; yellow: receiver YOLOX-Tiny detections (score ≥ 0.25). "
                            f"Frame {k}, chosen because the two differ clearly."), fontsize=8.5, color=INK2)
    fig.tight_layout()
    save(fig, "fig11_matched_frames.png")


if __name__ == "__main__":
    k = example_frame()
    fig_pipeline(k)
    fig_schedules()
    fig_rate_curve()
    fig_roi_vs_blur(k)
    fig_ladder()
    fig_coverage()
    fig_latency()
    fig_rd_curves()
    fig_forest()
    rho = fig_headroom()
    fig_matched_frames(k)
    (OUT / "meta.json").write_text(json.dumps({"spearman_headroom": rho, "example_frame": k}))
