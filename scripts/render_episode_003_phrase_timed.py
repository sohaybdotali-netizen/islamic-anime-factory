#!/usr/bin/env python3
"""Render Noorani Class Episode 003 using phrase-level Eleven v4 timestamps.

This script imports the existing renderer's caption, ambient-audio and scene
render functions. It does not change render_episode.py or Episodes 001/002.
Each scene is generated with the ElevenLabs timestamped Text-to-Dialogue API,
then phrase segments are fitted as one continuous performance into the visually
observed mouth-movement window. Character timings are mapped onto video time.
"""
from __future__ import annotations

import argparse
import base64
import json
import math
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from PIL import Image

# Running as `python scripts/render_episode_003_phrase_timed.py` puts `scripts`
# on sys.path, allowing reuse of the existing renderer helpers.
import render_episode as base

API_URL = "https://api.elevenlabs.io/v1/text-to-dialogue/with-timestamps"
FPS = base.FPS


def run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def get_duration(path: Path) -> float:
    return base.probe_duration(path)


def generate_timed_dialogue(phrases: list[str], voice_id: str, output_mp3: Path,
                            model_id: str, language_code: str,
                            output_format: str) -> dict[str, Any]:
    api_key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("ELEVENLABS_API_KEY is missing from GitHub Actions secrets.")
    if not phrases or any(not p.strip() for p in phrases):
        raise ValueError("Every phrase must contain non-empty Urdu text.")

    payload = {
        "inputs": [{"text": phrase, "voice_id": voice_id} for phrase in phrases],
        "model_id": model_id,
        "language_code": language_code,
        "apply_text_normalization": "auto"
    }
    query = urllib.parse.urlencode({"output_format": output_format})
    request = urllib.request.Request(
        f"{API_URL}?{query}",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"xi-api-key": api_key, "Content-Type": "application/json", "Accept": "application/json"},
        method="POST"
    )
    try:
        with urllib.request.urlopen(request, timeout=240) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:1500]
        raise RuntimeError(f"ElevenLabs timed dialogue API returned HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Could not reach ElevenLabs timed dialogue API: {exc.reason}") from exc

    audio_b64 = result.get("audio_base64")
    segments = result.get("voice_segments")
    alignment = result.get("alignment") or result.get("normalized_alignment")
    if not audio_b64 or not isinstance(segments, list) or not isinstance(alignment, dict):
        raise RuntimeError("ElevenLabs response did not contain audio_base64, voice_segments and alignment.")

    output_mp3.parent.mkdir(parents=True, exist_ok=True)
    try:
        output_mp3.write_bytes(base64.b64decode(audio_b64, validate=True))
    except Exception as exc:
        raise RuntimeError("Could not decode ElevenLabs audio_base64 response.") from exc
    if output_mp3.stat().st_size < 1000:
        raise RuntimeError("ElevenLabs returned an empty or unusually small audio file.")

    by_index: dict[int, dict[str, Any]] = {}
    for segment in segments:
        idx = int(segment.get("dialogue_input_index", -1))
        if idx in by_index:
            raise RuntimeError(f"Multiple timestamp segments returned for phrase input {idx}; manual review required.")
        by_index[idx] = segment
    expected = set(range(len(phrases)))
    if set(by_index) != expected:
        raise RuntimeError(f"Expected phrase timing indexes {sorted(expected)}, received {sorted(by_index)}.")

    chars = alignment.get("characters", [])
    starts = alignment.get("character_start_times_seconds", [])
    ends = alignment.get("character_end_times_seconds", [])
    if not (len(chars) == len(starts) == len(ends)):
        raise RuntimeError("ElevenLabs character-alignment arrays have inconsistent lengths.")
    return {"segments": by_index, "alignment": alignment, "audio_duration": get_duration(output_mp3)}


def atempo_chain(speed: float) -> str:
    """Create FFmpeg atempo chain; each filter factor must be in [0.5, 2.0]."""
    if speed <= 0:
        raise ValueError("Invalid audio speed factor.")
    factors: list[float] = []
    remainder = speed
    while remainder > 2.0:
        factors.append(2.0)
        remainder /= 2.0
    while remainder < 0.5:
        factors.append(0.5)
        remainder /= 0.5
    factors.append(remainder)
    return ",".join(f"atempo={f:.6f}" for f in factors)


