#!/usr/bin/env python3
"""Apply episode-scoped voice-start offsets to the existing renderer in CI.

This changes only the GitHub Actions checkout during the workflow run; it does
not rewrite the repository's committed scripts/render_episode.py.
"""
from pathlib import Path

path = Path("scripts/render_episode.py")
if not path.is_file():
    raise SystemExit("ERROR: scripts/render_episode.py was not found.")
source = path.read_text(encoding="utf-8")

replacements = [
    (
        "def render_scene(scene: dict[str, Any], source_video: Path, caption_png: Path,\n                 voice_mp3: Path | None, background_wav: Path,\n                 target_duration: float, output: Path) -> None:",
        "def render_scene(scene: dict[str, Any], source_video: Path, caption_png: Path,\n                 voice_mp3: Path | None, background_wav: Path,\n                 target_duration: float, output: Path,\n                 voice_start_seconds: float = 0.0) -> None:",
        "render_scene signature",
    ),
    (
        'f"[2:a]apad,atrim=duration={target_duration:.3f}[voice];"',
        'f"[2:a]adelay={max(0, int(round(voice_start_seconds * 1000)))}|{max(0, int(round(voice_start_seconds * 1000)))},apad,atrim=duration={target_duration:.3f}[voice];"',
        "audio delay filter",
    ),
    (
        "        tts_duration = probe_duration(voice_path) if voice_path else 0.0\n        target_duration = max(planned_duration, source_duration, tts_duration + (0.25 if tts_duration else 0.0))",
        "        tts_duration = probe_duration(voice_path) if voice_path else 0.0\n        voice_start_seconds = max(0.0, float(scene.get(\"voice_start_seconds\", 0.0) or 0.0))\n        target_duration = max(planned_duration, source_duration, tts_duration + voice_start_seconds + (0.25 if tts_duration else 0.0))",
        "duration calculation",
    ),
    (
        "        render_scene(scene, source_video, caption_path, voice_path, background_path, target_duration, segment)",
        "        render_scene(scene, source_video, caption_path, voice_path, background_path, target_duration, segment, voice_start_seconds)",
        "render invocation",
    ),
    (
        '            "voice_id": voice_id if voice_status == "generated" else None,\n            "tts_model": model_id if voice_status == "generated" else None,',
        '            "voice_id": voice_id if voice_status == "generated" else None,\n            "voice_start_seconds": round(voice_start_seconds, 3),\n            "tts_model": model_id if voice_status == "generated" else None,',
        "metadata timing",
    ),
]

if 'voice_start_seconds: float = 0.0' in source and 'adelay={max(0, int(round(voice_start_seconds * 1000)))}' in source:
    print("[timing] Renderer already supports voice_start_seconds; no change needed.")
    raise SystemExit(0)

for old, new, label in replacements:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"ERROR: Expected exactly one match for {label}; found {count}. No file written.")
    source = source.replace(old, new, 1)

# Basic syntax sanity check before replacing the working copy.
compile(source, str(path), "exec")
path.write_text(source, encoding="utf-8")
print("[timing] Applied per-scene voice_start_seconds support to the CI working copy.")
