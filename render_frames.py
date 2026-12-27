#!/usr/bin/env python3
"""
STARTUPTALK — Ninja Xpress business documentary generator
Requirements:
  - Python 3.10+
  - Pillow: pip install pillow
  - FFmpeg installed and available on PATH

Optional assets in ./assets:
  - voiceover.mp3  (narration; mixed into the final video)
  - music.mp3      (background music)
  - ninja_courier.jpg, warehouse.jpg, parcels.jpg, marketplace.jpg
    (optional photos; generated motion graphics are used when absent)

Run:
  python render.py
  python render.py --output startuptalk_ninja_xpress.mp4 --fps 30
  python render.py --duration 65 --resolution 1080x1920 --fps 30

Note: The financial figures below are kept as supplied in the brief.
Verify them against the linked source reports before publication.
"""

from __future__ import annotations

import argparse
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H = 1080, 1920
FPS = 30
DURATION = 65
BG = (7, 8, 10)
WHITE = (245, 245, 242)
MUTED = (157, 161, 167)
RED = (220, 45, 55)
DARK_RED = (75, 18, 24)
ASSET_DIR = Path("assets")

SCENES = [
    {
        "start": 0, "end": 6, "kind": "hook",
        "eyebrow": "STARTUPTALK  /  BUSINESS DOCUMENTARY",
        "lines": ["10 TAHUN.", "LALU TUTUP."],
        "sub": "APA YANG TERJADI PADA NINJA XPRESS?",
        "tag": "INDONESIA  •  2015—2026",
    },
    {
        "start": 6, "end": 16, "kind": "timeline",
        "eyebrow": "THE EXIT",
        "lines": ["SATU DEKADE", "PERJALANAN BERAKHIR."],
        "sub": "Ninja Xpress mengakhiri operasionalnya di Indonesia.",
        "tag": "2015  →  NOVEMBER 2026",
    },
    {
        "start": 16, "end": 28, "kind": "metric",
        "eyebrow": "THE SURPRISE",
        "lines": ["21,3%"],
        "sub": "Kontribusi Indonesia terhadap pendapatan grup Ninja Van pada FY2025.",
        "tag": "PASAR TERBESAR KEDUA BERDASARKAN KONTRIBUSI PENDAPATAN",
    },
    {
        "start": 28, "end": 43, "kind": "pressure",
        "eyebrow": "THE PRESSURE",
        "lines": ["VOLUME BESAR", "≠", "MARGIN BESAR"],
        "sub": "Perang harga • biaya operasional • perebutan volume",
        "tag": "TEKANAN STRUKTURAL INDUSTRI LOGISTIK",
    },
    {
        "start": 43, "end": 56, "kind": "lesson",
        "eyebrow": "THE BUSINESS LESSON",
        "lines": ["REVENUE", "IS NOT", "PROFIT."],
        "sub": "Pertumbuhan harus ditopang model bisnis yang berkelanjutan.",
        "tag": "GROWTH  ≠  PROFITABILITY",
    },
    {
        "start": 56, "end": 65, "kind": "closing",
        "eyebrow": "STARTUPTALK",
        "lines": ["RAMAI BELUM", "TENTU UNTUNG."],
        "sub": "Menurutmu, apakah perang harga mengubah masa depan industri logistik?",
        "tag": "UNDERSTAND BUSINESS BEHIND STARTUPS",
    },
]

def font_path():
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
    ]
    for p in candidates:
        if Path(p).exists():
            return p
    return None

FONT_FILE = font_path()

def font(size, bold=True):
    if FONT_FILE:
        return ImageFont.truetype(FONT_FILE, size=size)
    return ImageFont.load_default()

def fit_text(draw, text, max_width, initial_size, min_size=28):
    size = initial_size
    while size > min_size:
        f = font(size)
        if draw.textbbox((0, 0), text, font=f)[2] <= max_width:
            return f
        size -= 2
    return font(min_size)

def wrap_lines(draw, text, f, max_width):
    words = text.split()
    lines, current = [], ""
    for word in words:
        test = (current + " " + word).strip()
        if draw.textbbox((0, 0), test, font=f)[2] <= max_width:
            current = test
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines

def draw_tracking(draw, xy, text, f, fill, spacing=4):
    x, y = xy
    for ch in text:
        draw.text((x, y), ch, font=f, fill=fill)
        x += draw.textbbox((0, 0), ch, font=f)[2] + spacing

