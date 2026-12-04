#!/usr/bin/env python3
"""Phrase-timed ElevenLabs render for Noorani Class Episode 004.

Uses the approved Google Flow clips and observed mouth-movement windows in
voice_timeline.json. Phrase text must exactly reconstruct story.json dialogue.
The script refuses excessive time stretching rather than producing unnatural speech.
"""
from __future__ import annotations
import argparse, base64, json, math, os, subprocess, sys, urllib.error, urllib.parse, urllib.request
from pathlib import Path
from typing import Any
from PIL import Image
import render_episode as base

API_URL = "https://api.elevenlabs.io/v1/text-to-dialogue/with-timestamps"

def run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

def atempo_chain(speed: float) -> str:
    if speed <= 0: raise ValueError("Invalid audio speed factor")
    factors=[]; rem=speed
    while rem > 2.0: factors.append(2.0); rem/=2.0
    while rem < 0.5: factors.append(0.5); rem/=0.5
    factors.append(rem)
    return ",".join(f"atempo={x:.6f}" for x in factors)

def generate_timed_dialogue(phrases: list[str], voice_id: str, output: Path, model: str, language: str, fmt: str) -> dict[str, Any]:
    key=os.environ.get("ELEVENLABS_API_KEY","").strip()
    if not key: raise RuntimeError("ELEVENLABS_API_KEY is missing from GitHub Actions secrets")
    payload={"inputs":[{"text":p,"voice_id":voice_id} for p in phrases],"model_id":model,"language_code":language,"apply_text_normalization":"auto"}
    url=API_URL+"?"+urllib.parse.urlencode({"output_format":fmt})
    req=urllib.request.Request(url,data=json.dumps(payload,ensure_ascii=False).encode("utf-8"),headers={"xi-api-key":key,"Content-Type":"application/json","Accept":"application/json"},method="POST")
    try:
        with urllib.request.urlopen(req,timeout=240) as resp: data=json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"ElevenLabs HTTP {e.code}: {e.read().decode('utf-8',errors='replace')[:1200]}") from e
    except urllib.error.URLError as e: raise RuntimeError(f"Could not reach ElevenLabs: {e.reason}") from e
    if not data.get("audio_base64") or not isinstance(data.get("voice_segments"),list):
        raise RuntimeError("Timestamped response lacks audio_base64 or voice_segments")
    alignment=data.get("alignment") or data.get("normalized_alignment")
    if not isinstance(alignment,dict): raise RuntimeError("Timestamped response lacks character alignment")
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_bytes(base64.b64decode(data["audio_base64"],validate=True))
    by_index={}
    for seg in data["voice_segments"]:
        idx=int(seg.get("dialogue_input_index",-1))
        if idx in by_index: raise RuntimeError(f"Duplicate timing segment index {idx}")
        by_index[idx]=seg
    expected=set(range(len(phrases)))
    if set(by_index)!=expected: raise RuntimeError(f"Expected phrase indexes {sorted(expected)}, got {sorted(by_index)}")
    chars=alignment.get("characters",[]); starts=alignment.get("character_start_times_seconds",[]); ends=alignment.get("character_end_times_seconds",[])
    if not (len(chars)==len(starts)==len(ends)): raise RuntimeError("Character alignment arrays differ in length")
    return {"segments":by_index,"alignment":alignment}

def fit_phrase(source: Path, segment: dict[str,Any], target: float, target_file: Path, max_change: float) -> float:
    st=float(segment["start_time_seconds"]); en=float(segment["end_time_seconds"]); src=en-st
    if src<=0 or target<=0: raise RuntimeError("Non-positive phrase duration from timestamp API")
    speed=src/target; lo=1.0-max_change; hi=1.0+max_change
    if not lo<=speed<=hi:
        raise RuntimeError(f"Phrase requires {speed:.3f}x speed; allowed {lo:.2f}–{hi:.2f}. No distorted audio created.")
    af=(f"atrim=start={st:.6f}:end={en:.6f},asetpts=PTS-STARTPTS,{atempo_chain(speed)},"
        f"aresample=24000,apad=pad_dur={target:.6f},atrim=duration={target:.6f},afade=t=out:st={max(0,target-.035):.6f}:d=0.035")
    run(["ffmpeg","-y","-v","error","-i",str(source),"-af",af,"-ar","24000","-ac","1","-c:a","pcm_s16le",str(target_file)])
    return speed