def extract_and_fit_phrase(source_mp3: Path, segment: dict[str, Any],
                           target_duration: float, output_wav: Path,
                           max_rate_change: float = 0.24) -> float:
    start = float(segment["start_time_seconds"])
    end = float(segment["end_time_seconds"])
    source_duration = end - start
    if source_duration <= 0 or target_duration <= 0:
        raise RuntimeError("ElevenLabs returned a non-positive phrase duration.")
    speed = source_duration / target_duration
    low, high = 1.0 - max_rate_change, 1.0 + max_rate_change
    if not low <= speed <= high:
        raise RuntimeError(
            f"Phrase needs an excessive speed change ({speed:.3f}x; allowed {low:.2f}–{high:.2f}x). "
            "Review the phrase window or regenerate the voice; no distorted audio was rendered."
        )
    filters = (
        f"atrim=start={start:.6f}:end={end:.6f},asetpts=PTS-STARTPTS,"
        f"{atempo_chain(speed)},aresample=24000,"
        f"apad=pad_dur={target_duration:.6f},atrim=duration={target_duration:.6f},"
        f"afade=t=out:st={max(0.0, target_duration - 0.035):.6f}:d=0.035"
    )
    run([
        "ffmpeg", "-y", "-v", "error", "-i", str(source_mp3),
        "-af", filters, "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", str(output_wav)
    ])
    return speed


def build_aligned_scene_audio(source_mp3: Path, phrase_segments: list[dict[str, Any]],
                              phrase_texts: list[str], window: dict[str, float],
                              scene_duration: float, work_dir: Path,
                              scene_id: str, alignment: dict[str, Any]) -> tuple[Path, dict[str, Any]]:
    window_start = float(window["start"])
    window_end = float(window["end"])
    if not (0 <= window_start < window_end <= scene_duration):
        raise ValueError(f"Invalid speech window for {scene_id}: {window_start}–{window_end}s")

    phrase_pairs = sorted(
        zip(phrase_texts, phrase_segments),
        key=lambda pair: float(pair[1]["start_time_seconds"])
    )
    ordered_texts = [pair[0] for pair in phrase_pairs]
    ordered = [pair[1] for pair in phrase_pairs]
    source_start = min(float(s["start_time_seconds"]) for s in ordered)
    source_end = max(float(s["end_time_seconds"]) for s in ordered)
    source_span = source_end - source_start
    target_span = window_end - window_start
    scale = target_span / source_span
    speed = 1.0 / scale
    if not (0.76 <= speed <= 1.24):
        raise RuntimeError(
            f"{scene_id} overall voice needs {speed:.3f}x speed to fit its mouth animation. "
            "Adjust the speech window or voice delivery before rendering."
        )

    phrase_dir = work_dir / "phrases" / scene_id
    phrase_dir.mkdir(parents=True, exist_ok=True)
    phrase_files: list[Path] = []
    phrase_records: list[dict[str, Any]] = []
    for idx, (text, segment) in enumerate(zip(ordered_texts, ordered)):
        raw_start = float(segment["start_time_seconds"])
        raw_end = float(segment["end_time_seconds"])
        video_start = window_start + (raw_start - source_start) * scale
        video_end = window_start + (raw_end - source_start) * scale
        target_duration = video_end - video_start
        phrase_path = phrase_dir / f"phrase-{idx + 1:02d}.wav"
        local_speed = extract_and_fit_phrase(source_mp3, segment, target_duration, phrase_path)
        phrase_files.append(phrase_path)
        phrase_records.append({
            "phrase_index": idx,
            "text": text,
            "source_audio_start": round(raw_start, 4),
            "source_audio_end": round(raw_end, 4),
            "video_start": round(video_start, 4),
            "video_end": round(video_end, 4),
            "video_duration": round(target_duration, 4),
            "audio_speed_factor": round(local_speed, 4)
        })

    # Map every character-level alignment timestamp to the video timeline.
    mapped_chars: list[dict[str, Any]] = []
    chars = alignment.get("characters", [])
    starts = alignment.get("character_start_times_seconds", [])
    ends = alignment.get("character_end_times_seconds", [])
    for ch, st, en in zip(chars, starts, ends):
        stf, enf = float(st), float(en)
        if enf < source_start or stf > source_end:
            continue
        mapped_chars.append({
            "character": ch,
            "video_start": round(window_start + (stf - source_start) * scale, 4),
            "video_end": round(window_start + (enf - source_start) * scale, 4)
        })

    aligned_wav = work_dir / f"{scene_id}-phrase-aligned.wav"
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-t", f"{scene_duration:.4f}",
           "-i", "anullsrc=r=24000:cl=mono"]
    for file in phrase_files:
        cmd += ["-i", str(file)]

    filters: list[str] = []
    mix_labels = ["[0:a]"]
    for idx, record in enumerate(phrase_records, start=1):
        delay_ms = max(0, int(round(record["video_start"] * 1000)))
        label = f"[p{idx}]"
        filters.append(f"[{idx}:a]adelay={delay_ms}|{delay_ms}{label}")
        mix_labels.append(label)
    filter_complex = ";".join(filters) + ";" + "".join(mix_labels) + \
        f"amix=inputs={len(mix_labels)}:duration=first:normalize=0,atrim=duration={scene_duration:.4f}[out]"
    cmd += ["-filter_complex", filter_complex, "-map", "[out]", "-ar", "24000", "-ac", "1",
            "-c:a", "pcm_s16le", str(aligned_wav)]
    run(cmd)

    mapped_words: list[dict[str, Any]] = []
    current_word: list[dict[str, Any]] = []
    def flush_word() -> None:
        if not current_word:
            return
        mapped_words.append({
            "text": "".join(item["character"] for item in current_word),
            "video_start": round(min(item["video_start"] for item in current_word), 4),
            "video_end": round(max(item["video_end"] for item in current_word), 4)
        })
        current_word.clear()
    for item in mapped_chars:
        if item["character"].isspace():
            flush_word()
        else:
            current_word.append(item)
    flush_word()

    timing = {
        "scene_id": scene_id,
        "speech_window": {"start": window_start, "end": window_end},
        "source_speech_start": round(source_start, 4),
        "source_speech_end": round(source_end, 4),
        "global_time_scale": round(scale, 4),
        "overall_audio_speed_factor": round(speed, 4),
        "phrases": phrase_records,
        "word_alignment_video_time": mapped_words,
        "character_alignment_video_time": mapped_chars
    }
    return aligned_wav, timing


