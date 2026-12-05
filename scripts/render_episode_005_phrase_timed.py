#!/usr/bin/env python3
"""Reusable phrase-timed ElevenLabs render script template for Noorani Class."""
from __future__ import annotations
import argparse, base64, json, os, subprocess, sys, urllib.error, urllib.parse, urllib.request
from pathlib import Path
from typing import Any
from PIL import Image
import render_episode as base

API_URL = "https://api.elevenlabs.io/v1/text-to-dialogue/with-timestamps"

def run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

def atempo_chain(speed: float) -> str:
    if speed <= 0: raise ValueError("Invalid speed factor")
    parts=[]; rem=speed
    while rem > 2.0: parts.append(2.0); rem/=2.0
    while rem < 0.5: parts.append(0.5); rem/=0.5
    parts.append(rem)
    return ",".join(f"atempo={x:.6f}" for x in parts)

def generate_timed_dialogue(phrases: list[str], voice_id: str, output: Path, model: str, language: str, fmt: str) -> dict[str, Any]:
    sidecar=output.with_suffix(".timing.json")
    if output.is_file() and sidecar.is_file():
        try:
            cached=json.loads(sidecar.read_text(encoding="utf-8"))
            segments={int(k):v for k,v in cached["segments"].items()}
            alignment=cached["alignment"]
            if set(segments)==set(range(len(phrases))) and output.stat().st_size>1000 and isinstance(alignment,dict):
                print(f"[episode005] Reusing cached TTS: {output.name}")
                return {"segments":segments,"alignment":alignment,"cached":True}
        except Exception:
            print(f"[episode005] Cached metadata invalid; regenerating {output.name}")
    key=os.environ.get("ELEVENLABS_API_KEY","").strip()
    if not key: raise RuntimeError("ELEVENLABS_API_KEY is missing from GitHub Actions secrets")
    payload={"inputs":[{"text":p,"voice_id":voice_id} for p in phrases],"model_id":model,"language_code":language,"apply_text_normalization":"auto"}
    url=API_URL+"?"+urllib.parse.urlencode({"output_format":fmt})
    req=urllib.request.Request(url,data=json.dumps(payload,ensure_ascii=False).encode("utf-8"),headers={"xi-api-key":key,"Content-Type":"application/json","Accept":"application/json"},method="POST")
    try:
        with urllib.request.urlopen(req,timeout=240) as resp: data=json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e: raise RuntimeError(f"ElevenLabs HTTP {e.code}: {e.read().decode('utf-8',errors='replace')[:1200]}") from e
    except urllib.error.URLError as e: raise RuntimeError(f"Could not reach ElevenLabs: {e.reason}") from e
    if not data.get("audio_base64") or not isinstance(data.get("voice_segments"),list): raise RuntimeError("Timestamped response lacks audio_base64 or voice_segments")
    alignment=data.get("alignment") or data.get("normalized_alignment")
    if not isinstance(alignment,dict): raise RuntimeError("Timestamped response lacks character alignment")
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_bytes(base64.b64decode(data["audio_base64"],validate=True))
    if output.stat().st_size<1000: raise RuntimeError("ElevenLabs returned empty audio")
    by_index={}
    for seg in data["voice_segments"]:
        idx=int(seg.get("dialogue_input_index",-1))
        if idx in by_index: raise RuntimeError(f"Duplicate phrase timing index {idx}")
        by_index[idx]=seg
    if set(by_index)!=set(range(len(phrases))): raise RuntimeError("ElevenLabs phrase indexes do not match the input phrase list")
    chars=alignment.get("characters",[]); starts=alignment.get("character_start_times_seconds",[]); ends=alignment.get("character_end_times_seconds",[])
    if not (len(chars)==len(starts)==len(ends)): raise RuntimeError("Character alignment arrays differ in length")
    sidecar.write_text(json.dumps({"segments":{str(k):v for k,v in by_index.items()},"alignment":alignment},ensure_ascii=False,indent=2),encoding="utf-8")
    return {"segments":by_index,"alignment":alignment,"cached":False}

