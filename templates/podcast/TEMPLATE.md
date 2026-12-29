# Podcast: presenter and robot co-host (vertical 1080×1920)

A 3D podcast set rendered with Blender: a stylised presenter, a floating robot, a desk, microphones and warm light strips. The camera cuts to whoever speaks. HyperFrames adds the title card, name tags, topic cards, captions and an end card. Needs the Standard profile (Blender and Rhubarb).

## Make an episode
1. `studio new <project> --template podcast`
2. Edit `production/narration_script.json`: `speakers` (voices) and `segments`, each with `"speaker": "host"` or `"robot"`.
3. Edit `window.CAST` and `window.SHOW` in `index.html` (names, roles, show name, episode line).
4. `studio produce <project> --preview-only`, look at the frames, then `studio produce <project>`.

`studio plate <project> --scale 0.5` renders a faster half-size plate for previews. `--engine CYCLES` uses the GPU when Blender supports it and gives softer light, but takes much longer. An interrupted plate continues from the last finished frame.

## Topic cards
Give a segment a `card` and the camera switches to a two-shot with free space at the top, where the card appears:

| `type` | Fields | Use for |
| --- | --- | --- |
| `steps` | `kicker`, `title`, `items` (up to 3) | processes and lists |
| `compare` | `title`, `left: [label, text]`, `right: [label, text]` | before and after, A and B |
| `stat` | `title`, `value`, `note` | one real number, with its source in the brief |
| `question` | `kicker`, `title` | the closing question |

Lines without a card get a close-up of the speaker, so mix both. Titles fit two lines of about 22 characters; items fit about 30 characters.

## Look
`meta.json` → `blender` holds wall, floor, light strip, warm light and screen colours, the key light, the host's clothing and the robot's colours. Keep them the same from episode to episode for continuity.
