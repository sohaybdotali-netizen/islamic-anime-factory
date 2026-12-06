#!/usr/bin/env python3
"""Apply reviewed phrase-level lip-sync windows and Safar pronunciation fix.

This patch preserves every approved Flow video. Only the JSON timing/voice
metadata and the render/audit placement logic are changed.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STORY = ROOT / "episodes/long-video-001/story.json"
TIMELINE = ROOT / "episodes/long-video-001/voice_timeline.json"
RENDERER = ROOT / "scripts/render_long_video_001.py"
AUDIT = ROOT / "scripts/audit_long_video_001_timing.py"

# Frame-reviewed phrase windows (seconds in the already-approved Flow clips).
# The per-phrase renderer places each exact ElevenLabs segment at these start
# points; it no longer spreads pauses evenly across a whole line.
WINDOWS = {
    "intro": {
        "intro_teacher": [[1.75, 2.60], [2.60, 4.65]],
        "intro_student": [[4.50, 6.50]],
    },
    "month-01": {
        "m01_teacher": [[1.50, 2.60], [2.70, 4.55]],
        "m01_student": [[5.75, 7.50]],
    },
    "month-02": {
        "m02_teacher": [[1.50, 2.55], [2.65, 3.80]],
        "m02_student": [[7.00, 7.85]],
    },
    "month-03": {
        "m03_teacher": [[2.00, 3.00], [3.00, 4.05]],
        "m03_student": [[6.00, 7.75]],
    },
    "month-04": {
        "m04_teacher": [[2.00, 3.25], [3.35, 5.10]],
        "m04_student": [[6.50, 7.90]],
    },
    "month-05": {
        "m05_teacher": [[0.65, 1.85], [1.95, 3.65]],
        "m05_student": [[6.25, 7.90]],
    },
    "month-06": {
        "m06_teacher": [[1.25, 2.20], [2.30, 3.55]],
        "m06_student": [[6.00, 7.85]],
    },
    "month-07": {
        "m07_teacher": [[1.75, 2.80], [2.90, 3.80]],
        "m07_student": [[6.00, 7.50]],
    },
    "month-08": {
        "m08_teacher": [[2.00, 3.00], [3.10, 4.20]],
        "m08_student": [[6.00, 7.50]],
    },
    "month-09": {
        "m09_teacher": [[1.25, 2.25], [2.35, 3.55]],
        "m09_student": [[6.00, 7.55]],
    },
    "month-10": {
        "m10_teacher": [[1.75, 2.75], [2.85, 3.85]],
        "m10_student": [[6.00, 7.50]],
    },
    "month-11": {
        "m11_teacher": [[2.00, 2.95], [2.95, 3.95]],
        "m11_student": [[6.00, 7.50]],
    },
    "month-12": {
        "m12_teacher": [[2.00, 2.95], [3.05, 3.90]],
        "m12_student": [[4.75, 6.60]],
    },
    "ending-v2": {
        "ending_teacher": [[2.00, 2.90], [3.00, 4.00]],
        "ending_student": [[4.75, 5.75], [5.75, 7.90]],
    },
}


def replace_between(source: str, start_marker: str, end_marker: str, replacement: str, label: str) -> str:
    start = source.find(start_marker)
    if start < 0:
        raise RuntimeError(f"Could not find {label} start marker: {start_marker!r}")
    end = source.find(end_marker, start)
    if end < 0:
        raise RuntimeError(f"Could not find {label} end marker: {end_marker!r}")
    return source[:start] + replacement.rstrip() + "\n\n" + source[end:]


def patch_renderer() -> None:
    src = RENDERER.read_text(encoding="utf-8")
    new_fit = r'''def fit_and_place_line(raw_mp3: Path, line: dict[str,Any], indices: list[int], segments: dict[int,dict[str,Any]], work: Path, scene_duration: float, max_change: float):
    """Place every generated phrase at its own reviewed mouth-movement window."""
    spoken_phrases = line.get("tts_phrases", line["phrases"])
    if len(indices) != len(spoken_phrases):
        raise RuntimeError(f"Phrase/input count mismatch for {line['id']}")
    windows = line.get("phrase_windows")
    if windows is None:
        if len(indices) == 1:
            windows = [line["window"]]
        else:
            # Safe fallback for any legacy multi-phrase line not explicitly
            # reviewed: allocate contiguous windows in proportion to the
            # actual timestamped segment durations. Do not add artificial gaps.
            durations = []
            for idx in indices:
                seg = segments[idx]
                a = float(seg["start_time_seconds"]); b = float(seg["end_time_seconds"])
                if b <= a:
                    raise RuntimeError(f"Non-positive TTS segment for {line['id']}")
                durations.append(b-a)
            total = sum(durations)
            cursor = float(line["window"]["start"])
            span = float(line["window"]["end"]) - cursor
            windows = []
            for n, duration in enumerate(durations):
                piece = span * duration / total
                end = float(line["window"]["end"]) if n == len(durations)-1 else cursor + piece
                windows.append({"start": cursor, "end": end})
                cursor = end
    if len(windows) != len(indices):
        raise RuntimeError(f"phrase_windows count does not match phrases for {line['id']}")

    safe_limit = 1.0 + max_change
    phrase_files = []
    records = []
    pdir = work / "phrases" / line["id"]
    pdir.mkdir(parents=True, exist_ok=True)

    for n, (idx, phrase, win) in enumerate(zip(indices, spoken_phrases, windows), 1):
        ws = float(win["start"]); we = float(win["end"]); span = we - ws
        if not (0 <= ws < we <= scene_duration):
            raise RuntimeError(f"Invalid phrase window for {line['id']} phrase {n}: {ws}-{we}")
        seg = segments[idx]
        source_start = float(seg["start_time_seconds"])
        source_end = float(seg["end_time_seconds"])
        duration = source_end - source_start
        if duration <= 0:
            raise RuntimeError(f"Non-positive TTS segment for {line['id']} phrase {n}")
        speed = duration / span if duration > span else 1.0
        if speed > safe_limit + 1e-9:
            raise RuntimeError(
                f"{line['id']} phrase {n} ({phrase}) needs {speed:.3f}x speed; "
                f"safe limit is {safe_limit:.2f}x. Adjust this phrase window; no audio is distorted."
            )
        target = duration / speed
        phrase_path = pdir / f"phrase-{n:02d}.wav"
        af = (
            f"atrim=start={source_start:.6f}:end={source_end:.6f},"
            f"asetpts=PTS-STARTPTS,{atempo_chain(speed)},aresample=24000,"
            f"afade=t=out:st={max(0.0,target-0.025):.6f}:d=0.025"
        )
        run(["ffmpeg", "-y", "-v", "error", "-i", str(raw_mp3), "-af", af,
             "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", str(phrase_path)])
        phrase_files.append(phrase_path)
        records.append({
            "input_index": idx,
            "text": phrase,
            "source_start": round(source_start, 4),
            "source_end": round(source_end, 4),
            "video_start": round(ws, 4),
            "video_end": round(ws + target, 4),
            "window_end": round(we, 4),
            "speed_factor": round(speed, 4),
            "pause_after": round(max(0.0, we - (ws + target)), 4),
        })

    aligned = work / "line-audio" / f"{line['id']}.wav"
    aligned.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-t", f"{scene_duration:.4f}",
           "-i", "anullsrc=r=24000:cl=mono"]
    for phrase_path in phrase_files:
        cmd += ["-i", str(phrase_path)]
    filters = []
    labels = ["[0:a]"]
    for i, record in enumerate(records, 1):
        delay = max(0, round(record["video_start"] * 1000))
        tag = f"[p{i}]"
        filters.append(f"[{i}:a]adelay={delay}|{delay}{tag}")
        labels.append(tag)
    filter_graph = ";".join(filters) + ";" + "".join(labels) + (
        f"amix=inputs={len(labels)}:duration=first:normalize=0,"
        f"atrim=duration={scene_duration:.4f}[out]"
    )
    cmd += ["-filter_complex", filter_graph, "-map", "[out]", "-ar", "24000", "-ac", "1",
            "-c:a", "pcm_s16le", str(aligned)]
    run(cmd)
    first = min(r["video_start"] for r in records)
    last = max(r["video_end"] for r in records)
    return aligned, records, first, last
'''
    src = replace_between(src, "def fit_and_place_line(", "def create_scene_voice(", new_fit, "renderer fit_and_place_line")

    # The ElevenLabs inputs must use the pronunciation-only override where supplied.
    old = '''    for line in lines:\n        ids=[]\n        for phrase in line["phrases"]:\n            ids.append(len(inputs)); inputs.append({"text":phrase,"voice_id":line["voice_id"]})\n        index_groups.append(ids)'''
    new = '''    for line in lines:\n        ids=[]\n        spoken_phrases = line.get("tts_phrases", line["phrases"])\n        for phrase in spoken_phrases:\n            ids.append(len(inputs)); inputs.append({"text":phrase,"voice_id":line["voice_id"]})\n        index_groups.append(ids)'''
    if old not in src:
        raise RuntimeError("Could not find renderer TTS input builder")
    src = src.replace(old, new, 1)
    RENDERER.write_text(src, encoding="utf-8", newline="\n")


def patch_audit() -> None:
    src = AUDIT.read_text(encoding="utf-8")
    old_build = '''def build_inputs(lines: list[dict[str, Any]]) -> tuple[list[dict[str, str]], list[list[int]]]:\n    inputs: list[dict[str, str]] = []\n    groups: list[list[int]] = []\n    for line in lines:\n        indices: list[int] = []\n        for phrase in line["phrases"]:\n            indices.append(len(inputs))\n            inputs.append({"text": phrase, "voice_id": line["voice_id"]})\n        groups.append(indices)\n    return inputs, groups'''
    new_build = '''def build_inputs(lines: list[dict[str, Any]]) -> tuple[list[dict[str, str]], list[list[int]]]:\n    inputs: list[dict[str, str]] = []\n    groups: list[list[int]] = []\n    for line in lines:\n        indices: list[int] = []\n        spoken_phrases = line.get("tts_phrases", line["phrases"])\n        for phrase in spoken_phrases:\n            indices.append(len(inputs))\n            inputs.append({"text": phrase, "voice_id": line["voice_id"]})\n        groups.append(indices)\n    return inputs, groups'''
    if old_build not in src:
        raise RuntimeError("Could not find audit build_inputs block")
    src = src.replace(old_build, new_build, 1)

    start_marker = "        for line, indices in zip(lines, groups):\n"
    end_marker = "    print(\n        f\"[timing-audit] Complete:"
    new_loop = '''        for line, indices in zip(lines, groups):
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
'''
    src = replace_between(src, start_marker, end_marker, new_loop, "audit per-phrase loop")
    AUDIT.write_text(src, encoding="utf-8", newline="\n")


def update_episode_json(path: Path) -> None:
    doc = json.loads(path.read_text(encoding="utf-8"))
    for scene in doc["scenes"]:
        if scene["id"] == "month-02":
            scene["id"] = "month-02-safar-pronunciation-v2"
        scene_id = scene["id"]
        mapping = WINDOWS.get(scene_id)
        # month-02 is mapped after the id has been changed
        if scene_id == "month-02-safar-pronunciation-v2":
            mapping = WINDOWS["month-02"]
        if not mapping:
            continue
        for line in scene.get("lines", []):
            ranges = mapping.get(line["id"])
            if not ranges:
                continue
            if len(ranges) != len(line.get("phrases", [])):
                raise RuntimeError(f"{line['id']}: timing window count does not match phrase count")
            line["phrase_windows"] = [{"start": float(a), "end": float(b)} for a, b in ranges]
            line["window"] = {"start": min(a for a, _ in ranges), "end": max(b for _, b in ranges)}
            if line["id"] == "m02_student":
                # Keep the lesson/display text as صفر, but force the TTS vowel
                # to the intended Safar reading rather than a Sifar-like output.
                line["tts_phrases"] = ["سَفَر!"]
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def main() -> None:
    for p in (STORY, TIMELINE, RENDERER, AUDIT):
        if not p.is_file():
            raise FileNotFoundError(f"Required project file not found: {p}")

    patch_renderer()
    patch_audit()
    update_episode_json(STORY)
    update_episode_json(TIMELINE)

    story = json.loads(STORY.read_text(encoding="utf-8"))
    timeline = json.loads(TIMELINE.read_text(encoding="utf-8"))
    if len(story["scenes"]) != 15 or len(timeline["scenes"]) != 15:
        raise RuntimeError("The patch changed the expected 15-scene count")
    if [s["id"] for s in story["scenes"]] != [s["id"] for s in timeline["scenes"]]:
        raise RuntimeError("Story and voice timeline scene IDs no longer match")
    if story["months"][1]["urdu"] != "صفر":
        raise RuntimeError("Safar display label unexpectedly changed")

    for s, t in zip(story["scenes"], timeline["scenes"]):
        if s["id"] != t["id"] or len(s.get("lines", [])) != len(t.get("lines", [])):
            raise RuntimeError(f"Story/timeline structure mismatch in {s['id']}")
        for line in t.get("lines", []):
            if "phrase_windows" in line:
                spoken = line.get("tts_phrases", line["phrases"])
                if len(line["phrase_windows"]) != len(spoken):
                    raise RuntimeError(f"{line['id']}: phrase window/input count mismatch")

    print("Applied frame-reviewed phrase-level lip-sync windows.")
    print("Safar voice cue: سَفَر! (visual label remains صفر).")
    print("All 15 approved Flow MP4 clips are unchanged.")
    print("Renderer and audit now place/check every TTS phrase independently.")


if __name__ == "__main__":
    main()
