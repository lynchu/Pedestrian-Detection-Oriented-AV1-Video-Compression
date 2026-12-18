"""Rate curve: find where compression actually hurts the receiver.

Encodes plain AV1 (no ROI) over a wide CRF range, optionally also with AV1
reference scaling (--resize-mode 1, decoded size unchanged so the receiver and
GT stay valid), and scores AP50 against the uncompressed source.

Output
  results/rate_curve/points.csv     every operating point
  results/rate_curve/selected.json  CRFs per clip whose AP50 loss vs source is
                                    within [--min-drop, --max-drop] pp; later
                                    experiments read this as their CRF ladder
  results/rate_curve/summary.md     readable table
"""
import argparse
import json

from harness import CLIPS, RESULTS, ROOT, SENDER, Variant, run_experiment, ground_truth, evaluate, clip_info

CRFS = [36, 44, 48, 52, 55, 58, 60, 63]


def source_ap(clip):
    w, h, n, fps = clip_info(clip)
    truth = ground_truth(ROOT / "inputs" / clip / "gt.txt", n, w, h)
    dets = [json.loads(l) for l in (SENDER / clip / "source.boxes.jsonl").read_text().splitlines()]
    return evaluate(truth, dets, fps)[0]["ap50"]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--clips", nargs="+", default=list(CLIPS))
    p.add_argument("--crfs", nargs="+", type=float, default=CRFS)
    p.add_argument("--resize", action="store_true", help="also sweep with 1/2 reference scaling")
    p.add_argument("--min-drop", type=float, default=2.0)
    p.add_argument("--max-drop", type=float, default=20.0)
    a = p.parse_args()

    plan = {}
    for clip in a.clips:
        plan[clip] = [Variant(f"base-{c:g}", c, tags=dict(family="base")) for c in a.crfs]
        if a.resize:
            plan[clip] += [Variant(f"half-{c:g}", c, extra=["--resize-mode", "1", "--resize-denom", "16"],
                                   tags=dict(family="base-half")) for c in a.crfs]
    rows = run_experiment("rate_curve", plan)

    selected, lines = {}, ["| clip | family | CRF | kbps | AP50 | 相對原片 (pp) | 小框 AP50 | GT PSNR-Y |",
                           "|---|---|---:|---:|---:|---:|---:|---:|"]
    for clip in a.clips:
        ref = source_ap(clip)
        for r in rows:
            if r["clip"] != clip:
                continue
            r["drop_pp"] = 100 * (ref - r["ap50"])
            lines.append(f"| {clip} | {r['family']} | {r['crf']:g} | {r['kbps']:.1f} | {r['ap50']:.4f} | "
                         f"{-r['drop_pp']:+.2f} | {r['ap50_small']:.4f} | {r['gt_psnr_y_db']:.2f} |")
        pick = [r for r in rows if r["clip"] == clip and r["family"] == "base"
                and a.min_drop <= r["drop_pp"] <= a.max_drop]
        selected[clip] = dict(source_ap50=ref, crfs=[r["crf"] for r in pick])
    (RESULTS / "rate_curve" / "selected.json").write_text(json.dumps(selected, indent=2) + "\n")
    notes = [f"- {c}: 原片 AP50 {s['source_ap50']:.4f}；落在 {a.min_drop}–{a.max_drop} pp 損失的 CRF = {s['crfs'] or '無（需加 --resize 或更高 CRF）'}"
             for c, s in selected.items()]
    (RESULTS / "rate_curve" / "summary.md").write_text("# 碼率–偵測曲線\n\n" + "\n".join(lines) + "\n\n" + "\n".join(notes) + "\n",
                                              encoding="utf-8")
    print("\n".join(notes))


if __name__ == "__main__":
    main()
