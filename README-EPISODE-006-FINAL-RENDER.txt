NOORANI CLASS — EPISODE 006 FINAL ASSEMBLY PATCH

WHAT THIS ADDS
- A separate final-render script: scripts/render_episode_006_final.py
- A separate GitHub Actions workflow: .github/workflows/render-episode-006-final.yml
- A preview of the 3-second Urdu end card in previews/

WHAT IT USES
- The seven existing Flow visual clips in episodes/episode-006/source-scenes/
- The six existing approved ElevenLabs scene recordings in episodes/episode-006/voice-assets/
- The existing ElevenLabs phrase/word timing file in episodes/episode-006/timing/voice_timing.json
- The already-approved Urdu dialogue and voice identities; this workflow does not regenerate voices or call ElevenLabs.

WHAT IT PRODUCES
- A 50-second story plus a 3-second end card (about 53 seconds total)
- 1080x1920, 24 fps MP4
- Flow audio removed and the approved ElevenLabs scene tracks used instead
- A newly synthesized, original gentle instrumental background bed (not a stock or copyrighted song), ducked under speech
- Urdu end card: نورانی کلاس / اچھی باتیں، پیاری باتیں
- Scene renders, the generated music WAV, end-card PNG and render-manifest.json

INSTALL ON WINDOWS
1. Extract this ZIP into the root of your existing islamic-anime-factory repository. Keep the folder structure.
2. Open PowerShell in the repository folder and run:

   git add scripts/render_episode_006_final.py .github/workflows/render-episode-006-final.yml README-EPISODE-006-FINAL-RENDER.txt previews/episode-006-ending-card-preview.png
   git commit -m "Add Episode 006 final assembly with music and end card"
   git push origin main

3. In GitHub, open Actions and run:
   Render Noorani Class Episode 006 — Final Assembly

4. Download the artifact:
   Noorani-Class-Episode-006-Final-53s

IMPORTANT LIP-SYNC LIMITATION
This workflow aligns the approved recordings to their timestamped scene timeline, removes the Flow soundtrack, adds music and appends the end card. It does NOT change mouth animation inside the existing Flow videos. Correct audio placement alone cannot repair a mouth that was animated at the wrong time. The final manifest explicitly records this limitation; the visuals still need to have been generated or processed with the speaker mouth windows correctly timed.

The previous voice-mix workflow and its files are not overwritten.
