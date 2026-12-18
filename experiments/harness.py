"""Shared machinery for the optimization experiments in experiments/.

Every experiment describes a list of *variants* (input Y4M, CRF, optional ROI map,
extra SVT flags). The harness encodes each one with the same SVT settings as
scripts/encode.py, runs the unchanged receiver (YOLOX-Tiny on every decoded
frame), scores AP50 with task_score.evaluate and records the real bitrate and
GT-box PSNR-Y. Results are cached per variant, so re-running an experiment only does
the missing work.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import csv
import hashlib
import json
import math
import re
from pathlib import Path
import subprocess
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "pipeline"), str(ROOT / "scripts")]

from task_score import ground_truth, evaluate  # noqa: E402
from measure_y import probe, read_boxes, luma  # noqa: E402

WORK = ROOT / "work"          # encodes, decoded detections, maps, blurred Y4M (not in git)
RESULTS = ROOT / "results"
# Sender detections rerun on this machine's reference (detect_run.py <clip> source --artifact-dir ...),
# because a different FFmpeg build decodes the source JPEGs with slightly different rounding.
SENDER = WORK / "sender"
CLIPS = ("tud", "pets")
# Same encoder settings as scripts/encode.py (random access, preset 8).
SVT_BASE = ["--preset", "8", "--lp", "2", "--keyint", "100", "--progress", "0"]


# ---------------------------------------------------------------- inputs
def reference(clip: str) -> Path:
    return ROOT / "inputs" / clip / "reference.y4m"


def clip_info(clip: str):
    """Width, height, frame count, fps of the reference clip."""
    w, h, n, fps = probe(reference(clip))
    return w, h, n, fps


def gt_boxes(clip: str):
    """Integer GT boxes per frame (x0, y0, x1, y1), as used by measure_y.py."""
    w, h, n, _ = clip_info(clip)
    return read_boxes(ROOT / "inputs" / clip / "gt.txt", n, w, h)


def trace_boxes(clip: str, mode: str):
    """Sender-side boxes in effect for each frame, from this machine's schedule traces."""
    rows = [json.loads(l) for l in (SENDER / clip / f"{mode}.trace.jsonl").read_text().splitlines()]
    return [[b[:4] for b in r["boxes"]] for r in rows], [r["called"] for r in rows]


# ---------------------------------------------------------------- encoding
@dataclass
class Variant:
    name: str                       # unique within an experiment+clip
    crf: float
    source: Path | None = None      # defaults to the reference Y4M
    roi_map: Path | None = None
    extra: list[str] = field(default_factory=list)
    tags: dict = field(default_factory=dict)  # free-form columns for the results table

    def key(self) -> str:
        parts = [self.name, f"{self.crf:.2f}", str(self.source or ""), " ".join(self.extra)]
        if self.roi_map:
            parts.append(hashlib.sha256(self.roi_map.read_bytes()).hexdigest())
        if self.source:
            parts.append(str(self.source.stat().st_size))
        return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]


def packet_bytes(path: Path) -> int:
    out = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
                                   "-show_entries", "packet=size", "-of", "csv=p=0", str(path)])
    return sum(map(int, out.split()))


def encode(src: Path, dest: Path, crf: float, roi_map: Path | None, extra: list[str]):
    # SVT-AV1 4.0.1 accepts quarter-step CRF values.
    cmd = ["SvtAv1EncApp", "-i", str(src), "-b", str(dest), *SVT_BASE, "--crf", f"{crf:g}", *extra]
    if roi_map:
        cmd += ["--roi-map-file", str(roi_map)]
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError(result.stdout.decode(errors="replace"))


# ---------------------------------------------------------------- receiver
_detector = None


def detect(ivf: Path, clip: str):
    """Run the unchanged receiver on every decoded frame (same conversion as detect_run.py)."""
    global _detector
    from detect_run import bgr_frames
    from detector import Detector
    if _detector is None:
        _detector = Detector()
    w, h, n, _ = clip_info(clip)
    return [{"frame": i, "boxes": _detector(frame)} for i, frame in enumerate(bgr_frames(ivf, w, h, n))]


