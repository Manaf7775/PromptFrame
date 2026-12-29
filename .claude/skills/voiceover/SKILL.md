---
name: voiceover
description: "Local text to speech: English and seven more languages with Kokoro, German and others with Piper, several speakers per script, timing data. Use for narration, voice-over or reading a text aloud."
---

# /voiceover

- In a project: `studio voice <project> [--voice V] [--lang L] [--speed 1.05]`. Options are remembered.
- Several speakers: `"speakers": {"host": {"voice": "am_michael"}, "robot": {"voice": "bm_george", "speed": 1.08}}` and `"speaker"` on each segment. This also writes one file per speaker for lip-sync.
- Stand-alone: `studio py media integrations/audio/narrate.py --script <script.json> --out <file.wav>`; `--list-voices` lists the voices.
- Kokoro speaks English, Spanish, French, Hindi, Italian, Portuguese; Japanese and Chinese are less reliable here, so listen before using them. German and others need Piper (`studio engines install piper-env`, `studio models install piper-de`).
- Good English voices: `am_michael`, `am_onyx` (deep), `af_heart`, `af_bella`, `bm_george` and `bf_emma` (British).
- Fix pronunciation by respelling the word in `text`. Short sentences sound better than long ones.
- Never present a generated voice as a real person.
