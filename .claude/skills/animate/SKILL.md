---
name: animate
description: "Short motion graphics without a full production: titles, logo animation, kinetic type, charts, lower thirds, transparent overlays. Use for animate this text, logo or chart."
---

# /animate

- `studio new <project> --template blank --format <F>`, then `/hyperframes` for the scene rules.
- One idea, developed: a shape or word that arrives, does something and becomes the next thing. Rhythm comes from contrast (fast and still, large and small), not from constant movement. Hold the last frame at least 1 s.
- Silent piece: delete the captions host and the `<audio>` element from `index.html`, set the root length, state in `production/SOURCES.md` whether it claims any facts, then `studio render <project>`.
- Transparent overlay: `studio hf --project <project> render --format webm -o overlay.webm`.
- React components or data-driven batches: Remotion is optional (`studio engines install remotion`). It has its own licence; companies above three people need a paid one. Tell the user before installing.
- Check with `studio hf --project <project> check` and look at the sheets from `studio review <project>` before delivering.
