# Explainer (vertical 1080×1920)

An educational explainer on the light `paper` theme: a question that is typed in (intro), a numbered four-step diagram whose arrows draw as each step lights up (flow), a stack of layers that drops in and spreads (layers), and a payoff card (outro). Wipes between scenes, dark captions, calm music.

## Make one
1. `studio new <name> --template explainer`
2. `production/narration_script.json`: write the script; keep the ids `intro`, `flow`, `layers`, `outro`.
3. `compositions/flow.html`: the four step labels and tags. `layers.html`: the three layer names. `intro.html` and `outro.html`: the words.
4. `studio produce <name> --preview-only`, look at the frames, then `studio produce <name>`.

Scene lengths follow the voice. The animation needs at least: intro 2.6 s, flow 5.2 s (one step every 1.25 s), layers 4.2 s, outro 2.6 s, so give each scene a sentence that long. Step colours are literal hex values in `flow.html`, because GSAP does not tween CSS variables; change them there if the theme changes.

A subject that is not a four-step process needs its own scenes, and most mechanisms are not one. Replace these compositions; `examples/explainer` ("Why is the sky blue?") shows how. For maths and physics graphs, render a clip with `studio manim` (optional extension) and place it as a `<video>`.
