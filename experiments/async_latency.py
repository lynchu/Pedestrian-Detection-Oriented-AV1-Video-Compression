"""Asynchronous detection (live): non-blocking detection for low-delay ROI encoding.

Modes (same low-delay SVT settings as scripts/latency.py: preset 8, lp 2, pred-struct 1,
lookahead 0, keyint 100):
  base         no ROI, no detection
  sync4        fixed4 schedule: frames 0,4,8,... wait for YOLO in the encode loop
  async4       YOLO runs in a worker thread on frames 0,4,8,... (skipped while busy);
               the encoder never waits and uses the newest finished boxes
  async4-flow  async4 + boxes moved to the current frame with sparse LK optical flow
               on the luma plane (no colour conversion on the encode path)

Per mode and trial: release->packet latency per frame, p50/p95, % over one frame
period, detector calls, staleness (current frame - frame the boxes came from).
The first paced trial's bitstream is saved, decoded and scored by the receiver
(AP50, kbps) so speed is reported together with accuracy.

  python experiments/async_latency.py --crf 36 --fg -16 --bg 24
"""
import argparse
import ctypes as ct
import csv
import json
import os
import shlex
import subprocess
import sys
import threading
import time
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT / "pipeline"), str(ROOT / "scripts"), str(HERE)]
from detector import Detector, ROI_CONFIDENCE  # noqa: E402
from latency import source  # noqa: E402
from roi_refinement import blur_frame  # noqa: E402
from harness import block_grid, clip_info, detect, ground_truth, evaluate, packet_bytes, RESULTS, WORK  # noqa: E402

MODES = ["base", "sync4", "async4", "async4-flow"]
MODE_RE = r"^(base|sync\d+|async\d+|async\d+-flow)$"  # e.g. async12-flow: detect every 12th frame


def bridge(temp):
    """Compile live_svt_multi.c with zig cc (Windows) or cc (POSIX) against the env's SVT / FFmpeg."""
    ext = ".dll" if os.name == "nt" else ".so"
    out = Path(temp) / f"live_svt_multi{ext}"
    if os.name == "nt":
        lib = Path(sys.prefix) / "Library"
        cmd = [sys.executable, "-m", "ziglang", "cc", "-std=c11", "-O2", "-shared",
               "-target", "x86_64-windows-gnu", str(HERE / "live_svt_multi.c"),
               f"-I{lib / 'include' / 'svt-av1'}", f"-I{lib / 'include'}",
               str(lib / "lib" / "SvtAv1Enc.lib"), str(lib / "lib" / "swscale.lib"), str(lib / "lib" / "avutil.lib"),
               "-o", str(out)]
        os.add_dll_directory(str(lib / "bin"))
    else:
        flags = shlex.split(subprocess.check_output(
            ["pkg-config", "--cflags", "--libs", "SvtAv1Enc", "libswscale", "libavutil"], text=True))
        cmd = ["cc", "-std=c11", "-O2", "-shared", "-fPIC", "-pthread", str(HERE / "live_svt_multi.c"), *flags, "-o", str(out)]
    subprocess.run(cmd, check=True)
    dll = ct.CDLL(str(out))
    p, i = ct.c_void_p, ct.c_int
    for name, args, ret in [("live_now", [], ct.c_uint64),
                            ("live_open", [i] * 7 + [p, p, ct.c_char_p, ct.c_char_p], p),
                            ("live_bgr", [p] * 3, i), ("live_submit", [p, i, p, p], i),
                            ("live_close", [p, ct.c_char_p], i)]:
        f = getattr(dll, name)
        f.argtypes, f.restype = args, ret
    return dll


