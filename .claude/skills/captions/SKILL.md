---
name: captions
description: "Subtitles and animated captions: word-level timing from a script or from speech in a file, SRT and VTT files, burned-in styles, right-to-left languages. Use for captions, subtitles or transcribing."
---

# /captions

- For narration made here, `studio voice` already writes `production/captions.srt`, `captions.vtt`, `words.json` and the animated captions.
- Look: `meta.json` → `captions`: `style` (`bold`, `pop`, `box`, `clean`, `ink`, `panel`), `accent`, `ink`, `top`, `size`. `panel` is the safe choice when backgrounds change.
- Existing recording with a known text: `studio py media integrations/transcription/word_timings.py --wav <wav> --script <script.json> --out words.json --srt captions.srt --vtt captions.vtt --lang en`.
- Speech without a text: run the same script without `--script`, then read and correct the transcript before using it.
- Languages other than English need the multilingual model: `studio models install whisper-model-multi`.
- Arabic, Hebrew, Persian and Urdu switch to right-to-left automatically.
