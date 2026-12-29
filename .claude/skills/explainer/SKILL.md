---
name: explainer
description: "Educational or technical explainer video with narration, diagrams, charts or maths. Use for explain, how does X work, tutorials and lessons."
---

# /explainer

Rules for this kind of film. No plan yet? Start with `/video`; it sets template and format.
- Check facts before writing. `production/SOURCES.md` is always `Facts: yes` here. Leave out what you cannot support.
- Write `production/scene_specs.json` before you animate (`docs/QUALITY.md`): directions, angles, labels, positions and sizes come from the sources. The studio measures the animation against it.
- An independent review is recommended; the job card says when to ask the user. Without one, say so.
- The mechanism happens on screen, large and in contrast: cause, contact, effect. List its moving parts under `objects`, so the studio checks that they can be seen.
- One idea per scene. Picture first, words second. Go closer when the matter gets smaller, wider when it has consequences; the same cutaway with a new title in every scene teaches little. Label what a stranger would not recognise.
- Teach in order: question, mechanism in steps, consequence, one-line summary.
- Diagrams, charts and interfaces: HyperFrames. Formulas and geometry: Manim is optional (`studio engines install manim`, then `studio manim <file.py> <Scene> --resolution 1080,1920 --media-dir <project>/assets/manim`); place the clip as a muted `<video>`.
- Films over two minutes get a chapter card every 30 to 45 s.
