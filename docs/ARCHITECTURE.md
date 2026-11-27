# Architecture — separate Islamic Anime Factory

## Design decision

The reference `makevoid/claude-make-an-anime` repository is a Claude Code plugin, but its production entry point is a Ruby CLI (`skills/make-an-anime/scripts/mv.rb`). Its own documentation says Ruby is the execution layer and shells out to media backends. Its MCP server is only an optional Claude-facing interface. Therefore Claude is not a hard requirement for the underlying architecture.

This new project does **not** copy the upstream toolkit wholesale. It borrows the separation of concerns and review-first production structure while keeping a standalone, free-first implementation.

## Current proof-of-concept architecture

```text
story.json + config/style.md
          |
          v
     bin/iaf (Ruby CLI)
          |
          v
 scripts/render_poc.py
     |        |         |
     |        |         +--> Urdu text shaping (Pillow + system Noto Arabic font)
     |        +------------> optional Edge TTS (Asad / Uzma; best effort)
     +---------------------> deterministic cartoon scene renderer (Pillow)
          |
          v
     FFmpeg encode + mux
          |
          +--> output/islamic-anime-poc.mp4
          +--> output/storyboard-contact-sheet.jpg
```

## Planned production layers

1. **Story and verification** — keep a simple JSON scene schema compatible with teacher/student/silent dialogue. Add a review record for Quran/Hadith references before publication.
2. **Creative planning** — write an approved cast bible, style bible, location bible, scene/shot plan, framing, character actions and subtitle plan before generation.
3. **Identity assets** — create a character sheet and location sheet once; store stable IDs and reference assets, then use the same references for every later shot.
4. **Keyframes** — produce one reviewed keyframe per planned shot. In the free phase this is hand-authored/vector art or user-supplied assets; no paid image API is called.
5. **Animation** — free POC uses deterministic local 2D motion. Later, optionally support a locally hosted open model if the user's own hardware is suitable. Generative cloud video models are not assumed free.
6. **Dialogue/audio** — keep Edge TTS optional as an unpriced, best-effort convenience. A reliable paid voice provider is not enabled by default.
7. **Overlay and finish** — keep captions independent from character artwork; render Urdu using a system font; use FFmpeg for assembly, loudness, and export.
8. **Review** — produce contact sheets and short scene previews; inspect identity consistency, frame crop, Urdu shaping, voice timing and acting before moving to longer output.

## Provider boundary

Paid Fal image/video models and ElevenLabs voices/music/SFX are deliberately **not wired into this repository**. Add providers only behind explicit adapters, disabled by default, with a written cost estimate and user approval before any call.

## Why this is separate

This project has its own repository, schema, workflows and outputs. It will not change `sohaybdotali-netizen/islamic-video-factory`. Once the new POC is stable, reusable story content may be copied deliberately; no automatic coupling is planned.