def roi_psnr(ivf: Path, clip: str):
    """Pooled PSNR-Y inside GT boxes, outside them, and on the full frame."""
    w, h, n, _ = clip_info(clip)
    ref = luma(reference(clip), n, h, w)
    dec = luma(ivf, n, h, w)
    inside = total = area = 0
    for i, frame in enumerate(gt_boxes(clip)):
        mask = np.zeros((h, w), bool)
        for x0, y0, x1, y1 in frame:
            mask[y0:y1, x0:x1] = True
        err = np.square(ref[i].astype(np.int32) - dec[i])
        inside += int(err[mask].sum()); total += int(err.sum()); area += int(mask.sum())
    pix = w * h * n
    p = lambda sse, cnt: 10 * math.log10(255 ** 2 * cnt / sse) if sse else math.inf
    return p(inside, area), p(total - inside, pix - area), p(total, pix)


def run_variant(exp: str, clip: str, v: Variant) -> dict:
    folder = WORK / exp / clip
    folder.mkdir(parents=True, exist_ok=True)
    key = v.key()
    stem = re.sub(r"[^\w.+@-]", "_", v.name)
    ivf, boxes_path, meta_path = (folder / f"{stem}.{s}" for s in ("ivf", "boxes.jsonl", "json"))
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    if meta.get("key") != key or not ivf.exists():
        encode(v.source or reference(clip), ivf, v.crf, v.roi_map, v.extra)
        boxes_path.unlink(missing_ok=True)
        meta = {"key": key}
    if not boxes_path.exists():
        rows = detect(ivf, clip)
        boxes_path.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows))
    if "psnr" not in meta:
        meta["psnr"] = roi_psnr(ivf, clip)
        meta_path.write_text(json.dumps(meta) + "\n")
    w, h, n, fps = clip_info(clip)
    truth = ground_truth(ROOT / "inputs" / clip / "gt.txt", n, w, h)
    dets = [json.loads(l) for l in boxes_path.read_text().splitlines()]
    summary, _ = evaluate(truth, dets, fps)
    small = score_by_size(truth, dets, fps)
    size = packet_bytes(ivf)
    roi, nonroi, full = meta["psnr"]
    row = dict(experiment=exp, clip=clip, variant=v.name, crf=v.crf, **v.tags,
               kbps=size * 8 * float(fps) / (n * 1000), packet_bytes=size,
               gt_psnr_y_db=roi, bg_psnr_y_db=nonroi, full_psnr_y_db=full,
               ap50=summary["ap50"], recall25=summary["recall25"], precision25=summary["precision25"],
               fp25=summary["fp25"], ap50_small=small[0], ap50_large=small[1],
               mean_first_delay_frames=summary["mean_first_delay_frames"], tracks_missed=summary["tracks_missed"])
    print(f"[{exp}] {clip:4s} {v.name:28s} crf {v.crf:5.2f} {row['kbps']:8.1f} kbps  AP50 {row['ap50']:.4f}", flush=True)
    return row