def main() -> int:
    parser = argparse.ArgumentParser(description="Render Episode 003 with phrase-level timed Eleven v4 dialogue.")
    parser.add_argument("--story", type=Path, default=Path("episodes/episode-003/story.json"))
    parser.add_argument("--timeline", type=Path, default=Path("episodes/episode-003/voice_timeline.json"))
    parser.add_argument("--output", type=Path, default=Path("output/episode-003/noorani-class-episode-003-timed.mp4"))
    args = parser.parse_args()

    story = json.loads(args.story.read_text(encoding="utf-8"))
    timeline = json.loads(args.timeline.read_text(encoding="utf-8"))
    if len(story.get("scenes", [])) != 4 or len(timeline.get("scenes", [])) != 4:
        raise RuntimeError("Episode 003 requires exactly four story scenes and four timing scenes.")
    if story.get("tts", {}).get("model_id") != "eleven_v4":
        raise RuntimeError("Episode 003 must retain Eleven v4.")

    episode_dir = args.story.resolve().parent
    out_dir = args.output.parent
    work_dir = out_dir / "episode-work-timed"
    work_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    font_path = base.find_urdu_font()
    segment_files: list[Path] = []
    scene_results: list[dict[str, Any]] = []
    detailed_timings: list[dict[str, Any]] = []
    ambient_offset = 0.0

    voices = story.get("voices", {})
    for idx, (scene, plan) in enumerate(zip(story["scenes"], timeline["scenes"]), start=1):
        scene_id = str(scene.get("id", f"scene-{idx:02d}"))
        if plan.get("id") != scene_id:
            raise RuntimeError(f"Scene order mismatch: story={scene_id}, timeline={plan.get('id')}")
        if plan.get("speaker") != scene.get("speaker"):
            raise RuntimeError(f"Speaker mismatch for {scene_id}.")
        phrase_texts = plan.get("phrases", [])
        if "".join(phrase_texts).replace(" ", "") != str(scene.get("text", "")).replace(" ", ""):
            raise RuntimeError(f"Phrase text does not exactly reconstruct the approved dialogue in {scene_id}.")
        voice_id = str(plan.get("voice_id", voices.get(scene.get("speaker"), ""))).strip()
        if not voice_id or voice_id != str(voices.get(scene.get("speaker"), "")):
            raise RuntimeError(f"Unapproved or missing voice ID for {scene_id}.")
        source_video = (episode_dir / str(plan["video"])).resolve()
        if not source_video.is_file():
            raise FileNotFoundError(f"Approved Flow clip missing: {source_video}")
        scene_duration = float(plan["scene_duration_seconds"])
        source_duration = get_duration(source_video)
        if source_duration > scene_duration + 0.12:
            raise RuntimeError(f"Scene {scene_id} source clip is longer than its approved target duration.")

        print(f"[timed-render] Generating phrase-timestamped Eleven v4 dialogue for {scene_id} ({plan['speaker']})")
        raw_mp3 = work_dir / "raw-audio" / f"{scene_id}-eleven-v4-timestamped.mp3"
        response = generate_timed_dialogue(
            phrase_texts, voice_id, raw_mp3,
            str(timeline.get("model_id", "eleven_v4")),
            str(timeline.get("language_code", "ur")),
            str(timeline.get("output_format", "mp3_44100_128"))
        )
        phrase_segments = [response["segments"][i] for i in range(len(phrase_texts))]
        aligned_voice, timing = build_aligned_scene_audio(
            raw_mp3, phrase_segments, phrase_texts, plan["speech_window"],
            scene_duration, work_dir, scene_id, response["alignment"]
        )
        timing["voice_direction"] = plan.get("voice_direction", "")
        detailed_timings.append(timing)

        caption_path = work_dir / "captions" / f"{scene_id}.png"
        if scene.get("caption", True):
            base.make_caption_png(scene, caption_path, font_path)
        else:
            Image.new("RGBA", (base.WIDTH, base.HEIGHT), (0, 0, 0, 0)).save(caption_path)
        background_path = work_dir / "ambient" / f"{scene_id}.wav"
        base.create_ambient_wav(background_path, scene_duration, ambient_offset)
        segment_path = work_dir / f"{scene_id}.mp4"
        base.render_scene(scene, source_video, caption_path, aligned_voice,
                          background_path, scene_duration, segment_path)
        segment_files.append(segment_path)
        ambient_offset += scene_duration
        scene_results.append({
            "id": scene_id,
            "speaker": scene["speaker"],
            "video": plan["video"],
            "voice_id": voice_id,
            "tts_model": timeline.get("model_id", "eleven_v4"),
            "duration_seconds": round(scene_duration, 3),
            "caption": bool(scene.get("caption", True)),
            "voice_status": "generated_with_phrase_timestamps"
        })
        print(f"[timed-render] Rendered {scene_id}: {scene_duration:.2f}s; phrase timing saved.")

    concat_file = work_dir / "concat.txt"
    concat_file.write_text("\n".join(f"file '{p.resolve().as_posix()}'" for p in segment_files), encoding="utf-8")
    base.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(concat_file),
              "-c", "copy", "-movflags", "+faststart", str(args.output)])

    metadata_path = args.output.with_suffix(".metadata.json")
    metadata = {
        "title": story.get("title"),
        "resolution": f"{base.WIDTH}x{base.HEIGHT}",
        "fps": FPS,
        "duration_seconds": round(get_duration(args.output), 3),
        "tts_provider": "ElevenLabs Text-to-Dialogue with timestamps",
        "tts_model": "eleven_v4",
        "language_code": "ur",
        "speech_loudness_target": "-19 LUFS, -2 dBTP",
        "background_audio": "original soft ambient bed; no vocals or percussion; 5.5% gain under speech",
        "scenes": scene_results
    }
    metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "voice_timing.json").write_text(json.dumps({
        "episode": "003", "timing_method": "ElevenLabs phrase-level voice_segments + character alignment",
        "scenes": detailed_timings
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    # Preserve the existing 286 overlay implementation and position calculation.
    graphic = episode_dir / "assets" / "number-286-overlay.png"
    add_graphic_script = Path("scripts/add_episode_003_graphic.py")
    if not add_graphic_script.is_file() or not graphic.is_file():
        raise FileNotFoundError("Episode 003 number-286 overlay script or image is missing.")
    base.run([sys.executable, str(add_graphic_script), "--video", str(args.output),
              "--metadata", str(metadata_path), "--graphic", str(graphic)])

    # Create contact sheet using the same approach as the existing renderer.
    thumbs: list[Image.Image] = []
    for idx, seg in enumerate(segment_files, start=1):
        thumb = work_dir / f"thumb-{idx:02d}.jpg"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", "1", "-i", str(seg),
                        "-frames:v", "1", str(thumb)], check=False,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if thumb.is_file():
            with Image.open(thumb) as im:
                thumbs.append(im.convert("RGB").resize((270, 480), Image.Resampling.LANCZOS))
    if thumbs:
        sheet = Image.new("RGB", (270 * len(thumbs), 480), (10, 25, 22))
        for i, thumb in enumerate(thumbs):
            sheet.paste(thumb, (270 * i, 0))
        sheet.save(out_dir / "storyboard-contact-sheet.jpg", quality=90)

    print(f"[timed-render] SUCCESS: {args.output}")
    print(f"[timed-render] Duration: {metadata['duration_seconds']:.2f}s")
    print(f"[timed-render] Phrase timing: {out_dir / 'voice_timing.json'}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"[timed-render] ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