def build_scene_audio(source: Path, segments: list[dict[str,Any]], phrases: list[str], window: dict[str,float], duration: float, work: Path, scene_id: str, alignment: dict[str,Any], max_change: float) -> tuple[Path,dict[str,Any]]:
    ws=float(window["start"]); we=float(window["end"])
    if not 0<=ws<we<=duration: raise RuntimeError(f"Invalid speech window {ws}–{we} for {scene_id}")
    pairs=sorted(zip(phrases,segments),key=lambda x:float(x[1]["start_time_seconds"]))
    ss=min(float(p[1]["start_time_seconds"]) for p in pairs); se=max(float(p[1]["end_time_seconds"]) for p in pairs)
    span=se-ss; target_span=we-ws; scale=target_span/span; overall_speed=1/scale
    if not 1-max_change <= overall_speed <= 1+max_change:
        raise RuntimeError(f"{scene_id} complete line requires {overall_speed:.3f}x speed; revise speech window or phrase plan")
    pdir=work/"phrases"/scene_id; pdir.mkdir(parents=True,exist_ok=True)
    pf=[]; records=[]
    for i,(txt,seg) in enumerate(pairs):
        a=float(seg["start_time_seconds"]); b=float(seg["end_time_seconds"])
        va=ws+(a-ss)*scale; vb=ws+(b-ss)*scale; target=vb-va
        out=pdir/f"phrase-{i+1:02d}.wav"; sp=fit_phrase(source,seg,target,out,max_change); pf.append(out)
        records.append({"phrase_index":i,"text":txt,"video_start":round(va,4),"video_end":round(vb,4),"duration":round(target,4),"audio_speed_factor":round(sp,4)})
    wav=work/f"{scene_id}-aligned.wav"
    cmd=["ffmpeg","-y","-v","error","-f","lavfi","-t",f"{duration:.4f}","-i","anullsrc=r=24000:cl=mono"]
    for p in pf: cmd += ["-i",str(p)]
    fs=[]; mix=["[0:a]"]
    for i,r in enumerate(records,1):
        ms=max(0,round(r["video_start"]*1000)); lab=f"[p{i}]"; fs.append(f"[{i}:a]adelay={ms}|{ms}{lab}"); mix.append(lab)
    fc=";".join(fs)+";"+"".join(mix)+f"amix=inputs={len(mix)}:duration=first:normalize=0,atrim=duration={duration:.4f}[out]"
    cmd += ["-filter_complex",fc,"-map","[out]","-ar","24000","-ac","1","-c:a","pcm_s16le",str(wav)]
    run(cmd)
    chars=alignment.get("characters",[]); starts=alignment.get("character_start_times_seconds",[]); ends=alignment.get("character_end_times_seconds",[])
    mapped=[]
    for c,a,b in zip(chars,starts,ends):
        a=float(a); b=float(b)
        if b<ss or a>se: continue
        mapped.append({"character":c,"video_start":round(ws+(a-ss)*scale,4),"video_end":round(ws+(b-ss)*scale,4)})
    words=[]; buf=[]
    def flush():
        if buf:
            words.append({"text":"".join(x["character"] for x in buf),"video_start":min(x["video_start"] for x in buf),"video_end":max(x["video_end"] for x in buf)}); buf.clear()
    for x in mapped:
        if str(x["character"]).isspace(): flush()
        else: buf.append(x)
    flush()
    return wav,{"scene_id":scene_id,"speech_window":{"start":ws,"end":we},"phrases":records,"word_alignment_video_time":words,"character_alignment_video_time":mapped,"overall_audio_speed_factor":round(overall_speed,4)}

