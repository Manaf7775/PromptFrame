# Template gallery

Templates are complete small films. Claude picks one, then rewrites the script and scenes for your idea.

![Frames from the four sample films](images/gallery.jpg)

| Template | Format | What it gives you | Profile |
| --- | --- | --- | --- |
| [stickman](../templates/stickman/TEMPLATE.md) | vertical | A posable stick figure, four story scenes, cliffhanger with a vote | Minimal |
| [explainer](../templates/explainer/TEMPLATE.md) | vertical | A question, a four-step diagram, a layer stack, a summary | Minimal |
| [motion-graphics](../templates/motion-graphics/TEMPLATE.md) | vertical | Kinetic type and colour blocks cut on a 120 BPM beat | Minimal |
| [podcast](../templates/podcast/TEMPLATE.md) | vertical | 3D host and robot with lip sync, camera changes and topic cards | Standard |
| [blank](../templates/blank/TEMPLATE.md) | vertical, landscape, square, 4K | One empty scene with fonts, captions and sound ready | Minimal |

## Sample films
Each one is original and can be rebuilt from its source in `examples/`:

| Command | Film |
| --- | --- |
| `studio demo stickman` | "The Door", a story with a cliffhanger |
| `studio demo explainer` | "Why is the sky blue?", with sources in `production/SOURCES.md` |
| `studio demo motion-graphics` | A landscape reel about the studio |
| `studio demo podcast` | "The Studio: Passwords", human and robot (Standard profile) |

Sample films go to `workspace\previews`, because nobody has reviewed them. Add `--preview-only` for a faster draft.

## Formats
`vertical` 1080×1920 · `youtube` 1920×1080 · `square` 1080×1080 · `cinema4k` 3840×2160. Settings are in `config/presets`.

## Scene changes
Stickman, explainer and motion-graphics draw a wipe on every scene change. The studio keeps their times equal to the scenes, also when `index.html` was rewritten.

- One hard cut: put `data-cut="hard"` on the element of the scene that follows it in `index.html`.
- Only hard cuts: remove the `wipes` element from `index.html` and delete `compositions/wipes.html`.

The whoosh that these templates add by themselves is left out at hard cuts. A sound that the storyboard asks for stays.

## Your own template
Copy a folder in `templates/`, change `meta.json` (`id`, `name`, `formats`), the scenes and the sample script, and write a short `TEMPLATE.md`. `studio test` checks it.