def gradient_bg(t):
    im = Image.new("RGB", (W, H), BG)
    px = im.load()
    for y in range(H):
        v = int(9 + 10 * (y / H))
        for x in range(W):
            glow = max(0, 1 - math.sqrt(((x-W*0.82)/(W*0.95))**2 + ((y-H*0.35)/(H*0.8))**2))
            r = min(255, int(v + glow * 22))
            px[x, y] = (r, max(0, v-1), max(0, v))
    return im

def draw_grid(draw, t):
    step = 90
    offset = int((t * 16) % step)
    for x in range(-step, W+step, step):
        draw.line((x+offset, 0, x+offset, H), fill=(20, 22, 26), width=1)
    for y in range(-step, H+step, step):
        draw.line((0, y+offset, W, y+offset), fill=(18, 20, 24), width=1)

def draw_photo(im, name, box, alpha=150):
    p = ASSET_DIR / name
    if not p.exists():
        return False
    try:
        photo = Image.open(p).convert("RGB")
        x0, y0, x1, y1 = box
        target = (x1-x0, y1-y0)
        ratio = max(target[0]/photo.width, target[1]/photo.height)
        photo = photo.resize((int(photo.width*ratio), int(photo.height*ratio)))
        left = (photo.width-target[0])//2
        top = (photo.height-target[1])//2
        photo = photo.crop((left, top, left+target[0], top+target[1]))
        photo = photo.filter(ImageFilter.GaussianBlur(1.2))
        overlay = Image.new("RGBA", target, (0,0,0,255-alpha))
        photo = Image.blend(photo, Image.new("RGB", target, (5,6,8)), 0.45)
        im.paste(photo, (x0,y0))
        im.paste(overlay, (x0,y0), overlay)
        return True
    except Exception:
        return False

def draw_common(im, scene, local_t, scene_duration):
    d = ImageDraw.Draw(im)
    draw_grid(d, local_t)
    # Brand header and progress
    d.rounded_rectangle((58, 68, 150, 160), radius=16, outline=(90,92,98), width=2)
    d.text((78, 83), "ST", font=font(48), fill=WHITE)
    d.line((79, 145, 130, 145), fill=RED, width=5)
    draw_tracking(d, (182, 101), "STARTUPTALK", font(25), WHITE, 3)
    d.text((58, 1820), "BUSINESS  /  TECHNOLOGY  /  FOUNDER STORIES",
           font=font(18), fill=MUTED)
    d.text((925, 1820), "ST  /  01", font=font(18), fill=MUTED)
    # progress bar
    d.rounded_rectangle((58, 1775, 1022, 1785), radius=5, fill=(42,44,49))
    progress = max(0, min(1, local_t / max(scene_duration, 0.001)))
    d.rounded_rectangle((58, 1775, 58 + int(964*progress), 1785), radius=5, fill=RED)
    return d

