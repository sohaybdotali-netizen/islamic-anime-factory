#!/usr/bin/env python3
"""Preflight every Long Video 001 timestamped voice line before video rendering.

Uses the same ElevenLabs response cache and timing calculations as the renderer.
Missing scene audio is generated once and cached; a later render reuses it.
No video is rendered by this audit command.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import render_long_video_001 as renderer


def build_inputs(lines: list[dict[str, Any]]) -> tuple[list[dict[str, str]], list[list[int]]]:
    inputs: list[dict[str, str]] = []
    groups: list[list[int]] = []
    for line in lines:
        indices: list[int] = []
        spoken_phrases = line.get("tts_phrases", line["phrases"])
        for phrase in spoken_phrases:
            indices.append(len(inputs))
            inputs.append({"text": phrase, "voice_id": line["voice_id"]})
        groups.append(indices)
    return inputs, groups


def audit(args: argparse.Namespace) -> int:
    story = json.loads(args.story.read_text(encoding="utf-8"))
    timeline = json.loads(args.timeline.read_text(encoding="utf-8"))
    if len(story.get("scenes", [])) != len(timeline.get("scenes", [])):
        raise RuntimeError("Story and voice timeline have different scene counts.")

    work = args.output_dir / "episode-work"
    raw_dir = work / "raw-audio"
    raw_dir.mkdir(parents=True, exist_ok=True)
    max_speed = 1.0 + float(timeline.get("max_rate_change", 0.24))
    failures: list[str] = []
    audited_lines = 0
    cached_scenes = 0
    generated_scenes = 0

    for scene, timed_scene in zip(story["scenes"], timeline["scenes"]):
        if scene["id"] != timed_scene["id"]:
            raise RuntimeError(f"Story/timeline mismatch: {scene['id']} vs {timed_scene['id']}")
        lines = timed_scene.get("lines", [])
        if not lines:
            print(f"[timing-audit] {scene['id']}: no dialogue; skipped")
            continue

        inputs, groups = build_inputs(lines)
        raw_mp3 = raw_dir / f"{scene['id']}.mp3"
        sidecar = raw_mp3.with_suffix(".timing.json")
        was_cached = raw_mp3.is_file() and sidecar.is_file()
        raw_mp3, segments, _ = renderer.tts_request(
            inputs,
            raw_mp3,
            sidecar,
            timeline["model_id"],
            timeline["language_code"],
            timeline["output_format"],
        )
        if was_cached:
            cached_scenes += 1
        else:
            generated_scenes += 1

        for line, indices in zip(lines, groups):
            spoken_phrases = line.get("tts_phrases", line["phrases"])
            phrase_windows = line.get("phrase_windows")
            if phrase_windows is None:
                if len(indices) == 1:
                    phrase_windows = [line["window"]]
                else:
                    # Legacy fallback mirrors the renderer: contiguous phrase
                    # slots proportional to the measured source durations.
                    durations = []
                    for index in indices:
                        segment = segments[index]
                        durations.append(float(segment["end_time_seconds"]) - float(segment["start_time_seconds"]))
                    total = sum(durations)
                    cursor = float(line["window"]["start"])
                    span = float(line["window"]["end"]) - cursor
                    phrase_windows = []
                    for n, duration in enumerate(durations):
                        piece = span * duration / total
                        end = float(line["window"]["end"]) if n == len(durations)-1 else cursor + piece
                        phrase_windows.append({"start": cursor, "end": end})
                        cursor = end
            if len(phrase_windows) != len(indices):
                failures.append(f"{line['id']}: phrase_windows count does not match phrase count")
                continue

            for phrase_no, (index, phrase, window) in enumerate(zip(indices, spoken_phrases, phrase_windows), 1):
                start = float(segments[index]["start_time_seconds"])
                end = float(segments[index]["end_time_seconds"])
                speech_duration = end - start
                ws = float(window["start"]); we = float(window["end"]); span = we - ws
                if end <= start or not (0 <= ws < we <= float(timed_scene["duration_seconds"])):
                    failures.append(f"{line['id']} phrase {phrase_no}: invalid audio timestamp or mouth window")
                    continue
                needed_speed = speech_duration / span if speech_duration > span else 1.0
                audited_lines += 1
                status = "PASS" if needed_speed <= max_speed + 1e-9 else "FAIL"
                message = (
                    f"[timing-audit] {status} {line['id']} phrase {phrase_no} ({phrase}): "
                    f"speech={speech_duration:.3f}s, mouth_window={span:.3f}s "
                    f"({ws:.2f}-{we:.2f}), required_speed={needed_speed:.3f}x, limit={max_speed:.2f}x"
                )
                print(message, flush=True)
                if needed_speed > max_speed + 1e-9:
                    failures.append(
                        f"{line['id']} phrase {phrase_no}: requires {needed_speed:.3f}x; "
                        f"safe limit {max_speed:.2f}x; mouth window {ws:.2f}-{we:.2f}s"
                    )

    print(
        f"[timing-audit] Complete: {audited_lines} dialogue lines; "
        f"{cached_scenes} cached scenes; {generated_scenes} newly generated scenes.",
        flush=True,
    )
    if failures:
        print("[timing-audit] TIMING ISSUES FOUND — no video rendering should start:", flush=True)
        for item in failures:
            print(f"[timing-audit]  - {item}", flush=True)
        print(
            "[timing-audit] All successful TTS responses have been cached. "
            "After timing windows are corrected, a retry can reuse them.",
            flush=True,
        )
        return 2

    print("[timing-audit] ALL DIALOGUE WINDOWS PASS. Safe to start the video renderer.", flush=True)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit all Long Video 001 voice windows before rendering")
    parser.add_argument("--story", type=Path, default=Path("episodes/long-video-001/story.json"))
    parser.add_argument("--timeline", type=Path, default=Path("episodes/long-video-001/voice_timeline.json"))
    parser.add_argument("--output-dir", type=Path, default=Path("output/long-video-001"))
    args = parser.parse_args()
    return audit(args)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"[timing-audit] ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
