# Architecture

```
prompt ── Claude Code ── studio plan ── studio next ── skills write: brief, script, storyboard, scenes
                              │
                         studio produce
   voice ─► word times ─► captions ─► 3D plate ─► music, effects, mix ─► check ─► measure ─► render ─► validate
  Kokoro     Whisper        HTML       Blender           NumPy          HyperFrames, Chrome, FFmpeg
```

Claude does the creative work and edits files. `studio` does the mechanical work and gives the same result for the same input. Neither needs a server.

| Folder | Contents |
| --- | --- |
| `.claude/` | skills, helper roles, rules and settings that Claude Code loads |
| `core/` | the `studio` command: `main.py` commands, `pipeline.py` production steps, `manifest.py` state, `tools.py` running programs, `director.py` route, next job and budget, `capabilities.py` what this computer can do, `events.py` local log, `media.py` technical checks, `quality.py` and `probe.mjs` release gates, `evidence.py` sources, `units.py` quantities, `specs.py` scene specifications, `creative.py` the creative plan in the storyboard, `sound.py` planned against mixed effects, `look.py` poses before the preview, `review.py` reviews, `locks.py` running work |
| `installer/` | `components.json` (every download: version, address, SHA-256, size, licence), download, setup, hardware, `ownership.py` what uninstall may remove |
| `engines/` | HyperFrames, Blender, Manim and Remotion: pinned dependencies and helper scripts |
| `config/` | picture formats and `director.json`, the routing rules |
| `integrations/` | narration, music, mixing, captions, images, video analysis |
| `templates/`, `examples/` | starting points and sample films |
| `packs/` | optional skills, off by default |
| `assets/` | fonts and sound effects that may be redistributed |
| `tests/` | automated tests |
| `workspace/` | ignored by Git: tools, models, projects, previews, exports |

## Decisions
- **Everything in one folder.** Tools and models live in the workspace with fixed versions. Nothing global changes. Uninstall removes only files that its records prove to be the studio's.
- **The first step needs only Windows.** `bootstrap.cmd` uses curl, tar and certutil to get a private Python; all else is Python.
- **A program directs, a model creates.** Which template, skills, checks and limits a film gets is decided by rules that can be tested, not from memory in each session. See [The Production Director](DIRECTOR.md).
- **State on disk.** `production/manifest.json` has 15 stages and a fingerprint of the inputs of each build step. A step runs only if its inputs changed. A `running` mark with a process number shows an interrupted step.
- **Files appear only when complete.** Downloads, plates and videos are written under a temporary name, checked, then moved. Exports get `_v2` instead of being replaced.
- **Done needs proof.** A final render is refused while a finding is open or the current preview has no accepted review. Approvals are bound to fingerprints of the file and its inputs and expire when one changes. Machine, creator, independent and human checks are reported apart. Programs cannot tell whether a source is right or whether the frames were really looked at. See [Quality checks](QUALITY.md).
- **Meaning is written down before it is drawn.** `scene_specs.json` says what a scene is meant to show; the probe measures the animation and `specs.py` compares.
- **Cheap checks first.** The scenes are measured, and may be photographed, before a film is drawn. One measurement serves the look, the preview and the report until the scenes change.
- **A decision beats a habit.** What the storyboard says about a scene counts more than what it says about the film, and both count more than the default of a template.
- **Geometry is not truth.** `specs.py` measures that an arrow leaves one thing, crosses another and ends at a third. Whether nature does that is a question for the sources and the reviewer, and the plan says which points no program can see.
- **Offline by default.** `studio hf` has a list of allowed commands; everything unknown counts as online.
- **Covered text is measured in the browser.** `probe.mjs` moves the film 15 times per second and asks Chrome which shape lies over each letter. It uses internal parts of the pinned HyperFrames version and stops with an error if they change.
- **The voice sets the timing.** Scene lengths follow the narration; animations use times relative to their scene.
- **Little context.** `CLAUDE.md` is short, a job card names the one to three files that a stage needs, and long references are separate files.
- **Isolation.** Tools get a cleaned environment without keys, usage reporting or other Python and Node settings.

## Add something
- **Component:** an entry in `installer/components.json`, a check in `core/tools.py`.
- **Skill:** a folder in `.claude/skills` with `SKILL.md`; keep the description short.
- **Template:** see [Templates](TEMPLATES.md).

Then run `studio test --unit --functional`.