def draw_scene(scene, t):
    local = max(0, t-scene["start"])
    dur = scene["end"]-scene["start"]
    im = gradient_bg(t)
    d = draw_common(im, scene, local, dur)

    # subtle red accent line
    d.rounded_rectangle((58, 300, 70, 390), radius=5, fill=RED)
    draw_tracking(d, (100, 316), scene["eyebrow"], font(23), RED, 3)

    kind = scene["kind"]
    if kind == "hook":
        draw_photo(im, "ninja_courier.jpg", (0, 500, W, 1430), alpha=95)
        d = ImageDraw.Draw(im)
        y = 590
        for i, line in enumerate(scene["lines"]):
            f = fit_text(d, line, 950, 112)
            color = WHITE if i == 0 else RED
            d.text((58, y), line, font=f, fill=color, stroke_width=1)
            y += 150
        d.text((62, 1000), scene["sub"], font=fit_text(d, scene["sub"], 940, 39, 26), fill=WHITE)
        d.text((62, 1090), scene["tag"], font=font(23), fill=MUTED)

    elif kind == "timeline":
        draw_photo(im, "warehouse.jpg", (0, 580, W, 1330), alpha=70)
        d = ImageDraw.Draw(im)
        d.text((58, 590), "2015", font=font(100), fill=WHITE)
        d.line((65, 760, 1000, 760), fill=(80,82,88), width=5)
        d.ellipse((62, 738, 106, 782), fill=RED)
        d.ellipse((960, 738, 1004, 782), fill=RED)
        d.text((700, 805), "2026", font=font(100), fill=RED)
        y = 1120
        for i, line in enumerate(scene["lines"]):
            f = fit_text(d, line, 950, 58)
            d.text((58, y+i*78), line, font=f, fill=WHITE)
        d.text((58, 1370), scene["sub"], font=fit_text(d, scene["sub"], 940, 34, 25), fill=MUTED)

    elif kind == "metric":
        draw_photo(im, "warehouse.jpg", (0, 500, W, 1430), alpha=65)
        d = ImageDraw.Draw(im)
        # animated circular ring
        cx, cy, radius = 540, 850, 330
        d.ellipse((cx-radius, cy-radius, cx+radius, cy+radius), outline=(55,58,64), width=22)
        sweep = int(360 * min(1, local/dur))
        d.arc((cx-radius, cy-radius, cx+radius, cy+radius), -90, -90+sweep, fill=RED, width=24)
        f = font(160)
        bb = d.textbbox((0,0), "21,3%", font=f)
        d.text((cx-(bb[2]-bb[0])/2, cy-100), "21,3%", font=f, fill=WHITE)
        for i, line in enumerate(wrap_lines(d, scene["sub"], font(34), 900)):
            d.text((58, 1320+i*52), line, font=font(34), fill=WHITE)
        d.text((58, 1510), scene["tag"], font=font(20), fill=RED)

    elif kind == "pressure":
        draw_photo(im, "parcels.jpg", (0, 520, W, 1390), alpha=65)
        d = ImageDraw.Draw(im)
        y = 600
        for i, line in enumerate(scene["lines"]):
            f = fit_text(d, line, 950, 95 if line != "≠" else 120, 45)
            color = RED if line == "MARGIN BESAR" else WHITE
            d.text((58, y), line, font=f, fill=color)
            y += 160
        # falling margin bars
        base_y = 1450
        heights = [210, 170, 125, 85, 55]
        for i, h in enumerate(heights):
            x = 610 + i*82
            d.rounded_rectangle((x, base_y-h, x+48, base_y), radius=8,
                                fill=RED if i >= 3 else (105,108,114))
        d.text((58, 1510), scene["sub"], font=fit_text(d, scene["sub"], 950, 31, 24), fill=MUTED)

    elif kind == "lesson":
        d = ImageDraw.Draw(im)
        y = 560
        for i, line in enumerate(scene["lines"]):
            color = RED if line == "PROFIT." else WHITE
            f = fit_text(d, line, 950, 130, 55)
            d.text((58, y), line, font=f, fill=color)
            y += 175
        d.text((58, 1220), scene["sub"], font=fit_text(d, scene["sub"], 940, 37, 26), fill=MUTED)
        # equation blocks
        labels = [("REVENUE", WHITE), ("COST", MUTED), ("PROFIT", RED)]
        for i, (label, color) in enumerate(labels):
            x = 58 + i*330
            d.rounded_rectangle((x, 1420, x+290, 1530), radius=16,
                                outline=color, width=3)
            d.text((x+25, 1450), label, font=font(30), fill=color)

    elif kind == "closing":
        d = ImageDraw.Draw(im)
        y = 590
        for i, line in enumerate(scene["lines"]):
            f = fit_text(d, line, 950, 105, 45)
            d.text((58, y), line, font=f, fill=RED if i == 1 else WHITE)
            y += 150
        sub_lines = wrap_lines(d, scene["sub"], font(35), 940)
        for i, line in enumerate(sub_lines):
            d.text((58, 1050+i*55), line, font=font(35), fill=MUTED)
        d.text((58, 1330), "UNDERSTAND BUSINESS", font=font(33), fill=WHITE)
        d.text((58, 1385), "BEHIND STARTUPS.", font=font(33), fill=RED)

    # fade in/out each scene for clean transitions
    fade = 0.45
    alpha = min(1.0, local/max(fade,0.001), (dur-local)/max(fade,0.001))
    alpha = max(0.0, min(1.0, alpha))
    if alpha < 1:
        black = Image.new("RGB", (W,H), (0,0,0))
        im = Image.blend(black, im, alpha)
    return im

