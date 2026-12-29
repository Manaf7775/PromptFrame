---
name: studio-help
description: "Set up, check, repair or extend PromptFrame: installation, missing tools, engines, models, disk space, failed or interrupted work. Use when a studio command fails, something is not installed or the user asks what the studio can do."
---

# /studio-help

- `studio capabilities`: what this computer can do, and what is missing for each kind of film.
- `studio doctor`: hardware, tools, models, disk. `studio test`: automated tests; `--functional` also makes a short real video.
- First installation: `studio setup --minimal`. Bigger: `--standard`, `--full`. Show the user the plan (`--dry-run`) with sizes and licences first, and let them decide. Add `--yes` only after they agree, and `--accept-large` only when they agreed to a download over 1 GB.
- Single parts: `studio engines`, `studio models`, then `install <id>` or `remove <id>`.
- Removing: `studio uninstall --all --dry-run` lists what would go and what stays. Show that list and let the user decide; never add `--yes` on your own. Folders that belong to the user stay.
- Interrupted installation, render or production: run the same command again.
- Unfinished film: `studio status`, then `studio next <project>` and `/video`.
- Extra motion skills: `studio packs`.
- Findings, waivers and reviews: `docs/QUALITY.md`.
- Known problems: `docs/TROUBLESHOOTING.md`.

Never solve a problem by turning off security software, changing the execution policy, using administrator rights or editing files in `workspace/tools`.
