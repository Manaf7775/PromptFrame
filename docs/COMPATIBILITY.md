# Compatibility

What was tested before version 0.1.0-alpha, and what was not. "Not tested" means exactly that: it may work, but nobody has checked.

## Test computer
All tests ran on **one** computer: Windows 11 (build 26300), AMD Ryzen 7 9800X3D, 32 GB memory, Radeon RX 9070 XT with 16 GB.

The clean installation ran on the same computer, from a fresh `git clone`, in a folder with spaces and brackets in its name, with an empty user profile and a `PATH` holding only Windows folders. It is not the same as a second computer: Windows itself, its drivers and its runtime libraries were already there.

## Tested

| Test | Result |
| --- | --- |
| Minimal, clean installation | Passed: setup, doctor, `demo stickman` |
| Setup stopped by force during the download, then repeated | Passed: continued and finished |
| Standard, clean installation (added to Minimal, also after a stopped download) | Passed: setup, doctor, `demo explainer`, `demo motion-graphics`, `demo podcast` |
| Full, in the development folder | Passed: setup and doctor. 6.6 GB of the Stable Diffusion file came from an existing local copy; the installer fetched the rest and verified the checksum |
| Four example films | Passed validation; frames of the final MP4 files were looked at. Nobody has listened to the sound |
| Templates without changes: stickman, explainer, motion-graphics, blank (16:9 and square) | Passed |
| Render stopped by force, then repeated | Passed: continued |
| Second render of a finished film | Passed: writes `_v2`, the first file stays |
| Damaged model file | Passed: found, and the repair command is shown |
| Claude Code finds the skills and agents | Passed: 20 skills, 5 agents |
| Whole video from one plain sentence in Claude Code | Passed once: "Make me a vertical video of about 20 seconds that explains why cats always land on their feet…" gave a 20 s film in 6 minutes, without questions. It passed the technical checks, but a person later found drawings covering two titles for a moment, and the narration repeats an inaccurate claim (cats *usually*, not always, land on their feet). The release gates added since then refuse this film for both reasons. A second film, from a longer request with the first gates in place, was finished without help; a later review found a turn, an arrow and labels that did not match its sources. Claude Sonnet, Standard profile; usage worth about 0.77 US dollars at API prices |
| Quality checks, on copies of those two films | Both are refused now. The first for covered and cut-off text and the word "always"; the second for the turn, the arrow and two labels, after scene specifications had been written from its sources. The specifications were written with knowledge of the defects, so this shows that the measuring works, not that an author would have written the right specification. A turn drawn by mirroring was not recognised as a turn |
| Quality checks, on the four example films | No open problem; a few points are left to the reviewer |
| Final render without an accepted review, changed inputs after a review, damaged files | Refused in the automated tests |
| Film without narration, from plan to video, with six scenes, wipes and one hard cut | Passed as an automated test with real rendering |
| Narration in German (Piper), a short test | Passed: 20 of 20 words matched, special characters correct. Nobody has listened to it |
| Narration stopped by force, then repeated | Passed: `studio status` names the interrupted step, the repeat finished |
| 3D render stopped by force, then repeated | Passed: finished frames were kept |
| `studio uninstall --all` with user files in every folder, links to other folders, foreign folders, running work | Passed in temporary test folders: user files stay, unsafe folders are refused. Also passed once on a real Standard installation: 34,975 files were removed and the project stayed; Python cache files made later also stay |
| Setup into a folder that already holds other files | Refused, with an explanation |
| Rendering without the graphics card, simulated on the test computer | HyperFrames: passed. Blender with Cycles on the processor: six small frames passed |
| Blender rendering on an AMD card | Passed |

## What is checked where

| Check | Where | When |
| --- | --- | --- |
| Unit tests | GitHub, workflow "unit tests" | every change |
| Minimal installation, all tests, one sample film | GitHub, workflow "minimal install" | by hand, before a release |
| Standard installation | the test computer only; no workflow | before a release |
| Full installation (experimental) | the test computer only; no workflow, and no image generation on GitHub | see the tables here |

A green badge means that the unit tests passed. It does not mean that Standard or Full was installed.

## Started, but not checked

| Feature | State |
| --- | --- |
| Text to image, background removal (AMD) | Ran and wrote a file; the pictures were not judged |
| Upscaling, image to image | No result. The test was stopped because the computer became unstable while image generation was running; the cause is not known. Close other programs and run one graphics job at a time |

## Not tested
- The Arabic narration of earlier drafts: the voice was removed, because its licence is not stated
- A second computer, Windows 10, less than 32 GB of memory
- NVIDIA and Intel graphics cards, and real computers without a graphics card (Blender's EEVEE, the default for the podcast, may not work there)
- Remotion and Manim, the optional skill packs, `setup --reuse` with a real render
- Narration in languages other than English and German
- The podcast template without changes (its example film passed), blank template in 9:16 and 4K
- The workflow "minimal install" on GitHub
- An independent review by a second agent with the review packet

macOS and Linux are not supported: the installer downloads Windows programs.

Tried it on something else? Please open the issue form "It works (or not) on my computer".
