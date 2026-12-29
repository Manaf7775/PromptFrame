---
name: render
description: "Render, re-render, encode, join or validate video files of a studio project. Use for render, export, encode, combine clips or check a file."
---

# /render

- Normal: `studio produce <project> [--preview-only] [--name NAME]`. It repeats only steps whose inputs changed and continues after an interruption.
- The final waits for an accepted review of the preview (`/review-video`). To try something without one: `--dev`; that file goes to `previews/` and is never a delivery.
- Only the video: `studio render <project>`. Full HD drafts: `--quality draft`.
- Previews go to `previews/`, finals to `exports/` (inside the workspace; `studio status` prints the paths). An existing export gets a new version number unless you pass `--overwrite`.
- Image sequence to video: `studio encode "<folder>/f_%04d.png" out.mp4 --fps 30` (`--alpha webm` keeps transparency).
- Join clips: `studio concat out.mp4 a.mp4 b.mp4 --width 1080 --height 1920 --fps 30`; add sound: `studio mux video.mp4 audio.wav final.mp4`.
- Files made with `encode`, `concat` or `mux` are not reviewed deliveries. Always finish with `studio validate <file> --width W --height H --fps F` (`--no-audio` for silent parts).
