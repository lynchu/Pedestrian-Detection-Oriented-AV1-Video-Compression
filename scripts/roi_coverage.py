# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy==2.2.6"]
# ///
"""Describe where each schedule actually spent its 64x64 ROI blocks."""
import csv
import json
from pathlib import Path
import numpy as np
from measure_y import probe, read_boxes

ROOT = Path(__file__).resolve().parents[1]


def measure(clip, mode):
    ref = ROOT/"inputs"/clip
    run = ROOT/"results"/"schedules"/"runs"/clip
    w,h,n,_ = probe(ref/"reference.y4m")
    gt = read_boxes(ref/"gt.txt",n,w,h)
    lines = (run/f"{mode}.map").read_text().splitlines()
    traces = [json.loads(line) for line in (run/f"{mode}.trace.jsonl").read_text().splitlines()]
    assert len(lines) == len(traces) == n
    annotated = protected = overlap = calls = 0
    age = []
    last = None
    for i,(line,step,boxes) in enumerate(zip(lines,traces,gt)):
        index,*offsets = map(int,line.split())
        assert step["frame"] == index == i
        if step["called"]:
            last = i
            calls += 1
        age.append(i-last)
        grid = np.array(offsets).reshape((h+63)//64,(w+63)//64)
        mask = (grid < 0).repeat(64,axis=0).repeat(64,axis=1)[:h,:w]
        target = np.zeros((h,w),dtype=bool)
        for x,y,r,b in boxes:
            target[y:b,x:r] = True
        annotated += int(target.sum())
        protected += int(mask.sum())
        overlap += int((mask & target).sum())
    return dict(clip=clip,mode=mode,frames=n,calls=calls,call_pct=100*calls/n,
                mean_age_frames=np.mean(age),max_age_frames=max(age),
                protected_pct=100*protected/(w*h*n),gt_pct=100*annotated/(w*h*n),
                gt_covered_pct=100*overlap/annotated,protected_inside_gt_pct=100*overlap/protected)


if __name__ == "__main__":
    rows = [measure(c,m) for c in ("tud","pets") for m in ("full","fixed4","adaptive")]
    with (ROOT/"results/schedules/coverage.csv").open("w",newline="") as f:
        writer = csv.DictWriter(f,fieldnames=rows[0]); writer.writeheader(); writer.writerows(rows)
