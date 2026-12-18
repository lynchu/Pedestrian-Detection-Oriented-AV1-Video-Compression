"""Join codec and task measurements and summarize the repeated native timing trials."""
from pathlib import Path
import csv


ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT/"results"/"schedules"

def read(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))

def write(path, rows):
    with path.open("w",newline="") as f:
        writer = csv.DictWriter(f,fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)

def operating_points():
    combined = []
    tasks = {clip: {r["stream"]:r for r in read(RESULTS/"runs"/clip/"task_metrics.csv")} for clip in ("tud","pets")}
    for c in read(RESULTS/"codec.csv"):
        clip, mode, level = c["clip"], c["method"], c["level"]
        row = tasks[clip][f"{mode}-{level}"]
        baseline = tasks[clip][f"base-{level}"]
        assert int(c["frames"]) == int(row["frames"])
        combined.append({**c, **{k:v for k,v in row.items() if k not in ("stream","clip","frames")},
                         "delta_ap50_pp":100*(float(row["ap50"])-float(baseline["ap50"]))})
    assert len(combined) == len({(x["clip"],x["method"],x["level"]) for x in combined}) == 16
    write(RESULTS/"operating-points.csv",combined)

def latency():
    records = read(RESULTS/"latency/trials.csv")
    rows=[]
    for mode in ("base","full","fixed4","adaptive"):
        paced = [r for r in records if r["mode"]==mode and r["paced"]=="1"]
        free = [r for r in records if r["mode"]==mode and r["paced"]=="0"]
        assert len(paced)==3 and len(free)==1
        pooled = next(r for r in read(RESULTS/"latency/summary.csv") if r["mode"]==mode)
        assert int(pooled["frame_observations"])==sum(int(r["n"]) for r in paced)
        rows.append(dict(mode=mode,calls_per_trial=int(paced[0]["calls"]),
                         p50_ms=pooled["p50_ms"],p95_ms=pooled["p95_ms"],
                         min_trial_p95_ms=min(float(r["p95_ms"]) for r in paced),
                         max_trial_p95_ms=max(float(r["p95_ms"]) for r in paced),
                         mean_preproc_ms=pooled["mean_preproc_ms"],unpaced_fps=pooled["unpaced_fps"]))
    write(RESULTS/"latency-summary.csv",rows)

if __name__ == "__main__":
    operating_points()
    if (RESULTS/"latency/trials.csv").is_file():
        latency()
