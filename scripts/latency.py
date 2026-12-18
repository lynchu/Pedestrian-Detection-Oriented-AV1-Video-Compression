# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["numpy==2.2.6", "opencv-python-headless==4.12.0.88", "onnxruntime==1.23.2"]
# ///
"""Measure source-ready to SVT packet latency. Invoke from any working directory."""
import argparse
import os
import csv
import ctypes as ct
from fractions import Fraction
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import time

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
from detector import Detector, Scheduler, grid_for


def bridge(temp):
    path = Path(temp) / "live_svt.so"
    flags = shlex.split(subprocess.check_output(
        ["pkg-config", "--cflags", "--libs", "SvtAv1Enc", "libswscale", "libavutil"], text=True))
    subprocess.run(["cc", "-std=c11", "-O2", "-shared", "-fPIC", "-pthread",
                    str(ROOT / "scripts/live_svt.c"), *flags, "-o", str(path)], check=True)
    lib = ct.CDLL(str(path))
    ptr, val = ct.c_void_p, ct.c_int
    for name, args, ret in [
        ("live_now", [], ct.c_uint64), ("live_open", [val]*7 + [ptr, ptr], ptr),
        ("live_bgr", [ptr]*3, val), ("live_submit", [ptr, val, ptr, ptr], val),
        ("live_close", [ptr, ct.c_char_p], val),
    ]:
        func = getattr(lib, name)
        func.argtypes, func.restype = args, ret
    return lib


