"""Paired moving-block bootstrap confidence interval for BD-AP50 between two families.

Frames are resampled in blocks (default 15 frames, keeps temporal correlation of
detections); the *same* resampled frame list is applied to every operating point
of both families, then AP50 and BD-AP50 are recomputed. Reports the 2.5 / 97.5 %
percentiles and the share of replicates with BD-AP50 > 0.

  python experiments/bootstrap.py roi_ceiling pets "gt fg-24 bg+24" base
"""
import argparse
import csv
import json

import numpy as np

from harness import RESULTS, ROOT, WORK, bd_quality, clip_info, ground_truth
from task_score import ious


def events_per_frame(truth, dets):
    """Per frame: list of (score, tp) and GT count, using task_score's greedy matching."""
    out = []
    for ann, pred in zip(truth, dets):
        coords = np.asarray([a[1] for a in ann]).reshape(-1, 4)
        used = np.zeros(len(coords), bool)
        ev = []
        for box in sorted(pred["boxes"], key=lambda b: b[4], reverse=True):
            m = ious(np.array(box[:4]), coords) if len(coords) else np.zeros(0)
            m[used] = 0
            hit = bool(len(m) and m.max() >= 0.5)
            if hit:
                used[int(m.argmax())] = True
            ev.append((box[4], int(hit)))
        out.append((ev, len(coords)))
    return out


def ap(per_frame, idx):
    ev = [e for i in idx for e in per_frame[i][0]]
    n_gt = sum(per_frame[i][1] for i in idx)
    ev.sort(key=lambda e: e[0], reverse=True)
    hit = np.array([e[1] for e in ev], int)
    prec = np.cumsum(hit) / np.arange(1, len(hit) + 1)
    env = np.maximum.accumulate(prec[::-1])[::-1]
    return float(np.sum(env * hit) / n_gt)


def run_bootstrap(exp, clip, family, anchor, block=15, reps=1000, seed=0, record=True):
    import re
    rows = [r for r in csv.DictReader(open(RESULTS / exp / "points.csv", encoding="utf-8")) if r["clip"] == clip]
    w, h, n, _ = clip_info(clip)
    truth = ground_truth(ROOT / "inputs" / clip / "gt.txt", n, w, h)

    def load(fam):
        data = []
        for r in (r for r in rows if r["family"] == fam):
            stem = re.sub(r"[^\w.+@-]", "_", r["variant"])
            dets = [json.loads(l) for l in (WORK / exp / clip / f"{stem}.boxes.jsonl").read_text().splitlines()]
            data.append((float(r["kbps"]), events_per_frame(truth, dets)))
        return data

    fa, fb = load(anchor), load(family)
    rng = np.random.default_rng(seed)
    block = min(block, n)
    full = np.arange(n)
    bd = lambda idx: 100 * bd_quality([k for k, _ in fa], [ap(e, idx) for _, e in fa],
                                      [k for k, _ in fb], [ap(e, idx) for _, e in fb])
    point = bd(full)
    samples = np.array([bd(np.concatenate([np.arange(s, s + block)
                                           for s in rng.integers(0, n - block + 1, -(-n // block))])[:n])
                        for _ in range(reps)])
    lo, hi = np.percentile(samples, [2.5, 97.5])
    result = dict(experiment=exp, clip=clip, family=family, anchor=anchor, bd_ap50_pp=point,
                  ci95_lo=float(lo), ci95_hi=float(hi), p_positive=float(np.mean(samples > 0)),
                  block=block, reps=reps)
    if record:
        out = RESULTS / exp / "bootstrap.csv"
        exists = out.exists()
        with out.open("a", newline="", encoding="utf-8") as f:
            wri = csv.DictWriter(f, fieldnames=list(result))
            if not exists:
                wri.writeheader()
            wri.writerow(result)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("experiment", help="results/<experiment>/points.csv, e.g. roi_ceiling"); p.add_argument("clip"); p.add_argument("family"); p.add_argument("anchor")
    p.add_argument("--block", type=int, default=15)
    p.add_argument("--reps", type=int, default=1000)
    p.add_argument("--seed", type=int, default=0)
    a = p.parse_args()
    print(json.dumps(run_bootstrap(a.experiment, a.clip, a.family, a.anchor, a.block, a.reps, a.seed), ensure_ascii=False))


if __name__ == "__main__":
    main()
