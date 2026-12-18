"""Box propagation (offline): keep ROI boxes on the pedestrians between sparse detections.

For a fixed detection interval N (detector runs on frames 0, N, 2N, ...), the
frames in between need boxes. Compared propagation rules:
  hold      - reuse the last detection (what the fixed4 schedule does)
  velocity  - constant-velocity extrapolation of each box, velocity from greedy
              IoU matching between the last two detections
  flow      - median sparse Lucas-Kanade flow of points inside each box,
              tracked frame to frame from the last detection (causal, cheap)

Detections come from work/sender/<clip>/source.boxes.jsonl (the detector already run on
every source frame), filtered at the sender threshold 0.25, so no new inference
is needed. Reported:
  results/box_propagation/coverage.csv  - % of GT pixels protected and % of protected
                                          pixels on GT, per rule/N
  results/box_propagation[_blur]/points.csv, bd.csv - AP50 BD-rate vs plain AV1 (block ROI
                                          offsets) or vs base aq0 (--blur)
"""
import argparse
import json
import math

import cv2
import numpy as np

from harness import (CLIPS, RESULTS, ROOT, SENDER, WORK, bd_table, block_grid, clip_info, gt_boxes,
                     make_map, write_csv)
from roi_offsets import family, finish, ladder
from roi_refinement import read_y4m, blur_background
from harness import Variant, reference, run_experiment

SENDER_THRESHOLD = 0.25


def detections(clip):
    rows = [json.loads(l) for l in (SENDER / clip / "source.boxes.jsonl").read_text().splitlines()]
    return [[b[:4] for b in r["boxes"] if b[4] >= SENDER_THRESHOLD] for r in rows]


def iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0])); iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def clip_box(b, w, h):
    return [min(max(b[0], 0), w), min(max(b[1], 0), h), min(max(b[2], 0), w), min(max(b[3], 0), h)]


def propagate(clip, n_interval, rule):
    w, h, n, _ = clip_info(clip)
    dets = detections(clip)
    gray = None
    if rule == "flow":
        _, _, _, frames = read_y4m(reference(clip))
        gray = [f[:w * h].reshape(h, w) for f in frames]
    out, current, previous, velocity = [], [], None, []
    for i in range(n):
        if i % n_interval == 0:
            new = dets[i]
            velocity = []
            for b in new:
                if previous:
                    best = max(previous[1], key=lambda p: iou(b, p))
                    if iou(b, best) > 0.1:
                        dt = i - previous[0]
                        velocity.append([(b[k] - best[k]) / dt for k in range(4)])
                        continue
                velocity.append([0.0] * 4)
            previous = (i, new)
            current = [list(b) for b in new]
        elif rule == "velocity":
            current = [clip_box([c + v for c, v in zip(b, vel)], w, h) for b, vel in zip(current, velocity)]
        elif rule == "flow":
            moved = []
            for b in current:
                x0, y0, x1, y1 = map(int, b)
                if x1 - x0 < 4 or y1 - y0 < 4:
                    moved.append(b); continue
                pts = cv2.goodFeaturesToTrack(gray[i - 1][y0:y1, x0:x1], 20, 0.01, 3)
                if pts is None:
                    moved.append(b); continue
                pts = (pts + np.array([x0, y0], np.float32)).astype(np.float32)
                nxt, st, _ = cv2.calcOpticalFlowPyrLK(gray[i - 1], gray[i], pts, None, winSize=(15, 15), maxLevel=2)
                ok = st.ravel() == 1
                if ok.sum() < 3:
                    moved.append(b); continue
                dx, dy = np.median((nxt - pts)[ok].reshape(-1, 2), axis=0)
                moved.append(clip_box([b[0] + dx, b[1] + dy, b[2] + dx, b[3] + dy], w, h))
            current = moved
        out.append([list(b) for b in current])
    return out


