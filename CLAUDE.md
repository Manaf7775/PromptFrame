# PromptFrame: a prompt-driven video studio for Claude Code

The user describes a video; you make it with the local tools in this repository and hand over a validated MP4. Work in this folder. It is an independent community project, not an Anthropic product.

## Running commands
Every tool goes through one command, written `studio …` in all skills:
- Bash tool: `./studio <command>` from the repository root
- PowerShell or cmd: `.\studio.cmd <command>`

Stay in the repository root: do not `cd`, and write or change project files with the Write and Edit tools, not with shell text commands. That avoids permission questions. `studio voice` refits scene times in `index.html`, so read that file again afterwards.

`studio help` lists the commands. `studio doctor` shows what works on this computer. If it says nothing is installed, tell the user what `studio setup --minimal` downloads (about 1 GB; `studio setup --minimal --dry-run` prints the plan) and run it with `--yes` once they agree. Use a 10 minute timeout, or run it in the background, for `setup`, `produce`, `plate` and `render`.

## Where things are
Projects, previews and finished videos are in the workspace: `workspace/` here, or the folder chosen in setup. `studio status` prints the paths. Repository files (`core/`, `engines/`, `templates/`…) are the tool itself: edit a production in its project folder, not in `templates/`.

## Making a video
Any request for a video, also in plain words: load `/video` and follow it. The user needs no commands. The Production Director in the studio picks template, engine, skills, reviews and budget, and hands out one job at a time:

1. `studio plan <project> --prompt "<the user's words>" --kind <K> …`: you turn the request into fields, the studio checks them against this computer.
2. `studio next <project>`: one card with the files to read, what to write and the command to run. Repeat until it says `finished`.

Do not load the kind skills (`/reel`, `/explainer`, `/podcast`, `/stickman`, `/commercial`) or read the whole project in advance; the cards name them when they are needed. A single task without a production, such as a thumbnail or checking a file, goes straight to its own skill.

Choose sensible defaults, say them in one line and start. After an interruption `studio next <project>` goes on where it stopped.

## Engine
HyperFrames (HTML and GSAP) is the default. Blender is for 3D characters and products (Standard profile). ComfyUI makes images (Full profile). Manim and Remotion are optional extensions; Remotion has its own licence, so mention it before installing. The plan chooses; use one engine per film unless combining clearly helps.

## Changing the studio itself
Run `studio test` after changes. Files use UTF-8. `docs/ARCHITECTURE.md` explains the parts, `docs/QUALITY.md` the checks and reviews.
