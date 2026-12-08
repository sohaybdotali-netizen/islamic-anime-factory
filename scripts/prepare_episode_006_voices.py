#!/usr/bin/env python3
"""Generate Episode 006 voices first, retaining ElevenLabs character timestamps.

No video is rendered here. This creates one timestamped dialogue MP3 per scene,
plus phrase/word/character timings for subsequent Flow prompt and lip-sync work.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

API_URL = "https://api.elevenlabs.io/v1/text-to-dialogue/with-timestamps"


def run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, check=True, capture_output=True, text=True)


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def media_duration(path: Path) -> float:
    if not shutil.which("ffprobe"):
        raise RuntimeError("ffprobe is required. GitHub Actions installs it with FFmpeg.")
    result = run([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path)
    ])
    try:
        duration = float(result.stdout.strip())
    except ValueError as exc:
        raise RuntimeError(f"Could not read audio duration: {path.name}") from exc
    if duration <= 0:
        raise RuntimeError(f"Invalid audio duration for {path.name}: {duration}")
    return duration


def validate(story: dict[str, Any], voice_script: dict[str, Any], require_api_key: bool = True) -> None:
    if story.get("episode") != "006" or voice_script.get("episode") != "006":
        raise RuntimeError("This voice workflow is reserved for Episode 006.")
    if story.get("status") != "approved_locked_script":
        raise RuntimeError("Episode 006 story is not marked as the approved locked script.")
    if story.get("tts", {}).get("model_id") != "eleven_v4":
        raise RuntimeError("Episode 006 must use the approved eleven_v4 model.")
    if voice_script.get("model_id") != "eleven_v4" or voice_script.get("language_code") != "ur":
        raise RuntimeError("Voice script model/language does not match Episode 006 settings.")

    recordings = voice_script.get("recordings", [])
    by_id = {item["id"]: item for item in recordings}
    if len(by_id) != len(recordings):
        raise RuntimeError("Voice recording IDs must be unique.")
    expected_voice = {
        "ammi": story["characters"]["ammi"]["voice_id"],
        "abu": story["characters"]["abu"]["voice_id"],
        "mohammad_ali": story["characters"]["mohammad_ali"]["voice_id"],
    }
    story_scenes = story.get("scenes", [])
    script_scenes = voice_script.get("scenes", [])
    if [s["id"] for s in story_scenes] != [s["id"] for s in script_scenes]:
        raise RuntimeError("Story and voice-script scene order does not match.")

    seen: list[str] = []
    for scene, script_scene in zip(story_scenes, script_scenes):
        if scene.get("recording_ids") != script_scene.get("recording_ids"):
            raise RuntimeError(f"Recording assignment mismatch in {scene['id']}.")
        for recording_id in script_scene["recording_ids"]:
            if recording_id not in by_id:
                raise RuntimeError(f"Missing recording {recording_id}.")
            recording = by_id[recording_id]
            if recording.get("scene_id") != scene["id"]:
                raise RuntimeError(f"{recording_id} is assigned to the wrong scene.")
            character = recording.get("character")
            if character not in expected_voice:
                raise RuntimeError(f"Unknown character role for {recording_id}: {character}")
            if recording.get("voice_id") != expected_voice[character]:
                raise RuntimeError(f"Voice ID mismatch for {recording_id}; refusing to substitute voices.")
            text = recording.get("text", "")
            phrases = recording.get("phrases", [])
            if not text.strip() or not phrases:
                raise RuntimeError(f"{recording_id} has no text or phrase breakdown.")
            joined_phrases = "\n".join(p["text"] for p in phrases) if recording_id == "SONG-01" else " ".join(p["text"] for p in phrases)
            if " ".join(joined_phrases.split()) != " ".join(text.split()):
                raise RuntimeError(f"Phrase breakdown does not reconstruct exact approved text for {recording_id}.")
            seen.append(recording_id)

    if len(seen) != len(set(seen)) or set(seen) != set(by_id):
        raise RuntimeError("Every voice recording must be referenced exactly once in scene order.")
    if require_api_key and not os.environ.get("ELEVENLABS_API_KEY", "").strip():
        raise RuntimeError("ELEVENLABS_API_KEY is missing from GitHub Actions secrets.")
    print(f"[episode006] VALIDATION PASSED: {len(recordings)} recordings across {len(story_scenes)} scenes.")


def validate_response(data: dict[str, Any], expected_count: int) -> dict[str, Any]:
    if not data.get("audio_base64"):
        raise RuntimeError("ElevenLabs response did not include audio_base64.")
    segments = data.get("voice_segments")
    if not isinstance(segments, list):
        raise RuntimeError("ElevenLabs response did not include voice_segments.")
    indices = [int(s.get("dialogue_input_index", -1)) for s in segments]
    if sorted(indices) != list(range(expected_count)):
        raise RuntimeError(f"Unexpected voice segment indexes: {indices}")
    alignment = data.get("alignment") or data.get("normalized_alignment")
    if not isinstance(alignment, dict):
        raise RuntimeError("ElevenLabs response did not include character alignment.")
    chars = alignment.get("characters", [])
    starts = alignment.get("character_start_times_seconds", [])
    ends = alignment.get("character_end_times_seconds", [])
    if not (len(chars) == len(starts) == len(ends)) or not chars:
        raise RuntimeError("ElevenLabs character alignment arrays are missing or inconsistent.")
    return alignment


def generate_scene_audio(
    inputs: list[dict[str, str]], output: Path, cache_path: Path,
    model_id: str, language_code: str, output_format: str, force: bool,
) -> tuple[dict[str, Any], bool]:
    payload = {
        "inputs": inputs,
        "model_id": model_id,
        "language_code": language_code,
        "apply_text_normalization": "auto",
    }
    request_hash = hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()

    if not force and output.is_file() and cache_path.is_file():
        try:
            cached = load_json(cache_path)
            if cached.get("request_hash") == request_hash and output.stat().st_size > 1000:
                data = {
                    "voice_segments": cached["voice_segments"],
                    "alignment": cached["alignment"],
                    "normalized_alignment": cached.get("normalized_alignment"),
                }
                validate_response({"audio_base64": "cached", **data}, len(inputs))
                print(f"[episode006] Reusing cached voice audio: {output.name}")
                return data, True
        except Exception as exc:
            print(f"[episode006] Cached response invalid for {output.name}; regenerating: {exc}")

    api_key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("ELEVENLABS_API_KEY is missing from GitHub Actions secrets.")
    url = API_URL + "?" + urllib.parse.urlencode({"output_format": output_format})
    request = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"xi-api-key": api_key, "Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=240) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:1600]
        raise RuntimeError(f"ElevenLabs HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Could not reach ElevenLabs: {exc.reason}") from exc

    alignment = validate_response(data, len(inputs))
    audio = base64.b64decode(data["audio_base64"], validate=True)
    if len(audio) < 1000:
        raise RuntimeError(f"ElevenLabs returned unusually small audio for {output.name}.")
    output.parent.mkdir(parents=True, exist_ok=True)
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(audio)
    cache_path.write_text(json.dumps({
        "request_hash": request_hash,
        "inputs": inputs,
        "voice_segments": data["voice_segments"],
        "alignment": alignment,
        "normalized_alignment": data.get("normalized_alignment"),
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"voice_segments": data["voice_segments"], "alignment": alignment}, False


def segment_for_input(segments: list[dict[str, Any]], index: int) -> dict[str, Any]:
    matches = [item for item in segments if int(item.get("dialogue_input_index", -1)) == index]
    if len(matches) != 1:
        raise RuntimeError(f"Expected one timestamp segment for input {index}; found {len(matches)}.")
    return matches[0]


def locate_text_span(characters: list[str], start: int, end: int, target: str) -> tuple[int, int] | None:
    local = characters[start:end]
    joined = "".join(local)
    pos = joined.find(target)
    if pos >= 0:
        return start + pos, start + pos + len(target)
    compact_chars: list[str] = []
    source_map: list[int] = []
    for index, char in enumerate(local):
        if not str(char).isspace():
            compact_chars.append(char)
            source_map.append(start + index)
    compact_target = "".join(ch for ch in target if not ch.isspace())
    pos = "".join(compact_chars).find(compact_target)
    if pos < 0 or not compact_target:
        return None
    return source_map[pos], source_map[pos + len(compact_target) - 1] + 1


def words_in_span(alignment: dict[str, Any], span: tuple[int, int]) -> list[dict[str, Any]]:
    chars = alignment["characters"]
    starts = alignment["character_start_times_seconds"]
    ends = alignment["character_end_times_seconds"]
    words: list[dict[str, Any]] = []
    buffer: list[int] = []

    def flush() -> None:
        if buffer:
            indexes = list(buffer)
            words.append({
                "text": "".join(chars[i] for i in indexes),
                "start_seconds": round(min(float(starts[i]) for i in indexes), 4),
                "end_seconds": round(max(float(ends[i]) for i in indexes), 4),
            })
            buffer.clear()

    for i in range(span[0], span[1]):
        if str(chars[i]).isspace():
            flush()
        else:
            buffer.append(i)
    flush()
    return words


def timestamps_for_recording(recording: dict[str, Any], segment: dict[str, Any], alignment: dict[str, Any]) -> dict[str, Any]:
    seg_start = float(segment["start_time_seconds"])
    seg_end = float(segment["end_time_seconds"])
    char_start = int(segment.get("character_start_index", 0))
    char_end = int(segment.get("character_end_index", len(alignment["characters"])))
    phrases: list[dict[str, Any]] = []
    for phrase in recording["phrases"]:
        span = locate_text_span(alignment["characters"], char_start, char_end, phrase["text"])
        if span is None:
            phrases.append({"id": phrase["id"], "text": phrase["text"], "start_seconds": round(seg_start, 4),
                            "end_seconds": round(seg_end, 4), "alignment_status": "phrase_text_not_found_in_character_alignment", "words": []})
            continue
        starts = alignment["character_start_times_seconds"]
        ends = alignment["character_end_times_seconds"]
        phrases.append({
            "id": phrase["id"], "text": phrase["text"],
            "start_seconds": round(min(float(starts[i]) for i in range(span[0], span[1])), 4),
            "end_seconds": round(max(float(ends[i]) for i in range(span[0], span[1])), 4),
            "alignment_status": "character_aligned", "words": words_in_span(alignment, span),
        })
    aligned = sum(1 for item in phrases if item["alignment_status"] == "character_aligned")
    return {
        "recording_id": recording["id"], "character": recording["character"], "voice_id": recording["voice_id"],
        "voice_direction": recording.get("voice_direction", ""), "text": recording["text"],
        "segment_start_seconds": round(seg_start, 4), "segment_end_seconds": round(seg_end, 4),
        "speech_duration_seconds": round(seg_end - seg_start, 4),
        "phrase_alignment": f"{aligned}/{len(phrases)}", "phrases": phrases,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate timestamped voice assets for Noorani Class Episode 006.")
    parser.add_argument("--story", type=Path, default=Path("episodes/episode-006/story.json"))
    parser.add_argument("--voice-script", type=Path, default=Path("episodes/episode-006/voice_script.json"))
    parser.add_argument("--output-dir", type=Path, default=Path("output/episode-006"))
    parser.add_argument("--force", action="store_true", help="Ignore cached audio and regenerate all scene audio.")
    parser.add_argument("--validate-only", action="store_true")
    args = parser.parse_args()

    story = load_json(args.story)
    voice_script = load_json(args.voice_script)
    validate(story, voice_script, require_api_key=not args.validate_only)
    if args.validate_only:
        return 0

    output_dir = args.output_dir
    raw_dir = output_dir / "voice-assets" / "raw-scenes"
    cache_dir = output_dir / "voice-assets" / "cache"
    timing_dir = output_dir / "voice-assets" / "timing"
    for folder in (raw_dir, cache_dir, timing_dir):
        folder.mkdir(parents=True, exist_ok=True)

    recordings = {item["id"]: item for item in voice_script["recordings"]}
    results: list[dict[str, Any]] = []
    cached_count = generated_count = 0

    for scene, script_scene in zip(story["scenes"], voice_script["scenes"]):
        scene_id = scene["id"]
        selected = [recordings[item_id] for item_id in script_scene["recording_ids"]]
        inputs = [{"text": item["tts_text"], "voice_id": item["voice_id"]} for item in selected]
        audio_path = raw_dir / f"{scene_id}.mp3"
        cache_path = cache_dir / f"{scene_id}.response.json"
        data, cached = generate_scene_audio(
            inputs, audio_path, cache_path, story["tts"]["model_id"],
            story["tts"]["language_code"], story["tts"]["output_format"], args.force,
        )
        cached_count += int(cached)
        generated_count += int(not cached)
        alignment = data["alignment"]
        line_results = []
        for input_index, recording in enumerate(selected):
            segment = segment_for_input(data["voice_segments"], input_index)
            line_results.append(timestamps_for_recording(recording, segment, alignment))
        duration = media_duration(audio_path)
        results.append({
            "scene_id": scene_id, "title": scene["title"], "visual_brief": scene["visual_brief"],
            "audio_file": audio_path.as_posix(), "audio_duration_seconds": round(duration, 4),
            "recordings": line_results, "voice_generation_cached": cached,
        })
        detail = {"scene_id": scene_id, "audio_duration_seconds": round(duration, 4),
                  "inputs": inputs, "voice_segments": data["voice_segments"], "alignment": alignment}
        (timing_dir / f"{scene_id}.timing.json").write_text(json.dumps(detail, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[episode006] {scene_id}: {duration:.2f}s; {len(line_results)} recording(s); cached={cached}", flush=True)

    lead = float(story["timing_settings"]["scene_lead_in_seconds"])
    tail = float(story["timing_settings"]["scene_tail_seconds"])
    gap = float(story["timing_settings"]["inter_scene_gap_seconds"])
    end_hold = float(story["timing_settings"]["end_card_hold_seconds"])
    target = float(story["target_duration_seconds"])
    max_clip = float(story["timing_settings"]["max_flow_clip_seconds"])
    scene_specs = {scene["id"]: scene for scene in story["scenes"]}
    cursor = 0.0

    for index, scene_result in enumerate(results):
        scene_id = scene_result["scene_id"]
        scene_spec = scene_specs[scene_id]
        scene_result["scene_lead_in_seconds"] = lead
        scene_result["scene_tail_seconds"] = tail
        is_last_scene = index == len(results) - 1
        required_end_card_hold = end_hold if is_last_scene else 0.0
        minimum_duration = (
            lead + scene_result["audio_duration_seconds"] + tail + required_end_card_hold
        )
        clip_duration = float(scene_spec.get("planned_duration_seconds", 0.0))
        if clip_duration <= 0:
            raise RuntimeError(f"Missing approved planned duration for {scene_id}.")
        if clip_duration + 1e-6 < minimum_duration:
            raise RuntimeError(
                f"Approved scene {scene_id} is {clip_duration:.2f}s, but measured audio "
                f"plus required lead/tail/end-card hold needs {minimum_duration:.2f}s. "
                "Do not cut or speed up speech; revise the locked scene allocation."
            )

        scene_result["scene_duration_seconds"] = round(clip_duration, 4)
        scene_result["planned_scene_duration_seconds"] = round(clip_duration, 4)
        scene_result["required_end_card_hold_seconds"] = round(required_end_card_hold, 4)
        scene_result["additional_silent_hold_seconds"] = round(
            clip_duration - minimum_duration, 4
        )
        scene_result["episode_start_seconds"] = round(cursor, 4)

        for recording in scene_result["recordings"]:
            recording["scene_video_start_seconds"] = round(
                lead + recording["segment_start_seconds"], 4
            )
            recording["scene_video_end_seconds"] = round(
                lead + recording["segment_end_seconds"], 4
            )
            recording["episode_start_seconds"] = round(
                cursor + recording["scene_video_start_seconds"], 4
            )
            recording["episode_end_seconds"] = round(
                cursor + recording["scene_video_end_seconds"], 4
            )
            for phrase in recording["phrases"]:
                phrase["scene_video_start_seconds"] = round(
                    lead + phrase["start_seconds"], 4
                )
                phrase["scene_video_end_seconds"] = round(
                    lead + phrase["end_seconds"], 4
                )
                phrase["episode_start_seconds"] = round(
                    cursor + phrase["scene_video_start_seconds"], 4
                )
                phrase["episode_end_seconds"] = round(
                    cursor + phrase["scene_video_end_seconds"], 4
                )

        scene_result["flow_clip_limit_seconds"] = max_clip
        scene_result["requires_clip_split"] = clip_duration > max_clip

        # The 12-second song must become two Flow clips. Place the cut in the
        # measured pause between S02 and S03 so no sung word is cut in half.
        if scene_id == "scene-05" and scene_result["requires_clip_split"]:
            song = next(
                (r for r in scene_result["recordings"] if r["recording_id"] == "SONG-01"),
                None,
            )
            if song is None:
                raise RuntimeError("SONG-01 timing is missing; cannot create safe Flow split.")
            phrases = {p["id"]: p for p in song["phrases"]}
            if "S02" not in phrases or "S03" not in phrases:
                raise RuntimeError("Song phrase S02/S03 timestamps are missing.")
            cut = lead + (
                float(phrases["S02"]["end_seconds"])
                + float(phrases["S03"]["start_seconds"])
            ) / 2.0
            first_duration = cut
            second_duration = clip_duration - cut
            if not (0 < first_duration <= max_clip and 0 < second_duration <= max_clip):
                raise RuntimeError(
                    f"Measured song pause at {cut:.3f}s does not split the song into "
                    f"Flow clips no longer than {max_clip:.1f}s."
                )
            scene_result["flow_clip_segments"] = [
                {
                    "clip_id": "scene-05A",
                    "start_seconds": 0.0,
                    "end_seconds": round(cut, 4),
                    "duration_seconds": round(first_duration, 4),
                    "phrase_ids": ["S01", "S02"],
                    "split_note": "Ends in the measured pause after S02, before S03 begins.",
                },
                {
                    "clip_id": "scene-05B",
                    "start_seconds": round(cut, 4),
                    "end_seconds": round(clip_duration, 4),
                    "duration_seconds": round(second_duration, 4),
                    "phrase_ids": ["S03", "S04"],
                    "split_note": "Begins in the measured pause before S03; continue Mohammad Ali singing.",
                },
            ]

        cursor += clip_duration + (gap if index < len(results) - 1 else 0.0)

    if abs(cursor - target) > 0.05:
        raise RuntimeError(
            f"Approved scene durations plus inter-scene gaps total {cursor:.2f}s, "
            f"not the {target:.2f}s target. No end-hug extension or filler is allowed."
        )
    results[-1]["additional_end_card_hold_to_target_seconds"] = 0.0

    timing = {
        "episode": "006", "title": story["title"],
        "status": "generated_audio_timestamps; scene_prompts_not_yet_written",
        "timestamp_source": "ElevenLabs Text-to-Dialogue with timestamps API response",
        "model_id": story["tts"]["model_id"], "language_code": story["tts"]["language_code"],
        "output_format": story["tts"]["output_format"], "target_duration_seconds": target,
        "measured_sequence_duration_seconds": round(cursor, 4),
        "duration_policy": "No audio is sped up, stretched, truncated or given invented speaking windows. If generated voices exceed the target, retain their real duration and flag for editorial review.",
        "scenes": results,
        "generation_summary": {
            "scene_audio_files": len(results), "generated_this_run": generated_count,
            "reused_from_cache": cached_count,
            "total_recordings": sum(len(s["recordings"]) for s in results),
            "phrase_alignment_failures": sum(1 for s in results for r in s["recordings"] for p in r["phrases"] if p["alignment_status"] != "character_aligned"),
        },
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "voice_timing.json").write_text(json.dumps(timing, ensure_ascii=False, indent=2), encoding="utf-8")
    (output_dir / "voice_script_manifest.json").write_text(json.dumps(voice_script, ensure_ascii=False, indent=2), encoding="utf-8")

    guide = [f"# Episode 006 — Voice-locked scene timing", "", f"**{story['title']}**",
             f"Measured sequence duration: {cursor:.2f}s (target: {target:.2f}s)", "",
             "All mouth windows below come from generated ElevenLabs timestamps. Only the named character moves their mouth; listeners stay silent.", ""]
    for scene_result in results:
        guide.extend([f"## {scene_result['scene_id']} — {scene_result['title']}",
                      f"Scene duration: {scene_result['scene_duration_seconds']:.2f}s | Audio: {scene_result['audio_duration_seconds']:.2f}s",
                      scene_result["visual_brief"], ""])
        for recording in scene_result["recordings"]:
            speaker = story["characters"][recording["character"]]["character_name"]
            guide.append(f"**{speaker} — {recording['recording_id']}**")
            for phrase in recording["phrases"]:
                guide.append(f"- {phrase['id']} ({phrase['scene_video_start_seconds']:.3f}–{phrase['scene_video_end_seconds']:.3f}s): {phrase['text']} [{phrase['alignment_status']}]")
            guide.append("")
        if scene_result.get("flow_clip_segments"):
            guide.append("**Measured Flow clip split plan:**")
            for clip in scene_result["flow_clip_segments"]:
                guide.append(
                    f"- {clip['clip_id']}: {clip['start_seconds']:.3f}–"
                    f"{clip['end_seconds']:.3f}s ({clip['duration_seconds']:.3f}s); "
                    f"phrases {', '.join(clip['phrase_ids'])}. {clip['split_note']}"
                )
            guide.append("")
        elif scene_result["requires_clip_split"]:
            guide.extend([f"> This scene exceeds the {max_clip:.1f}s Flow clip target. Split only at a measured phrase boundary; never cut speech.", ""])
    guide.extend([
        "## Lip-sync rules", "- Start mouth movement at the measured phrase start and stop at its measured end.",
        "- Close the speaking character's mouth after the line ends.",
        "- Never animate listeners as speaking during another character's line.",
        "- During the song, Mohammad Ali is the only singer; both parents listen silently.",
        "- Add titles, captions and the end card in editing, not inside Flow footage.",
        "- Do not create final Flow prompts until the generated audio has been listened to and approved.", ""
    ])
    (output_dir / "voice_scene_guide.md").write_text("\n".join(guide), encoding="utf-8")
    print(f"[episode006] SUCCESS: {generated_count} scene audio files generated, {cached_count} reused; sequence {cursor:.2f}s.", flush=True)
    print(f"[episode006] Timing report: {output_dir / 'voice_timing.json'}", flush=True)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"[episode006] ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