def flow_step(prev_y, cur_y, boxes, w, h):
    moved = []
    for b in boxes:
        x0, y0, x1, y1 = (int(v) for v in b[:4])
        if x1 - x0 < 4 or y1 - y0 < 4:
            moved.append(b); continue
        pts = cv2.goodFeaturesToTrack(prev_y[y0:y1, x0:x1], 20, 0.01, 3)
        if pts is None:
            moved.append(b); continue
        pts = (pts + np.array([x0, y0], np.float32)).astype(np.float32)
        nxt, st, _ = cv2.calcOpticalFlowPyrLK(prev_y, cur_y, pts, None, winSize=(15, 15), maxLevel=2)
        ok = st.ravel() == 1
        if ok.sum() < 3:
            moved.append(b); continue
        dx, dy = np.median((nxt - pts)[ok].reshape(-1, 2), axis=0)
        moved.append([min(max(b[0] + dx, 0), w), min(max(b[1] + dy, 0), h),
                      min(max(b[2] + dx, 0), w), min(max(b[3] + dy, 0), h)])
    return moved


class Tracker:
    """Cheap box propagation: corners are found once per detection, then one batched
    pyramidal LK call per frame moves all boxes by the median motion of their points."""

    def __init__(self, w, h):
        self.w, self.h, self.boxes, self.pts, self.owner = w, h, [], None, None

    def reset(self, y, boxes):
        self.boxes = [list(b[:4]) for b in boxes]
        pts, owner = [], []
        for k, b in enumerate(self.boxes):
            x0, y0, x1, y1 = (int(v) for v in b)
            if x1 - x0 < 4 or y1 - y0 < 4:
                continue
            found = cv2.goodFeaturesToTrack(y[y0:y1, x0:x1], 15, 0.01, 3)
            if found is not None:
                pts.append(found.reshape(-1, 2) + (x0, y0)); owner += [k] * len(found)
        self.pts = np.concatenate(pts).astype(np.float32) if pts else None
        self.owner = np.array(owner)

    def step(self, prev_y, cur_y):
        if self.pts is None or not len(self.pts):
            return self.boxes
        nxt, st, _ = cv2.calcOpticalFlowPyrLK(prev_y, cur_y, self.pts.reshape(-1, 1, 2), None,
                                              winSize=(15, 15), maxLevel=2)
        nxt, ok = nxt.reshape(-1, 2), st.ravel() == 1
        motion = nxt - self.pts
        for k, b in enumerate(self.boxes):
            sel = ok & (self.owner == k)
            if sel.sum() >= 3:
                dx, dy = np.median(motion[sel], axis=0)
                self.boxes[k] = [min(max(b[0] + dx, 0), self.w), min(max(b[1] + dy, 0), self.h),
                                 min(max(b[2] + dx, 0), self.w), min(max(b[3] + dy, 0), self.h)]
        self.pts, self.owner = nxt[ok], self.owner[ok]
        return self.boxes


class Worker(threading.Thread):
    """Runs YOLO on the newest submitted frame; publishes (frame_id, boxes)."""

    def __init__(self, detector):
        super().__init__(daemon=True)
        self.detector, self.cv = detector, threading.Condition()
        self.job, self.result, self.busy, self.stop, self.calls = None, None, False, False, 0

    def submit(self, i, bgr):
        with self.cv:
            if self.busy or self.job is not None:
                return False
            self.job = (i, bgr); self.cv.notify()
            return True

    def take(self):
        with self.cv:
            r, self.result = self.result, None
            return r

    def run(self):
        while True:
            with self.cv:
                while self.job is None and not self.stop:
                    self.cv.wait()
                if self.stop:
                    return
                (i, bgr), self.job, self.busy = self.job, None, True
            boxes = [b[:4] for b in self.detector(bgr) if b[4] >= ROI_CONFIDENCE]
            with self.cv:
                self.result, self.busy = (i, boxes), False
                self.calls += 1


