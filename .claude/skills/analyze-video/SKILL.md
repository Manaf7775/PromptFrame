---
name: analyze-video
description: "Measure a reference or finished video: cuts, shot lengths, palette, motion, black or frozen frames, loudness, key frames. Use for analyse this video or why does this edit work. Needs the Standard profile."
---

# /analyze-video

`studio analyze <video> --out <folder> [--threshold 27]` writes `report.json`, a contact sheet and one frame per scene. Use `--threshold 15` for dark films with fast cuts.

Open the contact sheet, then write `ANALYSIS.md`: rhythm, camera, type, palette, transitions, sound timing, structure. Only analyse files the user may use. To make something new from a reference, take the structure and rhythm, never the footage, characters, text or branding.
