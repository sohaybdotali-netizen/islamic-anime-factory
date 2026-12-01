#!/usr/bin/env python3
"""Render Flow MP4 scenes with Urdu captions and ElevenLabs Eleven v4 dialogue audio."""
from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any
from array import array
import wave

from PIL import Image, ImageDraw, ImageFont, features

FPS = 24
WIDTH, HEIGHT = 1080, 1920
ELEVENLABS_DIALOGUE_URL = "https://api.elevenlabs.io/v1/text-to-dialogue?output_format=mp3_44100_128"


def run(cmd: list[str], *, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=check, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def probe_duration(path: Path) -> float:
    result = run([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path)
    ])
    try:
        value = float(result.stdout.strip())
    except ValueError as exc:
        raise RuntimeError(f"Could not read duration for {path}") from exc
    if value <= 0:
        raise RuntimeError(f"Invalid media duration for {path}: {value}")
    return value


def find_urdu_font() -> str | None:
    candidates = [
        os.environ.get("IAF_URDU_FONT", ""),
        "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoNaskhArabicUI-Regular.ttf",
    ]
    return next((candidate for candidate in candidates if candidate and Path(candidate).is_file()), None)


def load_urdu_font(size: int, font_path: str | None) -> ImageFont.ImageFont:
    if font_path:
        try:
            layout = ImageFont.Layout.RAQM if features.check("raqm") else ImageFont.Layout.BASIC
            return ImageFont.truetype(font_path, size=size, layout_engine=layout)
        except Exception:
            pass
    return ImageFont.load_default()


def text_width(font: ImageFont.ImageFont, value: str) -> float:
    try:
        return float(font.getlength(value, direction="rtl", language="ur"))
    except Exception:
        return float(font.getlength(value))


def wrap_urdu(text: str, font: ImageFont.ImageFont, max_width: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    line = ""
    for word in words:
        candidate = word if not line else f"{line} {word}"
        if line and text_width(font, candidate) > max_width:
            lines.append(line)
            line = word
        else:
            line = candidate
    if line:
        lines.append(line)
    return lines or [""]


def draw_urdu(draw: ImageDraw.ImageDraw, xy: tuple[int, int], text: str,
              font: ImageFont.ImageFont, fill: str, anchor: str = "mm") -> None:
    kwargs = {"font": font, "fill": fill, "anchor": anchor}
    if features.check("raqm"):
        draw.text(xy, text, direction="rtl", language="ur", **kwargs)
    else:
        draw.text(xy, text, **kwargs)


def make_caption_png(scene: dict[str, Any], path: Path, font_path: str | None) -> None:
    image = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image, "RGBA")
    speaker = str(scene.get("speaker", "teacher"))
    label = {"teacher": "استاد", "student": "طالب علم", "silent": "سوچنے کا وقت"}.get(speaker, "استاد")
    caption_text = str(scene.get("text", "")).strip()

    draw.rounded_rectangle((54, 1485, 1026, 1855), radius=42,
                           fill=(5, 25, 22, 225), outline=(224, 190, 118, 255), width=5)
    label_font = load_urdu_font(46, font_path)
    caption_font = load_urdu_font(58, font_path)
    draw.rounded_rectangle((390, 1440, 690, 1518), radius=30,
                           fill=(224, 190, 118, 255), outline=(255, 238, 190, 255), width=3)
    draw_urdu(draw, (540, 1478), label, label_font, "#173d32")

    lines = wrap_urdu(caption_text, caption_font, 850)
    if len(lines) > 3:
        caption_font = load_urdu_font(49, font_path)
        lines = wrap_urdu(caption_text, caption_font, 850)
    if len(lines) > 4:
        caption_font = load_urdu_font(43, font_path)
        lines = wrap_urdu(caption_text, caption_font, 850)
    line_height = 76 if getattr(caption_font, "size", 58) >= 58 else 65
    start_y = 1670 - ((len(lines) - 1) * line_height // 2)
    for index, line in enumerate(lines[:4]):
        draw_urdu(draw, (540, start_y + index * line_height), line, caption_font, "#fff8e8")

    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path)


