#!/usr/bin/env python3
"""Final Episode 006 assembly: approved ElevenLabs audio + original BGM + Urdu end card.

This script DOES NOT alter facial animation or perform audio-driven lip-sync.
It places the existing, timestamped voice recordings against the supplied Flow
clips, removes the Flow soundtrack, creates an original instrumental bed and
adds a three-second typographic end card.
"""
from __future__ import annotations

import json
import math
import shutil
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, features

ROOT = Path(__file__).resolve().parents[1]
EP = ROOT / "episodes" / "episode-006"
VIDEO_DIR = EP / "source-scenes"
VOICE_DIR = EP / "voice-assets"
TIMING_FILE = EP / "timing" / "voice_timing.json"
OUT_DIR = ROOT / "output" / "episode-006" / "final"
FPS = 24
WIDTH, HEIGHT = 1080, 1920
END_CARD_SECONDS = 3.0
SCENES = [
    {"key": "scene-01", "duration": 8.0, "audio": "scene-01.mp3", "audio_start": 0.0, "audio_duration": 6.269388, "lead_in": 0.35},
    {"key": "scene-02", "duration": 7.0, "audio": "scene-02.mp3", "audio_start": 0.0, "audio_duration": 4.205714, "lead_in": 0.35},
    {"key": "scene-03", "duration": 8.0, "audio": "scene-03.mp3", "audio_start": 0.0, "audio_duration": 4.754286, "lead_in": 0.35},
    {"key": "scene-04", "duration": 8.0, "audio": "scene-04.mp3", "audio_start": 0.0, "audio_duration": 5.799184, "lead_in": 0.35},
    {"key": "scene-05A", "duration": 5.375, "audio": "scene-05.mp3", "audio_start": 0.0, "audio_duration": 5.0, "lead_in": 0.35},
    {"key": "scene-05B", "duration": 6.625, "audio": "scene-05.mp3", "audio_start": 5.0, "audio_duration": 5.031020, "lead_in": 0.0},
    {"key": "scene-06", "duration": 7.0, "audio": "scene-06.mp3", "audio_start": 0.0, "audio_duration": 2.272653, "lead_in": 0.35},
]


def run(cmd: list[str]) -> None:
    p = subprocess.run(cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode:
        raise RuntimeError(f"Command failed ({p.returncode}): {' '.join(cmd)}\n{p.stderr[-6000:]}")


def probe_duration(path: Path) -> float:
    p = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        check=True, text=True, capture_output=True,
    )
    return float(p.stdout.strip())


def validate_inputs() -> dict:
    if not TIMING_FILE.is_file():
        raise RuntimeError(f"Missing voice timestamp manifest: {TIMING_FILE}")
    timing = json.loads(TIMING_FILE.read_text(encoding="utf-8"))
    if timing.get("episode") != "006" or timing.get("target_duration_seconds") != 50.0:
        raise RuntimeError("Episode 006 timing manifest is not the approved 50-second version.")
    if abs(sum(s["duration"] for s in SCENES) - 50.0) > 0.001:
        raise RuntimeError("Configured scene durations do not total 50 seconds.")
    for binary in ("ffmpeg", "ffprobe", "fc-match"):
        if not shutil.which(binary):
            raise RuntimeError(f"Required executable is missing: {binary}")
    for spec in SCENES:
        video = VIDEO_DIR / f"{spec['key']}.mp4"
        audio = VOICE_DIR / spec["audio"]
        if not video.is_file():
            raise RuntimeError(f"Missing Flow visual: {video}")
        if not audio.is_file():
            raise RuntimeError(f"Missing approved ElevenLabs recording: {audio}")
        actual = probe_duration(audio)
        if spec["audio_start"] + spec["audio_duration"] > actual + 0.10:
            raise RuntimeError(f"Requested audio slice exceeds {audio.name}: {actual:.3f}s")
    return timing


def render_scene(spec: dict, output: Path) -> dict:
    video = VIDEO_DIR / f"{spec['key']}.mp4"
    audio = VOICE_DIR / spec["audio"]
    d = float(spec["duration"])
    vfilter = (
        f"fps={FPS},scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase:flags=lanczos,"
        f"crop={WIDTH}:{HEIGHT},setsar=1,tpad=stop_mode=clone:stop_duration={d:.3f},"
        f"trim=end_frame={round(d * FPS)},setpts=PTS-STARTPTS[v]"
    )
    afilter = (
        f"atrim=start={spec['audio_start']:.6f}:duration={spec['audio_duration']:.6f},"
        f"asetpts=PTS-STARTPTS,adelay=delays={round(spec['lead_in'] * 1000)}:all=1,"
        f"apad,atrim=duration={d:.3f},asetpts=PTS-STARTPTS[a]"
    )
    run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(video), "-i", str(audio),
        "-filter_complex", f"[0:v]{vfilter};[1:a]{afilter}", "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", "-r", str(FPS),
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-t", f"{d:.3f}",
        "-movflags", "+faststart", str(output),
    ])
    measured = probe_duration(output)
    if abs(measured - d) > 0.08:
        raise RuntimeError(f"{spec['key']} render duration {measured:.3f}s != {d:.3f}s")
    return {
        "scene": spec["key"], "duration_seconds": round(measured, 3),
        "source_visual": video.name, "approved_elevenlabs_track": audio.name,
        "audio_source_start_seconds": spec["audio_start"],
        "audio_slice_seconds": spec["audio_duration"],
        "lead_in_seconds": spec["lead_in"],
        "original_flow_audio": "removed",
    }