def run(lib, src, mode, detector, paced, kw, crf, aq, save, blur=0.0):
    w, h, fps, frames = src
    n = len(frames)
    done = np.zeros(n, np.uint64); sizes = np.zeros(n, np.uint32)
    roi = mode != "base"
    use_map = roi and not blur  # with --blur the boxes drive a pixel pre-filter, not an ROI map
    handle = lib.live_open(w, h, n, fps.numerator, fps.denominator, int(use_map), int(save is not None),
                           done.ctypes.data, sizes.ctypes.data, str(crf).encode(), str(aq).encode())
    if not handle:
        raise RuntimeError("SVT initialization failed")
    import re
    interval = int(re.search(r"\d+", mode).group()) if roi else 0
    flow = mode.endswith("-flow")
    worker = Worker(detector) if mode.startswith("async") else None
    tracker = Tracker(w, h) if flow else None
    if worker:
        worker.start()
    boxes, source_frame, calls = [], -1, 0
    prev_y = None
    rows, maps = [], []
    origin = lib.live_now()
    for i, frame in enumerate(frames):
        target = origin + int(i / fps * 1e9) if paced else lib.live_now()
        delay = (target - lib.live_now()) / 1e9
        if delay > 0:
            time.sleep(delay)
        start = lib.live_now()
        offsets = None
        if roi:
            y = frame[:w * h].reshape(h, w)
            if mode.startswith("sync") and i % interval == 0:
                bgr = np.empty((h, w, 3), np.uint8)
                lib.live_bgr(handle, frame.ctypes.data, bgr.ctypes.data)
                boxes = [b[:4] for b in detector(bgr) if b[4] >= ROI_CONFIDENCE]
                source_frame, calls = i, calls + 1
            elif worker:
                if flow and prev_y is not None and boxes:
                    boxes = tracker.step(prev_y, y)
                got = worker.take()
                if got:
                    source_frame, boxes = got
                    if flow:  # re-seed on the detected frame, then catch up to now
                        luma = lambda k: frames[k][:w * h].reshape(h, w)
                        tracker.reset(luma(source_frame), boxes)
                        for k in range(source_frame + 1, i + 1):
                            boxes = tracker.step(luma(k - 1), luma(k))
                if i % interval == 0:
                    bgr = np.empty((h, w, 3), np.uint8)
                    lib.live_bgr(handle, frame.ctypes.data, bgr.ctypes.data)
                    worker.submit(i, bgr)
            prev_y = y
            if blur:
                frame = np.frombuffer(blur_frame(frame, w, h, boxes, blur), np.uint8)
                maps.append([list(map(float, b[:4])) for b in boxes])
            else:
                offsets = block_grid(boxes, w, h, **kw).astype(np.int16).ravel()
                maps.append(offsets.copy())
        prepared = lib.live_now()
        if lib.live_submit(handle, i, frame.ctypes.data, None if offsets is None else offsets.ctypes.data):
            raise RuntimeError("SVT frame input failed")
        rows.append(dict(frame=i, release=target, start=start, prepared=prepared,
                         stale=(i - source_frame) if roi else 0))
    if worker:
        while worker.busy:
            time.sleep(0.001)
        with worker.cv:
            worker.stop = True; worker.cv.notify()
        worker.join()
        calls = worker.calls
    if lib.live_close(handle, os.fsencode(save) if save else None) or not np.all(sizes):
        raise RuntimeError("Expected one packet per presentation timestamp")
    for r, t, s in zip(rows, done, sizes):
        r.update(latency_ms=(int(t) - r["release"]) / 1e6, prep_ms=(r["prepared"] - r["start"]) / 1e6, bytes=int(s))
    return rows, calls, maps


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--clip", default="tud")
    p.add_argument("--modes", nargs="+", default=MODES, help="base, syncN, asyncN, asyncN-flow")
    p.add_argument("--repeats", type=int, default=3)
    p.add_argument("--crf", default="36")
    p.add_argument("--aq", default="2")
    p.add_argument("--fg", type=int, default=-16)
    p.add_argument("--bg", type=int, default=24)
    p.add_argument("--blur", type=float, default=0.0, help="background-blur sigma instead of an ROI map")
    p.add_argument("--frames", type=int, default=10**9, help="smoke test on the first N frames (skips scoring)")
    a = p.parse_args()
    import re
    bad = [m for m in a.modes if not re.match(MODE_RE, m)]
    if bad:
        p.error(f"unknown modes {bad}")
    kw = dict(fg=a.fg, bg=a.bg)
    from harness import reference
    src = source(reference(a.clip), a.frames)
    w, h, fps, frames = src
    period = 1000 / float(fps)
    detector = Detector()
    for _ in range(4):
        detector(np.zeros((h, w, 3), np.uint8))
    tag = f"{a.clip}-crf{a.crf}-aq{a.aq}-" + (f"blur{a.blur:g}" if a.blur else f"fg{a.fg}-bg{a.bg}")
    out = WORK / "async_latency" / tag
    out.mkdir(parents=True, exist_ok=True)
    trials, frames_rows = [], []
    build = WORK / "build"  # not a temp dir: Windows cannot delete a loaded DLL
    build.mkdir(parents=True, exist_ok=True)
    if True:
        lib = bridge(build)
        for r in range(a.repeats):
            for k in range(len(a.modes)):
                mode = a.modes[(r + k) % len(a.modes)]  # rotate order
                save = out / f"{mode}.ivf" if r == 0 else None
                rows, calls, maps = run(lib, src, mode, detector, True, kw, a.crf, a.aq, save, a.blur)
                lat = np.array([x["latency_ms"] for x in rows])
                trials.append(dict(mode=mode, trial=r + 1, calls=calls, p50_ms=np.percentile(lat, 50),
                                   p95_ms=np.percentile(lat, 95), over_period_pct=100 * np.mean(lat > period),
                                   mean_prep_ms=np.mean([x["prep_ms"] for x in rows]),
                                   mean_stale=np.mean([x["stale"] for x in rows]),
                                   kbps=sum(x["bytes"] for x in rows) * 8 * float(fps) / (len(rows) * 1000)))
                frames_rows += [dict(mode=mode, trial=r + 1, **x) for x in rows]
                print(trials[-1], flush=True)
                if save and maps:
                    if a.blur:
                        (out / f"{mode}.boxes-used.json").write_text(json.dumps(maps))
                    else:
                        with (out / f"{mode}.map").open("w") as f:
                            for i, m in enumerate(maps):
                                print(i, *m, file=f)
    if a.frames < 10**9:
        print("smoke test done:", [(t["mode"], round(t["p95_ms"], 1), t["calls"]) for t in trials])
        return
    # Receiver accuracy of the saved first-trial bitstreams.
    _, _, n, fpsr = clip_info(a.clip)
    truth = ground_truth(ROOT / "inputs" / a.clip / "gt.txt", n, w, h)
    acc = {}
    for mode in a.modes:
        ivf = out / f"{mode}.ivf"
        dets = detect(ivf, a.clip)
        acc[mode] = dict(ap50=evaluate(truth, dets, fpsr)[0]["ap50"], kbps_file=packet_bytes(ivf) * 8 * float(fpsr) / (n * 1000))
    summary = []
    for mode in a.modes:
        t = [x for x in trials if x["mode"] == mode]
        lat = np.array([x["latency_ms"] for x in frames_rows if x["mode"] == mode])
        summary.append(dict(clip=a.clip, crf=a.crf, aq=a.aq, method=f"blur s={a.blur:g}" if a.blur else f"roi {a.fg}/{a.bg:+d}", mode=mode,
                            calls=t[0]["calls"], p50_ms=np.percentile(lat, 50), p95_ms=np.percentile(lat, 95),
                            over_period_pct=100 * np.mean(lat > period),
                            mean_prep_ms=np.mean([x["mean_prep_ms"] for x in t]),
                            mean_stale_frames=np.mean([x["mean_stale"] for x in t]), **acc[mode]))
    dest = RESULTS / "async_latency"
    dest.mkdir(parents=True, exist_ok=True)
    for name, rows in ((f"{tag}.summary.csv", summary), (f"{tag}.trials.csv", trials)):
        with (dest / name).open("w", newline="") as f:
            wri = csv.DictWriter(f, fieldnames=list(rows[0])); wri.writeheader(); wri.writerows(rows)
    with (out / "frames.csv").open("w", newline="") as f:
        wri = csv.DictWriter(f, fieldnames=list(frames_rows[0])); wri.writeheader(); wri.writerows(frames_rows)
    for s in summary:
        print(json.dumps(s))


if __name__ == "__main__":
    main()
