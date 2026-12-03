NOORANI CLASS — EPISODE 003 PHRASE-TIMED VOICE PATCH

Purpose
- Re-render the same four approved Flow clips.
- Generate voice lines using ElevenLabs Text-to-Dialogue with timestamps.
- Preserve Naqi and Ahmad voice IDs and Eleven v4.
- Fit phrase timing to each scene's mouth-movement window.
- Export character-level mapped timing in output/episode-003/voice_timing.json.
- Preserve current Urdu captions, ambient bed, -19 LUFS / -2 dBTP mix, and 286 graphic.

No Google Flow clips are regenerated. No Episodes 001/002 or root story.json are changed.
No API key is included. The workflow uses the existing ELEVENLABS_API_KEY secret.

INSTALL
1. Extract this ZIP into the root of:
   C:\Users\USER\Downloads\islamic-anime-factory-episode003-clean
   Merge folders when Windows asks.

2. In PowerShell:
   cd "C:\Users\USER\Downloads\islamic-anime-factory-episode003-clean"
   git status --short
   git add .github/workflows/render-episode-003-timed.yml scripts/render_episode_003_phrase_timed.py episodes/episode-003/voice_timeline.json README-EPISODE-003-TIMED.txt
   git diff --cached --check
   git commit -m "Add phrase-timed voice rendering for Episode 003"
   git push origin main

3. Open GitHub > Actions >
   Render Noorani Class — Episode 003 (Phrase-Timed Voice)
   Select Run workflow on main.

4. Download artifact:
   Noorani-Class-Episode-003-Phrase-Timed

TECHNICAL NOTES
- Uses POST /v1/text-to-dialogue/with-timestamps with model_id eleven_v4 and language_code ur.
- Every phrase is an individual dialogue input using the same approved voice for that character.
- The API's voice_segments and character alignment are mapped into the video scene timeline.
- All phrases in a scene are time-scaled together (pitch-preserving FFmpeg atempo) so phrase boundaries and natural relative pauses remain consistent.
- The patch refuses to render when it would need more than a 24% tempo change. If so, the timeline must be reviewed rather than creating noticeably distorted speech.
- Scene speech windows are initial visual estimates. Review the generated video against the source animation before publishing.
