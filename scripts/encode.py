"""Encode normal AV1 and rate-match each available YOLO ROI map to its own clip baseline."""
import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
MODES = ["base", "full", "fixed4", "adaptive"]
LEVELS = [36, 44]

def packet_bytes(path):
    packets = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "packet=size", "-of", "csv=p=0", path])
    return sum(map(int,packets.split()))

def encode(ref, output, crf, roi):
    cmd = ["SvtAv1EncApp","-i",ref,"-b",output,"--preset","8","--lp","2","--keyint","100",
           "--progress","0","--crf",str(crf)]
    if roi:
        cmd += ["--roi-map-file",roi]
    result = subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError(result.stdout.decode(errors="replace"))
    return packet_bytes(output)

def match(ref, folder, mode, level):
    dest = folder / f"{mode}-{level}.ivf"
    with TemporaryDirectory(dir=folder) as tmp:
        tmp = Path(tmp)
        measured = {}
        roi = None if mode == "base" else folder/f"{mode}.map"
        def trial(index):
            # SVT-AV1 v4 accepts quarter-unit CRF increments.
            if index not in measured:
                measured[index] = encode(ref, tmp/f"{index}.ivf", index/4, roi)
            return measured[index]
        anchor = level*4
        if mode == "base":
            target = trial(anchor)
        else:
            target = packet_bytes(folder/f"base-{level}.ivf")
            lo, hi = anchor, anchor
            while trial(lo) < target and lo > 4:
                lo = max(4,lo-16)
            while trial(hi) > target and hi < 280:
                hi = min(280,hi+16)
            while hi-lo>1:
                mid = (hi+lo)//2
                if trial(mid)>target:
                    lo=mid
                else:
                    hi=mid
        best = min(measured,key=lambda q:(abs(measured[q]-target),q))
        (tmp/f"{best}.ivf").replace(dest)
    stats = dict(target_bytes=target, selected_crf=best/4,
                 trials=[dict(crf=q/4,packet_bytes=b) for q,b in sorted(measured.items())])
    (folder/f"{mode}-{level}.json").write_text(json.dumps(stats,indent=2)+"\n")
    print(dest.relative_to(ROOT),best/4,measured[best],flush=True)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clips",nargs="+",choices=["tud","pets"],default=["tud","pets"])
    parser.add_argument("--modes",nargs="+",choices=MODES,default=MODES)
    opts = parser.parse_args()
    for clip in opts.clips:
        folder = ROOT/"results"/"schedules"/"runs"/clip
        folder.mkdir(parents=True,exist_ok=True)
        for mode in MODES:
            if mode in opts.modes:
                for level in LEVELS:
                    match(ROOT/"inputs"/clip/"reference.y4m",folder,mode,level)
