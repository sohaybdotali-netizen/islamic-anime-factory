# Islamic Anime Factory — Free-First Proof of Concept

A separate, Claude-independent starter for producing short Pakistani-Urdu children's educational cartoon videos through GitHub Actions.

## What this first version does

- Reads `story.json` (teacher / student / silent scene schema).
- Draws a consistent Ustad and student in a warm madrasa classroom.
- Animates simple pose changes (teacher gesture, student's thinking pose, student's answer gesture, teacher praise).
- Places Urdu captions as a separate overlay using Pillow's right-to-left text layout when available.
- Attempts Pakistani Urdu voice generation using the already-used Edge TTS voices (`ur-PK-AsadNeural` and `ur-PK-UzmaNeural`). If the service is unavailable, it still completes a silent preview instead of failing the render.
- Produces `output/islamic-anime-poc.mp4` plus a storyboard contact sheet.

## Important quality boundary

This is intentionally a **free-first 2D vector animatic**, not the final cinematic AI-anime pipeline shown in `makevoid/claude-make-an-anime`. That reference repository uses paid Fal image/video generation and paid ElevenLabs voice/music/SFX for its showcase-quality output. This starter makes no paid API calls and does not pretend that CPU-only GitHub Actions can provide equivalent generative footage for free.

## Run on GitHub

1. Create a new public or private repository named `islamic-anime-factory`.
2. Upload the contents of this folder to the repository root (do not upload the enclosing folder as a nested directory).
3. Open **Actions**. The workflow is named **Render Islamic Anime — Free POC**.
4. Run workflow manually. It also runs when `story.json`, `scripts/`, or the workflow changes.
5. Download the artifact **Islamic-Anime-Free-POC**. It contains the MP4 and storyboard contact sheet.

No Claude Code, Fal API key, ElevenLabs key, or paid API is required.

## Run locally (Windows / macOS / Linux)

Requirements: Python 3.11+, FFmpeg, and the Python packages in `requirements.txt`. For Urdu rendering, install a system Arabic-supporting font such as Noto Sans Arabic. `edge-tts` is an optional free-first voice dependency; the GitHub workflow installs it and tries the Microsoft Edge Read Aloud endpoint, but this external service is not an offline guarantee and may be rate-limited. It may be unavailable or rate-limited because it is not a guaranteed offline TTS engine.

```bash
python -m pip install -r requirements.txt
# Optional voice generation (not required for a silent visual preview)
python -m pip install -r requirements-tts.txt
python scripts/render_poc.py --story story.json --output output/islamic-anime-poc.mp4
```

If you want to test visuals without requesting speech, set `ENABLE_TTS=0`.

## Project structure

```text
bin/iaf                 Ruby entry point (doctor / render)
config/style.md         visual style bible
story.json              scene-based story input
scripts/render_poc.py   free local renderer + optional Edge TTS
.github/workflows/      GitHub Actions workflow
output/                 rendered files (created at runtime)
docs/                   architecture, dependencies and migration plan
```

## Safety / content review

Verify Quran and Hadith references against reliable sources before publishing. The sample dialogue here only tests the video pipeline; it is not a religious ruling or a substitute for scholarly review.


## Reviewed reference repository

The pipeline design was informed by the MIT-licensed [makevoid/claude-make-an-anime](https://github.com/makevoid/claude-make-an-anime). See [docs/UPSTREAM_REVIEW.md](docs/UPSTREAM_REVIEW.md) for the source-derived findings and what is intentionally not reused. This POC is a separately authored project and does not include the upstream toolkit.