def create_elevenlabs_tts(text: str, voice_id: str, output: Path) -> None:
    """Create one Urdu utterance through Eleven v4 Text-to-Dialogue API."""
    api_key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("ELEVENLABS_API_KEY is missing. Add it under GitHub Settings > Secrets and variables > Actions.")
    if not voice_id:
        raise RuntimeError("A voice ID is missing for this speaker in story.json.")
    if len(text) > 2000:
        raise RuntimeError("This scene exceeds the 2,000-character Text-to-Dialogue request guidance. Split the scene into shorter parts.")

    payload = {
        "inputs": [{"text": text, "voice_id": voice_id}],
        "model_id": "eleven_v4",
        "language_code": "ur",
        "apply_text_normalization": "auto",
    }
    request = urllib.request.Request(
        ELEVENLABS_DIALOGUE_URL,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "xi-api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "audio/mpeg",
        },
        method="POST",
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            audio_bytes = response.read()
            content_type = response.headers.get("Content-Type", "")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:1200]
        # Do not print request headers or the API key.
        raise RuntimeError(f"ElevenLabs API returned HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Could not reach ElevenLabs API: {exc.reason}") from exc

    if not audio_bytes or len(audio_bytes) < 1000:
        raise RuntimeError(f"ElevenLabs returned an empty or unusually small audio response (Content-Type: {content_type}).")
    if "json" in content_type.lower():
        raise RuntimeError("ElevenLabs returned JSON instead of audio. Check the API response and voice permissions.")
    output.write_bytes(audio_bytes)


def create_ambient_wav(path: Path, duration: float, start_seconds: float = 0.0) -> None:
    """Create an original, soft ambient bed: warm sustained tones and sparse gentle plucks."""
    sample_rate = 24000
    frame_count = max(1, int(math.ceil(duration * sample_rate)))
    melody = (220.00, 261.63, 293.66, 329.63, 293.66, 261.63, 246.94, 220.00)
    samples = array("h")

    for index in range(frame_count):
        t = start_seconds + (index / sample_rate)
        note_step = int(t // 2.8)
        note_position = t - (note_step * 2.8)
        frequency = melody[note_step % len(melody)]

        # A very soft, slowly moving pad plus a rounded plucked tone; no beat or percussion.
        pad = (
            0.34 * math.sin(2.0 * math.pi * 110.00 * t)
            + 0.20 * math.sin(2.0 * math.pi * 164.81 * t)
            + 0.12 * math.sin(2.0 * math.pi * 220.00 * t)
        )
        attack = min(1.0, note_position / 0.045)
        decay = math.exp(-note_position / 1.05)
        envelope = attack * decay
        pluck = envelope * (
            0.48 * math.sin(2.0 * math.pi * frequency * t)
            + 0.13 * math.sin(2.0 * math.pi * frequency * 2.0 * t)
            + 0.035 * math.sin(2.0 * math.pi * frequency * 3.0 * t)
        )
        slow_breath = 0.90 + 0.10 * math.sin(2.0 * math.pi * 0.075 * t)
        value = (0.36 * pad + 0.52 * pluck) * slow_breath
        value = max(-0.85, min(0.85, value))
        samples.append(int(value * 32767))

    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(samples.tobytes())


def render_scene(scene: dict[str, Any], source_video: Path, caption_png: Path,
                 voice_mp3: Path | None, background_wav: Path,
                 target_duration: float, output: Path) -> None:
    source_duration = probe_duration(source_video)
    extension = max(0.0, target_duration - source_duration)
    video_filter = (
        f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,"
        f"crop={WIDTH}:{HEIGHT},setsar=1,fps={FPS},"
        f"tpad=stop_mode=clone:stop_duration={extension:.3f},format=yuv420p"
    )
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(source_video),
           "-loop", "1", "-framerate", str(FPS), "-i", str(caption_png)]
    if voice_mp3 is not None:
        cmd += ["-i", str(voice_mp3)]
    else:
        cmd += ["-f", "lavfi", "-t", f"{target_duration:.3f}", "-i", "anullsrc=r=24000:cl=mono"]
    cmd += ["-i", str(background_wav)]

    # The bed is mixed at 5.5% under speech. Speech segments are then balanced
    # individually so the teacher and student remain at a consistent loudness.
    music_gain = "0.055" if voice_mp3 is not None else "0.10"
    audio_loudness = ",loudnorm=I=-19:TP=-2:LRA=7" if voice_mp3 is not None else ""
    audio_filter = (
        f"[2:a]apad,atrim=duration={target_duration:.3f}[voice];"
        f"[3:a]volume={music_gain},atrim=duration={target_duration:.3f}[music];"
        f"[voice][music]amix=inputs=2:duration=first:dropout_transition=0:normalize=0"
        f"{audio_loudness}[a]"
    )
    cmd += [
        "-filter_complex",
        f"[0:v]{video_filter}[base];"
        f"[1:v]format=rgba[cap];"
        f"[base][cap]overlay=0:0:eof_action=repeat:shortest=0[v];"
        f"{audio_filter}",
        "-map", "[v]", "-map", "[a]",
        "-t", f"{target_duration:.3f}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
        "-r", str(FPS), "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", "-ar", "24000", "-ac", "1",
        "-movflags", "+faststart", str(output)
    ]
    run(cmd)




