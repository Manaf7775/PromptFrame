# Stickman story (vertical 1080×1920)

Original SVG stick figures on a paper background: four story beats (meet, problem, idea, vote) that end on a cliffhanger with an A or B vote. Solid wipes, synced captions, calm music, a whoosh on each cut. About 15–25 s.

## Make a film
1. `studio new <project> --template stickman`
2. Edit `production/narration_script.json`. Keep the four ids `meet`, `problem`, `idea`, `vote`, or add a scene file and a host in `index.html` for each new id.
3. Edit the drawings, titles and card labels in `compositions/*.html`.
4. `studio produce <project> --preview-only`, look at the frames, then `studio produce <project>`.

## Characters and continuity
- Sam wears the `--accent` scarf, Kit the `--second` scarf. Keep the colours in every scene.
- All scenes share one document, so ids carry a scene prefix (`m-sam`, `p-sam`, `i-kit`, `v-sam`).
- The figure rig is `assets/shared/stickman.js` and its guide is `assets/shared/STICKMAN.md`.
- Feet stand on the ground line at y = 1150; the captions sit on the floor below it.

## Series
For a serial, end each episode on a choice, open the next one on the choice the audience made, and keep the cast, colours and ground line the same. Record the cast and the open question in `production/CONCEPT.md` so the next episode can pick them up.

## Timing
Scene ids equal narration ids. `studio voice` starts each scene 0.25 s before its line and ends it at the next one. Animations use scene-local seconds and expect at least: meet 3.0 s, problem 4.0 s, idea 4.6 s, vote 4.5 s. Longer lines are fine because the last pose holds.
