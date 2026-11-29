"""Fetch two MOT15 excerpts by byte range, verify ZIP CRCs, and build native-rate Y4M."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
URL = "https://motchallenge.net/data/2DMOT2015.zip"
CLIPS = {"tud": ("TUD-Stadtmitte", 25, 179), "pets": ("PETS09-S2L1", 7, 179)}

def fetch(spec):
    request = Request(URL, headers={"Range": "bytes=" + spec})
    with urlopen(request, timeout=180) as response:
        if response.status != 206:
            raise RuntimeError("Expected HTTP range support")
        data = response.read()
        if len(data) != int(response.headers["Content-Length"]):
            raise RuntimeError("Incomplete HTTP range")
        return data

def prepare(clip, temp):
    seq, fps, count = CLIPS[clip]
    archive = temp / "archive.zip"
    tail = fetch("-65536")
    eocd = tail.rfind(b"PK\x05\x06")
    _, _, _, _, _, central_bytes, central_offset, comment_bytes = struct.unpack_from(
        "<4s4H2LH", tail, eocd)
    end = central_offset + central_bytes + 22 + comment_bytes
    central = fetch(f"{central_offset}-{end-1}")
    namespace = f"2DMOT2015/train/{seq}/"
    names = [namespace + "gt/gt.txt"] + [namespace + f"img1/{n:06d}.jpg" for n in range(1,count+1)]
    with archive.open("w+b") as local:
        local.seek(central_offset)
        local.write(central)
        local.flush()
        with ZipFile(local) as z:
            files = [z.getinfo(name) for name in names]
        start = min(x.header_offset for x in files)
        stop = min(central_offset, max(x.header_offset + x.compress_size + 1024 for x in files))
        chunk = 4 * 1024**2
        spans = [(i,min(i+chunk,stop)-1) for i in range(start,stop,chunk)]
        with ThreadPoolExecutor(max_workers=5) as pool:
            parts = pool.map(fetch,[f"{a}-{b}" for a,b in spans])
            for (a,b), data in zip(spans,parts):
                if len(data) != b-a+1:
                    raise ValueError("Range length mismatch")
                local.seek(a)
                local.write(data)
    out = ROOT / "inputs" / clip
    out.mkdir(parents=True, exist_ok=True)
    with ZipFile(archive) as z:
        for name in names[1:]:
            (temp / Path(name).name).write_bytes(z.read(name))
        rows = z.read(names[0]).splitlines(keepends=True)
        (temp / "gt.txt").write_bytes(b"".join(r for r in rows if int(r.split(b",",1)[0]) <= count))
    subprocess.run(["ffmpeg","-v","error","-framerate",str(fps),"-start_number","1","-i",
        str(temp / "%06d.jpg"),"-vf","scale=in_range=full:out_range=limited","-pix_fmt","yuv420p",
        "-color_range","tv","-f","yuv4mpegpipe",str(temp/"reference.y4m")],check=True)
    hashes = {}
    for name in ("reference.y4m","gt.txt"):
        with (temp/name).open("rb") as source:
            hashes[name] = hashlib.file_digest(source,"sha256").hexdigest()
    if clip == "tud" and hashes["reference.y4m"] != "4ec1c84205f5e1a9578cb8155afda3de8f19dc37e0f16eae2e5f028ce5672c94":
        raise ValueError("TUD reference differs from the pilot")
    for name in hashes:
        (temp/name).replace(out/name)
    metadata = dict(sequence=seq, first_frame=1,last_frame=count, fps=fps,source_zip=URL,sha256=hashes)
    (out/"source.json").write_text(json.dumps(metadata,indent=2)+"\n")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clips", nargs="*", default=list(CLIPS))
    (ROOT/"inputs").mkdir(parents=True, exist_ok=True)
    for clip in parser.parse_args().clips:
        with TemporaryDirectory(dir=ROOT/"inputs") as tmp:
            prepare(clip, Path(tmp))
