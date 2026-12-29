# Motion graphics reel (vertical 1080×1920)

Kinetic typography in yellow and black: a hook that is readable on the first frame, a counter with a filling grid, three word blocks that land on the beat, and a call to action with a drawn underline. Original music at 120 BPM, so one beat is 0.5 s.

## Make one
1. `studio new <project> --template motion-graphics`
2. Edit `production/narration_script.json` (ids `hook`, `stat`, `list`, `cta`; 3 to 9 words per line).
3. Edit the words and the number in `compositions/*.html`. Only show numbers you can support.
4. `studio produce <project> --preview-only`, look at the frames, then `studio produce <project>`.

Animations sit on 0.5 s steps so that they land with the music. If you change `music.bpm` in `meta.json`, scale those times by 120/BPM.
