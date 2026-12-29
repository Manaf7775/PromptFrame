# Storyboard
`STORYBOARD.md`: first the creative plan for the whole film, one line each; the card lists the keys (`Audience:`, `Hook:`, `Emotion:` …). Then the scenes, as headings with fields or as a table: times, what a stranger sees, text on screen, motion, sound. A field inside a scene counts for that scene only and never replaces the line of the film. A few concrete words are enough: `Light: s1 bright, s2 dark; a safe room, then only the moon`.

## Direct it
- **Hook:** the first frame already shows the conflict, the result or the odd thing itself, with at most six words. A neutral object under a title is a cover, not a hook.
- **Frame:** the safe area limits text and decisive details, not the picture. Ground, setting and subject run through the whole frame, also behind and below the captions. The thing that the sentence is about is the largest thing. Use the shape of the format: a tall picture can stack, rise, fall and dive in.
- **Progress:** write for each scene what is different from the one before: distance (wide, close, inside), place, state, light. If only the title changes, it is a slide show; draw it again or merge the scenes.
- **Action:** one thing starts, it arrives, the other thing answers, then a rest to read. Two things that move at once need a reason.
- **Camera:** it moves to reveal, to follow, to compare or to go inside. Otherwise it stands still, and that is fine.
- **Cut:** something carries over: an object, a shape, a direction. A wipe says "another place or time"; most cuts need none.
- **Faces and light** say the same as the sentence. If the narrator is afraid, distance, pose and eyes show it. The studio measures whether a scene planned `dark` is dark.
- **Ending:** it answers the picture of the hook, in a changed state.
- **Calm is a decision.** Name the empty space and what it is for. Do not add decoration to fill it.

`Sound:` say what is meant, because the mix follows it: `effects none` · `a whoosh on scene changes` · `s2 a click when the lid closes`. If nothing is said, the template decides. Name only sounds that exist (`/sound-design` lists them) or that you can supply.

## An explanation
It shows its central mechanism **happening**: what moves, meets, turns back or changes because of what. A label beside a still picture does not show it. Name the scene in `Mechanism:`.

Also write `scene_specs.json`, **before** you animate and from the sources, not from the drawing. Answer for each scene: which things have to be there and stay visible; which one starts it; where the movement begins, what it crosses, which barrier stops it, where it ends; what is different afterwards. What can be measured goes into `flows`, `motion`, `positions`, `labels`; cause and effect into `mechanism`; what no program can see into `by_eye`. `docs/QUALITY.md`, section "Scene specifications", has the format.