def coverage(clip, per_frame, **kw):
    w, h, n, _ = clip_info(clip)
    gt = gt_boxes(clip)
    annotated = protected = overlap = 0
    for boxes, truth in zip(per_frame, gt):
        g = block_grid(boxes, w, h, **kw)
        mask = (g < 0).repeat(64, 0).repeat(64, 1)[:h, :w]
        t = np.zeros((h, w), bool)
        for x0, y0, x1, y1 in truth:
            t[y0:y1, x0:x1] = True
        annotated += t.sum(); protected += mask.sum(); overlap += (mask & t).sum()
    return dict(protected_pct=100 * protected / (w * h * n), gt_covered_pct=100 * overlap / annotated,
                protected_inside_gt_pct=100 * overlap / protected if protected else math.nan)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--clips", nargs="+", default=list(CLIPS))
    p.add_argument("--crfs", nargs="+", type=float)
    p.add_argument("--intervals", nargs="+", type=int, default=[4, 8, 12])
    p.add_argument("--rules", nargs="+", default=["hold", "velocity", "flow"])
    p.add_argument("--fg", type=int, default=-24)
    p.add_argument("--bg", type=int, default=0)
    p.add_argument("--coverage-only", action="store_true")
    p.add_argument("--blur", type=float, default=0.0,
                   help="evaluate with background blur (sigma, see roi_refinement.py) + --aq-mode 0 instead of an ROI map")
    a = p.parse_args()
    kw = dict(fg=a.fg, bg=a.bg)

    cov, plan = [], {}
    for clip in a.clips:
        w, h, _, _ = clip_info(clip)
        aq0 = ["--aq-mode", "0"]
        anchor = "base aq0" if a.blur else "base"
        plan[clip] = family(clip, anchor, ladder(clip, a.crfs), extra=aq0 if a.blur else []) if not a.coverage_only else []
        every = detections(clip)
        if a.blur and not a.coverage_only:
            y4m = blur_background(reference(clip), WORK / "blur" / clip / f"prop_every_s{a.blur:g}.y4m", every, a.blur)
            plan[clip] += [Variant(f"every-frame blur@{c:g}", c, source=y4m, extra=aq0,
                                   tags=dict(family="N=1 every-frame", interval=1, rule="every-frame"))
                           for c in ladder(clip, a.crfs)]
        cov.append(dict(clip=clip, interval=1, rule="every-frame", calls=len(every), **coverage(clip, every, **kw)))
        for N in a.intervals:
            for rule in a.rules:
                boxes = propagate(clip, N, rule)
                calls = len(range(0, len(boxes), N))
                cov.append(dict(clip=clip, interval=N, rule=rule, calls=calls, **coverage(clip, boxes, **kw)))
                print(cov[-1], flush=True)
                if not a.coverage_only and a.blur:
                    y4m = blur_background(reference(clip), WORK / "blur" / clip / f"prop_N{N}_{rule}_s{a.blur:g}.y4m", boxes, a.blur)
                    plan[clip] += [Variant(f"N={N} {rule} blur@{c:g}", c, source=y4m, extra=aq0,
                                           tags=dict(family=f"N={N} {rule}", interval=N, rule=rule))
                                   for c in ladder(clip, a.crfs)]
                elif not a.coverage_only:
                    m = make_map(WORK / "maps" / clip / f"prop_N{N}_{rule}.map", boxes, w, h, **kw)
                    plan[clip] += family(clip, f"N={N} {rule}", ladder(clip, a.crfs), m, interval=N, rule=rule, **kw)
    if a.coverage_only or not a.blur:
        write_csv(RESULTS / "box_propagation" / "coverage.csv", cov)
    if not a.coverage_only:
        exp = "box_propagation_blur" if a.blur else "box_propagation"
        rows = run_experiment(exp, plan)
        finish(exp, rows, bd_table(rows, "base aq0" if a.blur else "base"))


if __name__ == "__main__":
    main()
