#!/usr/bin/env python3
"""Free-first Islamic Anime Factory proof-of-concept renderer.

Creates a 2D vector-cartoon animatic from story.json. Optional Edge TTS is
best-effort and has no paid API credentials. If unavailable, video rendering
still succeeds with a silent audio track.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
FPS = 24
W, H = 720, 1280


def run(cmd: list[str], *, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=check, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def ffprobe_duration(path: Path) -> float | None:
    try:
        result = run([
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(path)
        ])
        return max(0.0, float(result.stdout.strip()))
    except Exception:
        return None


def find_font() -> str | None:
    candidates = [
        os.environ.get("IAF_URDU_FONT", ""),
        "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansArabic-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for item in candidates:
        if item and Path(item).is_file():
            return item
    return None


def load_font(size: int, font_path: str | None, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    if font_path:
        path = font_path
        if bold:
            bold_candidates = [
                "/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            ]
            path = next((p for p in bold_candidates if Path(p).is_file()), font_path)
        try:
            return ImageFont.truetype(path, size=size, layout_engine=ImageFont.Layout.RAQM)
        except Exception:
            pass
    return ImageFont.load_default()


def text_length(font: ImageFont.ImageFont, text: str) -> float:
    try:
        return float(font.getlength(text, direction="rtl", language="ur"))
    except Exception:
        return float(font.getlength(text))


def draw_text(draw: ImageDraw.ImageDraw, xy: tuple[int, int], text: str, font: ImageFont.ImageFont,
              fill: str, anchor: str = "mm", stroke_width: int = 0,
              stroke_fill: str = "#000000") -> None:
    try:
        draw.text(xy, text, font=font, fill=fill, anchor=anchor,
                  direction="rtl", language="ur", stroke_width=stroke_width,
                  stroke_fill=stroke_fill)
    except (TypeError, ValueError):
        draw.text(xy, text, font=font, fill=fill, anchor=anchor,
                  stroke_width=stroke_width, stroke_fill=stroke_fill)


def wrap_urdu(text: str, font: ImageFont.ImageFont, max_width: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = word if not current else current + " " + word
        if current and text_length(font, candidate) > max_width:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines or [""]


def rounded_line(draw: ImageDraw.ImageDraw, points: list[tuple[int, int]], fill: str,
                 width: int) -> None:
    draw.line(points, fill=fill, width=width, joint="curve")
    r = width // 2
    for x, y in (points[0], points[-1]):
        draw.ellipse((x-r, y-r, x+r, y+r), fill=fill)


_BASE_GRADIENT: Image.Image | None = None

def draw_gradient_background() -> Image.Image:
    global _BASE_GRADIENT
    if _BASE_GRADIENT is None:
        strip = Image.new("RGB", (1, H))
        pix = strip.load()
        top = (23, 73, 58)
        bottom = (9, 35, 31)
        for y in range(H):
            t = y / (H - 1)
            pix[0, y] = tuple(int(top[i] * (1-t) + bottom[i] * t) for i in range(3))
        _BASE_GRADIENT = strip.resize((W, H))
    return _BASE_GRADIENT.copy()


def draw_background(im: Image.Image, global_time: float) -> None:
    d = ImageDraw.Draw(im, "RGBA")
    # Soft luminous arch behind the cast.
    d.rounded_rectangle((118, 145, 604, 815), radius=235,
                        fill=(229, 207, 151, 28), outline=(232, 196, 112, 180), width=7)
    d.rounded_rectangle((145, 175, 577, 795), radius=210,
                        fill=(9, 45, 38, 210), outline=(245, 222, 168, 100), width=3)
    # Central window glow.
    d.rounded_rectangle((265, 220, 455, 610), radius=90,
                        fill=(38, 101, 78, 210), outline=(224, 190, 112, 190), width=5)
    d.line((360, 225, 360, 605), fill=(238, 207, 145, 130), width=3)
    d.line((270, 405, 450, 405), fill=(238, 207, 145, 130), width=3)
    # Wall tile band and simple geometric pattern.
    d.rectangle((0, 755, W, 875), fill=(12, 50, 42, 230))
    for x in range(-10, W+40, 70):
        d.polygon([(x, 790), (x+28, 820), (x+56, 790), (x+28, 760)],
                  outline=(210, 174, 94, 120), width=2)
        d.ellipse((x+22, 784, x+34, 796), fill=(224, 190, 112, 95))
    # Bookshelves left and right.
    for sx in (22, 596):
        d.rounded_rectangle((sx, 340, sx+98, 810), radius=12,
                            fill=(75, 47, 34, 255), outline=(196, 151, 82, 255), width=5)
        for sy in (470, 625, 760):
            d.rectangle((sx+5, sy, sx+93, sy+10), fill=(197, 153, 89, 255))
        palette = [(159, 72, 55), (219, 174, 85), (44, 119, 86), (69, 95, 141), (132, 76, 118)]
        for i in range(13):
            x = sx + 10 + (i % 4) * 20
            row = i // 4
            y = 390 + row * 145 + (i % 3) * 3
            d.rounded_rectangle((x, y, x+15, y+62+(i%2)*13), radius=3,
                                fill=palette[i % len(palette)], outline=(245, 220, 165, 180), width=1)
    # Floor / baseboard.
    d.rectangle((0, 858, W, 1280), fill=(72, 49, 39, 255))
    d.rectangle((0, 858, W, 875), fill=(215, 175, 100, 255))
    d.polygon([(0, 875), (W, 875), (W, 1280), (0, 1280)], fill=(79, 52, 39, 255))
    for y in range(910, 1280, 70):
        d.line((0, y, W, y), fill=(126, 88, 59, 100), width=2)
    # Hanging lantern.
    cx = 360
    d.line((cx, 0, cx, 105), fill=(221, 188, 121, 210), width=4)
    d.polygon([(330, 105), (390, 105), (378, 165), (342, 165)],
              fill=(226, 180, 87, 180), outline=(255, 225, 154, 230))
    d.ellipse((344, 118, 376, 153), fill=(255, 218, 130, 150))
    d.ellipse((335, 162, 385, 175), fill=(222, 177, 88, 230))
    # Floating light specks, subtle and deterministic.
    for i in range(18):
        x = (i * 83 + 40) % W
        y = 190 + ((i * 137) % 610)
        r = 2 + (i % 3)
        alpha = 35 + int(20 * (0.5 + 0.5 * math.sin(global_time * 1.2 + i)))
        d.ellipse((x-r, y-r, x+r, y+r), fill=(255, 220, 145, alpha))


def draw_teacher(im: Image.Image, t: float, action: str, speaking: bool) -> None:
    d = ImageDraw.Draw(im, "RGBA")
    bob = int(3 * math.sin(t * 2.4))
    xoff = 0
    # Robe silhouette, shoulders and torso.
    robe = (21, 99, 74, 255)
    d.rounded_rectangle((92, 608+bob, 344, 965+bob), radius=82,
                        fill=robe, outline=(9, 48, 40, 255), width=8)
    d.polygon([(146, 615+bob), (290, 615+bob), (324, 940+bob), (110, 940+bob)],
              fill=(27, 112, 82, 255), outline=(9, 48, 40, 255))
    d.line((217, 640+bob, 217, 922+bob), fill=(222, 186, 112, 210), width=4)
    # Neck joins head and torso.
    d.rounded_rectangle((183, 555+bob, 247, 652+bob), radius=25,
                        fill=(169, 105, 72, 255), outline=(93, 53, 39, 255), width=4)
    # Head and ears.
    d.ellipse((128, 396+bob, 294, 592+bob), fill=(188, 125, 88, 255), outline=(83, 47, 36, 255), width=7)
    d.ellipse((118, 472+bob, 155, 530+bob), fill=(181, 113, 79, 255), outline=(83, 47, 36, 255), width=5)
    d.ellipse((268, 472+bob, 305, 530+bob), fill=(181, 113, 79, 255), outline=(83, 47, 36, 255), width=5)
    # Turban, layered folds and trim.
    d.ellipse((116, 340+bob, 306, 470+bob), fill=(246, 242, 225, 255), outline=(91, 75, 57, 255), width=7)
    d.arc((128, 354+bob, 294, 463+bob), 195, 345, fill=(201, 190, 165, 255), width=6)
    d.arc((143, 350+bob, 280, 461+bob), 200, 340, fill=(255, 255, 246, 255), width=6)
    d.arc((128, 378+bob, 296, 470+bob), 5, 175, fill=(219, 205, 177, 255), width=5)
    d.line((150, 456+bob, 272, 456+bob), fill=(203, 164, 82, 255), width=7)
    # Eyes and brows.
    for ex in (177, 245):
        d.arc((ex-23, 450+bob, ex+22, 484+bob), 195, 345, fill=(72, 43, 33, 255), width=7)
        d.ellipse((ex-13, 469+bob, ex+13, 499+bob), fill=(255, 246, 225, 255))
        d.ellipse((ex-7, 474+bob, ex+7, 493+bob), fill=(53, 36, 27, 255))
        d.ellipse((ex-3, 477+bob, ex+1, 482+bob), fill=(255, 255, 255, 255))
    d.line((160, 449+bob, 194, 444+bob), fill=(83, 48, 36, 255), width=7)
    d.line((229, 444+bob, 261, 449+bob), fill=(83, 48, 36, 255), width=7)
    # Nose, beard and moustache.
    d.ellipse((205, 491+bob, 222, 521+bob), fill=(168, 101, 71, 255), outline=(110, 66, 48, 255), width=2)
    d.polygon([(147, 510+bob), (175, 535+bob), (217, 548+bob), (260, 531+bob),
               (281, 507+bob), (272, 590+bob), (241, 637+bob), (192, 649+bob),
               (157, 612+bob)], fill=(91, 54, 38, 255), outline=(54, 34, 27, 255))
    d.ellipse((169, 508+bob, 220, 542+bob), fill=(105, 63, 43, 255))
    d.ellipse((209, 508+bob, 258, 542+bob), fill=(105, 63, 43, 255))
    # Glasses over eyes, with bridge.
    for ex in (177, 245):
        d.ellipse((ex-25, 460+bob, ex+25, 505+bob), outline=(206, 169, 97, 255), width=5)
    d.line((201, 481+bob, 221, 481+bob), fill=(206, 169, 97, 255), width=5)
    # Mouth visible beneath moustache; animated only while speaking.
    mouth_h = 5 + (10 if speaking and int(t*7) % 2 == 0 else 0)
    d.ellipse((196, 542+bob, 229, 542+bob+mouth_h), fill=(54, 22, 22, 255), outline=(54, 22, 22, 255))
    # Arms: one remains near the desk; the right hand gestures during teacher lines.
    rounded_line(d, [(136, 670+bob), (113, 750+bob), (139, 826+bob)], (18, 82, 65, 255), 40)
    d.ellipse((120, 807+bob, 160, 847+bob), fill=(184, 119, 82, 255), outline=(83, 47, 36, 255), width=4)
    if action in ("teacher_asks", "teacher_praises"):
        lift = 45 if action == "teacher_asks" else 70
        rounded_line(d, [(294, 668+bob), (330, 735+bob-lift//3), (322, 805+bob-lift)], (18, 82, 65, 255), 40)
        d.ellipse((302, 780+bob-lift, 344, 822+bob-lift), fill=(184, 119, 82, 255), outline=(83, 47, 36, 255), width=4)
        # Open palm / gentle praise gesture.
        d.ellipse((309, 750+bob-lift, 337, 794+bob-lift), fill=(193, 132, 96, 255), outline=(83, 47, 36, 255), width=3)
    else:
        rounded_line(d, [(294, 668+bob), (313, 746+bob), (278, 820+bob)], (18, 82, 65, 255), 40)
        d.ellipse((258, 804+bob, 298, 844+bob), fill=(184, 119, 82, 255), outline=(83, 47, 36, 255), width=4)


def draw_student(im: Image.Image, t: float, action: str, speaking: bool) -> None:
    d = ImageDraw.Draw(im, "RGBA")
    bob = int(3 * math.sin(t * 2.8 + 0.8))
    # Cream kurta torso.
    d.rounded_rectangle((392, 620+bob, 650, 965+bob), radius=78,
                        fill=(239, 224, 190, 255), outline=(87, 64, 45, 255), width=8)
    d.polygon([(425, 635+bob), (620, 635+bob), (642, 940+bob), (400, 940+bob)],
              fill=(242, 230, 202, 255), outline=(97, 72, 50, 255))
    # Neck and face.
    d.rounded_rectangle((478, 565+bob, 547, 650+bob), radius=25,
                        fill=(190, 128, 91, 255), outline=(93, 55, 39, 255), width=4)
    d.ellipse((431, 405+bob, 589, 594+bob), fill=(204, 143, 105, 255), outline=(91, 55, 40, 255), width=7)
    d.ellipse((420, 475+bob, 454, 527+bob), fill=(196, 132, 95, 255), outline=(91, 55, 40, 255), width=4)
    d.ellipse((566, 475+bob, 600, 527+bob), fill=(196, 132, 95, 255), outline=(91, 55, 40, 255), width=4)
    # White topi with stitched band.
    d.ellipse((424, 355+bob, 596, 468+bob), fill=(250, 248, 237, 255), outline=(91, 75, 57, 255), width=7)
    d.arc((440, 374+bob, 579, 460+bob), 185, 355, fill=(205, 197, 177, 255), width=4)
    d.line((444, 450+bob, 576, 450+bob), fill=(207, 199, 180, 255), width=5)
    # Eyes, brows, cheeks, nose and smiling mouth.
    for ex in (474, 545):
        d.ellipse((ex-15, 470+bob, ex+15, 507+bob), fill=(255, 250, 236, 255))
        d.ellipse((ex-7, 478+bob, ex+8, 500+bob), fill=(57, 39, 29, 255))
        d.ellipse((ex-3, 481+bob, ex+1, 486+bob), fill=(255, 255, 255, 255))
        d.arc((ex-21, 455+bob, ex+20, 485+bob), 195, 345, fill=(82, 48, 34, 255), width=6)
    d.ellipse((455, 518+bob, 479, 533+bob), fill=(226, 137, 123, 110))
    d.ellipse((541, 518+bob, 565, 533+bob), fill=(226, 137, 123, 110))
    d.ellipse((506, 501+bob, 520, 526+bob), fill=(185, 116, 84, 255))
    mouth_h = 5 + (10 if speaking and int(t*7) % 2 == 0 else 0)
    if speaking:
        d.ellipse((493, 540+bob, 528, 540+bob+mouth_h), fill=(83, 30, 30, 255))
    else:
        d.arc((492, 526+bob, 530, 558+bob), 15, 165, fill=(113, 48, 43, 255), width=5)
    # Emerald waistcoat with actual side panels, open center and gold piping.
    d.polygon([(431, 625+bob), (478, 618+bob), (493, 682+bob),
               (492, 934+bob), (409, 935+bob), (404, 710+bob)],
              fill=(22, 120, 76, 255), outline=(8, 63, 45, 255))
    d.polygon([(548, 618+bob), (590, 625+bob), (616, 710+bob),
               (611, 935+bob), (526, 934+bob), (526, 682+bob)],
              fill=(22, 120, 76, 255), outline=(8, 63, 45, 255))
    d.line((411, 700+bob, 412, 920+bob), fill=(231, 193, 111, 255), width=5)
    d.line((609, 700+bob, 608, 920+bob), fill=(231, 193, 111, 255), width=5)
    d.line((499, 691+bob, 499, 896+bob), fill=(207, 172, 100, 180), width=3)
    # Student arms show listening / thinking / answer poses.
    if action == "student_thinks":
        rounded_line(d, [(430, 672+bob), (405, 754+bob), (459, 626+bob)], (232, 217, 185, 255), 36)
        d.ellipse((439, 608+bob, 478, 647+bob), fill=(192, 127, 91, 255), outline=(91, 55, 40, 255), width=4)
        rounded_line(d, [(593, 672+bob), (614, 765+bob), (577, 821+bob)], (232, 217, 185, 255), 36)
        d.ellipse((558, 803+bob, 598, 843+bob), fill=(192, 127, 91, 255), outline=(91, 55, 40, 255), width=4)
    elif action == "student_answers":
        rounded_line(d, [(430, 672+bob), (405, 756+bob), (435, 826+bob)], (232, 217, 185, 255), 36)
        d.ellipse((416, 807+bob, 456, 847+bob), fill=(192, 127, 91, 255), outline=(91, 55, 40, 255), width=4)
        rounded_line(d, [(593, 672+bob), (622, 590+bob), (613, 490+bob)], (232, 217, 185, 255), 36)
        d.ellipse((594, 462+bob, 632, 505+bob), fill=(192, 127, 91, 255), outline=(91, 55, 40, 255), width=4)
    else:
        for sign in (-1, 1):
            rounded_line(d, [(430 if sign < 0 else 593, 672+bob),
                             (410 if sign < 0 else 613, 760+bob),
                             (435 if sign < 0 else 588, 825+bob)],
                        (232, 217, 185, 255), 36)
            hx = 416 if sign < 0 else 570
            d.ellipse((hx, 806+bob, hx+40, 846+bob), fill=(192, 127, 91, 255), outline=(91, 55, 40, 255), width=4)


def draw_desk(im: Image.Image) -> None:
    d = ImageDraw.Draw(im, "RGBA")
    # Book and desk top, drawn in front of the lower torsos but below faces.
    d.rounded_rectangle((45, 846, 675, 928), radius=22,
                        fill=(145, 93, 55, 255), outline=(65, 42, 31, 255), width=8)
    d.rectangle((58, 900, 662, 1010), fill=(104, 65, 43, 255), outline=(65, 42, 31, 255), width=6)
    d.line((70, 930, 650, 930), fill=(197, 143, 82, 255), width=4)
    # Open book, centered.
    d.polygon([(288, 844), (358, 830), (358, 891), (292, 903)],
              fill=(255, 247, 221, 255), outline=(105, 76, 48, 255))
    d.polygon([(360, 830), (430, 844), (426, 903), (360, 891)],
              fill=(247, 234, 202, 255), outline=(105, 76, 48, 255))
    d.line((360, 833, 360, 890), fill=(140, 99, 57, 255), width=3)
    for y in (855, 866, 877):
        d.line((300, y, 343, y-7), fill=(181, 154, 112, 180), width=2)
        d.line((375, y-7, 414, y), fill=(181, 154, 112, 180), width=2)


def draw_caption(im: Image.Image, text: str, speaker: str, font_path: str | None,
                 scene_t: float, action: str) -> None:
    d = ImageDraw.Draw(im, "RGBA")
    # Caption panel with safe margins for 9:16.
    d.rounded_rectangle((30, 1030, 690, 1222), radius=30,
                        fill=(5, 25, 22, 242), outline=(223, 190, 119, 255), width=4)
    label = {"teacher": "استاد", "student": "طالب علم", "silent": "سوچنے کا وقت"}.get(speaker, "استاد")
    label_font = load_font(25, font_path, True)
    caption_font = load_font(39, font_path, False)
    d.rounded_rectangle((260, 1004, 460, 1055), radius=22,
                        fill=(220, 184, 109, 255), outline=(255, 235, 182, 255), width=2)
    draw_text(d, (360, 1030), label, label_font, "#183d31")

    lines = wrap_urdu(text, caption_font, 590)
    if len(lines) > 3:
        caption_font = load_font(33, font_path, False)
        lines = wrap_urdu(text, caption_font, 590)
    line_h = 51 if caption_font.size >= 39 else 44
    start_y = 1120 - ((len(lines)-1) * line_h // 2)
    for i, line in enumerate(lines[:3]):
        draw_text(d, (360, start_y + i*line_h), line, caption_font, "#fff8e8")

    if action == "student_thinks":
        thought_font = load_font(26, font_path, True)
        d.ellipse((505, 330, 630, 410), fill=(255, 249, 226, 245), outline=(50, 84, 65, 255), width=4)
        d.ellipse((490, 414, 510, 434), fill=(255, 249, 226, 240), outline=(50, 84, 65, 180), width=2)
        draw_text(d, (567, 370), "؟", thought_font, "#24513d")


def make_frame(scene: dict[str, Any], scene_t: float, global_t: float,
               font_path: str | None) -> Image.Image:
    im = draw_gradient_background()
    draw_background(im, global_t)
    speaker = scene.get("speaker", "teacher")
    action = scene.get("action", "teacher_asks")
    teacher_speaking = speaker == "teacher"
    student_speaking = speaker == "student"
    draw_teacher(im, scene_t, action, teacher_speaking)
    draw_student(im, scene_t, action, student_speaking)
    draw_desk(im)
    draw_caption(im, str(scene.get("text", "")), speaker, font_path, scene_t, action)
    return im


async def generate_edge_tts(scenes: list[dict[str, Any]], audio_dir: Path) -> dict[int, Path]:
    try:
        import edge_tts  # type: ignore
    except Exception as exc:
        print(f"[POC] edge-tts not installed; rendering without speech ({exc})")
        return {}

    voices = {"teacher": "ur-PK-AsadNeural", "student": "ur-PK-UzmaNeural"}
    generated: dict[int, Path] = {}
    audio_dir.mkdir(parents=True, exist_ok=True)
    for index, scene in enumerate(scenes):
        speaker = str(scene.get("speaker", "teacher"))
        text = str(scene.get("ttsText") or scene.get("text") or "").strip()
        if speaker == "silent" or not text:
            continue
        voice = voices.get(speaker, voices["teacher"])
        path = audio_dir / f"scene_{index:03d}.mp3"
        try:
            print(f"[POC] Generating free-first Urdu voice for scene {index+1} ({voice})")
            comm = edge_tts.Communicate(text, voice)
            await asyncio.wait_for(comm.save(str(path)), timeout=45)
            if path.exists() and path.stat().st_size > 1000:
                generated[index] = path
            else:
                print(f"[POC] Empty voice file for scene {index+1}; using silence")
        except Exception as exc:
            print(f"[POC] Voice generation unavailable for scene {index+1}; using silence: {exc}")
    return generated


def prepare_audio(scenes: list[dict[str, Any]], voice_files: dict[int, Path],
                  durations: list[float], audio_dir: Path, out_dir: Path) -> Path:
    audio_dir.mkdir(parents=True, exist_ok=True)
    segment_files: list[Path] = []
    for index, duration in enumerate(durations):
        segment = audio_dir / f"segment_{index:03d}.wav"
        if index in voice_files:
            run([
                "ffmpeg", "-y", "-v", "error", "-i", str(voice_files[index]),
                "-af", "apad", "-t", f"{duration:.3f}", "-ar", "24000", "-ac", "1",
                "-c:a", "pcm_s16le", str(segment)
            ])
        else:
            run([
                "ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                "anullsrc=r=24000:cl=mono", "-t", f"{duration:.3f}",
                "-c:a", "pcm_s16le", str(segment)
            ])
        segment_files.append(segment)

    concat = audio_dir / "audio_concat.txt"
    concat.write_text("\n".join(f"file '{p.resolve().as_posix()}'" for p in segment_files), encoding="utf-8")
    mixed = out_dir / "voiceover.wav"
    run([
        "ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(concat),
        "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", str(mixed)
    ])
    return mixed


def render_video(story_path: Path, output_path: Path, enable_tts: bool = True) -> None:
    story = json.loads(story_path.read_text(encoding="utf-8"))
    scenes = story.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        raise ValueError("story.json must contain a non-empty scenes array")

    fps = int(story.get("fps", FPS))
    if fps < 12 or fps > 60:
        raise ValueError("fps must be between 12 and 60")

    font_path = find_font()
    if not font_path:
        print("[POC] WARNING: no Arabic-supporting font found; Urdu captions may not shape correctly")
    else:
        print(f"[POC] Urdu font: {font_path}")

    out_dir = output_path.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    frames_dir = out_dir / "frames"
    if frames_dir.exists():
        shutil.rmtree(frames_dir)
    frames_dir.mkdir(parents=True)
    audio_dir = out_dir / "audio"

    voice_files: dict[int, Path] = {}
    if enable_tts and os.environ.get("ENABLE_TTS", "1") != "0":
        voice_files = asyncio.run(generate_edge_tts(scenes, audio_dir))
    else:
        print("[POC] TTS disabled; rendering a silent animatic")

    durations: list[float] = []
    for index, scene in enumerate(scenes):
        planned = max(1.0, float(scene.get("durationInSeconds", 4.0)))
        actual = ffprobe_duration(voice_files[index]) if index in voice_files else None
        # Quantize scene duration to an exact video-frame boundary so audio and picture stay aligned.
        chosen = max(planned, (actual or 0.0) + 0.25)
        durations.append(math.ceil(chosen * fps) / fps)

    total_frames = sum(max(1, round(d * fps)) for d in durations)
    print(f"[POC] Rendering {len(scenes)} scenes, {total_frames} frames at {fps} FPS")

    frame_index = 0
    contact_samples: list[Image.Image] = []
    elapsed = 0.0
    for scene_index, (scene, duration) in enumerate(zip(scenes, durations)):
        scene_frames = max(1, round(duration * fps))
        sample_indices = {0, scene_frames // 2, scene_frames - 1}
        for local_frame in range(scene_frames):
            local_t = local_frame / fps
            global_t = elapsed + local_t
            image = make_frame(scene, local_t, global_t, font_path)
            image.save(frames_dir / f"frame_{frame_index:06d}.png", optimize=False)
            if local_frame in sample_indices:
                contact_samples.append(image.copy())
            frame_index += 1
        elapsed += duration
        print(f"[POC] Scene {scene_index+1}/{len(scenes)} rendered ({duration:.2f}s)")

    silent_video = out_dir / "video_silent.mp4"
    run([
        "ffmpeg", "-y", "-v", "error", "-framerate", str(fps),
        "-i", str(frames_dir / "frame_%06d.png"), "-c:v", "libx264",
        "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(silent_video)
    ])

    voiceover = prepare_audio(scenes, voice_files, durations, audio_dir, out_dir)
    run([
        "ffmpeg", "-y", "-v", "error", "-i", str(silent_video), "-i", str(voiceover),
        "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac",
        "-b:a", "128k", "-shortest", "-movflags", "+faststart", str(output_path)
    ])

    # 3-column contact sheet for review.
    thumb_w, thumb_h = 180, 320
    cols = 3
    rows = math.ceil(len(contact_samples) / cols)
    sheet = Image.new("RGB", (cols * thumb_w, rows * thumb_h), (14, 31, 27))
    for i, sample in enumerate(contact_samples):
        thumb = sample.resize((thumb_w, thumb_h), Image.Resampling.LANCZOS)
        sheet.paste(thumb, ((i % cols) * thumb_w, (i // cols) * thumb_h))
    sheet.save(out_dir / "storyboard-contact-sheet.jpg", quality=90)

    print(f"[POC] SUCCESS: {output_path}")
    print(f"[POC] Duration: {ffprobe_duration(output_path) or sum(durations):.2f}s")
    print(f"[POC] Voice scenes generated: {len(voice_files)} / {sum(1 for s in scenes if s.get('speaker') != 'silent')}")
    print(f"[POC] Storyboard: {out_dir / 'storyboard-contact-sheet.jpg'}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Render the free-first Islamic Anime Factory POC")
    parser.add_argument("--story", default=str(ROOT / "story.json"))
    parser.add_argument("--output", default=str(ROOT / "output" / "islamic-anime-poc.mp4"))
    parser.add_argument("--no-tts", action="store_true", help="Render a silent visual animatic")
    args = parser.parse_args()
    try:
        render_video(Path(args.story), Path(args.output), enable_tts=not args.no_tts)
        return 0
    except Exception as exc:
        print(f"[POC] ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
