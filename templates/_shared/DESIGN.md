# PromptFrame shared design library

Every template copies what it needs from here into its own project (`studio new --template …` copies `_shared/` into `assets/shared/`). Change a production's look in its own copy; change the studio defaults here.

Files: `tokens.css` (themes as CSS variables) · `motion.js` (eases, durations, enter/exit/wipe/counter helpers for GSAP timelines) · `stickman.js` + `STICKMAN.md` (SVG stick-figure rig: poses, walk, blink, mouth) · this file.

## Themes (`tokens.css`, set `class="theme-<name>"` on the root `#root`)
| Theme | Ground | Ink | Accent (one focus per frame) | Second | Use |
| --- | --- | --- | --- | --- | --- |
| `studio` | #16181D charcoal with 3 % grain | #F4F1EA | #FF7A1A orange | #3FE0FF cyan (robot only) | podcast, character films (matches the Blender set and robot) |
| `paper` | #ECEAE4 light warm grey, flat | #15161A | #DC4410 vermilion (3.6:1 on paper) | #1F6FEB blue (diagrams only) | explainer, diagrams, stickman |
| `signal` | #FFD400 yellow, flat | #0B0B0C | #0B0B0C (inverse blocks) | #FFFFFF | motion reels, kinetic type, hooks |
| `field` | #0E3B2E deep green | #F2EFE6 | #C6F432 lime | #F2EFE6 | alternative dark look that is not a navy void |

Contrast: every ink/ground pair above is ≥ 7:1; accents on ground ≥ 3:1 (use for shapes and ≥ 48 px type only).

## Type (bundled fonts only, no network)
Font files live in `fonts/` (copied to `assets/shared/fonts/` by `studio new`) and are declared with `@font-face` in `tokens.css` — required, because the HyperFrames render compiler does not fetch families referenced only through `var(--font-*)`.
- Display: **Archivo Black** or **Inter 900**, 120–150 px on 1080-wide vertical, tracking −3 %, line-height 0.95, max 3 words per line.
- Body/labels: **Inter 700**, 40–56 px; never under 28 px.
- Numbers / code: **JetBrains Mono 700**.
- Arabic: **Noto Sans Arabic** (`assets/fonts/noto-sans-arabic`, OFL) via `@font-face`; `direction: rtl`.

## Layout (vertical 1080×1920, `config/presets/vertical.json`)
Safe **text** box x 132–948, y 340–1330; captions at y≈1240 (keep 1180–1420 free of other text). The picture is not bound to that box: ground, setting and subject use the whole frame, below the captions too. The thing that matters is the largest thing; empty space is planned and has a purpose. Change distance, place or state from scene to scene. One hero move per shot.

## Motion (`motion.js` → `SM`)
| Role | Ease | Duration |
| --- | --- | --- |
| enter | `power3.out` | 0.30–0.45 s |
| exit | `power3.in` | 0.18–0.25 s |
| move / camera | `power2.inOut` | 0.6–1.2 s |
| pop (objects landing) | `back.out(1.7)` | 0.35 s |
| stagger | — | 0.06–0.09 s |
Text holds 0.5 s + 0.3 s per word before it moves again; nothing drifts while it is read.

## Transitions
The `wipes` composition covers every scene change; the studio fits it to the scenes. `data-cut="hard"` on a scene in `index.html` means a hard cut into it, without wipe and automatic sound.
`SM.whip` (blur-whip out, 0.2 s, next scene lands from the opposite side) · `SM.wipe` (solid accent panel crosses the frame, 0.45 s, cut under it) · hard cut on a beat (default with music) · match cut on a shape that persists between scenes.

## Captions (`meta.json` → `captions`)
`bold` (white 900, black stroke, active word in accent) · `pop` (word pops 1.15×) · `box` (active word on an accent box) · `clean` (no stroke, soft shadow) · `ink` (dark 800 on light themes) · `panel` (text on a dark rounded backing, for 3D plates and footage). On light themes with characters standing on a ground line, captions sit just below it (paper: y 1176). ≤ 3 words per group on vertical, ≤ 6 on 16:9.

## Sound defaults
Music `studio music --style` per theme: studio → calm/cinematic, paper → calm, signal → energetic, field → tech. SFX: whoosh on real moves, pop on landings, one riser → impact on the payoff. Mix with `studio soundtrack` / `studio mix` to −14 LUFS.

## BANNED (studio defaults, add per film)
Dark navy void with small floating elements; glow/neon/lens flares/orbs; purple–blue gradients and glass cards; everything centred and fading up; text that moves while read; HUD corners and frame borders as decoration; three cards in a row; logo docked in a corner.
