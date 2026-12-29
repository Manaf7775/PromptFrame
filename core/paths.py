"""Where things live. Nothing here depends on a user name, a drive letter or a previous installation.

ROOT       the cloned repository (read-only at run time)
WORKSPACE  everything downloaded, rendered or recorded; default <repo>/workspace, or the folder given to
           `studio setup --workspace <dir>`, or the AI_STUDIO_WORKSPACE variable
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / ".studio-local"


def _workspace() -> Path:
    v = os.environ.get("AI_STUDIO_WORKSPACE")
    if v:
        return Path(v).resolve()
    py = LOCAL / "python.txt"  # <workspace>/envs/base/Scripts/python.exe, written by setup
    if py.exists():
        return Path(py.read_text(encoding="utf-8").strip()).parents[3]
    return ROOT / "workspace"


WORKSPACE = _workspace()
PROJECTS = WORKSPACE / "projects"
EXPORTS = WORKSPACE / "exports"
PREVIEWS = WORKSPACE / "previews"
TOOLS = WORKSPACE / "tools"
ENVS = WORKSPACE / "envs"
ENGINES = WORKSPACE / "engines"
MODELS = WORKSPACE / "models"
CACHE = WORKSPACE / "cache"
DOWNLOADS = WORKSPACE / "downloads"
TEMP = WORKSPACE / "temp"
LOGS = WORKSPACE / "logs"
STATE = WORKSPACE / "state.json"

TEMPLATES = ROOT / "templates"
SHARED = TEMPLATES / "_shared"
PRESETS = ROOT / "config" / "presets"
FONTS = ROOT / "assets" / "fonts"
SFX = ROOT / "assets" / "sfx"
EXAMPLES = ROOT / "examples"


def show(p) -> str:
    """Path for messages: relative to the workspace or repository when possible (no personal folders in logs)."""
    p = Path(p)
    for base, name in ((WORKSPACE, "workspace"), (ROOT, "")):
        try:
            return (Path(name) / p.resolve().relative_to(base)).as_posix()
        except ValueError:
            continue
    return str(p)
