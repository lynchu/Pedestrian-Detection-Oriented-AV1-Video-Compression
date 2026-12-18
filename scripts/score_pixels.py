"""Validate timestamps and compute bitrate and GT-box pooled PSNR for every operating point."""
import csv
import io
import json
from pathlib import Path
import re
import subprocess
from encode import ROOT, MODES, LEVELS

def measure(clip):
    folder = ROOT/"results"/"schedules"/"runs"/clip
    ref = ROOT/"inputs"/clip/"reference.y4m"
    gt = ROOT/"inputs"/clip/"gt.txt"
    paths = [folder/f"{mode}-{level}.ivf" for level in LEVELS for mode in MODES]
    output = subprocess.check_output(["uv","run","--script",ROOT/"scripts/measure_y.py",
                                    "score",ref,gt,*paths],text=True)
    for row in csv.DictReader(io.StringIO(output)):
        name = Path(row["file"]).stem
        mode, level = name.split("-")
        choice = json.loads((folder/f"{name}.json").read_text())
        # Independent check of the decoded, pooled full-frame Y score.
        verified = subprocess.run(["ffmpeg","-hide_banner","-i",folder/row["file"],"-i",ref,
            "-filter_complex","[0:v][1:v]psnr","-f","null","-"],check=True,capture_output=True,text=True)
        psnr_y = float(re.search(r"PSNR y:([\d.]+)",verified.stderr)[1])
        assert abs(psnr_y-float(row["full_psnr_y_db"])) < 1e-5
        yield dict(clip=clip,method=mode,level=level,crf=choice["selected_crf"],
                   rate_error_pct=100*(int(row["packet_bytes"])/choice["target_bytes"]-1),**row)

if __name__ == "__main__":
    rows = [r for c in ("tud","pets") for r in measure(c)]
    dest = ROOT/"results"/"schedules"/"codec.csv"
    dest.parent.mkdir(exist_ok=True)
    with dest.open("w",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(dest)
