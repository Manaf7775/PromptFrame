---
name: review-video
description: "Check the quality of a rendered video: technical validation, real frames, sound, captions and readability, then write a review with ranked fixes. Use before delivering or when asked to review or critique a video."
---

# /review-video

1. `studio validate <video> --width W --height H --fps F`: codec, size, length, sound, black or frozen parts.
2. In a project: `studio qa <project>`, then `studio review <project>` (the final video, or the preview if there is no final yet; `--preview` chooses the preview). It writes numbered sheets with the time on each frame, dense around every cut, where defects hide. After an accepted review it shows only what changed; `--all` shows everything. Open every sheet. A single file: `studio frames <video> <out.png> --every 0.5`.
3. Judge: hook on the first frame; text inside the safe area, not covered by captions, on screen long enough (0.5 s plus 0.3 s per word); no blank, clipped or overlapping elements; captions match the words; it does not look like an unedited template. For factual films compare each scene with `SOURCES.md` itself, not with your intention: does every arrow, direction, label, order and size show what the source says?
4. Decide every point that the program listed as *judge*.
5. Add a record to `production/REVIEW.md` (one for the preview, one for the final; never edit an accepted one) with these lines, then the notes:
   `Video: <file>`, `Reviewer: creator`, `Sheets: <n> of <n>`, `Judged: <n> of <n>` with one sentence per point, `Open P0: <number>`, `Listened: <who, or nobody>`. A planned film also answers the questions that `studio review` prints: `As planned:`, `Picture area:`, `Continuity:` and, if it explains something, `Mechanism:`.
   Notes: what was measured, what was only looked at, what nobody checked (you cannot hear the mix), and defects as `time, place, problem, fix`, ranked P0 (blocks delivery), P1, P2.
6. Fix every P0, render again, and check the new file, not the old one. `studio stage <project> review done` (preview) and `qa done` (final) are accepted only for the file you reviewed. Never write 0 for a frame you did not look at, and never count a sheet you did not open.
7. Higher risk (explanations, facts from outside, critical waivers): `studio review <project> --packet` writes a packet for somebody who did not make the film. Never write `INDEPENDENT_REVIEW.md` about your own film. If nobody reviews it, write `No independent review: <why>` into `REVIEW.md` and tell the user.

Detailed cut, colour and motion analysis: `/analyze-video`.