def find_font() -> str:
    p = subprocess.run(["fc-match", "-f", "%{file}", "Noto Naskh Arabic"], check=True, text=True, capture_output=True)
    path = p.stdout.strip()
    if not path or not Path(path).is_file():
        raise RuntimeError("Noto Naskh Arabic font was not found after installing fonts-noto-core.")
    return path


def draw_centered(draw: ImageDraw.ImageDraw, text: str, y: int, font: ImageFont.FreeTypeFont,
                  fill: tuple[int, int, int], language: str = "ur") -> None:
    draw.text((WIDTH // 2, y), text, font=font, fill=fill, anchor="mm", direction="rtl", language=language)


def create_end_card(path: Path) -> None:
    if not features.check("raqm"):
        raise RuntimeError("Pillow was built without libraqm; cannot shape Urdu end-card typography correctly.")
    image = Image.new("RGB", (WIDTH, HEIGHT), (14, 29, 48))
    px = image.load()
    # Subtle vertical navy-to-teal gradient, generated procedurally.
    for y in range(HEIGHT):
        t = y / max(1, HEIGHT - 1)
        top = (13, 27, 47)
        bottom = (20, 56, 65)
        color = tuple(round(top[i] * (1 - t) + bottom[i] * t) for i in range(3))
        for x in range(WIDTH):
            px[x, y] = color
    draw = ImageDraw.Draw(image, "RGBA")
    # Quiet ornamental frame and soft decorative dots.
    draw.rounded_rectangle((72, 130, WIDTH - 72, HEIGHT - 130), radius=34, outline=(214, 177, 96, 150), width=3)
    for cx, cy, r in [(170, 340, 5), (880, 420, 4), (245, 1500, 4), (820, 1450, 6), (540, 260, 3)]:
        draw.ellipse((cx-r, cy-r, cx+r, cy+r), fill=(232, 204, 143, 180))
    font_path = find_font()
    title_font = ImageFont.truetype(font_path, 108)
    subtitle_font = ImageFont.truetype(font_path, 64)
    latin_font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 27)
    draw.rounded_rectangle((WIDTH // 2 - 95, 685, WIDTH // 2 + 95, 693), radius=4, fill=(220, 184, 104, 230))
    draw_centered(draw, "نورانی کلاس", 850, title_font, (255, 248, 229))
    draw.rounded_rectangle((WIDTH // 2 - 145, 995, WIDTH // 2 + 145, 1002), radius=4, fill=(220, 184, 104, 210))
    draw_centered(draw, "اچھی باتیں، پیاری باتیں", 1110, subtitle_font, (238, 220, 179))
    draw.text((WIDTH // 2, 1290), "NOORANI CLASS", font=latin_font, fill=(219, 190, 127, 220), anchor="mm")
    image.save(path, quality=95)


def create_original_music(path: Path, seconds: float) -> None:
    """Create a gentle, original instrumental bed; no stock/copyrighted track used."""
    sr = 44100
    n = int(round(seconds * sr))
    t = np.arange(n, dtype=np.float64) / sr
    music = np.zeros(n, dtype=np.float64)
    bpm = 88.0
    beat = 60.0 / bpm
    bar = beat * 4
    progression = [
        (130.81, 164.81, 196.00),  # C major
        (146.83, 196.00, 220.00),  # G major colour
        (110.00, 130.81, 164.81),  # A minor
        (130.81, 174.61, 220.00),  # F major
    ]
    # Soft sustained chord pads, changing every bar.
    for i, start in enumerate(np.arange(0.0, seconds, bar)):
        end = min(seconds, start + bar)
        a = int(start * sr); b = int(end * sr)
        local = t[a:b] - start
        length = b - a
        env = np.ones(length, dtype=np.float64)
        attack = min(int(0.35 * sr), length)
        release = min(int(0.55 * sr), length)
        if attack: env[:attack] = np.linspace(0, 1, attack)
        if release: env[-release:] *= np.linspace(1, 0, release)
        chord = progression[i % len(progression)]
        pad = sum(np.sin(2 * np.pi * f * local) + 0.18 * np.sin(2 * np.pi * 2 * f * local) for f in chord) / 3.54
        music[a:b] += 0.075 * env * pad
    # Light, rounded plucked notes across the chord progression.
    scale = [523.25, 587.33, 659.25, 783.99, 659.25, 587.33, 523.25, 659.25]
    step = beat / 2
    for i, start in enumerate(np.arange(0.0, seconds, step)):
        start_i = int(start * sr)
        count = min(int(0.42 * sr), n - start_i)
        if count <= 0: continue
        local = np.arange(count, dtype=np.float64) / sr
        freq = scale[i % len(scale)]
        env = np.exp(-local * 8.0) * np.minimum(1.0, local * 70.0)
        tone = np.sin(2 * np.pi * freq * local) + 0.22 * np.sin(2 * np.pi * 2.01 * freq * local)
        music[start_i:start_i + count] += 0.045 * env * tone
    # Low, gentle bass pulse on each bar.
    bass = [65.41, 49.00, 55.00, 43.65]
    for i, start in enumerate(np.arange(0.0, seconds, bar)):
        start_i = int(start * sr)
        count = min(int(bar * sr), n - start_i)
        local = np.arange(count, dtype=np.float64) / sr
        env = np.exp(-local * 1.7) * np.minimum(1.0, local * 12.0)
        music[start_i:start_i + count] += 0.035 * env * np.sin(2 * np.pi * bass[i % 4] * local)
    fade_in = min(int(0.8 * sr), n)
    fade_out = min(int(2.5 * sr), n)
    if fade_in: music[:fade_in] *= np.linspace(0, 1, fade_in)
    if fade_out: music[-fade_out:] *= np.linspace(1, 0, fade_out)
    peak = float(np.max(np.abs(music))) if n else 0.0
    if peak > 0.30: music *= 0.30 / peak
    stereo = np.column_stack((music, music * 0.985))
    pcm = np.clip(stereo * 32767, -32768, 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(sr); wf.writeframes(pcm.tobytes())


def create_card_video(card_png: Path, out_mp4: Path) -> None:
    run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-loop", "1", "-framerate", str(FPS),
        "-i", str(card_png), "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
        "-t", str(END_CARD_SECONDS), "-vf", f"fps={FPS},format=yuv420p", "-c:v", "libx264", "-preset", "medium",
        "-crf", "19", "-r", str(FPS), "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest",
        "-movflags", "+faststart", str(out_mp4),
    ])


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    timing = validate_inputs()
    rendered = []
    scene_paths = []
    for spec in SCENES:
        out = OUT_DIR / f"{spec['key']}-final.mp4"
        rendered.append(render_scene(spec, out))
        scene_paths.append(out)
    card_png = OUT_DIR / "noorani-class-ending-card.png"
    card_mp4 = OUT_DIR / "ending-card-3s.mp4"
    create_end_card(card_png)
    create_card_video(card_png, card_mp4)
    scene_paths.append(card_mp4)
    concat_list = OUT_DIR / "concat.txt"
    concat_list.write_text("".join(f"file '{p.resolve().as_posix()}'\n" for p in scene_paths), encoding="utf-8")
    silent_final = OUT_DIR / "episode-006-voice-and-card.mp4"
    run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list),
        "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", "-r", str(FPS),
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(silent_final),
    ])
    total_seconds = 50.0 + END_CARD_SECONDS
    music_wav = OUT_DIR / "original-background-music.wav"
    create_original_music(music_wav, total_seconds)
    final = OUT_DIR / "Noorani-Class-Episode-006-Final-53s.mp4"
    # Voice remains foreground. The original instrumental bed is automatically ducked under dialogue.
    mix = (
        "[1:a]volume=0.34[bg];"
        "[bg][0:a]sidechaincompress=threshold=0.018:ratio=7:attack=18:release=520[ducked];"
        "[0:a][ducked]amix=inputs=2:duration=first:dropout_transition=1,"
        "alimiter=limit=0.95,aresample=48000[a]"
    )
    run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(silent_final), "-i", str(music_wav),
        "-filter_complex", mix, "-map", "0:v:0", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
        "-ar", "48000", "-t", str(total_seconds), "-movflags", "+faststart", str(final),
    ])
    actual = probe_duration(final)
    if abs(actual - total_seconds) > 0.15:
        raise RuntimeError(f"Final duration {actual:.3f}s != expected {total_seconds:.3f}s")
    video_check = subprocess.run([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate",
        "-of", "json", str(final),
    ], check=True, text=True, capture_output=True)
    stream = json.loads(video_check.stdout)["streams"][0]
    if (stream.get("width"), stream.get("height"), stream.get("r_frame_rate")) != (1080, 1920, "24/1"):
        raise RuntimeError(f"Unexpected final video format: {stream}")
    manifest = {
        "episode": "006", "title": "والدین سے اچھا سلوک کیسے کریں؟",
        "voice_source": "Existing approved ElevenLabs scene recordings; no voice regeneration performed",
        "voice_timing_source": "episodes/episode-006/timing/voice_timing.json",
        "source_visual_audio": "Removed; replacement ElevenLabs audio only",
        "background_music": "Original procedurally generated instrumental; automatically ducked under dialogue",
        "ending_card": {"duration_seconds": END_CARD_SECONDS, "urdu_title": "نورانی کلاس", "tagline": "اچھی باتیں، پیاری باتیں"},
        "output": {"file": final.name, "duration_seconds": round(actual, 3), "resolution": "1080x1920", "fps": FPS},
        "scene_renders": rendered,
        "lip_sync_note": "This assembly step aligns the approved voice tracks to their recorded timeline; it does not alter or guarantee frame-accurate mouth animation in the source visuals.",
        "timing_manifest_status": timing.get("status"),
    }
    (OUT_DIR / "render-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
