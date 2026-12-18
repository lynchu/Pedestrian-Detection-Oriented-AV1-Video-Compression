# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["numpy==2.2.6"]
# ///
"""Framewise pedestrian detection, with continuous precision-envelope AP at IoU 0.50."""
import argparse
import csv
import json
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT/"results"/"schedules"/"runs"
SCORE_THRESHOLD = 0.25


def ground_truth(path, n, w, h):
    frames = [list() for _ in range(n)]
    with path.open() as f:
        for row in csv.reader(f):
            i, identity = int(row[0]) - 1, int(row[1])
            if float(row[6]) <= 0:
                continue
            x, y, bw, bh = map(float, row[2:6])
            x, y = x-1, y-1
            coords = [max(0,x), max(0,y), min(w,x+bw), min(h,y+bh)]
            if coords[2] > coords[0] and coords[3] > coords[1]:
                frames[i].append((identity, coords))
    return frames


def ious(box, gt):
    overlap = np.maximum(0, np.minimum(box[2:], gt[:,2:]) - np.maximum(box[:2], gt[:,:2]))
    inter = np.prod(overlap, axis=1)
    union = np.prod(box[2:]-box[:2]) + np.prod(gt[:,2:]-gt[:,:2],axis=1) - inter
    return np.divide(inter, union, out=np.zeros_like(union, dtype=float), where=union>0)


def evaluate(frames, detections, fps):
    events = []
    first, found = {}, {}
    for i, (annotations, prediction) in enumerate(zip(frames, detections, strict=True)):
        assert prediction["frame"] == i, "Frame index mismatch"
        ids = [r[0] for r in annotations]
        for identity in ids:
            first.setdefault(identity, i)
        coords = np.asarray([r[1] for r in annotations]).reshape(-1,4)
        used = np.zeros(len(ids), dtype=bool)
        for box in sorted(prediction["boxes"], key=lambda b:b[4], reverse=True):
            score = box[4]
            matches = ious(np.array(box[:4]), coords)
            matches[used] = 0
            matched = bool(len(matches) and np.max(matches) >= 0.50)
            if matched:
                k = int(np.argmax(matches))
                used[k] = True
                if score >= SCORE_THRESHOLD:
                    found.setdefault(ids[k], i)
            events.append((score, int(matched)))
    n_gt = sum(map(len,frames))
    events.sort(key=lambda event: event[0], reverse=True)
    hit = np.asarray([tp for _,tp in events],dtype=int)
    precision = np.cumsum(hit) / np.arange(1,len(events)+1)
    envelope = np.maximum.accumulate(precision[::-1])[::-1]
    ap50 = float(np.sum(envelope * hit) / n_gt)
    confident = [tp for score,tp in events if score>=SCORE_THRESHOLD]
    tp = sum(confident)
    delay = [(identity, first[identity]+1, found[identity]+1, found[identity]-first[identity])
             if identity in found else (identity,first[identity]+1,"","") for identity in sorted(first)]
    observed = [row[-1] for row in delay if row[-1] != ""]
    summary = dict(frames=len(frames),gt=n_gt,ap50=ap50,recall25=tp/n_gt,
                   precision25=tp/len(confident) if confident else 0.0,
                   tp25=tp,fp25=len(confident)-tp,tracks=len(first),tracks_missed=len(first)-len(found),
                   median_first_delay_frames=float(np.median(observed)) if observed else None,
                   mean_first_delay_frames=float(np.mean(observed)) if observed else None,
                   mean_first_delay_ms=float(np.mean(observed))*1000/fps if observed else None)
    return summary, delay


def score(clip, stems, artifact_dir=None):
    out = artifact_dir or RUNS/clip
    inputs = ROOT/"inputs"/clip
    meta = json.loads((inputs/"source.json").read_text())
    n, fps = meta["last_frame"] - meta["first_frame"] + 1, meta["fps"]
    with (inputs/"reference.y4m").open("rb") as f:
        header = f.readline().decode().split()
    w = int(next(word[1:] for word in header if word.startswith("W")))
    h = int(next(word[1:] for word in header if word.startswith("H")))
    truth = ground_truth(inputs/"gt.txt",n,w,h)
    tasks, tracks = [], []
    for stem in stems:
        data = [json.loads(line) for line in (out/(stem+".boxes.jsonl")).read_text().splitlines()]
        summary, delays = evaluate(truth,data,fps)
        tasks.append(dict(clip=clip,stream=stem,**summary))
        for identity,first,matched,delay in delays:
            tracks.append(dict(clip=clip,stream=stem,track_id=identity,first_gt_frame1=first,
                               first_match_frame1=matched,delay_frames=delay))
    for filename, rows in (("task_metrics.csv",tasks),("entry_delays.csv",tracks)):
        with (out/filename).open("w") as f:
            writer = csv.DictWriter(f,fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)
    print(clip, len(tasks), "streams, reference GT", tasks[0]["gt"])


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clip")
    parser.add_argument("streams", nargs="+")
    parser.add_argument("--artifact-dir", type=Path, help="Read boxes and write scores in this directory")
    args=parser.parse_args()
    score(args.clip,args.streams,args.artifact_dir)
