<div align="center">

# PromptFrame

**From prompt to production.**

A local-first, AI-assisted video production environment for [Claude Code](https://claude.com/claude-code).
You describe a video in plain words. Claude writes and directs it. Your own computer animates, narrates, scores and renders it.

[![Tests](https://github.com/Manaf7775/PromptFrame/actions/workflows/tests.yml/badge.svg)](https://github.com/Manaf7775/PromptFrame/actions/workflows/tests.yml)
[![Licence: Apache-2.0](https://img.shields.io/badge/licence-Apache--2.0-blue.svg)](LICENSE)
![Status: experimental alpha](https://img.shields.io/badge/status-experimental%20alpha-orange.svg)
![Platform: Windows 11](https://img.shields.io/badge/platform-Windows%2011-0078D4.svg)

[Quick start](#quick-start) · [What it makes](#what-it-can-make) · [How it works](#how-it-works) · [Commands](#commands) · [Known issues](#known-issues-and-limits) · [Documentation](#documentation)

</div>

![Frames from the four sample films: a stickman story, an explainer, a 3D podcast and a motion graphics reel](docs/images/gallery.jpg)

> [!NOTE]
> **Version 0.1.0-alpha.** This is an early release that has been tested on one Windows 11 computer. Expect rough edges, and look at every video before you publish it.
> PromptFrame is an independent community project. It is not made, endorsed or supported by Anthropic.

## Why PromptFrame

- **Plain words in, an editable project out.** You get the MP4 and also its script, storyboard, scenes and sound. Ask for a change and only the affected parts are made again.
- **Production runs on your computer.** Animation, narration, captions, music, 3D and rendering are local. There is no render service, no watermark and no key for a video or voice API.
- **A program keeps order, a model creates.** Claude has the ideas and writes the scenes. A rule-based Production Director picks the route, sets limits and hands out one job at a time.
- **Checks that look at the picture.** Covered text, unreadable captions, clipped sound, black frames and leftover template text are measured before a final film is made.
- **You keep the last word.** PromptFrame cannot judge taste or truth. Creative review by a person stays part of the work.

## What it can make

| Kind of video | Say, for example | Profile | State |
| --- | --- | --- | --- |
| Stickman stories, cliffhangers with a vote | "A stickman finds a door in a field. End on an A or B question" | Minimal | Sample film |
| Motion graphics, kinetic type, promos | "A 20-second launch reel for my app, bold type, cuts on the beat" | Minimal | Sample film |
| Simple explainers | "Explain why the sky is blue, for teenagers, 30 seconds" | Minimal | Sample film. Check the facts yourself |
| 3D podcast with lip sync | "A human and a robot discuss strong passwords, funny but correct" | Standard | Sample film, vertical only |
| Original 3D short films | "A 30-second vertical 3D film about loneliness, no narration, emotional music" | Standard | Works; each film is built from code, so it takes longer |
| Films without narration | "No voice, only music and sound effects" | Minimal | Tested automatically |
| Captions, or a new cut, for your own footage | "Cut the best 20 seconds out of this clip and make it vertical" | Standard | Little tested |
| Generated still images, background removal, upscaling | "Use a generated misty forest as the background" | Full | Experimental |
| Technical and scientific explainers | "Show how a heat pump works" | Minimal | Experimental. Needs review by somebody who knows the subject |

PromptFrame does not generate realistic video clips and does not clone voices.

### Formats

| Name | Size | For |
| --- | --- | --- |
| `vertical` | 1080 × 1920 | Instagram Reels, TikTok, YouTube Shorts |
| `youtube` | 1920 × 1080 | landscape video |
| `square` | 1080 × 1080 | feed posts |
| `cinema4k` | 3840 × 2160 | large screens |

Films may be 5 to 600 seconds long, but only films of about a minute or less have been tried. The four designed templates are vertical; other formats start from the `blank` template.

### Example prompts

```text
Create a 30-second vertical animated video about loneliness, with an original character,
emotional music, cinematic lighting and a meaningful ending. No narration.
```
```text
A stickman tries to return a library book that is 40 years late. Funny, 30 seconds, end with an A or B question.
```
```text
A 20-second ad for a fictional coffee brand called "Morning Shift". Warm colours, one slogan, no invented reviews.
```
```text
Erkläre in 30 Sekunden, warum der Himmel blau ist. Auf Deutsch.
```

A good prompt says what it is about, who it is for, how long, and what mood. [More examples](docs/EXAMPLE_PROMPTS.md)

## Quick start

You need Windows 11 and Claude Code with your own account.

1. **Get the files.** Press **Code → Download ZIP** and unpack it, or use Git:
   ```
   git clone https://github.com/Manaf7775/PromptFrame.git
   cd PromptFrame
   ```
2. **Open a terminal in the folder.** In File Explorer, click the address bar, type `cmd` and press Enter.
3. **Install.** Setup lists every download with its size and licence, and asks before it starts.
   ```
   studio setup --minimal
   ```
4. **Check it**, then build a sample film:
   ```
   studio doctor
   studio demo stickman
   ```
5. **Start Claude Code in the same folder** and ask for a video:
   ```
   claude
   ```

In PowerShell write `.\studio` instead of `studio`. Finished videos are in `workspace\exports`, drafts and sample films in `workspace\previews`.

## Requirements

| | |
| --- | --- |
| **System** | Windows 11, 64-bit Intel or AMD. Windows 10 (1803 or newer) should work but is untested. macOS and Linux are not supported yet |
| **Claude Code** | Needed to make videos from prompts. It is a separate product of Anthropic and needs a paid Claude plan or API credit. [Install guide](https://code.claude.com/docs/en/setup) |
| **Not needed** | Python, Node.js, FFmpeg, Git, an administrator account, or any other account or API key. Setup downloads private copies of its tools |

## Installation profiles

| Profile | Adds | Download | Disk | Memory (planning value) | Command |
| --- | --- | --- | --- | --- | --- |
| **Minimal** | 2D animation, English narration, captions, music, sound effects, rendering | about 1 GB | about 2 GB | 8 GB, better 16 GB | `studio setup --minimal` |
| **Standard** | Blender, lip sync, German voice, captions in other languages, video analysis | about 1.9 GB | about 4 GB | 16 GB | `studio setup --standard` |
| **Full** *(experimental)* | ComfyUI with Stable Diffusion XL, background removal, upscaling | about 11 GB | about 18 GB | 16 GB, better 32 GB, and a graphics card with about 8 GB | `studio setup --full` |

Each profile includes the one above it, and you can go up later with the same kind of command. Leave some extra space for your films; 3D films need several gigabytes while they are made. Useful options: `--dry-run` shows the plan, `--workspace "D:\Folder"` keeps tools and videos on another drive.

Setup changes no PATH, registry or security settings. If it is interrupted, run the same command again. [Installation in detail](docs/INSTALLATION.md)

**Full is experimental.** Text to image and background removal have run, but nobody has judged the pictures. Upscaling and image to image have not been verified: the test computer became unstable during image generation and the test was stopped. Start with Minimal or Standard.

### Hardware

| Hardware | State |
| --- | --- |
| No graphics card | Enough for Minimal by design; only simulated so far. Blender would be slow |
| AMD Radeon | Tested with one card (RX 9070 XT, 16 GB) |
| NVIDIA, Intel Arc | Builds are provided, untested |

Everything was tested on **one** computer. If you try another one, please [tell us how it went](https://github.com/Manaf7775/PromptFrame/issues/new/choose). [Hardware](docs/HARDWARE.md) · [What was tested](docs/COMPATIBILITY.md)

## How it works

```mermaid
flowchart LR
  U([You]) -->|plain words| C[Claude Code<br/>ideas, script, scenes]
  C <-->|studio plan / next| D[Production Director<br/>route, limits, one job at a time]
  C -->|writes files| P[(Project folder)]
  P --> S[studio produce]
  subgraph Local tools
    S --> V[Voice<br/>Kokoro, Piper]
    S --> B[3D<br/>Blender]
    S --> M[Music, effects, mix<br/>NumPy, FFmpeg]
    V --> K[Captions<br/>Whisper timing]
    K --> H[Scenes<br/>HyperFrames, GSAP]
    B --> H
    M --> H
  end
  H --> Q{Checks}
  Q -->|problems| C
  Q -->|preview| R[Review<br/>Claude and you]
  R -->|changes| C
  R -->|accepted| F([Final MP4])
```

### The Production Director

The Director is a small program with written rules. It contains no AI model, so the same request on the same computer gives the same route.

1. **Plan.** Claude turns your words into fields such as kind, length, platform and needs. The Director compares them with the tools that are really installed. The answer is `ready`, a question for you, or a reason why it cannot be done.
2. **Direct.** `studio next` hands out one job card at a time: what to read, what to write, what counts as finished.
3. **Limit.** Previews and repair rounds have a budget. When it is used up, Claude has to ask you.
4. **Remember.** All state is in the project folder. Close everything, come back tomorrow and say "continue my film".

It decides what comes next. It does not decide whether the film is good. [More about the Director](docs/DIRECTOR.md)

### Engines and tools

| Part | Used for | Profile | State |
| --- | --- | --- | --- |
| [HyperFrames](https://github.com/heygen-com/hyperframes) with GSAP and three.js | scenes, type, captions, rendering | Minimal | Main engine |
| [FFmpeg](https://ffmpeg.org) | encoding, mixing, measuring | Minimal | Main tool |
| [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) | English narration and seven more languages | Minimal | English tested |
| [whisper.cpp](https://github.com/ggml-org/whisper.cpp) | word timing for captions | Minimal | Tested |
| Music generator and 17 CC0 effects | original music and sound | Minimal | Tested; the default music is simple |
| [Blender](https://www.blender.org) | 3D characters, scenes and lighting | Standard | Tested |
| [Rhubarb](https://github.com/DanielSWolf/rhubarb-lip-sync) | lip sync | Standard | Tested |
| [Piper](https://github.com/OHF-Voice/piper1-gpl) | German narration, or a voice of your own | Standard | Short test |
| [ComfyUI](https://github.com/Comfy-Org/ComfyUI) with SDXL, BiRefNet, Real-ESRGAN | images, background removal, upscaling | Full | Experimental |
| [Manim](https://www.manim.community) | maths animation | `studio engines install manim` | Untested here |
| [Remotion](https://www.remotion.dev) | React video | `studio engines install remotion` | Untested here; own licence |

### Skills

Claude Code loads 20 skills and 5 helper roles from this folder. You can use plain words, or name a skill:

| For | Skills |
| --- | --- |
| Whole videos | `/video` `/reel` `/explainer` `/stickman` `/podcast` `/commercial` `/animate` |
| Single steps | `/storyboard` `/voiceover` `/captions` `/sound-design` `/blender-scene` `/render` `/review-video` |
| Pictures and footage | `/generate-image` `/thumbnail` `/analyze-video` `/edit-footage` |
| Help | `/studio-help`, and `/hyperframes` for scene code |

Two optional packs add 16 design guides: `studio packs enable motion` and `studio packs enable threejs`.

## Your first video

Open Claude Code in the PromptFrame folder and describe the film. Claude then

1. names the choices it made, and asks if something important is missing;
2. writes the brief, the script (if there is a voice) and the storyboard;
3. builds the scenes, narration, music and captions;
4. measures and corrects them, then shows you a preview;
5. renders the final MP4 when the preview has been accepted.

A sample film takes about one to six minutes to render on the test computer. A new film takes longer, because Claude has to write it. A video uses more of your Claude plan than a short chat; rendering itself uses none.

### Changing a video

Say what you want in the same or a later session:

> The second scene is too slow. Shorten it and make the title larger.

> Keep the picture. Replace the music with something warmer.

> Continue my library book video.

Unchanged voice, music and 3D frames are reused. An earlier export is never replaced: the new one is called `_v2`.

## Project structure

```text
PromptFrame/
├─ CLAUDE.md, .claude/      instructions, skills and helper roles for Claude Code
├─ core/                    commands, Production Director, pipeline, checks
├─ installer/               setup, pinned downloads, uninstall
├─ engines/, integrations/  adapters for the tools above
├─ templates/, examples/    starting points and the sample films
├─ packs/, assets/          optional skills; fonts and sound effects
├─ docs/, tests/
└─ workspace/               created by setup and ignored by Git
   ├─ projects/<name>/      brief, script, storyboard, scenes, sound, reviews
   ├─ previews/  exports/   drafts and finished videos
   └─ tools/  engines/  envs/  models/
```

Back up `workspace\projects` and `workspace\exports`. They are your work, and Git does not store them.

## Commands

Claude Code runs these for you. They also work by hand.

| Command | Purpose |
| --- | --- |
| `studio setup --minimal \| --standard \| --full` | install a profile |
| `studio doctor` | check hardware, tools and models |
| `studio capabilities` | what this computer can do, and what is missing |
| `studio demo stickman \| explainer \| motion-graphics \| podcast` | build a sample film |
| `studio plan <project> --kind story --prompt "…"` | start or change a production |
| `studio next <project>` | the next job |
| `studio status [<project>]` | your projects, or the stages of one |
| `studio look <project>` | photographs of the scenes before a preview |
| `studio produce <project> [--preview-only]` | voice, 3D, sound and render; repeats only what changed |
| `studio qa <project>` · `studio review <project>` | measured problems · sheets for a review |
| `studio validate <video>` | technical check of a finished file |
| `studio engines` · `studio models` · `studio packs` | optional parts |
| `studio test` | automated tests |
| `studio update` · `studio uninstall` | update or remove the installed tools |

`studio help` shows all of them.

## Privacy and offline use

| | |
| --- | --- |
| **Stays on your computer** | rendering, narration, captions, music, 3D, image generation, your project files and videos |
| **Goes to Anthropic** | your prompts, and the project files, images and command output that Claude Code reads |
| **Uses the internet** | Claude Code itself, setup, and web research when a film needs facts |
| **Never happens by itself** | uploading or publishing a video, usage reporting by PromptFrame, a paid service |

After setup, the `studio` commands work offline. Making a film from a prompt needs Claude Code and therefore a connection. [Privacy](docs/PRIVACY.md) · [API keys](docs/API_KEYS.md)

## Known issues and limits

- **Facts are not guaranteed.** The checks compare words, numbers, units and drawn positions with sources and a specification that Claude writes itself. They cannot tell whether a source, or an explained mechanism, is right. In our own tests, technical explainers repeatedly showed something wrong while many checks passed.
- **Claude reviews its own creative work.** A film marked "Creator reviewed" has not been seen by an independent person. Watch it, and listen to it.
- **Sound is measured, not heard.** Loudness and timing are checked. Whether the music fits is for you to judge.
- **Generated music is simple.** You can use your own licensed file.
- **Results vary** from run to run, and a first version often needs a change.
- **Long lists of small findings** can hide the important one.
- **3D characters are built from code** and look stylised. Walking and other natural movement is a weak point.
- **One computer.** Second computers, Windows 10, NVIDIA and Intel cards and small memory sizes are untested.
- **Languages:** English is tested, German briefly. Spanish, French, Hindi, Italian, Japanese, Portuguese and Chinese are untested. No Arabic voice is included, because the licence of the usual one is not stated; captions from right to left are supported, and you can add a voice.

## Troubleshooting

| Problem | What to do |
| --- | --- |
| `'studio' is not recognized` | Open the terminal in the folder with `studio.cmd`. In PowerShell write `.\studio` |
| A download stopped | Run the same setup command again. It continues |
| Claude does not know the skills | Start Claude Code in the folder that contains `CLAUDE.md` |
| The computer crashed while rendering | Run `studio produce <project>`, or tell Claude to continue |
| Something else | `studio doctor`, then [Troubleshooting](docs/TROUBLESHOOTING.md) |

## Uninstalling

```
studio uninstall --all --dry-run
studio uninstall --all
```

The first command only shows what would go. The second one asks first. Only files that PromptFrame can prove it installed are removed; your projects, previews and exports stay. To remove everything, save your videos and then delete the folder.

## Documentation

| Start | Use | Understand |
| --- | --- | --- |
| [Quick start](docs/QUICK_START.md) | [Example prompts](docs/EXAMPLE_PROMPTS.md) | [Architecture](docs/ARCHITECTURE.md) |
| [Installation](docs/INSTALLATION.md) | [Templates](docs/TEMPLATES.md) | [Production Director](docs/DIRECTOR.md) |
| [Connect Claude Code](docs/CLAUDE_CODE.md) | [Models and voices](docs/MODELS.md) | [Quality checks](docs/QUALITY.md) |
| [Hardware](docs/HARDWARE.md) | [Troubleshooting](docs/TROUBLESHOOTING.md) | [Compatibility](docs/COMPATIBILITY.md) |

## Roadmap

More tested computers and graphics cards first, then landscape versions of the templates, reusable character kits, more tested languages, and macOS and Linux later. These are ideas, not promises. [Roadmap](docs/ROADMAP.md) · [Changelog](CHANGELOG.md)

## Contributing and security

Test results from other computers are the most useful contribution now. See [Contributing](CONTRIBUTING.md). Please report security problems privately, as described in the [Security policy](SECURITY.md).

## Licence

PromptFrame's own code and content use the [Apache License 2.0](LICENSE). This licence **does not cover** the programs and models that setup downloads, or the parts by others in this repository. They keep their own licences, listed in the [third-party notices](THIRD_PARTY_NOTICES.md). Four need your attention:

- **GSAP** is free of charge, also for commercial videos, but it is not open source. Its licence forbids use in no-code animation builders that compete with Webflow.
- **Remotion** (optional) is free for individuals, non-profit organisations and companies of up to three people. Larger companies need a paid licence.
- **Stable Diffusion XL** (Full profile) comes with use restrictions.
- **FFmpeg, Blender, Piper, espeak-ng and ComfyUI** use the GPL. PromptFrame runs them as separate programs and does not redistribute them.

You own the videos you make, as far as the material you put into them allows. Check the licence of every picture, sound, voice or model that you add.
