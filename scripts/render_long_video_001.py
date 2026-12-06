#!/usr/bin/env python3
"""Render Noorani Class Long Video 001 (15-scene, ~2-minute assembly).

Uses already-approved Flow MP4 assets, ElevenLabs timestamped Text-to-Dialogue,
center-screen month-name graphics and a 12-name recap board. No bottom subtitles
are generated. Existing scripts/render_episode.py is imported only for its
ambient-audio and media-probe helpers; it is not modified.
"""
from __future__ import annotations
import argparse, base64, json, math, os, subprocess, sys, urllib.error, urllib.parse, urllib.request
from pathlib import Path
from typing import Any
from PIL import Image, ImageDraw, ImageFont, ImageFilter, features
import render_episode as base

API_URL = "https://api.elevenlabs.io/v1/text-to-dialogue/with-timestamps"
W, H, FPS = 1920, 1080, 24
MONTHS = ["محرم","صفر","ربیع الاول","ربیع الثانی","جمادی الاول","جمادی الثانی","رجب","شعبان","رمضان","شوال","ذوالقعدہ","ذوالحجہ"]

def run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

def probe(path: Path) -> float:
    return base.probe_duration(path)

def find_font() -> str:
    candidates=[
      "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Bold.ttf",
      "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf",
      "/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf",
      "/usr/share/fonts/truetype/noto/NotoSansArabicUI-Regular.ttf",
    ]
    for p in candidates:
        if Path(p).is_file(): return p
    return base.find_urdu_font() or ""

def font_obj(path: str, size: int):
    layout=ImageFont.Layout.RAQM if features.check("raqm") else ImageFont.Layout.BASIC
    return ImageFont.truetype(path,size=size,layout_engine=layout) if path else ImageFont.load_default()

def draw_urdu(draw, xy, text, font, fill, anchor="mm", stroke_width=0, stroke_fill=None):
    kw={"font":font,"fill":fill,"anchor":anchor,"stroke_width":stroke_width}
    if stroke_fill is not None: kw["stroke_fill"]=stroke_fill
    if features.check("raqm"):
        draw.text(xy,text,direction="rtl",language="ur",**kw)
    else: draw.text(xy,text,**kw)

