# Installation

## Requirements
Windows 11, 64-bit Intel or AMD. Windows 10 (version 1803 or newer) should work but is not tested. No administrator rights. See [Hardware](HARDWARE.md).

## What setup does
`studio setup` (or `.\studio setup` in PowerShell, `./studio setup` in Git Bash):

1. downloads a private Python with curl, which is part of Windows, and checks its SHA-256 value;
2. detects processor, memory, graphics card, free disk space and compatible tools;
3. shows every component with version, download size, disk size and licence, and asks;
4. downloads fixed versions, checks each file, unpacks it to a temporary name and moves it into place only when complete;
5. records what is installed.

It does not change PATH, the registry, Windows security settings or anything outside the studio folder and the workspace.

## Options
| Option | Meaning |
| --- | --- |
| `--minimal`, `--standard`, `--full` | the profile; you can go up later |
| `--dry-run` | show the plan and download nothing except the private Python |
| `--workspace DIR` | put tools, models and videos in another folder or drive. It must be new or empty. The studio remembers it. Quote paths with spaces |
| `--reuse` | use a compatible Node.js or FFmpeg that is already installed |
| `--gpu amd\|nvidia\|intel\|cpu` | choose the ComfyUI build yourself (Full profile) |
| `--add ID` | add one optional component, see `studio engines` |
| `--yes` | do not ask; `--accept-large` is also needed for files above 1 GB |

## Interrupted or failed
Run the same command again. Finished components are skipped, partial downloads continue, and a file with a wrong checksum is downloaded again.

## Optional extensions
- `studio engines install manim`: maths and physics animation.
- `studio engines install remotion`: React-based video. Remotion is free for individuals and small teams and needs a paid licence for larger companies; read its [licence](https://www.remotion.dev/license).
- `studio packs enable motion` or `threejs`: more design guides for Claude Code.

## Updating
Get the new repository version (`git pull`, or unpack the new ZIP over the old folder), then run `studio update`.

## Removing
1. `studio uninstall --all --dry-run` lists what would be removed and what stays, and changes nothing.
2. `studio uninstall --all` shows the same list and asks.

Deleted is only a file whose present content has the checksum on record for it: installed files, downloads and models, the caches that npm and uv filled during the installation, and the studio's own logs. Each file is read again right before it goes. Everything else stays and is named: projects, previews, exports, settings, files that you added to any folder, and installed files that you changed. Single parts: `studio engines remove <id>` and `studio models remove <id>`; both name what stops working without that part.

It refuses a folder that it cannot recognise as its own workspace, does not follow links to other folders, and waits while a setup or a production is running. In workspaces from before these records existed nothing can be proven, so those parts stay. `--legacy` moves their folders to `workspace\kept` for you to look at; it deletes nothing. Caches and temporary files without a record stay too and are listed.

To remove everything, copy what you want from `workspace\exports` and `workspace\projects`, then delete the folder yourself.
