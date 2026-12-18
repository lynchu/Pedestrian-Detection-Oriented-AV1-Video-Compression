"""ROI refinement: make protection follow the pedestrians more tightly than 64x64 blocks.

Families (all CRF ladders, BD-rate vs plain AV1):
  roi                 - block ROI map (fg / bg from --fg/--bg, default -24 / 0)
  roi overlap>=25%    - only blocks at least 25% covered by a box are protected
  roi small-boost     - boxes shorter than 64 px get --small-fg (stronger) offset
  blur s=<sigma>      - pixel-level pre-filter: everything outside the (dilated) boxes is
                        Gaussian-blurred before encoding, no ROI map; the bitstream is plain AV1
  blur s=<sigma> + roi- both

Boxes come from the sender's YOLO schedule (--mode, default adaptive); --oracle adds the
same blur families with human boxes as an upper bound.

Output: results/roi_refinement/{points.csv, bd.csv, summary.md}; blurred Y4M in work/blur/.
"""
import argparse
import math

import cv2
import numpy as np

from harness import (CLIPS, RESULTS, WORK, Variant, bd_table, clip_info, gt_boxes, make_map,
                     reference, run_experiment, trace_boxes)
from roi_offsets import family, finish, ladder


def read_y4m(path):
    with open(path, "rb") as f:
        header = f.readline()
        words = header.split()
        w = int(next(x[1:] for x in words if x.startswith(b"W")))
        h = int(next(x[1:] for x in words if x.startswith(b"H")))
        size = w * h * 3 // 2
        frames = []
        while line := f.readline():
            assert line.startswith(b"FRAME"), line
            frames.append(np.frombuffer(f.read(size), np.uint8))
    return header, w, h, frames


def blur_frame(data, w, h, boxes, sigma, margin=8):
    """One I420 frame (flat uint8) -> new I420 bytes with everything outside the
    (dilated, soft-edged) boxes Gaussian-blurred in Y, U and V."""
    y = data[:w * h].reshape(h, w)
    u = data[w * h:w * h * 5 // 4].reshape(h // 2, w // 2)
    v = data[w * h * 5 // 4:].reshape(h // 2, w // 2)
    keep = np.zeros((h, w), np.float32)
    for x0, y0, x1, y1 in boxes:
        keep[max(0, int(y0) - margin):min(h, math.ceil(y1) + margin),
             max(0, int(x0) - margin):min(w, math.ceil(x1) + margin)] = 1
    keep = cv2.GaussianBlur(keep, (0, 0), margin / 2 + 1e-3)  # soft edge, no seam
    planes = []
    for plane, k, s in ((y, keep, sigma), (u, keep[::2, ::2], sigma / 2), (v, keep[::2, ::2], sigma / 2)):
        soft = cv2.GaussianBlur(plane, (0, 0), s).astype(np.float32)
        planes.append(np.clip(np.rint(k * plane + (1 - k) * soft), 0, 255).astype(np.uint8))
    return b"".join(p.tobytes() for p in planes)


def blur_background(src, dest, per_frame_boxes, sigma, margin=8):
    """Blur outside the boxes (dilated by `margin` px) in every frame of a Y4M."""
    if dest.exists():
        return dest
    header, w, h, frames = read_y4m(src)
    tmp = dest.with_suffix(".part")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with open(tmp, "wb") as out:
        out.write(header)
        for data, boxes in zip(frames, per_frame_boxes, strict=True):
            out.write(b"FRAME\n" + blur_frame(data, w, h, boxes, sigma, margin))
    tmp.replace(dest)
    return dest


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--clips", nargs="+", default=list(CLIPS))
    p.add_argument("--crfs", nargs="+", type=float)
    p.add_argument("--mode", default="adaptive", choices=["full", "fixed4", "adaptive"])
    p.add_argument("--fg", type=int, default=-24)
    p.add_argument("--bg", type=int, default=0)
    p.add_argument("--small-fg", type=int, default=-48)
    p.add_argument("--sigmas", nargs="+", type=float, default=[2.0, 4.0])
    p.add_argument("--oracle", action="store_true")
    p.add_argument("--aq0", action="store_true", help="add --aq-mode 0 to every ROI / blur family")
    a = p.parse_args()

    plan = {}
    for clip in a.clips:
        w, h, _, _ = clip_info(clip)
        crfs = ladder(clip, a.crfs)
        boxes, _ = trace_boxes(clip, a.mode)
        maps = WORK / "maps" / clip
        kw = dict(fg=a.fg, bg=a.bg)
        x = ["--aq-mode", "0"] if a.aq0 else []
        sfx = " aq0" if a.aq0 else ""
        half = ["--resize-mode", "1", "--resize-denom", "16"]
        roi = make_map(maps / f"refine_{a.mode}_roi.map", boxes, w, h, **kw)
        ovl = make_map(maps / f"refine_{a.mode}_ovl25.map", boxes, w, h, min_overlap=0.25, **kw)
        small = make_map(maps / f"refine_{a.mode}_small.map", boxes, w, h, small_fg=a.small_fg, **kw)
        # Non-ROI anchors: default, aq0, reference scaling, both (rate-curve / ROI-ceiling findings).
        fams = (family(clip, "base", crfs)
                + family(clip, "base aq0", crfs, extra=["--aq-mode", "0"])
                + family(clip, "base half", crfs, extra=half)
                + family(clip, "base aq0 half", crfs, extra=["--aq-mode", "0", *half])
                + family(clip, "roi" + sfx, crfs, roi, extra=x, **kw)
                + family(clip, "roi overlap>=25%" + sfx, crfs, ovl, extra=x, **kw)
                + family(clip, f"roi small{a.small_fg}" + sfx, crfs, small, extra=x, **kw))
        sources = [(a.mode, boxes)] + ([("gt", gt_boxes(clip))] if a.oracle else [])
        for who, bx in sources:
            for s in a.sigmas:
                y4m = blur_background(reference(clip), WORK / "blur" / clip / f"{who}_s{s:g}.y4m", bx, s)
                name = f"blur[{who}] s={s:g}{sfx}"
                fams += [Variant(f"{name}@{c:g}", c, source=y4m, extra=x, tags=dict(family=name, sigma=s, boxes=who)) for c in crfs]
                if who == a.mode:
                    fams += [Variant(f"{name}+roi@{c:g}", c, source=y4m, roi_map=roi, extra=x,
                                     tags=dict(family=f"{name} + roi", sigma=s, boxes=who, **kw)) for c in crfs]
        plan[clip] = fams
    rows = run_experiment("roi_refinement", plan)
    # Each family against plain AV1 and against the strongest non-ROI anchor it builds on.
    finish("roi_refinement", rows, bd_table(rows, "base") + bd_table(rows, "base aq0"))


if __name__ == "__main__":
    main()
