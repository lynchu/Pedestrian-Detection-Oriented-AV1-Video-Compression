"""Fetch missing benchmark inputs, then verify the model and input bytes used in this run."""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
WEIGHTS = "https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_tiny.onnx"
MODEL_HASH = "427cc366d34e27ff7a03e2899b5e3671425c262ea2291f88bb942bc1cc70b0f7"
HASHES = {
    "tud": ("4ec1c84205f5e1a9578cb8155afda3de8f19dc37e0f16eae2e5f028ce5672c94", "009b3ef8df68c963fd8104350083fd6bc9798b6b435858b99dbd1385cfbde873"),
    "pets": ("07fa3d3bbc4c0598fdaa776019f20fb2ea0c2bc7bbd0fe7c8770150ce0a5343d", "fa73cc2d419722f3e33f194df3f56a3f5818aeca79700c2441709fb37cb5656c"),
}

def verify(path, expected):
    with path.open("rb") as f:
        digest = sha256()
        while block := f.read(1 << 20):
            digest.update(block)
    if digest.hexdigest() != expected:
        raise ValueError(f"SHA-256 mismatch: {path}")

def main():
    (ROOT/"inputs").mkdir(exist_ok=True)
    model = ROOT/"models/yolox_tiny.onnx"
    model.parent.mkdir(exist_ok=True)
    if not model.exists():
        with tempfile.TemporaryDirectory(dir=model.parent) as temp:
            download = Path(temp)/model.name
            subprocess.run(["curl","-fL","--retry","3",WEIGHTS,"-o",download],check=True)
            verify(download,MODEL_HASH)
            download.replace(model)
    verify(model, MODEL_HASH)
    for clip, hashes in HASHES.items():
        folder = ROOT/"inputs"/clip
        if not all((folder/name).is_file() for name in ("reference.y4m","gt.txt","source.json")):
            subprocess.run([sys.executable,ROOT/"scripts/prepare_inputs.py",clip],check=True)
        for name, expected in zip(("reference.y4m","gt.txt"),hashes):
            verify(folder/name,expected)
    print("Model and both MOT15 sources verified.")

if __name__ == "__main__":
    main()
