# Connect Claude Code

PromptFrame has no window of its own: Claude Code is the interface. The repository contains the instructions (`CLAUDE.md`), the skills (`.claude/skills`) and helper roles (`.claude/agents`) that Claude Code loads by itself when you open this folder.

1. Install Claude Code from the [official guide](https://code.claude.com/docs/en/setup). It needs a paid Claude plan or API credit.
2. Open it in this folder: run `claude` in a terminal here, or pick this folder in the desktop app or your editor's extension.
3. Confirm that you trust the folder. Claude Code asks because project settings can allow commands; here they allow only some `studio` commands. You can read them in `.claude/settings.json`.
4. Type `/` to see the skills, or simply describe a video.

**Skills missing?** Claude Code must be started in the folder that contains `CLAUDE.md`, not one above or below it. Restart it after `studio packs enable`.

**Permissions.** Claude Code asks before commands it has no permission for. Allow `studio` commands. Creating a project and scenes means writing files, which "accept edits" mode does without asking each time.

**Usage.** A video needs many steps, so it uses more of your plan than a short chat. Shorter films and templates use less. Rendering happens on your computer and uses none.

**Your own skills.** Personal skills in your user folder still work and can overlap with the ones here. If Claude picks the wrong one, name the skill: `/video …`.