def score_by_size(truth, dets, fps, split=64):
    """AP50 on small (< split px tall) and large GT only.

    A prediction matched to a GT of the other size class is ignored (neither TP
    nor FP), mirroring the usual COCO area-range protocol.
    """
    from task_score import ious
    out = []
    for keep in (lambda hgt: hgt < split, lambda hgt: hgt >= split):
        events, n_gt = [], 0
        for annotations, pred in zip(truth, dets):
            coords = np.asarray([a[1] for a in annotations]).reshape(-1, 4)
            sel = np.array([keep(c[3] - c[1]) for c in coords], bool)
            n_gt += int(sel.sum())
            used = np.zeros(len(coords), bool)
            for box in sorted(pred["boxes"], key=lambda b: b[4], reverse=True):
                m = ious(np.array(box[:4]), coords) if len(coords) else np.zeros(0)
                m[used] = 0
                if len(m) and m.max() >= 0.5:
                    k = int(m.argmax()); used[k] = True
                    if sel[k]:
                        events.append((box[4], 1))
                    continue
                bh = box[3] - box[1]
                if keep(bh):
                    events.append((box[4], 0))
        if not n_gt:
            out.append(float("nan")); continue
        events.sort(key=lambda e: e[0], reverse=True)
        hit = np.array([e[1] for e in events], int)
        prec = np.cumsum(hit) / np.arange(1, len(hit) + 1)
        env = np.maximum.accumulate(prec[::-1])[::-1]
        out.append(float(np.sum(env * hit) / n_gt))
    return out


def run_experiment(exp: str, plan: dict[str, list[Variant]]) -> list[dict]:
    rows = [run_variant(exp, clip, v) for clip, variants in plan.items() for v in variants]
    write_csv(RESULTS / exp / "points.csv", rows)
    return rows


