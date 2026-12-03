NOORANI CLASS — EPISODE 003 PRODUCTION BUNDLE
Topic: سورۃ البقرہ میں کتنی آیات ہیں؟

This bundle contains the four approved Flow clips, episode-specific story.json,
a dedicated GitHub Actions workflow, and a small CI-only patch that delays each
voiceover to the observed start of the speaker's mouth animation.

IMPORTANT
- Do not replace root story.json.
- Do not edit or replace Episode 001 or Episode 002.
- Keep the existing ELEVENLABS_API_KEY secret. Do not paste the key into files.
- Existing render_episode.py is patched only inside the temporary Actions runner;
  the committed renderer is not changed.
- Voice start offsets (0.50s, 0.70s, 0.40s, 1.35s) are visual estimates and
  must be checked against the rendered waveform/video before publishing.

INSTALL (PowerShell)
1. Extract this ZIP into:
   C:\Users\USER\Downloads\islamic-anime-factory-recovered
   Choose Extract All and merge the folders when Windows asks.

2. Open PowerShell and run:
   cd "C:\Users\USER\Downloads\islamic-anime-factory-recovered"
   git status --short
   git add episodes/episode-003 .github/workflows/render-episode-003.yml scripts/patch_episode_003_timing.py
   git commit -m "Add Noorani Class Episode 003 production assets"
   git push

3. In GitHub open Actions, choose:
   Render Noorani Class — Episode 003
   Select Run workflow.

4. When complete, download artifact:
   Noorani-Class-Episode-003

The workflow uses the existing ElevenLabs API key secret. No API key is requested
or included in this bundle. The renderer retains the current Eleven v4 voices,
caption rendering, ambient bed and loudness settings.
- A transparent golden 286 plaque is added during the answer reveal, using the
  actual scene durations recorded in the render metadata so preceding voice
  extensions do not shift its appearance.
