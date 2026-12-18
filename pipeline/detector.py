"""YOLOX-Tiny person inference and causal AV1 ROI scheduling."""
from pathlib import Path
import cv2
import numpy as np
import onnxruntime as ort

MODEL = Path(__file__).resolve().parents[1] / "models/yolox_tiny.onnx"
ROI_CONFIDENCE = 0.25
SCORE_FLOOR = 0.01
cv2.setNumThreads(1)


class Detector:
    def __init__(self, model=MODEL):
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        session = ort.InferenceSession(str(model), sess_options=options, providers=["CPUExecutionProvider"])
        self.session = session
        tensor = session.get_inputs()[0]
        self.name = tensor.name
        self.size = int(tensor.shape[2])
        assert tensor.shape[2:] == [416, 416], tensor.shape
        locations, strides = [], []
        for stride in (8, 16, 32):
            n = self.size // stride
            yy, xx = np.indices((n, n))
            locations.append(np.stack([xx, yy], axis=-1).reshape(-1, 2))
            strides.append(np.full((n * n, 1), stride))
        self.grid = np.concatenate(locations).astype(np.float32)
        self.stride = np.concatenate(strides).astype(np.float32)

    def __call__(self, frame):
        h, w = frame.shape[:2]
        ratio = self.size / max(h, w)
        nh, nw = int(h * ratio), int(w * ratio)
        canvas = np.full((self.size, self.size, 3), 114, dtype=np.uint8)
        canvas[:nh, :nw] = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_LINEAR)
        data = np.ascontiguousarray(canvas.transpose(2, 0, 1)[None], dtype=np.float32)
        outputs = self.session.run(None, {self.name: data})[0][0]
        scores = outputs[:, 4] * outputs[:, 5]  # objectness times COCO person probability
        keep = scores >= SCORE_FLOOR
        centers = (outputs[keep, :2] + self.grid[keep]) * self.stride[keep] / ratio
        sizes = np.exp(outputs[keep, 2:4]) * self.stride[keep] / ratio
        scores = scores[keep]
        lower = np.clip(centers - sizes / 2, (0, 0), (w, h))
        upper = np.clip(centers + sizes / 2, (0, 0), (w, h))
        nms_boxes = np.concatenate((lower, upper - lower), axis=1)
        ids = cv2.dnn.NMSBoxes(nms_boxes.tolist(), scores.tolist(), 0.0, 0.45)
        return [[*lower[k].tolist(), *upper[k].tolist(), float(scores[k])] for k in np.ravel(ids)]


class Scheduler:
    def __init__(self, mode):
        if mode not in ("full", "fixed4", "adaptive"):
            raise ValueError(mode)
        self.mode = mode
        self.boxes = []
        self.last = -100
        self.previous = None
        self.mean = 0.0
        self.deviation = 0.0

    def step(self, i, frame, detector):
        """Return boxes in effect, whether a new inference ran, and motion fraction."""
        motion = 0.0
        if self.mode == "full":
            called = True
        elif self.mode == "fixed4":
            called = i % 4 == 0
        else:
            # Each consecutive four-frame window can spend one call. Pick an
            # above-recent-motion frame or use the last eligible frame in the window.
            gray = cv2.cvtColor(cv2.resize(frame, (64, 48), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
            if self.previous is not None:
                motion = float(np.mean(cv2.absdiff(gray, self.previous) > 12))
            unused = i // 4 != self.last // 4
            trigger = motion > self.mean + 0.25 * self.deviation
            called = i == 0 or (unused and i - self.last >= 2 and (trigger or i % 4 == 3))
            self.previous = gray
            residual = motion - self.mean
            self.mean += 0.125 * residual
            self.deviation += 0.125 * (abs(residual) - self.deviation)
        if called:
            self.last = i
            self.boxes = [box for box in detector(frame) if box[4] >= ROI_CONFIDENCE]
        return self.boxes, called, motion


def grid_for(boxes, width, height):
    grid = np.zeros(((height + 63) // 64, (width + 63) // 64), dtype=np.int16)
    for x0, y0, x1, y1, _ in boxes:
        grid[int(y0 // 64):int(np.ceil(y1 / 64)), int(x0 // 64):int(np.ceil(x1 / 64))] = -24
    return grid
