# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["numpy==2.2.6", "opencv-python-headless==4.12.0.88", "onnxruntime==1.23.2"]
# ///
"""Create encoder maps or run the independent receiver on every decoded display frame."""
import argparse
from contextlib import ExitStack
import json
import os
from fractions import Fraction
from pathlib import Path
import subprocess

import numpy as np
from detector import Detector, Scheduler, grid_for

MODES = ("full", "fixed4", "adaptive")
ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT/"results"/"schedules"/"runs"


def dimensions(path):
    options = ["-select_streams", "v:0", "-count_frames", "-show_entries",
               "stream=width,height,nb_read_frames,r_frame_rate", "-of", "json"]
    record = json.loads(subprocess.check_output(["ffprobe", "-v", "error", *options, path]))["streams"][0]
    return int(record["width"]), int(record["height"]), int(record["nb_read_frames"]), Fraction(record["r_frame_rate"])


def bgr_frames(path, w, h, n):
    filters = "scale=in_color_matrix=bt601:in_range=limited:out_range=full,format=bgr24"
    args = ["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-vf", filters,
            "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
    with subprocess.Popen(args, stdout=subprocess.PIPE) as proc:
        try:
            for _ in range(n):
                data = proc.stdout.read(w*h*3)
                if len(data) != w*h*3:
                    raise RuntimeError(f"Short decode on {path}")
                yield np.frombuffer(data, np.uint8).reshape(h, w, 3)
            if proc.stdout.read(1) or proc.wait() != 0:
                raise RuntimeError(f"Invalid end of decode on {path}")
        finally:
            proc.stdout.close()


def run(clip, sources, model, artifact_dir=None):
    out = artifact_dir or RUNS/clip
    out.mkdir(parents=True, exist_ok=True)
    y4m = ROOT/"inputs"/clip/"reference.y4m"
    geometry = dimensions(y4m)
    for source in sources:
        is_sender = source == "source"
        path = y4m if is_sender else out/(source + ".ivf")
        w, h, n, rate = dimensions(path)
        if (w, h, n, rate) != geometry:
            raise ValueError(f"Geometry/timing mismatch in {path}")
        # Publish only complete files; encoder can consume maps immediately on rename.
        outputs = {}
        with ExitStack() as stack:
            def open_output(filename):
                dest = out/filename
                tmp = dest.with_suffix(dest.suffix + ".part")
                outputs[dest] = tmp
                return stack.enter_context(tmp.open("w"))
            decoded = open_output(source + ".boxes.jsonl")
            if is_sender:
                schedules = {m: Scheduler(m) for m in MODES}
                maps = {m: open_output(m + ".map") for m in MODES}
                traces = {m: open_output(m + ".trace.jsonl") for m in MODES}
            for i, frame in enumerate(bgr_frames(path, w, h, n)):
                boxes = model(frame)
                print(json.dumps({"frame": i, "boxes": boxes}, separators=(",",":")), file=decoded)
                if is_sender:
                    for mode, schedule in schedules.items():
                        selected, called, motion = schedule.step(i, frame, lambda current: boxes)
                        grid = grid_for(selected, w, h)
                        print(i, *grid.ravel(), file=maps[mode])
                        row = {"frame": i, "called": called, "motion": motion, "boxes": selected}
                        print(json.dumps(row, separators=(",",":")), file=traces[mode])
        for dest, tmp in outputs.items():
            os.replace(tmp, dest)
        print(f"{clip}/{source}: {n} frames", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clip")
    parser.add_argument("sources", nargs="+", help="source for maps, or encoded names such as base-36")
    parser.add_argument("--artifact-dir", type=Path, help="Read IVF and write boxes in this directory")
    args = parser.parse_args()
    run(args.clip, args.sources, Detector(), args.artifact_dir)
