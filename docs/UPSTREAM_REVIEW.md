# Review of `makevoid/claude-make-an-anime`

Reviewed public source: https://github.com/makevoid/claude-make-an-anime

## Findings from the repository

- The README describes a Claude Code plugin that creates character sheets, camera-directed shots, voices, music, subtitles, SFX and VFX.
- The README's usage section explicitly requires a Fal account with credit and says paid generation goes through Fal.
- The README's example workflow lists GPT Image 2.6 for character/location sheets and keyframes, MiniMax H3 for video shots, and ElevenLabs for voice/music/SFX.
- `skills/make-an-anime/SKILL.md` says Ruby is the execution entry layer; it documents `scripts/mv.rb` as the CLI and the MCP server as the Claude-facing interface. This supports the conclusion that Claude Code is not required to run the Ruby toolkit itself.
- `skills/make-an-anime/scripts/mv.rb` is an OptionParser-based CLI that dispatches Rake tasks. It supports `init`, `setup`, `doctor`, and task execution.
- `skills/make-an-anime/scripts/lib/fal/client.rb` reads `FAL_AI_API_KEY` from the environment and sends requests to Fal's queue API. It checks an approval gate before Fal execution and persists receipts to avoid accidental duplicate calls.
- Its `requirements.txt` specifies NumPy and Pillow; its `package.json` includes p5 and puppeteer-core; its Gemfile includes Excon, JSON, Rake and RSpec.
- Its SKILL compatibility metadata lists Ruby 3.2+, Bundler, FFmpeg, ImageMagick, Python 3, Node.js 22.12+ and Chrome; optional Swift VFX is macOS-specific.

## What we reuse conceptually

- Explicit project initialization and a standalone command-line entry point.
- Story → plan → cast / locations → keyframes → shots → overlays → finish sequencing.
- Persistent character identity references and location references.
- Per-shot review, retake tracking, caching and cost approval as future design requirements.

## What this free POC does not reuse

- It does not install the Claude Code plugin or its MCP server.
- It does not copy the upstream Ruby toolkit or its Fal client.
- It does not call Fal, GPT Image, MiniMax, ElevenLabs or any other paid generation API.
- It does not claim to reproduce the upstream examples' cinematic generated footage.

The MIT license allows reuse subject to its terms, but this starter is a separately authored implementation that borrows architecture ideas rather than copying the upstream toolkit. Before copying upstream source code in a later phase, retain the upstream copyright and MIT license notices.

## Primary source files

- README: https://github.com/makevoid/claude-make-an-anime/blob/main/README.md
- Skill workflow: https://github.com/makevoid/claude-make-an-anime/blob/main/skills/make-an-anime/SKILL.md
- CLI: https://github.com/makevoid/claude-make-an-anime/blob/main/skills/make-an-anime/scripts/mv.rb
- Fal client: https://github.com/makevoid/claude-make-an-anime/blob/main/skills/make-an-anime/scripts/lib/fal/client.rb
- Dependencies: https://github.com/makevoid/claude-make-an-anime/tree/main/skills/make-an-anime/scripts
