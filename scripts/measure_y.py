# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["numpy==2.2.6"]
# ///
"""Make an SVT ROI map or report decoded, pixel-pooled Y PSNR against a CFR reference."""
import argparse
import csv
from fractions import Fraction
import json
import math
from pathlib import Path
import subprocess
import sys

import numpy as np


def probe(path):
    fields = "stream=width,height,time_base,r_frame_rate,pix_fmt:frame=best_effort_timestamp"
    result = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_streams", "-show_frames", "-show_entries", fields, "-of", "json", path])
    metadata = json.loads(result)
    stream = metadata["streams"][0]
    fps, tick = Fraction(stream["r_frame_rate"]), Fraction(stream["time_base"])
    frames = metadata["frames"]
    if stream["pix_fmt"] != "yuv420p" or not frames:
        raise ValueError(f"{path}: expected 8-bit 4:2:0 frames")
    if any(int(f["best_effort_timestamp"]) * tick != i / fps for i, f in enumerate(frames)):
        raise ValueError(f"{path}: expected consecutive display times starting at zero")
    return stream["width"], stream["height"], len(frames), fps


def read_boxes(gt, n, w, h):
    boxes = [[] for _ in range(n)]
    with gt.open() as f:
        for row in csv.reader(f):
            if float(row[6]) <= 0:
                continue
            i = int(row[0]) - 1
            if not 0 <= i < n:
                raise ValueError("Annotation frame outside source sequence")
            x, y, width, height = map(float, row[2:6])
            x, y = x - 1, y - 1
            box = (max(0, math.floor(x)), max(0, math.floor(y)),
                   min(w, math.ceil(x + width)), min(h, math.ceil(y + height)))
            if box[0] < box[2] and box[1] < box[3]:
                boxes[i].append(box)
    return boxes


def luma(path, n, h, w):
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", path, "-map", "0:v:0",
        "-vf", "extractplanes=y", "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "gray", "-"])
    return np.frombuffer(raw, dtype=np.uint8).reshape(n, h, w)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["map", "score"])
    parser.add_argument("reference", type=Path)
    parser.add_argument("gt", type=Path)
    parser.add_argument("paths", nargs="+", type=Path, help="one map output, or IVF files to score")
    args = parser.parse_args()
    w, h, n, fps = probe(args.reference)
    boxes = read_boxes(args.gt, n, w, h)
    if args.action == "map":
        if len(args.paths) != 1:
            parser.error("map takes one output path")
        with args.paths[0].open("w") as out:
            for i, frame in enumerate(boxes):
                grid = np.zeros((math.ceil(h / 64), math.ceil(w / 64)), dtype=int)
                for x0, y0, x1, y1 in frame:
                    grid[y0 // 64:math.ceil(y1 / 64), x0 // 64:math.ceil(x1 / 64)] = -24
                print(i, *grid.flat, file=out)
        return
    reference = luma(args.reference, n, h, w)
    writer = csv.writer(sys.stdout)
    writer.writerow("file frames kbps packet_bytes roi_fraction roi_psnr_y_db nonroi_psnr_y_db full_psnr_y_db".split())
    for path in args.paths:
        if probe(path) != (w, h, n, fps):
            raise ValueError(f"{path}: geometry, frame rate or frame count differs from reference")
        decoded = luma(path, n, h, w)
        area = inside = total = 0
        for i, frame in enumerate(boxes):
            mask = np.zeros((h, w), dtype=bool)
            for x0, y0, x1, y1 in frame:
                mask[y0:y1, x0:x1] = True
            error = np.square(reference[i].astype(np.int32) - decoded[i])
            inside += int(error[mask].sum())
            total += int(error.sum())
            area += int(mask.sum())
        packets = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "packet=size", "-of", "csv=p=0", path])
        size = sum(map(int, packets.split()))
        pixels = w * h * n
        def psnr(sse, count):
            return 10 * math.log10(255**2 * count / sse) if sse else (math.inf if count else math.nan)
        writer.writerow([path.name, n, float(size * 8 * fps / (n * 1000)), size, area/pixels,
                        psnr(inside, area), psnr(total-inside, pixels-area), psnr(total, pixels)])

if __name__ == "__main__":
    main()
