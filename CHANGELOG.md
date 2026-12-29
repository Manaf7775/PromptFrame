# Changelog

This project uses [semantic versioning](https://semver.org). Versions below 1.0 may change commands and project files.

## 0.1.0-alpha
First public version, for Windows. Experimental, and tested on one Windows 11 computer only.

- Films without narration run through `studio look` and `studio produce`: no voice is made, no sentence of the template is spoken, and the scene times stay as they are
- Wipes stay with their cuts: a scene table that was lost or got old while `index.html` was edited is made again, and films may have any number of wipes. `data-cut="hard"` marks a cut that is meant to be hard; it gets no automatic sound
- `studio look` photographs the scenes at the times that the voice gave them, also the first time

- `studio` command with setup, doctor, test, engines, models, packs, update and uninstall
- Three install profiles with pinned and verified downloads that continue after an interruption
- Production Director: `studio plan` chooses template, engine, skills, reviews and budget from tested rules and from what is installed; `studio next` hands out one job at a time; repairs stop at a limit and ask
- `studio capabilities` tells installed, tested, available and unavailable apart
- Production steps that repeat only what changed and continue after a crash
- 20 Claude Code skills and 5 helper roles; two optional skill packs
- Five templates and four sample films
- Quality checks: covered and cut-off text, leftover template text, evidence for spoken and shown claims, scene specifications measured against the animation
- Final renders wait for an accepted review of the current preview; approvals expire when their inputs or the review itself change, and an old record cannot renew them; figures are compared with their units; waivers need a reason and are reported
- Each film carries an honest state, from Draft to Independently reviewed
- Uninstall removes a file only when its present content has the recorded checksum, with a preview (`--dry-run`)
- What a viewer can see is measured in the finished picture: contrast of captions and text, invisible objects and arrows, lines through text, leader lines, planned light
- Captions are judged over time and word by word, so a stretch that nobody can read is not hidden by good moments around it
- A preview or final counts only while its content has the recorded SHA-256; changed files are kept, never overwritten
- Fingerprints of folders include the place of each file. Projects built by an earlier copy are checked again once
- Doubtful hints about sources are kept apart from contradictions; a film with an open critical point can only be exported as REVIEW-REQUIRED
- A lowered scene specification is recorded and needs a reason and somebody else's agreement
- A creative plan before the animation; job cards with constraints, required outcomes and recovery
- A decision in one scene of the storyboard no longer replaces the one for the film; tables, headings and lists are all read
- Planned sound effects are compared with the mixed ones; "no effects" in its common wordings switches off the effects of the template, and "no transition sounds" only those on scene changes
- Ways of arrows and moving things (from, through, stops at, to) are measured against the drawn shapes; a mechanism has a plan with cause, effect and what no program can see
- `studio look`: a few poses per scene before the first preview; problems that can be measured no longer cost a preview
- A renamed label or a check that moved to a shared layer is told apart from a lowered demand; the source that is named for a lowered demand has to speak about it
- Reports count documents and claims apart, and summaries apart from opened documents
- Job cards say who has to act and what is already done
- Findings with id, element, expected and measured value; `QA.md` and `delivery.json` follow the present state
- Offline by default: online HyperFrames commands need `--allow-online`
- Local narration, captions, generated music, sound effects, mixing and validation
- Optional: Blender characters with lip sync, local image generation, Manim, Remotion
