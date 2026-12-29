# Privacy

PromptFrame has no server, no account, no analytics and no telemetry. It never uploads your videos.

## What leaves your computer
| When | What | To |
| --- | --- | --- |
| You use Claude Code | your prompts, and the project files, images and command output that Claude reads | Anthropic, under [its terms](https://www.anthropic.com/legal/privacy) |
| Setup, or installing a component | normal download requests | GitHub, Hugging Face, npm, PyPI, Google (Chrome), gyan.dev (FFmpeg), blender.org |
| Claude checks a fact on the web | the search or address | the search provider and that website |
| You agree to an online HyperFrames command (`--allow-online`) | what that command needs | HyperFrames registry or its download servers |

Rendering, narration, captions, 3D and image generation work without internet after setup.

## How this is kept
- Tools start with a reduced environment: usage reporting is switched off, and variables that look like keys are removed.
- `studio hf` runs only commands that are known to work offline. Others stop until you allow them; commands with accounts, uploads or hosted rendering are blocked. Scenes that load files from another server are refused.
- Node tools get a private settings folder in the workspace instead of your user folder.
- ComfyUI, if installed, listens only on this computer (127.0.0.1) and only while it is running.
- Projects, videos, models and logs are in the workspace, which Git ignores.
- Each project keeps a local log of steps and times (`production/events.jsonl`) without texts, prompts, paths or keys. It is never sent.

Private footage: frames that Claude looks at are sent to Anthropic. To avoid that, run the `studio` commands yourself, without Claude Code.
