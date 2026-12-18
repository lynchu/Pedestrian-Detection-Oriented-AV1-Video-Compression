"""Block ROI: can SVT segment ROI buy detection accuracy at equal bitrate at all?

ceiling         - ROI from the *human* boxes (oracle). If even this has no
                   negative BD-rate against plain AV1, tuning the detector or the
                   schedule cannot help and the ROI mechanism itself is the problem.
                   Also runs the same pair with --aq-mode 0 to see whether SVT's own
                   adaptive QP / TPL delta-q is undoing the map.
sweep           - ROI from the sender's YOLO adaptive schedule (committed trace),
                   foreground offset x background offset grid.

Every family is a CRF ladder (from results/rate_curve/selected.json, widened to >= 4
points) so the comparison is a BD-rate on the AP50-kbps curve, not a single
rate-matched point.

Output: results/roi_ceiling | roi_offsets | roi_offsets_aq0/{points.csv, bd.csv, summary.md}
"""
import argparse
import json

import numpy as np

from harness import (CLIPS, RESULTS, WORK, Variant, bd_table, clip_info, gt_boxes, make_map,
                     run_experiment, trace_boxes, write_csv)


def ladder(clip, override):
    """Six CRFs from 6 below the first informative CRF of the rate curve up to 63 (quarter steps)."""
    if override:
        return override
    sel = json.loads((RESULTS / "rate_curve" / "selected.json").read_text())[clip]["crfs"]
    if not sel:
        raise SystemExit(f"The rate curve found no informative CRF for {clip}; pass --crfs")
    lo = max(1, min(sel) - 6)
    return sorted({round(x * 4) / 4 for x in np.linspace(lo, 63, 6)})


def family(clip, name, crfs, roi_map=None, extra=(), **tags):
    return [Variant(f"{name}@{c:g}", c, roi_map=roi_map, extra=list(extra), tags=dict(family=name, **tags))
            for c in crfs]


def ceiling(clips, crfs_override):
    plan = {}
    for clip in clips:
        w, h, _, _ = clip_info(clip)
        crfs = ladder(clip, crfs_override)
        boxes = gt_boxes(clip)
        maps = WORK / "maps" / clip
        one = make_map(maps / "gt_fg-24_bg0.map", boxes, w, h, fg=-24, bg=0)
        two = make_map(maps / "gt_fg-24_bg+24.map", boxes, w, h, fg=-24, bg=24)
        strong = make_map(maps / "gt_fg-48_bg+16.map", boxes, w, h, fg=-48, bg=16)
        plan[clip] = (family(clip, "base", crfs)
                      + family(clip, "gt fg-24 bg0", crfs, one, fg=-24, bg=0, boxes="gt")
                      + family(clip, "gt fg-24 bg+24", crfs, two, fg=-24, bg=24, boxes="gt")
                      + family(clip, "gt fg-48 bg+16", crfs, strong, fg=-48, bg=16, boxes="gt")
                      + family(clip, "base aq0", crfs, extra=["--aq-mode", "0"], aq=0)
                      + family(clip, "gt fg-24 bg0 aq0", crfs, one, extra=["--aq-mode", "0"], fg=-24, bg=0, boxes="gt", aq=0))
    rows = run_experiment("roi_ceiling", plan)
    bd = bd_table(rows, "base") + bd_table([r for r in rows if r["family"].endswith("aq0")], "base aq0")
    finish("roi_ceiling", rows, bd)


def sweep(clips, crfs_override, mode, fgs, bgs, aq0=False):
    """Offset sweep on the YOLO schedule; with aq0 the whole grid and its anchor use --aq-mode 0."""
    extra, suffix, exp = (["--aq-mode", "0"], " aq0", "roi_offsets_aq0") if aq0 else ([], "", "roi_offsets")
    plan = {}
    for clip in clips:
        w, h, _, _ = clip_info(clip)
        crfs = ladder(clip, crfs_override)
        boxes, _ = trace_boxes(clip, mode)
        plan[clip] = family(clip, "base" + suffix, crfs, extra=extra, aq=0 if aq0 else 2)
        for fg in fgs:
            for bg in bgs:
                m = make_map(WORK / "maps" / clip / f"{mode}_fg{fg}_bg{bg:+d}.map", boxes, w, h, fg=fg, bg=bg)
                plan[clip] += family(clip, f"{mode} fg{fg} bg{bg:+d}{suffix}", crfs, m, extra=extra,
                                     fg=fg, bg=bg, boxes=mode, aq=0 if aq0 else 2)
    rows = run_experiment(exp, plan)
    finish(exp, rows, bd_table(rows, "base" + suffix))


def finish(exp, rows, bd):
    write_csv(RESULTS / exp / "bd.csv", bd)
    f = lambda x, fmt: "n/a" if x != x else format(x, fmt)
    lines = [f"# {exp}", "",
             "BD-AP50：相同碼率下平均多得的 AP50（pp，正值較好）。BD-rate：相同 AP50 / GT PSNR 所需碼率（負值較好）。", "",
             "| clip | family（vs anchor） | 點數 | BD-AP50 (pp) | BD-rate AP50 | BD-PSNR 人工框 (dB) | BD-rate 人工框 PSNR |",
             "|---|---|---:|---:|---:|---:|---:|"]
    for b in sorted(bd, key=lambda b: (b["clip"], -b["bd_ap50_pp"])):
        lines.append(f"| {b['clip']} | {b['family']} vs {b['anchor']} | {b['points']} | {f(b['bd_ap50_pp'], '+.2f')} | "
                     f"{f(b['bd_rate_ap50_pct'], '+.1f')}% | {f(b['bd_psnr_gt_db'], '+.2f')} | {f(b['bd_rate_gt_psnr_pct'], '+.1f')}% |")
    (RESULTS / exp / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("part", choices=["ceiling", "sweep"])
    p.add_argument("--clips", nargs="+", default=list(CLIPS))
    p.add_argument("--crfs", nargs="+", type=float)
    p.add_argument("--mode", default="adaptive", choices=["full", "fixed4", "adaptive"])
    p.add_argument("--fgs", nargs="+", type=int, default=[-8, -16, -24, -40, -63])
    p.add_argument("--bgs", nargs="+", type=int, default=[0, 8, 16])
    p.add_argument("--aq0", action="store_true", help="run the sweep with --aq-mode 0 (anchor: base aq0)")
    a = p.parse_args()
    if a.part == "ceiling":
        ceiling(a.clips, a.crfs)
    else:
        sweep(a.clips, a.crfs, a.mode, a.fgs, a.bgs, a.aq0)


if __name__ == "__main__":
    main()
