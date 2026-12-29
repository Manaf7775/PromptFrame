# Blank project (vertical, 16:9, square or 4K wide)

One scene, captions, music and voice, ready to extend. Choose the frame with `studio new <project> --template blank --format vertical|youtube|square|cinema4k`.

## Add a scene
1. Add a segment with a new id to `production/narration_script.json`.
2. Copy `compositions/s1.html` to `compositions/<id>.html`; change `data-composition-id` and the timeline key to the id, and give element ids a new prefix.
3. Copy the `<div id="s1" …>` host in `index.html`, change `s1` to the id and raise the `z-index` by one.
4. Run `studio produce <project> --preview-only`. The voice sets each scene's start and length.
