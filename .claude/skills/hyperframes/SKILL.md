---
name: hyperframes
description: "How to write and fix HyperFrames scenes (HTML and GSAP rendered to video): the scene contract, layout, motion, 3D, charts, captions and checks. Load before editing any file in compositions/ or index.html."
---

<!-- Based on the HyperFrames 0.10.4 skill (https://github.com/heygen-com/hyperframes), Apache-2.0, see THIRD_PARTY_NOTICES.md.
     Rewritten for PromptFrame: local commands only, studio templates and pipeline, no usage reporting or hosted services. -->

# HyperFrames in PromptFrame

HyperFrames seeks a paused timeline frame by frame, so every render is identical. `index.html` is the root and mounts one scene per file in `compositions/`; media, fonts and shared scripts live in `assets/`.

Run commands as `studio hf --project <project> <command>`: `check`, `snapshot`, `timeline --json`, `catalog`, `keyframes`, `audio <video>`. Never `npx hyperframes`. Render with `studio render` or `studio produce`, which also validate.

## Contract
1. Each scene builds one paused timeline and registers it last: `window.__timelines["<scene id>"] = tl`. Host id, scene root `data-composition-id` and timeline key are the same id.
2. A scene file keeps styles, markup and scripts inside `<template>` and styles its root as `#root`. All scenes share one page, so prefix every other id and class per scene.
3. Everything visible is a function of timeline time: no `Date.now()`, timers, network, `repeat: -1` or unseeded `Math.random()` (use `SM.rng(seed)`).
4. Use `fromTo` with absolute times. Animate transforms and opacity, not `left`, `top`, `width` or `height`. No CSS `transform` on an element that GSAP transforms.
5. Timed elements use `class="clip"` with `data-start` and `data-duration`; never tween `display` or `visibility` on them.
6. Never play, pause or seek media. `<video>` is `muted`; the one `<audio id="mix">` carries all sound.
7. The root's `data-duration` is the film's length. `studio voice` sets it, and the scene times, from the narration, so do not set them by hand in a narrated film.
8. Fonts: Inter, Archivo Black and JetBrains Mono come with `assets/shared/tokens.css`. Any other family needs a licensed file and `@font-face`.
9. Paths start with `assets/`, without a leading slash, also in scene files.
10. Intended overflow or overlap needs `data-layout-allow-overflow` or `data-layout-allow-overlap` on the smallest element. An element that is meant to cross in front of text needs `data-layout-allow-occlusion="<reason>"`. Each waiver is listed in the report; one without a reason, or on a whole scene, is refused.
11. GSAP cannot tween CSS variables: use the hex value.

Helpers: `assets/shared/motion.js` (`SM.enter`, `exit`, `pop`, `draw`, `count`, `type`, `wipe`) and, for figures, `assets/shared/stickman.js`. Themes: `theme-studio`, `theme-paper`, `theme-signal`, `theme-field`.

## Loop
1. Write or change a scene. Keep it running until its end: something new at least every 2 to 4 s.
2. `studio hf --project <project> check`: fix every error, weigh every warning.
3. `studio hf --project <project> snapshot --at 1.5,4,7.2` and open the images. Compare with the storyboard.
4. Then preview with `studio produce <project> --preview-only`.

## References (read only what the task needs)
| Topic | File |
| --- | --- |
| Attributes, variables, lint errors | `references/format.md` |
| Eases, titles, cuts, camera moves | `references/motion.md` |
| Three.js, Lottie, canvas, GSAP details | `references/runtimes.md` |
| Look and palette; numbers instead of adjectives | `references/look.md`, `references/spec.md` |
| Story shapes; review method | `references/story.md`, `references/review.md` |
| Captions; cards over footage; sound placement | `references/captions.md`, `references/overlays.md`, `references/sound.md` |
| By kind of film | `references/types/`: `explainer`, `launch`, `vertical`, `character`, `data`, `music`, `3d` |

Where a reference and this page differ, this page wins: narration, captions, music and mixing come from `studio`. Commands that use the internet, such as `add` for ready-made blocks, stop until the user has agreed; then use `studio hf --allow-online …` and check the block's licence. Scenes may not load anything from another server.
