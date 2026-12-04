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
    """Generate once, then reuse the MP3 and timestamp response from the Actions cache."""
    sidecar = output.with_suffix(".timing.json")
    if output.is_file() and sidecar.is_file():
        try:
            cached = json.loads(sidecar.read_text(encoding="utf-8"))
            segments = {int(k): v for k, v in cached["segments"].items()}
            alignment = cached["alignment"]
            if set(segments) == set(range(len(phrases))) and output.stat().st_size > 1000 and isinstance(alignment, dict):
                print(f"[episode004] Reusing cached ElevenLabs audio: {output.name}")
                return {"segments": segments, "alignment": alignment, "cached": True}
        except Exception:
            print(f"[episode004] Cached audio metadata invalid; regenerating {output.name}")

    key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not key:
        raise RuntimeError("ELEVENLABS_API_KEY is missing from GitHub Actions secrets")
    payload = {
        "inputs": [{"text": phrase, "voice_id": voice_id} for phrase in phrases],
        "model_id": model,
        "language_code": language,
        "apply_text_normalization": "auto",
    }
    url = API_URL + "?" + urllib.parse.urlencode({"output_format": fmt})
    request = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"xi-api-key": key, "Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=240) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:1200]
        raise RuntimeError(f"ElevenLabs HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Could not reach ElevenLabs: {exc.reason}") from exc

    if not data.get("audio_base64") or not isinstance(data.get("voice_segments"), list):
        raise RuntimeError("Timestamped response lacks audio_base64 or voice_segments")
    alignment = data.get("alignment") or data.get("normalized_alignment")
    if not isinstance(alignment, dict):
        raise RuntimeError("Timestamped response lacks character alignment")

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(base64.b64decode(data["audio_base64"], validate=True))
    if output.stat().st_size < 1000:
        raise RuntimeError("ElevenLabs returned an empty or unusually small audio file")

    by_index: dict[int, dict[str, Any]] = {}
    for segment in data["voice_segments"]:
        index = int(segment.get("dialogue_input_index", -1))
        if index in by_index:
            raise RuntimeError(f"Duplicate timing segment index {index}")
        by_index[index] = segment
    expected = set(range(len(phrases)))
    if set(by_index) != expected:
        raise RuntimeError(f"Expected phrase indexes {sorted(expected)}, got {sorted(by_index)}")

    characters = alignment.get("characters", [])
    starts = alignment.get("character_start_times_seconds", [])
    ends = alignment.get("character_end_times_seconds", [])
    if not (len(characters) == len(starts) == len(ends)):
        raise RuntimeError("Character alignment arrays differ in length")

    # Save the exact phrase timing metadata beside the MP3. The workflow cache
    # preserves both files, allowing retries to reuse paid TTS generations.
    sidecar.write_text(
        json.dumps(
            {"segments": {str(k): v for k, v in by_index.items()}, "alignment": alignment},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return {"segments": by_index, "alignment": alignment, "cached": False}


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

def build_scene_audio(source: Path, segments: list[dict[str, Any]], phrases: list[str], window: dict[str, float], duration: float, work: Path, scene_id: str, alignment: dict[str, Any], max_change: float) -> tuple[Path, dict[str, Any]]:
    ws = float(window["start"])
    we = float(window["end"])
    if not 0 <= ws < we <= duration:
        raise RuntimeError(f"Invalid speech window {ws}–{we} for {scene_id}")

    pairs = sorted(zip(phrases, segments), key=lambda pair: float(pair[1]["start_time_seconds"]))
    source_start = min(float(pair[1]["start_time_seconds"]) for pair in pairs)
    source_end = max(float(pair[1]["end_time_seconds"]) for pair in pairs)
    source_span = source_end - source_start
    target_span = we - ws
    overall_speed = source_span / target_span
    minimum_speed = 1.0 - max_change
    maximum_speed = 1.0 + max_change

    # When the TTS line is naturally shorter than the animated speaking window,
    # keep every phrase at its generated pace and add silence between phrases.
    # This is preferable to slowing the voice until it sounds unnatural.
    pause_fill = overall_speed < minimum_speed
    if overall_speed > maximum_speed:
        raise RuntimeError(
            f"{scene_id} complete line needs {overall_speed:.3f}x speed; the approved mouth window is too short. "
            "Regenerate slower dialogue or extend the speaking animation."
        )

    phrase_durations = [
        float(pair[1]["end_time_seconds"]) - float(pair[1]["start_time_seconds"])
        for pair in pairs
    ]
    spoken_duration = sum(phrase_durations)
    extra_pause = max(0.0, target_span - spoken_duration) if pause_fill else 0.0
    if pause_fill and (len(pairs) < 2 or extra_pause <= 0):
        raise RuntimeError(f"{scene_id} cannot fill the mouth window naturally with phrase pauses")
    pause_each = extra_pause / (len(pairs) - 1) if pause_fill else 0.0

    if pause_fill:
        print(
            f"[episode004] {scene_id}: preserving natural voice speed and adding "
            f"{extra_pause:.2f}s total pause across {len(pairs) - 1} phrase breaks "
            f"(spoken audio {spoken_duration:.2f}s; mouth window {target_span:.2f}s)."
        )
    else:
        print(f"[episode004] {scene_id}: modest uniform timing fit at {overall_speed:.3f}x")

    phrase_dir = work / "phrases" / scene_id
    phrase_dir.mkdir(parents=True, exist_ok=True)
    phrase_files: list[Path] = []
    phrase_records: list[dict[str, Any]] = []
    phrase_video_starts: list[float] = []
    cursor = ws

    for index, (phrase_text, segment) in enumerate(pairs):
        raw_start = float(segment["start_time_seconds"])
        raw_end = float(segment["end_time_seconds"])
        raw_duration = raw_end - raw_start
        if pause_fill:
            video_start = cursor
            video_end = video_start + raw_duration
            target_duration = raw_duration
        else:
            scale = target_span / source_span
            video_start = ws + (raw_start - source_start) * scale
            video_end = ws + (raw_end - source_start) * scale
            target_duration = video_end - video_start

        phrase_file = phrase_dir / f"phrase-{index + 1:02d}.wav"
        speed_factor = fit_phrase(source, segment, target_duration, phrase_file, max_change)
        phrase_files.append(phrase_file)
        phrase_video_starts.append(video_start)
        pause_after = pause_each if pause_fill and index < len(pairs) - 1 else 0.0
        phrase_records.append({
            "phrase_index": index,
            "text": phrase_text,
            "source_audio_start": round(raw_start, 4),
            "source_audio_end": round(raw_end, 4),
            "video_start": round(video_start, 4),
            "video_end": round(video_end, 4),
            "duration": round(target_duration, 4),
            "audio_speed_factor": round(speed_factor, 4),
            "pause_after_seconds": round(pause_after, 4),
        })
        cursor = video_end + pause_after

    if pause_fill and abs(cursor - we) > 0.04:
        raise RuntimeError(
            f"{scene_id} pause placement ended at {cursor:.3f}s, expected {we:.3f}s"
        )

    aligned_wav = work / f"{scene_id}-aligned.wav"
    command = [
        "ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-t", f"{duration:.4f}",
        "-i", "anullsrc=r=24000:cl=mono",
    ]
    for phrase_file in phrase_files:
        command += ["-i", str(phrase_file)]

    filters: list[str] = []
    mix_labels = ["[0:a]"]
    for index, record in enumerate(phrase_records, start=1):
        delay_ms = max(0, round(record["video_start"] * 1000))
        label = f"[p{index}]"
        filters.append(f"[{index}:a]adelay={delay_ms}|{delay_ms}{label}")
        mix_labels.append(label)
    filter_complex = ";".join(filters) + ";" + "".join(mix_labels) + \
        f"amix=inputs={len(mix_labels)}:duration=first:normalize=0,atrim=duration={duration:.4f}[out]"
    command += [
        "-filter_complex", filter_complex, "-map", "[out]", "-ar", "24000",
        "-ac", "1", "-c:a", "pcm_s16le", str(aligned_wav),
    ]
    run(command)

    # Map character timestamps phrase-by-phrase. In pause-fill mode the speech
    # itself remains at 1.0x; only the silent gaps between phrase clips expand.
    characters = alignment.get("characters", [])
    starts = alignment.get("character_start_times_seconds", [])
    ends = alignment.get("character_end_times_seconds", [])
    mapped_characters: list[dict[str, Any]] = []
    for (_, segment), video_start in zip(pairs, phrase_video_starts):
        raw_start = float(segment["start_time_seconds"])
        char_start = max(0, int(segment.get("character_start_index", 0)))
        char_end = min(len(characters), int(segment.get("character_end_index", len(characters))))
        for char_index in range(char_start, char_end):
            source_char_start = float(starts[char_index])
            source_char_end = float(ends[char_index])
            if pause_fill:
                video_char_start = video_start + (source_char_start - raw_start)
                video_char_end = video_start + (source_char_end - raw_start)
            else:
                scale = target_span / source_span
                video_char_start = ws + (source_char_start - source_start) * scale
                video_char_end = ws + (source_char_end - source_start) * scale
            mapped_characters.append({
                "character": characters[char_index],
                "video_start": round(video_char_start, 4),
                "video_end": round(video_char_end, 4),
            })

    mapped_words: list[dict[str, Any]] = []
    current_word: list[dict[str, Any]] = []

    def flush_word() -> None:
        if current_word:
            mapped_words.append({
                "text": "".join(item["character"] for item in current_word),
                "video_start": min(item["video_start"] for item in current_word),
                "video_end": max(item["video_end"] for item in current_word),
            })
            current_word.clear()

    for item in mapped_characters:
        if str(item["character"]).isspace():
            flush_word()
        else:
            current_word.append(item)
    flush_word()

    timing = {
        "scene_id": scene_id,
        "speech_window": {"start": ws, "end": we},
        "source_speech_start": round(source_start, 4),
        "source_speech_end": round(source_end, 4),
        "source_speech_duration": round(source_span, 4),
        "spoken_phrase_duration_total": round(spoken_duration, 4),
        "overall_audio_speed_factor": round(overall_speed, 4),
        "alignment_mode": "insert_natural_phrase_pauses" if pause_fill else "uniform_phrase_timing_fit",
        "inserted_pause_total": round(extra_pause, 4),
        "phrases": phrase_records,
        "word_alignment_video_time": mapped_words,
        "character_alignment_video_time": mapped_characters,
    }
    return aligned_wav, timing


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
