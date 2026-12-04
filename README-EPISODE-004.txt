NOORANI CLASS — EPISODE 004 PRODUCTION BUNDLE
Topic: کھانا کھانے کا سنت طریقہ

This bundle contains all four reviewed Flow clips, approved Urdu dialogue,
phrase-level Eleven v4 timing plan, a dedicated timestamp-aware renderer,
and a manually triggered GitHub Actions workflow.

TIMING WINDOWS (based on visual frame review)
- Scene 01 Student: 1.20–5.50 seconds
- Scene 02 Ustad: 0.95–4.75 seconds
- Scene 03 Student: 1.20–4.35 seconds
- Scene 04 Ustad: 0.95–4.75 seconds

The windows are based on observed mouth movement in the supplied 24fps clips.
The renderer requests phrase-level timestamps from ElevenLabs, maps them into
these windows, and rejects speed changes outside 0.76x–1.24x. It does not force
unnatural speech or claim phoneme-perfect lip-sync.

INSTALL (PowerShell)
1. Download and extract this ZIP into the existing local repository folder:
   C:\Users\USER\Downloads\islamic-anime-factory-episode003-clean
   Choose Extract All and merge folders when Windows asks.

2. Open PowerShell and run:
   cd "C:\Users\USER\Downloads\islamic-anime-factory-episode003-clean"
   git status --short
   git add episodes/episode-004 scripts/render_episode_004_phrase_timed.py .github/workflows/render-episode-004-timed.yml
   git diff --cached --check
   git commit -m "Add Noorani Class Episode 004 phrase-timed production"
   git push origin main

3. Open GitHub Actions and select:
   Render Noorani Class — Episode 004 (Phrase-Timed Voice)
   Select Run workflow on main.

4. The workflow uses the existing ELEVENLABS_API_KEY GitHub Actions secret.
   Never paste the API key into source files or chat. Running the workflow uses
   ElevenLabs credits. The existing key/voice configuration is not changed.

OUTPUT
Artifact: Noorani-Class-Episode-004-Phrase-Timed
Includes final MP4, metadata, phrase/word timing report and storyboard contact sheet.

SAFETY / SCOPE
- Do not modify root story.json or Episodes 001–003.
- Existing render_episode.py is reused but not modified.
- Do not publish until the rendered MP4 and timing report are reviewed.