def main() -> int:
    ap=argparse.ArgumentParser()
    ap.add_argument("--story",type=Path,default=Path("episodes/episode-004/story.json"))
    ap.add_argument("--timeline",type=Path,default=Path("episodes/episode-004/voice_timeline.json"))
    ap.add_argument("--output",type=Path,default=Path("output/episode-004/noorani-class-episode-004-phrase-timed.mp4"))
    args=ap.parse_args()
    story=json.loads(args.story.read_text(encoding="utf-8")); timeline=json.loads(args.timeline.read_text(encoding="utf-8"))
    if len(story.get("scenes",[]))!=4 or len(timeline.get("scenes",[]))!=4: raise RuntimeError("Episode 004 requires exactly four scenes and four timing entries")
    if story.get("tts",{}).get("model_id")!="eleven_v4": raise RuntimeError("Episode 004 must use the approved Eleven v4 model")
    ep=args.story.resolve().parent; out=args.output; out.parent.mkdir(parents=True,exist_ok=True)
    work=out.parent/"episode-work-timed"; work.mkdir(parents=True,exist_ok=True)
    font=base.find_urdu_font(); max_change=float(timeline.get("max_rate_change",0.24)); voices=story.get("voices",{})
    segments=[]; scene_meta=[]; timing_meta=[]; ambience_offset=0.0
    for scene,plan in zip(story["scenes"],timeline["scenes"]):
        sid=scene["id"]
        if sid!=plan.get("id") or scene["speaker"]!=plan.get("speaker"): raise RuntimeError(f"Scene/timeline mismatch: {sid}")
        expected=str(scene.get("ttsText") or scene.get("text","")).replace(" ","")
        actual="".join(plan.get("phrases",[])).replace(" ","")
        if expected!=actual: raise RuntimeError(f"Phrase text does not exactly reconstruct approved dialogue in {sid}")
        voice=plan.get("voice_id")
        if voice!=voices.get(scene["speaker"]): raise RuntimeError(f"Unexpected voice ID in {sid}")
        source=(ep/plan["video"]).resolve()
        if not source.is_file(): raise FileNotFoundError(f"Approved clip missing: {source}")
        duration=float(plan["scene_duration_seconds"]); source_dur=base.probe_duration(source)
        if source_dur>duration+0.12: raise RuntimeError(f"Source clip longer than target duration for {sid}")
        print(f"[episode004] Requesting timestamped Eleven v4 phrases for {sid} ({scene['speaker']})")
        raw=work/"raw-audio"/f"{sid}.mp3"
        response=generate_timed_dialogue(plan["phrases"],voice,raw,timeline["model_id"],timeline["language_code"],timeline["output_format"])
        parts=[response["segments"][i] for i in range(len(plan["phrases"]))]
        voice_wav,timing=build_scene_audio(raw,parts,plan["phrases"],plan["speech_window"],duration,work,sid,response["alignment"],max_change)
        timing["voice_direction"]=plan.get("voice_direction",""); timing_meta.append(timing)
        cap=work/"captions"/f"{sid}.png"
        if scene.get("caption",True): base.make_caption_png(scene,cap,font)
        else: Image.new("RGBA",(base.WIDTH,base.HEIGHT),(0,0,0,0)).save(cap)
        bg=work/"ambient"/f"{sid}.wav"; base.create_ambient_wav(bg,duration,ambience_offset)
        seg=work/f"{sid}.mp4"; base.render_scene(scene,source,cap,voice_wav,bg,duration,seg)
        segments.append(seg); ambience_offset+=duration
        scene_meta.append({"id":sid,"speaker":scene["speaker"],"video":plan["video"],"voice_id":voice,"tts_model":"eleven_v4","duration_seconds":round(duration,3),"voice_status":"generated_with_phrase_timestamps"})
        print(f"[episode004] Rendered {sid}; speech window {plan['speech_window']['start']}–{plan['speech_window']['end']}s")
    concat=work/"concat.txt"; concat.write_text("\n".join(f"file '{p.resolve().as_posix()}'" for p in segments),encoding="utf-8")
    base.run(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",str(concat),"-c","copy","-movflags","+faststart",str(out)])
    duration=base.probe_duration(out)
    meta={"title":story["title"],"resolution":f"{base.WIDTH}x{base.HEIGHT}","fps":base.FPS,"duration_seconds":round(duration,3),"tts_provider":"ElevenLabs Text-to-Dialogue with timestamps","tts_model":"eleven_v4","language_code":"ur","speech_loudness_target":"-19 LUFS, -2 dBTP","background_audio":"original soft ambient bed; no vocals or percussion","scenes":scene_meta}
    out.with_suffix(".metadata.json").write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding="utf-8")
    (out.parent/"voice_timing.json").write_text(json.dumps({"episode":"004","timing_method":"timestamped phrase-level voice_segments + character alignment mapped to observed mouth movement","scenes":timing_meta},ensure_ascii=False,indent=2),encoding="utf-8")
    thumbs=[]
    for i,seg in enumerate(segments,1):
        thumb=work/f"thumb-{i:02d}.jpg"
        subprocess.run(["ffmpeg","-y","-v","error","-ss","1","-i",str(seg),"-frames:v","1",str(thumb)],check=False,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        if thumb.is_file():
            with Image.open(thumb) as im: thumbs.append(im.convert("RGB").resize((270,480),Image.Resampling.LANCZOS))
    if thumbs:
        sheet=Image.new("RGB",(270*len(thumbs),480),(10,25,22))
        for i,im in enumerate(thumbs): sheet.paste(im,(270*i,0))
        sheet.save(out.parent/"storyboard-contact-sheet.jpg",quality=90)
    print(f"[episode004] SUCCESS: {out} ({duration:.2f}s)")
    return 0

if __name__=="__main__":
    try: raise SystemExit(main())
    except Exception as exc:
        print(f"[episode004] ERROR: {exc}",file=sys.stderr); raise SystemExit(1)