# ---------------------------------------------------------------- ROI maps
def write_map(path: Path, frames: list[np.ndarray]):
    """SVT --roi-map-file: one line per picture, picture number then 64x64 offsets in raster order."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as f:
        for i, grid in enumerate(frames):
            if len(np.unique(grid)) > 8:
                raise ValueError("SVT allows at most 8 ROI segments per picture")
            print(i, *grid.astype(int).ravel(), file=f)


def block_grid(boxes, w, h, fg=-24, bg=0, guard=None, guard_blocks=1, min_overlap=0.0,
               small_fg=None, small_height=64):
    """Generalised version of detector.grid_for.

    fg / bg        offset for blocks touching a box / everything else
    guard          offset for a ring of `guard_blocks` blocks around fg blocks (None: off)
    min_overlap    a block is protected only if boxes cover at least this fraction of it
    small_fg       stronger offset for blocks of boxes shorter than small_height px
    """
    rows, cols = (h + 63) // 64, (w + 63) // 64
    grid = np.full((rows, cols), bg, np.int16)
    cover = np.zeros((rows * 64, cols * 64), bool)
    small = np.zeros((rows, cols), bool)
    for x0, y0, x1, y1 in boxes:
        cover[int(y0):int(math.ceil(y1)), int(x0):int(math.ceil(x1))] = True
        if small_fg is not None and (y1 - y0) < small_height:
            small[int(y0 // 64):int(math.ceil(y1 / 64)), int(x0 // 64):int(math.ceil(x1 / 64))] = True
    frac = cover.reshape(rows, 64, cols, 64).mean(axis=(1, 3))
    fg_mask = frac > 0 if min_overlap <= 0 else frac >= min_overlap
    # A box smaller than min_overlap of any block would vanish: keep its best block.
    if min_overlap > 0:
        for x0, y0, x1, y1 in boxes:
            r0, r1 = int(y0 // 64), int(math.ceil(y1 / 64))
            c0, c1 = int(x0 // 64), int(math.ceil(x1 / 64))
            sub = frac[r0:r1, c0:c1]
            if sub.size and not fg_mask[r0:r1, c0:c1].any():
                r, c = np.unravel_index(sub.argmax(), sub.shape)
                fg_mask[r0 + r, c0 + c] = True
    if guard is not None:
        ring = fg_mask.copy()
        for _ in range(guard_blocks):
            pad = np.pad(ring, 1)
            ring = ring | pad[:-2, 1:-1] | pad[2:, 1:-1] | pad[1:-1, :-2] | pad[1:-1, 2:]
        grid[ring & ~fg_mask] = guard
    grid[fg_mask] = fg
    if small_fg is not None:
        grid[fg_mask & small] = small_fg
    return grid


def make_map(path: Path, per_frame_boxes, w, h, **kw) -> Path:
    write_map(path, [block_grid(b, w, h, **kw) for b in per_frame_boxes])
    return path


# ---------------------------------------------------------------- analysis
def write_csv(path: Path, rows: list[dict]):
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = list(dict.fromkeys(k for r in rows for k in r))
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader(); w.writerows(rows)


def _fit(rates, q, degree):
    """Least-squares polynomial of quality over log10(rate); smooths the +-0.5 pp AP noise."""
    lr = np.log10(np.asarray(rates, float))
    deg = min(degree, len(lr) - 1)
    return np.poly1d(np.polyfit(lr, np.asarray(q, float), deg)), lr.min(), lr.max()


def bd_quality(rate_a, q_a, rate_b, q_b, degree=2):
    """Average quality difference of B minus A over the shared log-rate range (BD-AP / BD-PSNR)."""
    fa, la, ha = _fit(rate_a, q_a, degree)
    fb, lb, hb = _fit(rate_b, q_b, degree)
    lo, hi = max(la, lb), min(ha, hb)
    if hi <= lo:
        return float("nan")
    x = np.linspace(lo, hi, 400)
    return float(np.trapezoid(fb(x) - fa(x), x) / (hi - lo))


def bd_rate(rate_a, q_a, rate_b, q_b, degree=2):
    """Bjontegaard delta rate (%) of B vs A at equal quality; negative = B saves bits.

    Each fitted curve is inverted numerically on the log-rate interval where it is
    increasing; quality values reached by both curves define the integration range.
    NaN when the fitted curves are not monotone enough to overlap.
    """
    def inverse(rates, q):
        f, lo, hi = _fit(rates, q, degree)
        x = np.linspace(lo, hi, 2000)
        y = f(x)
        keep = np.concatenate(([True], np.diff(y) > 0))
        x, y = x[keep], np.maximum.accumulate(y[keep])
        return x, y
    xa, ya = inverse(rate_a, q_a)
    xb, yb = inverse(rate_b, q_b)
    lo, hi = max(ya.min(), yb.min()), min(ya.max(), yb.max())
    if len(xa) < 10 or len(xb) < 10 or hi - lo <= 1e-9:
        return float("nan")
    qs = np.linspace(lo, hi, 400)
    diff = np.interp(qs, yb, xb) - np.interp(qs, ya, xa)
    return float((10 ** (np.trapezoid(diff, qs) / (hi - lo)) - 1) * 100)


def bd_table(rows, anchor: str, group_key="family"):
    """BD metrics of every family against the anchor family, per clip.

    bd_ap50_pp       mean AP50 gain (percentage points) at equal bitrate  <- primary
    bd_rate_ap50_pct bitrate change at equal AP50 (NaN if AP curve is flat/non-monotone)
    bd_psnr_gt_db    mean PSNR-Y gain inside the human boxes at equal bitrate
    bd_rate_gt_psnr_pct
    """
    out = []
    for clip in sorted({r["clip"] for r in rows}):
        fam = {}
        for r in rows:
            if r["clip"] == clip:
                fam.setdefault(r[group_key], []).append(r)
        if anchor not in fam:
            continue
        a = fam[anchor]
        ka, apa, ga = [p["kbps"] for p in a], [p["ap50"] for p in a], [p["gt_psnr_y_db"] for p in a]
        for name, pts in fam.items():
            if name == anchor:
                continue
            kb, apb, gb = [p["kbps"] for p in pts], [p["ap50"] for p in pts], [p["gt_psnr_y_db"] for p in pts]
            out.append(dict(clip=clip, family=name, anchor=anchor, points=len(pts),
                            bd_ap50_pp=100 * bd_quality(ka, apa, kb, apb),
                            bd_rate_ap50_pct=bd_rate(ka, apa, kb, apb),
                            bd_psnr_gt_db=bd_quality(ka, ga, kb, gb, 3),
                            bd_rate_gt_psnr_pct=bd_rate(ka, ga, kb, gb, 3)))
    return out
