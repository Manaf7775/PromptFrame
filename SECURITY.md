# Security policy

## Report a problem
Use **Security → Report a vulnerability** on the GitHub page of this repository (private reporting). Please do not open a public issue for a vulnerability, and never include keys or personal files. This is a volunteer project, so there is no guaranteed response time. Only the latest release gets fixes.

## What the studio does to stay safe
- Setup downloads fixed versions over HTTPS. Single files are checked against SHA-256 values in `installer/components.json`; npm and Python packages against the hashes in their lock files. npm install scripts are off.
- Archives that try to write outside their folder are refused.
- It needs no administrator rights and does not change PATH, the registry, the execution policy, the firewall or antivirus settings.
- It opens no network port. The optional ComfyUI server listens on 127.0.0.1 only.
- Tools do not receive environment variables that look like keys.
- `.claude/settings.json` allows a short list of `studio` commands without asking. Everything else goes through Claude Code's own permission prompt.

## What to be aware of
- Claude Code runs commands on your computer. Read what it asks before you allow it, and be careful with "skip permissions" modes.
- Scene files are web pages with JavaScript, and `blender/plate.py` is a Python program. Open projects from strangers as you would open a program from a stranger.
- Text in a web page or document that Claude reads could try to give it instructions. The rules here tell Claude to treat such text as data; that lowers the risk but does not remove it.
- Checksums of Kokoro and Rhubarb were recorded by this project, because their publishers offer none.
