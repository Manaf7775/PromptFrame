# Troubleshooting

Start with `studio doctor`. It names what is missing and the command that fixes it. Logs are in `workspace\logs`.

## Setup
| Problem | What to do |
| --- | --- |
| `'studio' is not recognized` | Open the terminal in the folder that contains `studio.cmd`. In PowerShell write `.\studio` |
| "Windows protected your PC", or an antivirus warning | Do not switch protection off. Check that you downloaded from the official repository page. If one file was removed, restore or allow only that file if you trust it, then run setup again |
| A download fails or is slow | Run the same command again; it continues. Behind a company proxy, set `HTTPS_PROXY` first |
| "SHA-256 mismatch" | The file was damaged or changed. Run setup again. If it stays, open an issue with the component name |
| Not enough disk space | `studio setup --minimal --workspace "D:\PromptFrame Workspace"` |
| Path errors | Use a short folder such as `D:\promptframe`. Very long paths and synchronised folders such as OneDrive cause problems |
| "Another setup is running" | Wait for the other window. If there is none, close all terminals and try again |
| Uninstall refuses the folder | It found no proof that the folder is a workspace of the studio, or work is still running. The message says which. `studio uninstall --all --dry-run` shows the plan |
| "works offline by default" | The command would use the internet. If you want that, repeat it with `studio hf --allow-online …` |

## Making videos
| Problem | What to do |
| --- | --- |
| "the budget of this production is used up" | The set number of previews or repairs is reached. Nothing is lost and nothing is approved. Read what is still open and say whether Claude should go on; see [The Production Director](DIRECTOR.md) |
| A plan says `ask` or `CONFLICT` | A tool is missing, or the request contradicts itself. Install it, accept the substitute it describes, or change the request |
| "changed after it was accepted" | The text of an accepted review was edited. Read it again and accept it again |
| Claude does not know the skills | Start Claude Code in the folder with `CLAUDE.md`; see [Connect Claude Code](CLAUDE_CODE.md) |
| The computer slept or crashed | Say "continue my video", or run `studio produce <project>`. Finished steps are kept and 3D frames continue where they stopped |
| "blender is not installed" and similar | The message names the command, usually `studio setup --standard` |
| "open problem(s)" and no final film | Intended. The list names time, place and fix; `studio qa <project>` checks again. Exceptions need a reason, see [Quality checks](QUALITY.md) |
| "nobody has accepted it yet" (exit code 4) | The final waits for a review of the preview: `studio review <project> --preview`. Only trying something out: `studio produce <project> --dev` |
| A stage is open again | Its scenes, script, sources or specification changed after the approval. Review it again; only the changed scenes are shown |
| "delivered is not done" | The message lists what is missing. `studio review <project>` makes the sheets to look at |
| The render is slow | Use `--preview-only` while you work. Close other programs. 3D is the slowest part |
| The render stops for lack of memory | Close browsers and other large programs, then run it again |
| Captions show wrong words | Correct the script, not the captions; they use the script's spelling. Write numbers and names as they are spoken |
| A name is pronounced wrongly | Spell it by sound in the script, for example "Nyoo-ton" |
| No sound, or too quiet | `studio validate <video>` measures it. The target is −14 LUFS |
| Old version of a video opens | Exports are never overwritten: look for `_v2`, `_v3` |

## Image generation
| Problem | What to do |
| --- | --- |
| "ComfyUI is not running" | `studio comfy start`, and `studio comfy stop` afterwards |
| Out of video memory | Close games and browsers, use a smaller size |
| AMD card not used | The ROCm build supports recent Radeon cards only. Update the driver from AMD |

## Ask for help
Open an issue with the output of `studio doctor`. Remove your user name from paths first, and never post keys.
