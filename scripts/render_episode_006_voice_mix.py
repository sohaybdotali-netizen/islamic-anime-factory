#!/usr/bin/env python3
"""Mute Flow audio and add existing approved Episode 006 ElevenLabs tracks.

No TTS calls are made. Source clips are muted by mapping only the replacement
voice track. Song segment B continues from 5.0s with no second lead-in.
"""
from __future__ import annotations
import json, shutil, subprocess, sys
from pathlib import Path

SCENES = [
    {"key":"scene-01", "duration":8.0, "audio":"scene-01.mp3", "audio_start":0.0, "audio_duration":6.269388, "lead_in":0.35},
    {"key":"scene-02", "duration":7.0, "audio":"scene-02.mp3", "audio_start":0.0, "audio_duration":4.205714, "lead_in":0.35},
    {"key":"scene-03", "duration":8.0, "audio":"scene-03.mp3", "audio_start":0.0, "audio_duration":4.754286, "lead_in":0.35},
    {"key":"scene-04", "duration":8.0, "audio":"scene-04.mp3", "audio_start":0.0, "audio_duration":5.799184, "lead_in":0.35},
    {"key":"scene-05A", "duration":5.375, "audio":"scene-05.mp3", "audio_start":0.0, "audio_duration":5.0, "lead_in":0.35},
    {"key":"scene-05B", "duration":6.625, "audio":"scene-05.mp3", "audio_start":5.0, "audio_duration":5.031020, "lead_in":0.0},
    {"key":"scene-06", "duration":7.0, "audio":"scene-06.mp3", "audio_start":0.0, "audio_duration":2.272653, "lead_in":0.35},
]

def run(cmd: list[str]) -> None:
    p = subprocess.run(cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode:
        raise RuntimeError(f"Command failed ({p.returncode}): {' '.join(cmd)}\n{p.stderr[-5000:]}")

def duration(path: Path) -> float:
    p = subprocess.run(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",str(path)], check=True, text=True, capture_output=True)
    return float(p.stdout.strip())

def render_one(spec: dict, video: Path, audio: Path, output: Path) -> dict:
    d = float(spec["duration"])
    a_len = float(spec["audio_duration"])
    lead = float(spec["lead_in"])
    vfilter = (f"fps=24,scale=1080:1920:flags=lanczos,"
               f"tpad=stop_mode=clone:stop_duration={d:.3f},"
               f"trim=end_frame={round(d*24)},setpts=PTS-STARTPTS[v]")
    afilter = (f"atrim=start={float(spec['audio_start']):.6f}:duration={a_len:.6f},"
               f"asetpts=PTS-STARTPTS,adelay=delays={int(round(lead*1000))}:all=1,"
               f"apad,atrim=duration={d:.3f},asetpts=PTS-STARTPTS[a]")
    cmd = ["ffmpeg","-hide_banner","-loglevel","error","-y","-i",str(video),"-i",str(audio),
           "-filter_complex",f"[0:v]{vfilter};[1:a]{afilter}","-map","[v]","-map","[a]",
           "-c:v","libx264","-preset","ultrafast","-crf","20","-pix_fmt","yuv420p",
           "-r","24","-c:a","aac","-b:a","192k","-ar","48000","-t",f"{d:.3f}",
           "-movflags","+faststart",str(output)]
    run(cmd)
    actual = duration(output)
    if abs(actual-d) > 0.08:
        raise RuntimeError(f"{spec['key']} output duration {actual:.3f}s != {d:.3f}s")
    return {"scene":spec["key"],"duration_seconds":round(actual,3),
            "source_video":video.name,"approved_voice_track":audio.name,
            "voice_source_start_seconds":spec["audio_start"],
            "voice_segment_seconds":spec["audio_duration"],
            "voice_overlay_lead_in_seconds":lead,
            "source_video_audio":"removed; replacement track only"}

def main() -> int:
    root=Path(__file__).resolve().parent.parent
    vdir=root/"episodes"/"episode-006"/"source-scenes"
    adir=root/"episodes"/"episode-006"/"voice-assets"
    outdir=root/"output"/"episode-006"/"voice-mixed"
    outdir.mkdir(parents=True,exist_ok=True)
    for binary in ("ffmpeg","ffprobe"):
        if not shutil.which(binary): raise RuntimeError(f"{binary} is required")
    done=[]
    for s in SCENES:
        v=vdir/f"{s['key']}.mp4"; a=adir/s["audio"]
        if not v.is_file(): raise RuntimeError(f"Missing visual: {v}")
        if not a.is_file(): raise RuntimeError(f"Missing approved voice track: {a}")
        done.append(render_one(s,v,a,outdir/f"{s['key']}-voice-mixed.mp4"))
    concat=outdir/"concat.txt"
    concat.write_text("".join(f"file '{(outdir/(s['key']+'-voice-mixed.mp4')).resolve().as_posix()}'\n" for s in SCENES),encoding="utf-8")
    final=outdir/"Noorani-Class-Episode-006-Final-50s.mp4"
    run(["ffmpeg","-hide_banner","-loglevel","error","-y","-f","concat","-safe","0","-i",str(concat),"-c","copy","-movflags","+faststart",str(final)])
    total=duration(final)
    if abs(total-50.0)>0.12: raise RuntimeError(f"Final duration {total:.3f}s is not 50 seconds")
    manifest={"episode":"006","title":"والدین سے اچھا سلوک کیسے کریں؟",
      "voice_generation":"NOT RUN — existing approved ElevenLabs recordings reused",
      "source_audio":"All original Google Flow audio streams removed; only the approved replacement tracks are audible",
      "output":{"file":final.name,"duration_seconds":round(total,3),"resolution":"1080x1920","fps":24},
      "clips":done,"order":[s["key"] for s in SCENES],
      "song_split":"Continuous: segment A plays source 0–5.0s after 0.35s lead-in; segment B resumes source at 5.0s immediately at the cut.",
      "end_card":"Not added; per approved story, end card is a later edit."}
    (outdir/"render-manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8")
    (root/"render-result.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(manifest,ensure_ascii=False,indent=2))
    return 0

if __name__=="__main__":
    try: raise SystemExit(main())
    except Exception as e: print(f"ERROR: {e}",file=sys.stderr); raise SystemExit(1)
