"""Generalization: does the final pipeline generalise beyond TUD / PETS?

For every clip:
  1. sender detection on this machine's reference (detect_run.py logic, all three schedules)
  2. short plain-AV1 sweep (CRF 48 54 58 61 63) -> CRF ladder by the rate-curve rule:
     6 points from (first CRF losing >= 2 pp AP50 vs source) - 6 up to 63, or 57..63 if none
  3. families on that ladder
       base            plain AV1 (SVT defaults)
       base aq0        --aq-mode 0
       block roi       YOLO adaptive schedule, 64x64 SVT ROI offsets -24 / 0
       blur adaptive   YOLO adaptive schedule (45/179 calls), background blur s=2, aq0
       final           YOLO every 12th frame + LK flow, background blur s=2, aq0
  4. BD-AP50 / BD-rate vs base and vs base aq0, paired block bootstrap CIs

Output: results/generalization/{points.csv, bd.csv, ladders.json, bootstrap.csv, summary.md}
"""
import argparse
import json

import numpy as np

from bootstrap import run_bootstrap
from harness import (RESULTS, ROOT, SENDER, WORK, Variant, bd_table, clip_info, evaluate, ground_truth,
                     make_map, reference, run_variant, trace_boxes, write_csv)
from roi_refinement import blur_background
from box_propagation import propagate

CLIPS = ["tud", "pets", "tud-campus", "eth-bahnhof", "eth-sunnyday", "eth-pedcross2", "kitti-17",
         "adl-rundle-6", "venice-2"]
SWEEP = [48, 54, 58, 61, 63]
AQ0 = ["--aq-mode", "0"]
COMPARE = [("final", "base"), ("final", "base aq0"), ("blur adaptive", "base aq0"),
           ("block roi", "base"), ("base aq0", "base")]


def sender(clip):
    if not (SENDER / clip / "adaptive.trace.jsonl").exists():
        from detect_run import run
        from detector import Detector
        (SENDER / clip).mkdir(parents=True, exist_ok=True)
        run(clip, ["source"], Detector(), SENDER / clip)


def source_ap(clip):
    w, h, n, fps = clip_info(clip)
    truth = ground_truth(ROOT / "inputs" / clip / "gt.txt", n, w, h)
    dets = [json.loads(l) for l in (SENDER / clip / "source.boxes.jsonl").read_text().splitlines()]
    return evaluate(truth, dets, fps)[0]["ap50"]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--clips", nargs="+", default=CLIPS)
    p.add_argument("--reps", type=int, default=300)
    a = p.parse_args()
    rows, ladders = [], {}
    for clip in a.clips:
        sender(clip)
        w, h, n, _ = clip_info(clip)
        ref = source_ap(clip)
        sweep = [run_variant("generalization", clip, Variant(f"sweep-{c}", c, tags=dict(family="sweep"))) for c in SWEEP]
        lossy = [r["crf"] for r in sweep if 100 * (ref - r["ap50"]) >= 2]
        lo = max(30, min(lossy) - 6) if lossy else 57
        crfs = sorted({round(x * 4) / 4 for x in np.linspace(lo, 63, 6)})
        ladders[clip] = dict(source_ap50=ref, sweep={r["crf"]: r["ap50"] for r in sweep}, ladder=crfs)
        adaptive, _ = trace_boxes(clip, "adaptive")
        roi = make_map(WORK / "maps" / clip / "gen_adaptive_fg-24_bg+0.map", adaptive, w, h, fg=-24, bg=0)
        blur_a = blur_background(reference(clip), WORK / "blur" / clip / "gen_adaptive_s2.y4m", adaptive, 2.0)
        blur_f = blur_background(reference(clip), WORK / "blur" / clip / "gen_N12_flow_s2.y4m",
                                 propagate(clip, 12, "flow"), 2.0)
        fams = [("base", {}), ("base aq0", dict(extra=AQ0)), ("block roi", dict(roi_map=roi)),
                ("blur adaptive", dict(source=blur_a, extra=AQ0)), ("final", dict(source=blur_f, extra=AQ0))]
        for name, kw in fams:
            for c in crfs:
                rows.append(run_variant("generalization", clip, Variant(f"{name}@{c:g}", c, tags=dict(family=name), **kw)))
        write_csv(RESULTS / "generalization" / "points.csv", rows)  # keep partial progress
    (RESULTS / "generalization" / "ladders.json").write_text(json.dumps(ladders, indent=2) + "\n")
    bd = bd_table(rows, "base") + bd_table(rows, "base aq0")
    write_csv(RESULTS / "generalization" / "bd.csv", bd)

    (RESULTS / "generalization" / "bootstrap.csv").unlink(missing_ok=True)
    boot = [run_bootstrap("generalization", clip, f, an, reps=a.reps) for clip in a.clips for f, an in COMPARE]
    by = {(b["clip"], b["family"], b["anchor"]): b for b in boot}
    head = "| 片段 | 解析度／fps | 原片 AP50 | CRF 範圍 | " + " | ".join(f"{f} vs {an}" for f, an in COMPARE) + " |"
    lines = [f"# {len(a.clips)} 段 MOT15 的泛化結果", "",
             "數值為 BD-AP50（pp，相同碼率下平均多得的 AP50），括號內為 95% 區塊 bootstrap CI；粗體表示 CI 不含 0。", "",
             head, "|" + "---|" * (4 + len(COMPARE))]
    for clip in a.clips:
        w, h, n, fps = clip_info(clip)
        cells = []
        for f, an in COMPARE:
            b = by[(clip, f, an)]
            txt = f"{b['bd_ap50_pp']:+.2f} [{b['ci95_lo']:+.1f}, {b['ci95_hi']:+.1f}]"
            cells.append(f"**{txt}**" if b["ci95_lo"] > 0 or b["ci95_hi"] < 0 else txt)
        lad = ladders[clip]["ladder"]
        lines.append(f"| {clip} | {w}×{h}／{float(fps):g} | {ladders[clip]['source_ap50']:.3f} | {lad[0]:g}–{lad[-1]:g} | "
                     + " | ".join(cells) + " |")
    agg = []
    for f, an in COMPARE:
        v = np.array([by[(c, f, an)]["bd_ap50_pp"] for c in a.clips])
        sig_pos = sum(by[(c, f, an)]["ci95_lo"] > 0 for c in a.clips)
        sig_neg = sum(by[(c, f, an)]["ci95_hi"] < 0 for c in a.clips)
        agg.append(f"| {f} vs {an} | {v.mean():+.2f} | {np.median(v):+.2f} | {v.min():+.2f} … {v.max():+.2f} | "
                   f"{(v > 0).sum()}/{len(v)} | {sig_pos} | {sig_neg} |")
    lines += ["", f"## 彙整（{len(a.clips)} 段）", "",
              "| 比較 | 平均 | 中位數 | 範圍 | 為正的片段數 | 顯著為正 | 顯著為負 |", "|---|---:|---:|---|---:|---:|---:|", *agg]
    (RESULTS / "generalization" / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
