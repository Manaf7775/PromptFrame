"""Locks that the system releases when a process ends, however it ends. Used to keep setup, uninstall and productions apart."""
from __future__ import annotations

import atexit
import os
from pathlib import Path

RECORDS = ".ai-studio"  # inside the workspace: ownership records, activity and uninstall locks


def try_lock(path: Path):
    """An open, locked file, or None when another process (or another handle) holds it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    f = open(path, "a+")
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return f
    except OSError:
        f.close()
        return None


def working(workspace: Path, what: str) -> None:
    """Announce that this process uses the workspace. Raises BlockingIOError while an uninstall is running."""
    if not workspace.is_dir():
        return
    base = workspace / RECORDS
    mine = base / "active" / f"{os.getpid()}.lock"
    held = try_lock(mine)
    mine.with_suffix(".txt").write_text(what, encoding="utf-8")

    def done():
        if held:
            held.close()
        for f in (mine, mine.with_suffix(".txt")):
            try:
                f.unlink(missing_ok=True)
            except OSError:
                pass
    atexit.register(done)
    gate = try_lock(base / "uninstall.lock")
    if not gate:
        raise BlockingIOError("an uninstall is running in this workspace")
    gate.close()


def others(workspace: Path) -> list[str]:
    """What other studio processes are doing in this workspace right now."""
    res = []
    for f in (workspace / RECORDS / "active").glob("*.lock"):
        if f.stem == str(os.getpid()):
            continue
        note = f.with_suffix(".txt")
        held = try_lock(f)
        if held:  # its process is gone
            held.close()
            for x in (f, note):
                x.unlink(missing_ok=True)
        else:
            res.append(f"studio {note.read_text(encoding='utf-8') if note.exists() else 'command'} (process {f.stem})")
    return res