def fit_phrase(source: Path, seg: dict[str,Any], target: float, out: Path, max_change: float) -> float:
    st=float(seg["start_time_seconds"]); en=float(seg["end_time_seconds"]); span=en-st
    if span<=0 or target<=0: raise RuntimeError("Non-positive phrase duration")
    speed=span/target; low=1-max_change; high=1+max_change
    if not low<=speed<=high: raise RuntimeError(f"Phrase requires {speed:.3f}x speed; allowed {low:.2f}–{high:.2f}; will not distort voice")
    af=(f"atrim=start={st:.6f}:end={en:.6f},asetpts=PTS-STARTPTS,{atempo_chain(speed)},aresample=24000,"
        f"apad=pad_dur={target:.6f},atrim=duration={target:.6f},afade=t=out:st={max(0,target-.035):.6f}:d=0.035")
    run(["ffmpeg","-y","-v","error","-i",str(source),"-af",af,"-ar","24000","-ac","1","-c:a","pcm_s16le",str(out)])
    return speed

def build_scene_audio(source: Path, segments: list[dict[str,Any]], phrases: list[str], window: dict[str,float], duration: float, work: Path, sid: str, alignment: dict[str,Any], max_change: float):
    ws=float(window["start"]); we=float(window["end"]); target_span=we-ws
    if not 0<=ws<we<=duration: raise RuntimeError(f"Invalid speech window for {sid}")
    pairs=sorted(zip(phrases,segments),key=lambda x:float(x[1]["start_time_seconds"]))
    starts=[float(x[1]["start_time_seconds"]) for x in pairs]; ends=[float(x[1]["end_time_seconds"]) for x in pairs]
    source_start=min(starts); source_end=max(ends); source_span=source_end-source_start
    overall=source_span/target_span; lo=1-max_change; hi=1+max_change
    if overall>hi: raise RuntimeError(f"{sid} needs {overall:.3f}x speed; speaking window too short")
    phrase_durations=[b-a for a,b in zip(starts,ends)]; spoken=sum(phrase_durations)
    pause_fill=overall<lo
    extra=max(0,target_span-spoken) if pause_fill else 0
    if pause_fill and len(pairs)<2: raise RuntimeError(f"{sid}: cannot add pauses with fewer than two phrases")
    pause_each=extra/(len(pairs)-1) if pause_fill else 0
    if pause_fill: print(f"[episode005] {sid}: keeping natural TTS speed; distributing {extra:.2f}s as pauses between phrases")
    phrase_dir=work/"phrases"/sid; phrase_dir.mkdir(parents=True,exist_ok=True)
    files=[]; records=[]; video_starts=[]; cursor=ws
    for i,((text,seg),a,b) in enumerate(zip(pairs,starts,ends)):
        raw=b-a
        if pause_fill: va=cursor; vb=va+raw; target=raw
        else:
            scale=target_span/source_span; va=ws+(a-source_start)*scale; vb=ws+(b-source_start)*scale; target=vb-va
        p=phrase_dir/f"phrase-{i+1:02d}.wav"; speed=fit_phrase(source,seg,target,p,max_change)
        pause_after=pause_each if pause_fill and i<len(pairs)-1 else 0
        files.append(p); video_starts.append(va)
        records.append({"phrase_index":i,"text":text,"video_start":round(va,4),"video_end":round(vb,4),"duration":round(target,4),"audio_speed_factor":round(speed,4),"pause_after_seconds":round(pause_after,4)})
        cursor=vb+pause_after
    if pause_fill and abs(cursor-we)>0.05: raise RuntimeError(f"{sid}: pause placement did not fill speech window")
    wav=work/f"{sid}-aligned.wav"
    cmd=["ffmpeg","-y","-v","error","-f","lavfi","-t",f"{duration:.4f}","-i","anullsrc=r=24000:cl=mono"]
    for p in files: cmd += ["-i",str(p)]
    filters=[]; labels=["[0:a]"]
    for i,r in enumerate(records,1):
        ms=max(0,round(r["video_start"]*1000)); lab=f"[p{i}]"; filters.append(f"[{i}:a]adelay={ms}|{ms}{lab}"); labels.append(lab)
    fc=";".join(filters)+";"+"".join(labels)+f"amix=inputs={len(labels)}:duration=first:normalize=0,atrim=duration={duration:.4f}[out]"
    cmd += ["-filter_complex",fc,"-map","[out]","-ar","24000","-ac","1","-c:a","pcm_s16le",str(wav)]
    run(cmd)
    chars=alignment.get("characters",[]); cstarts=alignment.get("character_start_times_seconds",[]); cends=alignment.get("character_end_times_seconds",[])
    mapped=[]
    for (_,seg),va in zip(pairs,video_starts):
        raw_start=float(seg["start_time_seconds"]); i0=max(0,int(seg.get("character_start_index",0))); i1=min(len(chars),int(seg.get("character_end_index",len(chars))))
        for j in range(i0,i1):
            a=float(cstarts[j]); b=float(cends[j])
            if pause_fill: va0=va+(a-raw_start); vb0=va+(b-raw_start)
            else:
                scale=target_span/source_span; va0=ws+(a-source_start)*scale; vb0=ws+(b-source_start)*scale
            mapped.append({"character":chars[j],"video_start":round(va0,4),"video_end":round(vb0,4)})
    words=[]; buf=[]
    def flush():
        if buf: words.append({"text":"".join(x["character"] for x in buf),"video_start":min(x["video_start"] for x in buf),"video_end":max(x["video_end"] for x in buf)}); buf.clear()
    for x in mapped:
        if str(x["character"]).isspace(): flush()
        else: buf.append(x)
    flush()
    return wav,{"scene_id":sid,"speech_window":{"start":ws,"end":we},"source_speech_duration":round(source_span,4),"spoken_phrase_duration_total":round(spoken,4),"overall_audio_speed_factor":round(overall,4),"alignment_mode":"natural_phrase_pauses" if pause_fill else "uniform_fit","inserted_pause_total":round(extra,4),"phrases":records,"word_alignment_video_time":words,"character_alignment_video_time":mapped}

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--story",type=Path,default=Path("episodes/episode-005/story.json"))
    ap.add_argument("--timeline",type=Path,default=Path("episodes/episode-005/voice_timeline.json"))
    ap.add_argument("--output",type=Path,default=Path("output/episode-005/noorani-class-episode-005-phrase-timed.mp4"))
    args=ap.parse_args()
    story=json.loads(args.story.read_text(encoding="utf-8")); timeline=json.loads(args.timeline.read_text(encoding="utf-8"))
    if len(story.get("scenes",[]))!=4 or len(timeline.get("scenes",[]))!=4: raise RuntimeError("Episode 005 requires exactly four scenes and four timing entries")
    if story.get("tts",{}).get("model_id")!="eleven_v4": raise RuntimeError("Episode 005 must use approved Eleven v4")
    ep=args.story.resolve().parent; out=args.output; out.parent.mkdir(parents=True,exist_ok=True); work=out.parent/"episode-work-timed"; work.mkdir(parents=True,exist_ok=True)
    font=base.find_urdu_font(); voices=story.get("voices",{}); max_change=float(timeline.get("max_rate_change",0.24)); segments=[]; metas=[]; timing=[]; ambience=0.0
    for scene,plan in zip(story["scenes"],timeline["scenes"]):
        sid=scene["id"]
        if sid!=plan.get("id") or scene["speaker"]!=plan.get("speaker"): raise RuntimeError(f"Scene/timeline mismatch: {sid}")
        expected=str(scene.get("ttsText") or scene.get("text","")).replace(" ",""); actual="".join(plan.get("phrases",[])).replace(" ","")
        if expected!=actual: raise RuntimeError(f"Phrase text does not reconstruct approved dialogue in {sid}")
        voice=plan.get("voice_id")
        if voice!=voices.get(scene["speaker"]): raise RuntimeError(f"Unapproved voice ID in {sid}")
        video=(ep/plan["video"]).resolve()
        if not video.is_file(): raise FileNotFoundError(video)
        dur=float(plan["scene_duration_seconds"]); srcdur=base.probe_duration(video)
        if srcdur>dur+0.12: raise RuntimeError(f"Source clip exceeds target duration in {sid}")
        print(f"[episode005] Requesting timestamped Eleven v4 phrases for {sid} ({scene['speaker']})")
        raw=work/"raw-audio"/f"{sid}.mp3"; response=generate_timed_dialogue(plan["phrases"],voice,raw,timeline["model_id"],timeline["language_code"],timeline["output_format"])
        parts=[response["segments"][i] for i in range(len(plan["phrases"]))]
        voice_wav,timing_info=build_scene_audio(raw,parts,plan["phrases"],plan["speech_window"],dur,work,sid,response["alignment"],max_change)
        timing_info["voice_direction"]=plan.get("voice_direction",""); timing.append(timing_info)
        cap=work/"captions"/f"{sid}.png"
        if scene.get("caption",True): base.make_caption_png(scene,cap,font)
        else: Image.new("RGBA",(base.WIDTH,base.HEIGHT),(0,0,0,0)).save(cap)
        bg=work/"ambient"/f"{sid}.wav"; base.create_ambient_wav(bg,dur,ambience)
        seg=work/f"{sid}.mp4"; base.render_scene(scene,video,cap,voice_wav,bg,dur,seg)
        segments.append(seg); ambience+=dur
        metas.append({"id":sid,"speaker":scene["speaker"],"video":plan["video"],"voice_id":voice,"tts_model":"eleven_v4","duration_seconds":round(dur,3),"voice_status":"generated_with_phrase_timestamps"})
        print(f"[episode005] Rendered {sid}; window {plan['speech_window']['start']}–{plan['speech_window']['end']}s")
    concat=work/"concat.txt"; concat.write_text("\n".join(f"file '{p.resolve().as_posix()}'" for p in segments),encoding="utf-8")
    base.run(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",str(concat),"-c","copy","-movflags","+faststart",str(out)])
    total=base.probe_duration(out)
    meta={"title":story["title"],"resolution":f"{base.WIDTH}x{base.HEIGHT}","fps":base.FPS,"duration_seconds":round(total,3),"tts_provider":"ElevenLabs Text-to-Dialogue with timestamps","tts_model":"eleven_v4","language_code":"ur","speech_loudness_target":"-19 LUFS, -2 dBTP","background_audio":"original soft ambient bed; no vocals or percussion","scenes":metas}
    out.with_suffix(".metadata.json").write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding="utf-8")
    (out.parent/"voice_timing.json").write_text(json.dumps({"episode":"005","timing_method":"timestamped phrase voice segments and character alignment mapped to mouth movement","scenes":timing},ensure_ascii=False,indent=2),encoding="utf-8")
    thumbs=[]
    for i,seg in enumerate(segments,1):
        p=work/f"thumb-{i:02d}.jpg"; subprocess.run(["ffmpeg","-y","-v","error","-ss","1","-i",str(seg),"-frames:v","1",str(p)],check=False,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        if p.is_file():
            with Image.open(p) as im: thumbs.append(im.convert("RGB").resize((270,480),Image.Resampling.LANCZOS))
    if thumbs:
        sheet=Image.new("RGB",(270*len(thumbs),480),(10,25,22))
        for i,im in enumerate(thumbs): sheet.paste(im,(270*i,0))
        sheet.save(out.parent/"storyboard-contact-sheet.jpg",quality=90)
    print(f"[episode005] SUCCESS: {out} ({total:.2f}s)")

if __name__=="__main__":
    try: main()
    except Exception as exc: print(f"[episode005] ERROR: {exc}",file=sys.stderr); raise SystemExit(1)
