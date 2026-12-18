"""finish.py (runner): contact sheet with the time burned ON each tile, from the final MP4.

    python3 finish.py R01-v1.mp4 timeline.json out_dir

Tiles: every 0.5 s, plus the frame before, at and after every cut, plus every 0.25 s of the last 1.5 s and the last frame.
"""
import json, os, subprocess, sys
from PIL import Image, ImageDraw, ImageFont


def grab(mp4, frames, w, h):
    """decode the whole video once as raw RGB and keep the wanted frame numbers (select= with 150 terms overflows ffmpeg)"""
    want = set(frames); got = {}
    p = subprocess.Popen(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", mp4, "-vf", f"scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    n, size = 0, w * h * 3
    while True:
        buf = p.stdout.read(size)
        if len(buf) < size:
            break
        if n in want:
            got[n] = Image.frombytes("RGB", (w, h), buf)
        n += 1
    p.wait()
    return got

mp4, tlp, out = sys.argv[1:4]
tl = json.load(open(tlp)); fps = tl["fps"]; nf = tl["frames"]
os.makedirs(out, exist_ok=True)
fr = set(range(0, nf, fps // 2))
for c in tl["structural"]:
    f = int(round(c * fps))
    fr |= {f - 1, f, f + 1}
fr |= {int(round((tl["total"] - k * 0.25) * fps)) for k in range(7)}
fr |= {nf - 1, 0}
fr = sorted(f for f in fr if 0 <= f < nf)
got = grab(mp4, fr, 270, 480)
fr = [f for f in fr if f in got]
try:
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 22)
except Exception:
    font = ImageFont.load_default()
C, W, H = 10, 270, 480
rows = (len(fr) + C - 1) // C
sheet = Image.new("RGB", (C * W, rows * H), "black")
for k, f in enumerate(fr):
    im = got[f]
    d = ImageDraw.Draw(im)
    lab = f"{f / fps:.2f}s f{f}"
    d.rectangle([0, 0, 150, 28], fill="black"); d.text((4, 3), lab, fill="yellow", font=font)
    sheet.paste(im, ((k % C) * W, (k // C) * H))
sheet.save(os.path.join(out, "contact_sheet.jpg"), quality=86)
print("contact sheet", len(fr), "tiles", sheet.size)
