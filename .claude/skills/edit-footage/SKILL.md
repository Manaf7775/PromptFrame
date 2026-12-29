---
name: edit-footage
description: "Cut existing footage into a reel or a shorter video: shot detection, selection, reframing, music, captions. Use when the user has video clips to edit. Needs the Standard profile."
---

# /edit-footage

1. The user's clips stay where they are; never change the originals.
2. Look first: `studio analyze <clip> --out <project>/production/analysis`.
3. `studio py vision integrations/vision/edit_footage.py <clips…> --out <file.mp4> --duration 20 --format vertical [--keep-audio | --music <licensed file>]` writes the cut and an edit list.
4. Speech: `/captions`. Titles or a polished edit: place the clips in a HyperFrames project as muted `<video class="clip">` elements.
5. `studio validate` and `studio frames`. Reframing crops the centre, so check that faces stay in the picture.
