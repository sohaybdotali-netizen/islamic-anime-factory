NOORANI CLASS — EPISODE 005 PRODUCTION BUNDLE
Topic: سلام کا جواب کیسے دیں؟

CONTENTS
- Four approved Google Flow video clips
- episodes/episode-005/story.json
- episodes/episode-005/voice_timeline.json
- scripts/render_episode_005_phrase_timed.py
- .github/workflows/render-episode-005-timed.yml

PRODUCTION RULES
- Preserve the exact approved Naqi (Ustad) and Ahmad (Student) voice IDs.
- Use ElevenLabs eleven_v4, language ur, timestamped Text-to-Dialogue.
- Speech is fitted to the observed mouth movement windows. If speech is shorter, the renderer inserts natural phrase pauses. It will not force unnatural stretching.
- The script validates that all phrase fragments reconstruct the approved dialogue.
- Generated audio and timestamp metadata are cached to reduce repeat TTS requests on retries.
- Do not modify root story.json or Episodes 001–004.
- Final video target: 1080x1920, 24 fps, Urdu captions, original soft ambient bed, no vocals/percussion, speech loudness -19 LUFS / -2 dBTP.
- Religious reference: Qur'an 4:86. Dialogue is a child-friendly educational paraphrase, not a verbatim translation.

INSTALL (PowerShell)
1. Extract this ZIP into your repository folder:
   C:\Users\USER\Downloads\islamic-anime-factory-episode003-clean
   Merge folders if Windows asks.

2. Open PowerShell in that repository and run:
   git status --short
   git add episodes/episode-005 scripts/render_episode_005_phrase_timed.py .github/workflows/render-episode-005-timed.yml README-EPISODE-005.txt
   git diff --cached --check
   git commit -m "Add Noorani Class Episode 005 phrase-timed production"
   git push origin main

3. Open GitHub Actions and choose:
   Render Noorani Class — Episode 005 (Phrase-Timed Voice)
   Click Run workflow on main.

4. Download the artifact:
   Noorani-Class-Episode-005-Phrase-Timed

No API key is included. The workflow uses your existing ELEVENLABS_API_KEY GitHub Actions secret.