def source(path, limit):
    with path.open("rb") as inp:
        header = inp.readline().decode("ascii").split()
        spec = {v[0]: v[1:] for v in header[1:]}
        assert header[0] == "YUV4MPEG2" and spec["C"] in {"420jpeg", "420mpeg2", "420"}
        w, h = int(spec["W"]), int(spec["H"])
        fps = Fraction(spec["F"].replace(":", "/"))
        frames = []
        while len(frames) < limit:
            tag = inp.readline()
            if not tag:
                break
            assert tag.startswith(b"FRAME")
            frame = np.frombuffer(inp.read(w*h*3//2), dtype=np.uint8)
            assert frame.size == w*h*3//2
            frames.append(frame)
    return w, h, fps, frames


def run(lib, src, mode, detector, paced, trial, save_path):
    w, h, fps, frames = src
    n = len(frames)
    finished = np.zeros(n, dtype=np.uint64)
    sizes = np.zeros(n, dtype=np.uint32)
    handle = lib.live_open(w, h, n, fps.numerator, fps.denominator, mode != "base", save_path is not None,
                           finished.ctypes.data, sizes.ctypes.data)
    if not handle:
        raise RuntimeError("SVT initialization failed")
    bgr = np.empty((h, w, 3), np.uint8)
    scheduler = Scheduler(mode) if mode != "base" else None
    rows = []
    checks = []
    origin = lib.live_now()
    for i, frame in enumerate(frames):
        target = origin + int(i/fps * 1e9) if paced else lib.live_now()
        delay = (target - lib.live_now())/1e9
        if delay > 0:
            time.sleep(delay)
        start = lib.live_now()
        called = False
        offsets = None
        if scheduler:
            needs_color = mode != "fixed4" or i % 4 == 0
            if needs_color and lib.live_bgr(handle, frame.ctypes.data, bgr.ctypes.data):
                raise RuntimeError("YUV conversion failed")
            boxes, called, _ = scheduler.step(i, bgr, detector)
            offsets = grid_for(boxes, w, h)
        pre_submission = lib.live_now()
        if lib.live_submit(handle, i, frame.ctypes.data, None if offsets is None else offsets.ctypes.data):
            raise RuntimeError("SVT frame input failed")
        submitted = lib.live_now()
        rows.append([mode, trial, int(paced), i, int(called), target, start, pre_submission, submitted])
        if offsets is not None:
            checks.append(offsets.copy())
    if lib.live_close(handle, os.fsencode(save_path) if save_path else None) or not np.all(sizes):
        raise RuntimeError("Expected one packet matching every presentation timestamp")
    for row, received, size in zip(rows, finished, sizes):
        received = int(received)
        assert received >= row[6]
        row.extend((received, int(size), (received-row[5])/1e6,
                    (row[6]-row[5])/1e6, (row[7]-row[6])/1e6))
    measured = np.asarray([r[-3] for r in rows], dtype=float)
    print(f"{mode} repeat={trial} paced={int(paced)} p50/p95 {np.percentile(measured,[50,95])}", flush=True)
    return rows, checks


def write_table(path, header, rows):
    with path.open("w") as out:
        writer = csv.writer(out)
        writer.writerow(header.split())
        writer.writerows(rows)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, default=ROOT/"inputs/tud/reference.y4m")
    p.add_argument("--runs", type=Path, default=ROOT/"results/schedules/runs/tud")
    p.add_argument("--out", type=Path, default=ROOT/"results/schedules/latency")
    p.add_argument("--frames", type=int, default=179)
    p.add_argument("--repeats", type=int, default=3)
    p.add_argument("--modes", nargs="+", choices=["base", "full", "fixed4", "adaptive"],
                   default=["base", "full", "fixed4", "adaptive"])
    p.add_argument("--unpaced-only", action="store_true")
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    src = source(args.source, args.frames)
    n = len(src[3])
    detector = Detector() if args.modes != ["base"] else None
    if detector:
        for _ in range(4):
            detector(np.zeros((src[1],src[0],3), dtype=np.uint8))
    collected, summaries = [], []
    with tempfile.TemporaryDirectory() as temp:
        lib = bridge(temp)
        # Rotating order avoids running a single method always first or last.
        for r in range(1 if args.unpaced_only else args.repeats+1):
            paced = not args.unpaced_only and r < args.repeats
            for k in range(len(args.modes)):
                mode = args.modes[(r+k) % len(args.modes)]
                rows, maps = run(lib, src, mode, detector, paced, r+1,
                                   args.out / f"{mode}.ivf" if r == 0 else None)
                if maps:
                    offline = args.runs / f"{mode}.map"
                    if offline.exists():
                        imported = np.loadtxt(offline, dtype=int, max_rows=n)
                        actual = np.array(maps).reshape(n,-1)
                        if not np.array_equal(imported[:,1:], actual):
                            raise RuntimeError(f"Live {mode} ROI grids differ from offline {offline}")
                collected.extend(rows)
                steady = rows[8:] if len(rows)>8 else rows
                samples = np.array([v[-3] for v in rows])
                summaries.append([mode, r+1, int(paced), n, sum(row[4] for row in rows),
                    *np.percentile(samples, [50,95]), np.percentile([v[-3] for v in steady],95),
                    np.percentile([v[-2] for v in rows],95), np.mean([v[-1] for v in rows]),
                    n*1e9/(max(v[9] for v in rows)-rows[0][5]), sum(v[10] for v in rows)])
    aggregate = []
    frame_period_ms = 1000 / float(src[2])
    for mode in args.modes:
        timed = [v for v in collected if v[0] == mode and v[2] == 1]
        peak = [v[10] for v in summaries if v[0] == mode and v[2] == 0]
        if timed:
            delays = np.array([v[-3] for v in timed])
            aggregate.append([mode, len(timed), sum(v[4] for v in timed),
                              *np.percentile(delays, [50,95]),
                              100*np.mean(delays > frame_period_ms),
                              np.mean([v[-1] for v in timed]), peak[0]])
    if aggregate:
        write_table(args.out/"summary.csv",
            "mode frame_observations calls p50_ms p95_ms over_frame_period_pct mean_preproc_ms unpaced_fps", aggregate)
    write_table(args.out/"frames.csv",
        "mode trial paced frame called release_ns start_ns prepared_ns sent_ns packet_ns packet_bytes latency_ms dispatch_delay_ms preprocessing_ms", collected)
    write_table(args.out/"trials.csv",
        "mode trial paced n calls p50_ms p95_ms warm_p95_ms dispatch_p95_ms mean_preproc_ms fps payload_bytes", summaries)


if __name__ == "__main__":
    main()
