# API keys

**PromptFrame needs no API keys.** Narration, captions, music, images and rendering run on your computer.

- **Claude Code** signs in by itself. Never put that login into this folder.
- **Paid providers** (voices, video or image services) are not included. The studio also hides variables that end in `_API_KEY`, `_TOKEN` or `_SECRET` from its tools, so a key that is already on your computer cannot switch on a paid service.
- **Hosted HyperFrames functions** (cloud rendering, publishing, accounts) are blocked in the `studio hf` command.

If you add a service of your own, keep its key in a `.env` file in this folder. Git ignores that file, and `.claude/settings.json` tells Claude Code not to read it. Load it only in your own script. `.env.example` shows the one setting the studio itself knows; set it as an environment variable. Never paste keys into a prompt, a project or an issue.
