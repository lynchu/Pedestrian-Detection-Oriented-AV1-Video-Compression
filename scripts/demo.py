# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow==12.1.1"]
# ///
"""Show encoder ROI decisions and receiver detections at the lower bitrate."""
import json
import subprocess
import tempfile
from contextlib import ExitStack
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "deliverables"
TILE, HEADER, FOOT = 400, 70, 42
FONT = ImageFont.load_default(size=17)
TITLE = ImageFont.load_default(size=22)
GREEN, BLUE = "#74edd0", "#ffc779"


def records(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def segment(clip, destination):
    run, source = ROOT / "results" / "schedules" / "runs" / clip, ROOT / "inputs" / clip / "reference.y4m"
    schedule = records(run / "adaptive.trace.jsonl")
    decoded = [records(run / (name + "-44.boxes.jsonl")) for name in ("base", "adaptive")]
    probe = subprocess.check_output(["ffprobe","-v","error","-show_entries","stream=width,height,r_frame_rate","-of","json",source])
    stream = json.loads(probe)["streams"][0]
    w, h, fps = stream["width"], stream["height"], stream["r_frame_rate"]
    height = round(TILE*h/w)
    names = ("SOURCE / ROI blocks", "PLAIN AV1 / receiver", "ADAPTIVE AV1 / receiver")
    paths = (source, run/"base-44.ivf", run/"adaptive-44.ivf")
    with ExitStack() as stack:
        readers = [stack.enter_context(subprocess.Popen(["ffmpeg","-v","error","-i",p,"-f","rawvideo","-pix_fmt","rgb24","-"],stdout=subprocess.PIPE)) for p in paths]
        encoder = stack.enter_context(subprocess.Popen(["ffmpeg","-y","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s",f"{TILE*3}x{HEADER+height+FOOT}","-r",fps,"-i","-","-r","25","-c:v","libx264","-crf","18","-preset","veryfast","-pix_fmt","yuv420p",destination],stdin=subprocess.PIPE))
        maprows = (run / "adaptive.map").read_text().splitlines()
        assert len(schedule) == len(maprows) == len(decoded[0]) == len(decoded[1])
        for i, step in enumerate(schedule):
            canvas = Image.new("RGB",(TILE*3,HEADER+height+FOOT),"#102335")
            draw = ImageDraw.Draw(canvas)
            draw.text((10,6),f"{clip.upper()}   |   FRAME {i+1:03d}   |   {'YOLO refresh' if step['called'] else 'previous boxes held'}",font=TITLE,fill="white")
            for col, reader in enumerate(readers):
                image = Image.frombytes("RGB",(w,h),reader.stdout.read(w*h*3))
                pen = ImageDraw.Draw(image,"RGBA")
                if col == 0:
                    row = [int(v) for v in maprows[i].split()]
                    assert row[0] == i and step["frame"] == i
                    for j, offset in enumerate(row[1:]):
                        if offset < 0:
                            x, y = j % ((w+63)//64) * 64, j // ((w+63)//64) * 64
                            pen.rectangle((x,y,x+63,y+63),fill=(25,222,190,55),outline=(58,220,190,140))
                else:
                    item = decoded[col-1][i]
                    assert item["frame"] == i
                    for x,y,x1,y1,score in item["boxes"]:
                        if score >= .25:
                            pen.rectangle((x,y,x1,y1),outline=BLUE,width=3)
                canvas.paste(image.resize((TILE,height),Image.Resampling.LANCZOS),(col*TILE,HEADER))
                draw.text((col*TILE+10,42),names[col],font=FONT,fill=GREEN if col==0 else BLUE)
            draw.text((10,HEADER+height+9),"Teal = encoder ROI     /     Amber = receiver detections (score >= 0.25)     /     Both outputs target the plain CRF 44 bitrate",font=FONT,fill="white")
            if i == 89:
                canvas.save(TARGET / f"{clip}-frame90.png")
            encoder.stdin.write(canvas.tobytes())
        encoder.stdin.close()
        if encoder.wait() or any(p.wait() for p in readers):
            raise RuntimeError("FFmpeg failed")


if __name__ == "__main__":
    TARGET.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        directory = Path(folder)
        for clip in ("tud", "pets"):
            segment(clip,directory/f"{clip}.mp4")
        (directory/"cuts").write_text("file 'tud.mp4'\nfile 'pets.mp4'\n")
        subprocess.run(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",directory/"cuts","-c","copy","-movflags","+faststart",TARGET/"demo.mp4"],check=True)