def render_episode(story_path: Path, output_path: Path, enable_tts: bool = True) -> dict[str, Any]:
    story = json.loads(story_path.read_text(encoding="utf-8"))
    scenes = story.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        raise ValueError("story.json must contain a non-empty scenes array")

    episode_dir = story_path.resolve().parent
    work_dir = output_path.parent / "episode-work"
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    font_path = find_urdu_font()
    if not font_path:
        print("[episode] WARNING: Noto Arabic/Urdu font not found; captions may not shape correctly")

    voices = story.get("voices", {})
    model_id = str(story.get("tts", {}).get("model_id", "eleven_v4"))
    if model_id != "eleven_v4":
        raise ValueError("This renderer is configured for Eleven v4; story.json tts.model_id must be 'eleven_v4'.")

    segment_files: list[Path] = []
    scene_results: list[dict[str, Any]] = []
    ambient_offset = 0.0

    for index, scene in enumerate(scenes, start=1):
        relative_video = scene.get("video")
        if not relative_video:
            raise ValueError(f"Scene {index} has no 'video' path")
        source_video = (episode_dir / str(relative_video)).resolve()
        if not source_video.is_file():
            raise FileNotFoundError(f"Scene {index} video not found: {source_video}")

        planned_duration = float(scene.get("durationInSeconds", 0) or 0)
        if planned_duration <= 0:
            planned_duration = probe_duration(source_video)

        speaker = str(scene.get("speaker", "teacher"))
        spoken_text = str(scene.get("ttsText") or scene.get("text") or "").strip()
        voice_id = str(scene.get("voice_id") or voices.get(speaker) or "").strip()
        voice_path: Path | None = None
        voice_status = "disabled"

        if enable_tts and speaker != "silent" and spoken_text:
            if not voice_id:
                raise ValueError(f"No ElevenLabs voice ID configured for speaker '{speaker}'.")
            candidate = work_dir / "audio" / f"scene-{index:02d}.mp3"
            print(f"[episode] Generating Eleven v4 audio for scene {index} ({speaker})")
            create_elevenlabs_tts(spoken_text, voice_id, candidate)
            voice_path = candidate
            voice_status = "generated"

        source_duration = probe_duration(source_video)
        tts_duration = probe_duration(voice_path) if voice_path else 0.0
        target_duration = max(planned_duration, source_duration, tts_duration + (0.25 if tts_duration else 0.0))
        target_duration = math.ceil(target_duration * FPS) / FPS

        caption_path = work_dir / "captions" / f"scene-{index:02d}.png"
        if scene.get("caption", True):
            make_caption_png(scene, caption_path, font_path)
        else:
            Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0)).save(caption_path)

        background_path = work_dir / "audio" / f"background-{index:02d}.wav"
        create_ambient_wav(background_path, target_duration, ambient_offset)
        segment = work_dir / f"segment-{index:02d}.mp4"
        render_scene(scene, source_video, caption_path, voice_path, background_path, target_duration, segment)
        ambient_offset += target_duration
        segment_files.append(segment)
        scene_results.append({
            "id": scene.get("id", f"scene-{index:02d}"),
            "video": str(relative_video),
            "speaker": speaker,
            "voice_id": voice_id if voice_status == "generated" else None,
            "tts_model": model_id if voice_status == "generated" else None,
            "voice_status": voice_status,
            "duration_seconds": round(target_duration, 3),
            "caption": bool(scene.get("caption", True)),
        })
        print(f"[episode] Rendered scene {index}/{len(scenes)}: {target_duration:.2f}s ({voice_status})")

    concat_list = work_dir / "concat.txt"
    concat_list.write_text("\n".join(f"file '{p.resolve().as_posix()}'" for p in segment_files), encoding="utf-8")
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(concat_list),
         "-c", "copy", "-movflags", "+faststart", str(output_path)])

    metadata = {
        "title": story.get("title", "Islamic Anime Episode"),
        "source_story": str(story_path),
        "output": str(output_path),
        "resolution": f"{WIDTH}x{HEIGHT}",
        "fps": FPS,
        "duration_seconds": round(probe_duration(output_path), 3),
        "scenes": scene_results,
        "tts_provider": "ElevenLabs Text-to-Dialogue API",
        "tts_model": model_id,
        "language_code": "ur",
        "background_audio": "original soft ambient instrumental, no vocals or percussion; 5.5% gain under speech",
        "speech_loudness_target": "-19 LUFS, -2 dBTP",
    }
    metadata_path = output_path.with_suffix(".metadata.json")
    metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")

    thumbs: list[Image.Image] = []
    for index, segment in enumerate(segment_files, start=1):
        thumb_path = work_dir / f"thumb-{index:02d}.jpg"
        run(["ffmpeg", "-y", "-v", "error", "-ss", "1", "-i", str(segment), "-frames:v", "1", str(thumb_path)], check=False)
        if thumb_path.exists():
            with Image.open(thumb_path) as im:
                thumbs.append(im.convert("RGB").resize((270, 480), Image.Resampling.LANCZOS))
    if thumbs:
        sheet = Image.new("RGB", (270 * len(thumbs), 480), (10, 25, 22))
        for i, thumb in enumerate(thumbs):
            sheet.paste(thumb, (270 * i, 0))
        sheet.save(output_path.with_name("storyboard-contact-sheet.jpg"), quality=90)

    print(f"[episode] SUCCESS: {output_path}")
    print(f"[episode] Duration: {metadata['duration_seconds']:.2f}s")
    print(f"[episode] TTS provider/model: ElevenLabs / {model_id}")
    print(f"[episode] Metadata: {metadata_path}")
    return metadata


def main() -> int:
    parser = argparse.ArgumentParser(description="Render Flow scenes with ElevenLabs Eleven v4 Urdu dialogue")
    parser.add_argument("--story", default="episodes/episode-001/story.json", help="Path to episode story.json")
    parser.add_argument("--output", default="output/episode-001/islamic-anime-episode-001.mp4", help="Final MP4 output path")
    parser.add_argument("--no-tts", action="store_true", help="Render captions and Flow clips without voiceover")
    args = parser.parse_args()
    try:
        render_episode(Path(args.story), Path(args.output), enable_tts=not args.no_tts)
        return 0
    except Exception as exc:
        print(f"[episode] ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