def build_frame(t):
    scene = next((s for s in SCENES if s["start"] <= t < s["end"]), SCENES[-1])
    current = draw_scene(scene, t)
    # Crossfade with next scene in the final 0.45s
    idx = SCENES.index(scene)
    if idx < len(SCENES)-1 and scene["end"]-t <= 0.45:
        nxt = SCENES[idx+1]
        next_im = draw_scene(nxt, nxt["start"] + (0.45-(scene["end"]-t)))
        mix = 1 - (scene["end"]-t)/0.45
        current = Image.blend(current, next_im, max(0, min(1, mix)))
    return current

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="startuptalk_ninja_xpress.mp4")
    parser.add_argument("--duration", type=float, default=DURATION)
    parser.add_argument("--fps", type=int, default=FPS)
    parser.add_argument("--resolution", default="1080x1920")
    parser.add_argument("--crf", type=int, default=19)
    parser.add_argument("--voiceover", default=str(ASSET_DIR / "voiceover.mp3"))
    parser.add_argument("--music", default=str(ASSET_DIR / "music.mp3"))
    args = parser.parse_args()

    if shutil.which("ffmpeg") is None:
        sys.exit("ERROR: FFmpeg tidak ditemukan. Instal FFmpeg dan pastikan ada di PATH.")

    try:
        width, height = map(int, args.resolution.lower().split("x"))
    except Exception:
        sys.exit("Format --resolution harus WIDTHxHEIGHT, contoh 1080x1920.")

    global W, H
    W, H = width, height

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    total_frames = int(args.duration * args.fps)

    cmd = [
        "ffmpeg", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{W}x{H}", "-r", str(args.fps), "-i", "-",
        "-an", "-c:v", "libx264", "-preset", "medium",
        "-crf", str(args.crf), "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(output)
    ]

    print(f"Rendering {total_frames} frames → {output}")
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for frame_no in range(total_frames):
            t = frame_no / args.fps
            frame = build_frame(t).convert("RGB")
            if frame.size != (W,H):
                frame = frame.resize((W,H), Image.Resampling.LANCZOS)
            proc.stdin.write(frame.tobytes())
            if frame_no % args.fps == 0:
                print(f"  {t:05.1f}s / {args.duration:.1f}s")
        proc.stdin.close()
        code = proc.wait()
        if code != 0:
            sys.exit(f"FFmpeg gagal dengan exit code {code}.")
    except BrokenPipeError:
        sys.exit("FFmpeg menghentikan proses render lebih awal.")
    finally:
        if proc.stdin and not proc.stdin.closed:
            proc.stdin.close()

    # Mix optional narration and music. Keep narration dominant.
    voice = Path(args.voiceover)
    music = Path(args.music)
    if voice.exists() or music.exists():
        temp_out = output.with_name(output.stem + "_mux.mp4")
        inputs = ["-i", str(output)]
        if voice.exists():
            inputs += ["-i", str(voice)]
        if music.exists():
            inputs += ["-i", str(music)]
        if voice.exists() and music.exists():
            audio_filter = (
                "[1:a]aresample=48000,volume=1.0[vo];"
                "[2:a]aresample=48000,volume=0.16,aloop=loop=-1:size=2e+09,"
                "atrim=0:" + str(args.duration) + "[bg];"
                "[vo][bg]amix=inputs=2:duration=longest:dropout_transition=2,"
                "alimiter=limit=0.95[aout]"
            )
            map_args = ["-filter_complex", audio_filter, "-map", "0:v", "-map", "[aout]"]
        elif voice.exists():
            map_args = ["-map", "0:v", "-map", "1:a"]
        else:
            map_args = ["-map", "0:v", "-map", "1:a"]
        mux_cmd = ["ffmpeg", "-y"] + inputs + map_args + [
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-shortest", "-movflags", "+faststart", str(temp_out)
        ]
        subprocess.run(mux_cmd, check=True)
        temp_out.replace(output)

    print(f"Done: {output.resolve()}")
    print("Video settings: H.264 / MP4 / yuv420p / "
          f"{W}x{H} / {args.fps} FPS / {args.duration:.1f}s")
    if not voice.exists():
        print("NOTE: voiceover.mp3 tidak ditemukan; video dirender tanpa narasi.")
    if not music.exists():
        print("NOTE: music.mp3 tidak ditemukan; video dirender tanpa musik.")

if __name__ == "__main__":
    main()
