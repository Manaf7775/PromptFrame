---
name: blender-scene
description: "3D scenes with Blender: products, rooms, 3D text, camera moves, the studio's own host and robot characters with gestures and lip-sync. Use for 3D, Blender or talking characters. Needs the Standard profile."
---

# /blender-scene

Libraries: `engines/blender/scripts/studio_lib.py` (scene, materials, lights, cameras, output) and `characters.py` (host, robot, sets, gestures; its docstring is the full reference). `templates/podcast/blender/plate.py` is a complete example.

1. Write `<project>/blender/<scene>.py`. Start with:
   ```python
   import os, sys; sys.path.insert(0, os.path.join(os.environ["STUDIO_ROOT"], "engines", "blender", "scripts"))
   import bpy, studio_lib as sl, characters as ch
   sl.init_scene(1080, 1920, 30, seconds=6, engine="EEVEE", samples=32)
   ```
2. Render two or three stills with `sl.render_still(path, frame)` at half size and look at them first.
3. Animation: `sl.output_png_sequence("<folder>/f_")`, set `scene.render.use_overwrite = False`, render. Run with `studio blender <script.py> -- <args>`.
4. `studio encode "<folder>/f_%04d.png" <project>/assets/video/<scene>.mp4 --fps 30`, then place it in HyperFrames as a muted `<video class="clip">`.
5. Lip-sync: `studio lipsync <voice.wav> <cues.json>`, then `ch.lipsync(character, cues)`.

EEVEE needs a graphics driver; Cycles also runs on the processor but slowly. Procedural geometry only, or models whose licence you recorded.
