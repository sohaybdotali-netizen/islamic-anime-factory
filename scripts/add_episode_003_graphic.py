#!/usr/bin/env python3
"""Overlay the illustrated 286 badge during the answer reveal in scene 03."""
import argparse
import json
import shutil
import subprocess
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument("--video", required=True, type=Path)
p.add_argument("--metadata", required=True, type=Path)
p.add_argument("--graphic", required=True, type=Path)
a = p.parse_args()
for item in (a.video, a.metadata, a.graphic):
    if not item.is_file():
        raise SystemExit(f"Missing required file: {item}")
meta = json.loads(a.metadata.read_text(encoding="utf-8"))
scenes = meta.get("scenes", [])
if len(scenes) != 4:
    raise SystemExit(f"Expected 4 rendered scenes in metadata, found {len(scenes)}")
start_scene_3 = sum(float(s["duration_seconds"]) for s in scenes[:2])
scene_3_end = start_scene_3 + float(scenes[2]["duration_seconds"])
reveal_start = start_scene_3 + 2.55  # aligns with the 'چھیاسی' part of the planned line
video_duration = float(meta["duration_seconds"])
expression = f"between(t,{reveal_start:.3f},{scene_3_end:.3f})"
tmp = a.video.with_name(a.video.stem + ".graphic-tmp.mp4")
cmd = [
    "ffmpeg", "-y", "-v", "error", "-i", str(a.video),
    "-loop", "1", "-framerate", "24", "-i", str(a.graphic),
    "-filter_complex",
    f"[0:v][1:v]overlay=x=(W-w)/2:y=H*0.60:enable='{expression}':format=auto[v]",
    "-map", "[v]", "-map", "0:a", "-t", f"{video_duration:.3f}",
    "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
    "-r", "24", "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", str(tmp)
]
subprocess.run(cmd, check=True)
shutil.move(tmp, a.video)
print(f"Added 286 graphic from {reveal_start:.2f}s to {scene_3_end:.2f}s.")
