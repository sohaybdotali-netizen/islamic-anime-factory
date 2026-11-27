# Paid-provider approval gate

**Default state: OFF.** The Phase 0 repository has no Fal, OpenAI, MiniMax, ElevenLabs or other paid-generation client.

Before any paid integration is proposed, prepare a written estimate containing:

1. Provider and exact model / endpoint.
2. Number of character sheets, location sheets, keyframes and edits.
3. Total generated video seconds and target resolution.
4. Voice, music and SFX quantities.
5. Retry allowance and maximum spend.
6. Cache / receipt policy so retries do not accidentally duplicate charges.
7. A clear manual switch that is disabled by default.

Then show the estimate and wait for the user's explicit approval. Merely adding an API key to GitHub Secrets must never trigger a paid task. `doctor`, planning, and free preview workflows must remain safe without paid credentials.
