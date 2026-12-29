---
name: storyboard
description: "Write a script and a timed storyboard for a video without rendering it."
---

# /storyboard

1. `studio new <project> --template <T> --format <F> --prompt "…"`.
2. Write `production/BRIEF.md` and `production/narration_script.json` (see `/video`).
3. For exact times run `studio voice <project>`; otherwise estimate 2.6 words per second.
4. Write `production/STORYBOARD.md` as a table: scene, start and end, what a stranger sees and what is different from the scene before, on-screen text, motion, transition, sound. Add the palette, what to avoid and the creative plan (`.claude/skills/video/stages/storyboard.md`). For an explanation also write `production/SOURCES.md` and `production/scene_specs.json` (`docs/QUALITY.md`).

Return the paths. Do not render unless asked.
