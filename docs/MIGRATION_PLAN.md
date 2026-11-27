# Technical migration plan — Islamic Anime Factory (free-first)

## User decisions

- **Product:** separate Islamic Anime Factory repository.
- **Runner:** GitHub Actions.
- **Budget:** free-first; no paid API calls until a written estimate is approved.
- **Visual direction:** children's educational cartoon.
- **Audience/language:** Pakistani children; Pakistani Urdu dialogue and captions.

## What the inspected upstream repository contributes

The upstream `makevoid/claude-make-an-anime` README documents a production sequence of character/location sheets, dialogue and score, keyframes, video shots, overlays, sound effects and finishing VFX. Its `SKILL.md` describes a Ruby CLI (`scripts/mv.rb`) as the execution entry layer, with the Claude MCP server as an interface. Its README lists Ruby 3.2+, Bundler, FFmpeg, ImageMagick, Python 3, Node.js 22.12+ and Chrome for media work; Swift/Core Image is optional and macOS-specific.

The same README and skill identify GPT Image through Fal, MiniMax H3 through Fal, and ElevenLabs voice/music/SFX. These are paid generation stages. The upstream README says a Fal account with credit is required. Consequently, copying that pipeline unchanged would violate the selected free-first constraint.

## Migration phases

### Phase 0 — separate free POC (included here)

- Standalone `story.json` with Ustad/student/silent scenes.
- Style bible for recurring character identity and classroom.
- Ruby CLI entry point (`bin/iaf`) calling a deterministic Python/Pillow renderer.
- RTL Urdu caption shaping using Pillow's RAQM support and installed Noto Arabic font.
- Optional Edge TTS for `ur-PK-AsadNeural` and `ur-PK-UzmaNeural`; failures fall back to silence so the render can still complete. Edge TTS is not an offline guarantee and may be rate-limited; no paid API key is used.
- FFmpeg encodes the MP4 and storyboard contact sheet.
- GitHub Actions runs the entire POC and uploads both outputs.

**Acceptance:** Actions completes; MP4 and contact-sheet artifacts exist; both characters fit the portrait frame; each dialogue scene displays Urdu captions; TTS is either present or a clear silent fallback is reported.

### Phase 1 — lock visual identity (next)

- Review the POC contact sheet and MP4.
- Approve Ustad and student silhouette, clothing, face, palette and classroom.
- Split the renderer into reusable character, environment, camera, caption and audio modules.
- Make per-shot timing and camera direction explicit in a storyboard format.

### Phase 2 — free asset and animation options

- Test user-created or hand-authored character sheets and keyframes.
- Evaluate open-source local image/animation tools only against available hardware and actual render quality. GitHub-hosted CPU runners are not assumed to generate high-quality AI video.
- Keep the deterministic renderer as a fallback and preview path.

### Phase 3 — optional paid generative providers (disabled)

Only after a written estimate and explicit approval, evaluate Fal image/video generation and any external voice/music services. Each provider must be an adapter with: model identifier, input/output schema, estimated calls, estimated cost, retry budget, cache/receipt handling and an opt-out switch. No API call should occur during `doctor`, planning, or free preview tasks.

### Phase 4 — production and quality review

- Per-shot approval and retakes.
- Character reference consistency across shots.
- Urdu pronunciation and subtitle review.
- Authenticity review for religious facts and citations.
- Short pilot review before a longer episode.

## Dependency setup

### GitHub Actions runner

The included workflow installs:
- FFmpeg
- `fonts-noto-core` for Arabic script glyph coverage
- Python 3.11
- Pillow and optional `edge-tts`
- Ruby 3.3 for the small CLI wrapper

No npm/Node, Blender, Chrome, Fal key, ElevenLabs key or Claude installation is needed for Phase 0.

### Local Windows setup (optional)

Install Python 3.11+, Ruby 3.2+, and FFmpeg, then run:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
ruby bin/iaf doctor
ruby bin/iaf render story.json output/islamic-anime-poc.mp4
```

If PowerShell blocks activation, use `.venv\Scripts\python.exe` directly rather than changing execution policy. FFmpeg must be on PATH. Install a system font with Arabic glyphs; the GitHub workflow uses Noto fonts.

## Risks and honest limitations

- This POC is a 2D vector animatic with simple deterministic gestures, not the cinematic AI-generated anime demonstrated by the upstream repository.
- Edge TTS uses an external service and is best-effort, not a guaranteed offline or SLA-backed service.
- GitHub Actions has finite runtime and storage; use short previews and upload only final artifacts.
- High-quality generative video is not promised to be free. We will not evade provider pricing or use unauthorized access.
- Religious content must be verified before publication; this sample is a visual pipeline test only.