def create_month_overlay(path: Path, text: str, font_path: str):
    # Transparent full-frame image: only the month word, no number/title/subtitle.
    layer=Image.new("RGBA",(W,H),(0,0,0,0))
    mask=Image.new("RGBA",(W,H),(0,0,0,0)); md=ImageDraw.Draw(mask)
    f=font_obj(font_path,150)
    draw_urdu(md,(W//2,H//2),text,f,(255,218,132,255),anchor="mm",stroke_width=2,stroke_fill=(40,27,8,230))
    glow=mask.filter(ImageFilter.GaussianBlur(23))
    layer.alpha_composite(glow)
    layer.alpha_composite(mask)
    # A small soft shadow gives legibility without adding a plaque or any other text.
    path.parent.mkdir(parents=True,exist_ok=True); layer.save(path)

def create_recap_overlay(path: Path, font_path: str):
    # A refined 3x4 grid sits within the blank green board. Opaque-enough
    # emerald cells keep the labels legible even where a hand crosses behind.
    layer=Image.new("RGBA",(W,H),(0,0,0,0)); d=ImageDraw.Draw(layer,"RGBA")
    left,top,right,bottom=600,175,1180,750
    cols,rows=3,4
    cw=(right-left)/cols; rh=(bottom-top)/rows
    d.rounded_rectangle((left,top,right,bottom),radius=20,fill=(9,67,45,238),outline=(222,190,119,245),width=4)
    f=font_obj(font_path,34)
    for i,name in enumerate(MONTHS):
        row=i//cols; col=i%cols
        x0=left+col*cw; y0=top+row*rh; x1=x0+cw; y1=y0+rh
        if col>0: d.line((x0,y0+7,x0,y1-7),fill=(222,190,119,190),width=2)
        if row>0 and col==0: d.line((left+8,y0,right-8,y0),fill=(222,190,119,190),width=2)
        draw_urdu(d,(int((x0+x1)/2),int((y0+y1)/2)),name,f,(255,239,194,255),anchor="mm",stroke_width=1,stroke_fill=(10,47,34,240))
    path.parent.mkdir(parents=True,exist_ok=True); layer.save(path)

def tts_request(inputs: list[dict[str,str]], raw_mp3: Path, sidecar: Path, model: str, language: str, fmt: str):
    # Per-scene cache: don't repay for TTS on retries when audio + timing response exist.
    if raw_mp3.is_file() and sidecar.is_file():
        try:
            cache=json.loads(sidecar.read_text(encoding="utf-8"))
            segs={int(k):v for k,v in cache["segments"].items()}
            if set(segs)==set(range(len(inputs))) and raw_mp3.stat().st_size>1000:
                print(f"[long001] Reusing cached TTS: {raw_mp3.name}")
                return raw_mp3,segs,cache.get("alignment",{})
        except Exception: pass
    key=os.environ.get("ELEVENLABS_API_KEY","").strip()
    if not key: raise RuntimeError("ELEVENLABS_API_KEY is missing from GitHub Actions secrets")
    payload={"inputs":inputs,"model_id":model,"language_code":language,"apply_text_normalization":"auto"}
    url=API_URL+"?"+urllib.parse.urlencode({"output_format":fmt})
    req=urllib.request.Request(url,data=json.dumps(payload,ensure_ascii=False).encode("utf-8"),headers={"xi-api-key":key,"Content-Type":"application/json","Accept":"application/json"},method="POST")
    try:
        with urllib.request.urlopen(req,timeout=240) as resp: data=json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e: raise RuntimeError(f"ElevenLabs HTTP {e.code}: {e.read().decode('utf-8',errors='replace')[:1200]}") from e
    except urllib.error.URLError as e: raise RuntimeError(f"Could not reach ElevenLabs: {e.reason}") from e
    if not data.get("audio_base64") or not isinstance(data.get("voice_segments"),list): raise RuntimeError("Timestamped ElevenLabs response missing audio_base64 or voice_segments")
    alignment=data.get("alignment") or data.get("normalized_alignment") or {}
    raw_mp3.parent.mkdir(parents=True,exist_ok=True)
    raw_mp3.write_bytes(base64.b64decode(data["audio_base64"],validate=True))
    if raw_mp3.stat().st_size<1000: raise RuntimeError("ElevenLabs returned empty audio")
    segs={}
    for s in data["voice_segments"]:
        i=int(s.get("dialogue_input_index",-1))
        if i in segs: raise RuntimeError(f"Duplicate TTS segment index {i}")
        segs[i]=s
    if set(segs)!=set(range(len(inputs))): raise RuntimeError(f"TTS segment indexes {sorted(segs)} do not match {len(inputs)} inputs")
    sidecar.parent.mkdir(parents=True,exist_ok=True)
    sidecar.write_text(json.dumps({"segments":{str(k):v for k,v in segs.items()},"alignment":alignment},ensure_ascii=False,indent=2),encoding="utf-8")
    return raw_mp3,segs,alignment

def atempo_chain(speed: float) -> str:
    if speed<=0: raise ValueError("Invalid speed factor")
    parts=[]; rem=speed
    while rem>2.0: parts.append(2.0); rem/=2.0
    while rem<0.5: parts.append(0.5); rem/=0.5
    parts.append(rem)
    return ",".join(f"atempo={x:.6f}" for x in parts)

def fit_and_place_line(raw_mp3: Path, line: dict[str,Any], indices: list[int], segments: dict[int,dict[str,Any]], work: Path, scene_duration: float, max_change: float):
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

def create_scene_voice(scene: dict[str,Any], timeline_scene: dict[str,Any], work: Path, model: str, language: str, fmt: str, max_change: float):
    duration=float(scene["duration_seconds"])
    lines=timeline_scene.get("lines",[])
    if not lines:
        silent=work/"line-audio"/f"{scene['id']}-silent.wav"; silent.parent.mkdir(parents=True,exist_ok=True)
        run(["ffmpeg","-y","-v","error","-f","lavfi","-t",f"{duration:.4f}","-i","anullsrc=r=24000:cl=mono","-ar","24000","-ac","1","-c:a","pcm_s16le",str(silent)])
        return silent,[],None
    inputs=[]; index_groups=[]
    for line in lines:
        ids=[]
        spoken_phrases = line.get("tts_phrases", line["phrases"])
        for phrase in spoken_phrases:
            ids.append(len(inputs)); inputs.append({"text":phrase,"voice_id":line["voice_id"]})
        index_groups.append(ids)
    raw=work/"raw-audio"/f"{scene['id']}.mp3"; side=raw.with_suffix(".timing.json")
    raw,segs,alignment=tts_request(inputs,raw,side,model,language,fmt)
    # Build every line in scene-time, then mix the line beds together.
    line_beds=[]; line_records=[]; answer_start=None; answer_end=None
    for line,ids in zip(lines,index_groups):
        bed,records,first,last=fit_and_place_line(raw,line,ids,segs,work,duration,max_change)
        line_beds.append(bed)
        line_records.append({"line_id":line["id"],"speaker":line["speaker"],"window":line["window"],"phrases":records})
        if line.get("month_reveal"):
            answer_start=first
            answer_end=last
    combined=work/"scene-audio"/f"{scene['id']}.wav"; combined.parent.mkdir(parents=True,exist_ok=True)
    cmd=["ffmpeg","-y","-v","error"]
    for p in line_beds: cmd += ["-i",str(p)]
    tags="".join(f"[{i}:a]" for i in range(len(line_beds)))
    fc=f"{tags}amix=inputs={len(line_beds)}:duration=longest:normalize=0,atrim=duration={duration:.4f}[out]"
    cmd += ["-filter_complex",fc,"-map","[out]","-ar","24000","-ac","1","-c:a","pcm_s16le",str(combined)]
    run(cmd)
    return combined,line_records,(answer_start,answer_end) if answer_start is not None else None

def render_scene_video(scene: dict[str,Any], source: Path, voice_wav: Path, ambient_wav: Path, output: Path, overlay: Path|None, overlay_start: float|None, overlay_end: float|None, mask_bottom_text: bool=False):
    duration=float(scene["duration_seconds"])
    cmd=["ffmpeg","-y","-v","error","-i",str(source)]
    if overlay is not None:
        start=max(0.0,float(overlay_start or 0.0)); end=min(duration,float(overlay_end or duration)); hold=max(0.1,end-start)
        cmd += ["-loop","1","-framerate",str(FPS),"-i",str(overlay)]
        oi=1
    else: oi=None
    cmd += ["-i",str(voice_wav),"-i",str(ambient_wav)]
    voice_i=2 if oi is not None else 1; amb_i=voice_i+1
    vf=(f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps={FPS},format=yuv420p")
    if mask_bottom_text:
        # The already-approved Rabi al-Thani clip contains a small baked-in lower subtitle.
        # Delogo masks that region during editing so no bottom writing remains.
        vf += ",delogo=x=690:y=565:w=455:h=95:show=0"
    graph=f"[0:v]{vf}[base];"
    if oi is not None:
        fade_out=max(0.0,hold-0.30)
        graph += f"[1:v]format=rgba,fade=t=in:st=0:d=0.22:alpha=1,fade=t=out:st={fade_out:.4f}:d=0.30:alpha=1,setpts=PTS-STARTPTS+{start:.4f}/TB[ol];[base][ol]overlay=0:0:eof_action=pass:enable='between(t,{start:.4f},{end:.4f})'[v];"
    else: graph += "[base]null[v];"
    graph += (f"[{voice_i}:a]apad,atrim=duration={duration:.4f}[speech];"
              f"[{amb_i}:a]volume=0.055,atrim=duration={duration:.4f}[amb];"
              f"[speech][amb]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,loudnorm=I=-19:TP=-2:LRA=7[a]")
    graph += ""
    cmd += ["-filter_complex",graph,"-map","[v]","-map","[a]","-t",f"{duration:.4f}","-c:v","libx264","-preset","veryfast","-crf","19","-pix_fmt","yuv420p","-r",str(FPS),"-c:a","aac","-b:a","160k","-ar","24000","-ac","1","-movflags","+faststart",str(output)]
    run(cmd)

def main():
    ap=argparse.ArgumentParser(description="Render Noorani Class two-minute Islamic months lesson")
    ap.add_argument("--story",type=Path,default=Path("episodes/long-video-001/story.json"))
    ap.add_argument("--timeline",type=Path,default=Path("episodes/long-video-001/voice_timeline.json"))
    ap.add_argument("--output",type=Path,default=Path("output/long-video-001/noorani-class-islamic-months.mp4"))
    ap.add_argument("--validate-only",action="store_true")
    args=ap.parse_args()
    story=json.loads(args.story.read_text(encoding="utf-8")); timeline=json.loads(args.timeline.read_text(encoding="utf-8"))
    if len(story.get("scenes",[]))!=15 or len(timeline.get("scenes",[]))!=15: raise RuntimeError("Long Video 001 must contain exactly 15 scenes (intro + 12 months + recap + ending).")
    if story["tts"]["model_id"]!="eleven_v4": raise RuntimeError("Expected approved Eleven v4 model")
    ep=args.story.resolve().parent; total=0.0
    for s,t in zip(story["scenes"],timeline["scenes"]):
        if s["id"]!=t["id"]: raise RuntimeError(f"Story/timeline scene mismatch: {s['id']} vs {t['id']}")
        p=(ep/s["video"]).resolve()
        if not p.is_file(): raise FileNotFoundError(f"Missing approved Flow clip: {p}")
        actual=probe(p); planned=float(s["duration_seconds"])
        if actual+0.03<planned or actual>planned+0.15: raise RuntimeError(f"Duration mismatch for {s['id']}: source {actual:.3f}s, planned {planned:.3f}s")
        for line in t.get("lines",[]):
            if len(line["phrases"])<1: raise RuntimeError(f"No TTS phrases in {line['id']}")
            if not 0<=line["window"]["start"]<line["window"]["end"]<=planned: raise RuntimeError(f"Invalid speech window in {line['id']}")
            expected=str(line.get("text","")).replace(" ","")
            actual="".join(line.get("phrases",[])).replace(" ","")
            if expected!=actual: raise RuntimeError(f"Phrase list does not exactly reconstruct approved dialogue for {line['id']}")
        total+=planned
    print(f"[long001] VALIDATED: 15 clips; 12 month reveals; recap board; total planned duration {total:.2f}s")
    if args.validate_only: return
    work=args.output.parent/"episode-work"; work.mkdir(parents=True,exist_ok=True); args.output.parent.mkdir(parents=True,exist_ok=True)
    font=find_font(); ifnot=not font
    if ifnot: raise RuntimeError("No Urdu font found. Install fonts-noto-core.")
    recap_png=work/"recap-board.png"; create_recap_overlay(recap_png,font)
    scenes_out=[]; timing_out=[]; ambient_offset=0.0
    for scene,timeline_scene in zip(story["scenes"],timeline["scenes"]):
        sid=scene["id"]; duration=float(scene["duration_seconds"]); source=(ep/scene["video"]).resolve()
        print(f"[long001] Processing {sid} ({scene['kind']})")
        voice,records,answer=create_scene_voice(scene,timeline_scene,work,timeline["model_id"],timeline["language_code"],timeline["output_format"],float(timeline.get("max_rate_change",0.24)))
        overlay=None; os_=None; oe=None
        if scene["kind"]=="month":
            overlay=work/f"month-{scene['month_index']:02d}.png"; create_month_overlay(overlay,scene["month_name"],font)
            if answer:
                os_=answer[0]
                # Hold the single-word month name a little beyond its spoken duration for recognition.
                oe=min(duration,max(answer[1]+0.45,os_+1.35))
            else: raise RuntimeError(f"Missing actual student answer timing for {sid}")
        elif scene["kind"]=="recap":
            overlay=recap_png; os_=0.55; oe=7.65
        ambient=work/"ambient"/f"{sid}.wav"; ambient.parent.mkdir(parents=True,exist_ok=True)
        base.create_ambient_wav(ambient,duration,ambient_offset); ambient_offset+=duration
        rendered=work/f"{sid}.mp4"
        render_scene_video(scene,source,voice,ambient,rendered,overlay,os_,oe,bool(scene.get("mask_bottom_text",False)))
        scenes_out.append(rendered)
        timing_out.append({"scene_id":sid,"duration_seconds":duration,"lines":records,"month_graphic":{"text":scene.get("month_name"),"start":round(os_,3) if scene.get("kind")=="month" else None,"end":round(oe,3) if scene.get("kind")=="month" else None} if scene["kind"]=="month" else None})
        print(f"[long001] Rendered {sid} ({duration:.2f}s)")
    concat=work/"concat.txt"; concat.write_text("\n".join(f"file '{p.resolve().as_posix()}'" for p in scenes_out),encoding="utf-8")
    args.output.parent.mkdir(parents=True,exist_ok=True)
    run(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",str(concat),"-c","copy","-movflags","+faststart",str(args.output)])
    final_duration=probe(args.output)
    meta={"title":story["title"],"resolution":f"{W}x{H}","fps":FPS,"duration_seconds":round(final_duration,3),"scene_count":15,"month_names_centered":MONTHS,"tts_provider":"ElevenLabs Text-to-Dialogue with timestamps","tts_model":"eleven_v4","language_code":"ur","speech_loudness_target":"-19 LUFS, -2 dBTP","bottom_subtitles":False,"reused_source_clips":15}
    args.output.with_suffix(".metadata.json").write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding="utf-8")
    (args.output.parent/"voice_timing.json").write_text(json.dumps({"episode":"long-video-001","timing_method":"ElevenLabs timestamped phrase segments placed inside visually reviewed speaking windows","scenes":timing_out},ensure_ascii=False,indent=2),encoding="utf-8")
    # Save a 15-frame contact sheet for final review.
    thumbs=[]
    for i,p in enumerate(scenes_out,1):
        thumb=work/f"thumb-{i:02d}.jpg"; subprocess.run(["ffmpeg","-y","-v","error","-ss","2","-i",str(p),"-frames:v","1",str(thumb)],check=False,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        if thumb.is_file():
            with Image.open(thumb) as im: thumbs.append((i,im.convert("RGB").resize((320,180),Image.Resampling.LANCZOS)))
    if thumbs:
        sheet=Image.new("RGB",(4*340,4*215),(12,30,24)); d=ImageDraw.Draw(sheet)
        for idx,(n,im) in enumerate(thumbs):
            x=(idx%4)*340+10; y=(idx//4)*215+5; sheet.paste(im,(x,y)); d.text((x,y+184),f"Scene {n:02d}",fill=(245,225,185))
        sheet.save(args.output.parent/"storyboard-contact-sheet.jpg",quality=92)
    print(f"[long001] SUCCESS: {args.output} ({final_duration:.2f}s)")

if __name__=="__main__":
    try: main()
    except Exception as exc: print(f"[long001] ERROR: {exc}",file=sys.stderr); raise SystemExit(1)
