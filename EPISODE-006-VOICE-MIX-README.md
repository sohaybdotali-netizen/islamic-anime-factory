# Noorani Class — Episode 006 Voice-Mix Build

This is the GitHub-ready source package for the approved 50-second Episode 006.

## Included

- Seven visual clips in `episodes/episode-006/source-scenes/` (Scenes 1, 2, 3, 4, 5A, 5B and 6)
- The six existing, approved ElevenLabs scene recordings in `episodes/episode-006/voice-assets/`
- ElevenLabs timestamp metadata in `episodes/episode-006/timing/`
- FFmpeg renderer in `scripts/render_episode_006_voice_mix.py`
- GitHub Actions workflow in `.github/workflows/render-episode-006-voice-mix.yml`

## Build locally

Requirements: Python 3.10+ and FFmpeg/ffprobe on PATH.

```bash
python scripts/render_episode_006_voice_mix.py
```

The final MP4 and the seven voice-mixed scene files are written to `output/episode-006/voice-mixed/`.

## GitHub Actions

After this package's folders and files are copied into the repository, run **Actions → Render Noorani Class Episode 006 Voice Mix → Run workflow**. The workflow does not call ElevenLabs and does not require an API key; it reuses the included MP3s and uploads the result as a workflow artifact.

## Locked production rules

- No TTS regeneration. Existing approved ElevenLabs recordings are reused.
- Original Google Flow audio is removed from all visual clips.
- Only the replacement ElevenLabs tracks are audible.
- Order: Scene 1 → Scene 2 → Scene 3 → Scene 4 → Scene 5A → Scene 5B → Scene 6.
- Song continuity: segment 5B resumes the song source at 5.0 seconds with no second lead-in.
- Portrait picture: 1080 × 1920, 24 fps, exactly 50.000 seconds of video frames.
- The end card is intentionally left for the later edit.

The finished MP4 is supplied separately.
