"""Which files in a workspace belong to PromptFrame, and what an uninstall may delete.

The rule: a file is deleted only when its present content has the SHA-256 that is on record for exactly this path. A name, a size,
a date or a folder is never enough.
  components   a record of every file, written at installation
  models       the checksum of the pinned release; the same for finished downloads
  cache        the files that npm and uv added while a component was being installed
  written      files that the studio itself writes, such as logs
Everything else stays and is listed. Links (symlinks, junctions, mount points) are never followed or removed.
Projects, previews and exports are never looked at.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import stat
import tempfile
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

from core.locks import RECORDS
from core.tools import StudioError, write_json
from installer.download import sha256

MARKER = ".ai-studio-workspace"
OLD_MARKER = "Folder made by AI Studio. Setup and uninstall use this file to recognise it."
UV_ZIP = ("uv-0.14.0.zip", "4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f")  # the same pin as bootstrap.cmd
MINE = ("projects", "previews", "exports", "kept")  # the user's folders
def _long(p: Path) -> str:
    s = str(p)
    return "\\\\?\\" + s if os.name == "nt" and not s.startswith("\\\\") else s


def is_link(p) -> bool:
    try:
        st = os.lstat(_long(Path(p)))
    except OSError:
        return False
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & 0x400)  # any NTFS reparse point


# ---------------------------------------------------------------- is this folder ours?
def unsafe_location(ws: Path) -> str | None:
    """Folders that can never be a workspace, whatever files are in them."""
    from core.paths import ROOT
    p = Path(os.path.abspath(ws))
    if p == Path(p.anchor):
        return "it is the root of a drive"
    home = Path.home()
    special = {home: "your user folder", **{home / d: f"your {d} folder" for d in ("Desktop", "Documents", "Downloads", "Pictures", "Videos", "Music")},
               ROOT: "the PromptFrame program folder"}
    if p == Path(tempfile.gettempdir()):
        return "it is the folder for temporary files"
    for var in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData"):
        if v := os.environ.get(var):
            special[Path(v)] = "a Windows system folder"
            if p.is_relative_to(Path(v)):
                return "it is inside a Windows system folder"
    for s, what in special.items():
        if p == s:
            return f"it is {what}"
        if s.is_relative_to(p):
            return f"it contains {what}"
    return None


def marker(ws: Path) -> dict | None:
    """The content of a valid workspace marker."""
    f = ws / MARKER
    if is_link(f) or not f.is_file() or f.stat().st_size > 4096:
        return None
    text = f.read_text(encoding="utf-8-sig", errors="replace").strip()
    if text == OLD_MARKER:
        return {"kind": "ai-studio-workspace", "format": 1}
    try:
        d = json.loads(text)
    except json.JSONDecodeError:
        return None
    return d if isinstance(d, dict) and d.get("kind") == "ai-studio-workspace" and d.get("format") == 2 and d.get("id") else None


def _old_workspace(ws: Path) -> bool:
    """Made before the marker existed. A state.json alone proves nothing: its content and the installed files have to agree."""
    from installer import catalog
    try:
        d = json.loads((ws / "state.json").read_text(encoding="utf-8"))
        comps = d["components"]
    except (OSError, json.JSONDecodeError, KeyError, TypeError):
        return False
    known = catalog.components()
    if not isinstance(comps, dict) or not comps or not all(i in known and isinstance(r, dict) and r.get("version") and r.get("at") for i, r in comps.items()):
        return False
    here = sum(all((ws / f["dest"]).exists() for f in c["files"]) if c["kind"] == "files" else
               (ws / c["dest"]).is_file() if c["kind"] == "file" else (ws / c["dest"] / c["check"]).exists() for c in (known[i] for i in comps))
    return here >= max(1, len(comps) / 2) and (ws / "envs" / "base").is_dir()


def verify(ws: Path) -> None:
    """Raise unless this folder is certainly a workspace of PromptFrame."""
    if why := unsafe_location(ws):
        raise StudioError(f"{ws} cannot be a workspace: {why}. Nothing was changed.")
    if not ws.is_dir():
        raise StudioError(f"there is no workspace at {ws}")
    if is_link(ws):
        raise StudioError(f"{ws} is a link to another folder. Nothing was changed. Use the real folder.")
    if not marker(ws) and not _old_workspace(ws):
        raise StudioError(f"{ws} is not recognised as a workspace of PromptFrame (no valid {MARKER} file). Nothing was changed.\n"
                          "       A state.json file alone is not enough, because other programs use that name too.")


def claim(ws: Path) -> None:
    """Write the marker of a new workspace, or bring an old one up to date. The folder must be empty or already ours."""
    if why := unsafe_location(ws):
        raise StudioError(f"{ws} cannot be the workspace: {why}. Choose a new folder with --workspace.")
    m = marker(ws)
    if m and m["format"] == 2:
        return
    if ws.is_dir() and not m and any(k.name not in (RECORDS, ".setup.lock") for k in ws.iterdir()) and not _old_workspace(ws):
        raise StudioError(f"{ws} already contains other files. Nothing was changed.\n       Choose a new or empty folder with --workspace.")
    write_json(ws / MARKER, {"kind": "ai-studio-workspace", "format": 2, "id": uuid.uuid4().hex,
                             "note": "Folder made by AI Studio. Setup and uninstall use this file to recognise it."})


# ---------------------------------------------------------------- records
def _record_file(ws: Path, cid: str) -> Path:
    return ws / RECORDS / "owned" / f"{cid}.json"


def walk(root: Path, links: list | None = None):
    """Every file below root (or root itself), without entering links."""
    if is_link(root):
        if links is not None:
            links.append(root)
        return
    if root.is_file():
        yield root
        return
    todo = [root]
    while todo:
        folder = todo.pop()
        try:
            entries = list(os.scandir(_long(folder)))
        except (FileNotFoundError, NotADirectoryError):
            continue
        for e in entries:
            p = folder / e.name
            if is_link(p):
                if links is not None:
                    links.append(p)
            elif e.is_dir(follow_symlinks=False):
                todo.append(p)
            else:
                yield p


def roots(ws: Path, cid: str, c: dict) -> list[Path]:
    res = [ws / f["dest"] for f in c["files"]] if c["kind"] == "files" else [ws / c["dest"]]
    return res + ([ws / "config" / "comfyui_model_paths.yaml"] if cid == "comfyui" else [])


def _entry(p: Path) -> list:
    st = os.stat(_long(p))
    return [st.st_size, st.st_mtime_ns, sha256(_long(p))]


def record(ws: Path, cid: str, places: list[Path]) -> int:
    """Write down every file that an installation has just created."""
    files = [f for r in places for f in walk(r)]
    with ThreadPoolExecutor(8) as ex:
        got = list(ex.map(_entry, files))
    write_json(_record_file(ws, cid), {"component": cid, "at": dt.datetime.now().isoformat(timespec="seconds"),
                                       "files": {f.relative_to(ws).as_posix(): e for f, e in zip(files, got)}})
    journal(ws, cid).unlink(missing_ok=True)
    return len(files)


def load_record(ws: Path, cid: str) -> dict | None:
    try:
        d = json.loads(_record_file(ws, cid).read_text(encoding="utf-8"))["files"]
        return d if isinstance(d, dict) else None
    except (OSError, json.JSONDecodeError, KeyError, TypeError):
        return None


def journal(ws: Path, cid: str) -> Path:
    """Exists while a component is being installed, so a stopped installation can continue in its own half-filled folder."""
    return ws / RECORDS / "installing" / cid


def _written(ws: Path) -> dict[str, str]:
    """{path: SHA-256} of the files that the studio wrote itself; the last entry counts."""
    res = {}
    try:
        for ln in (ws / RECORDS / "written.jsonl").read_text(encoding="utf-8").splitlines():
            try:
                rel, digest = json.loads(ln)
                res[rel] = digest
            except (ValueError, TypeError):
                continue
    except OSError:
        pass
    return res


@contextmanager
def writing(f: Path, ws: Path):
    """Around every write of a shared file. It is recorded only if it is new, or unchanged since the studio wrote it last."""
    try:
        rel = f.relative_to(ws).as_posix()
        ours = bool(marker(ws)) and (not f.exists() or _written(ws).get(rel) == sha256(f))
    except (OSError, ValueError):
        ours = False
    yield
    if ours:
        try:
            reg = ws / RECORDS / "written.jsonl"
            reg.parent.mkdir(parents=True, exist_ok=True)
            with open(reg, "a", encoding="utf-8") as h:
                h.write(json.dumps([rel, sha256(f)]) + "\n")
        except OSError:
            pass  # without a record the file simply stays


INSTALL_CACHES = ("cache/npm", "cache/uv")


@contextmanager
def caching(ws: Path):
    """Around npm and uv: records the cache files that appear meanwhile."""
    before = {f for d in INSTALL_CACHES for f in walk(ws / d)}
    try:
        yield
    finally:
        new = [f for d in INSTALL_CACHES for f in walk(ws / d) if f not in before]
        old = load_record(ws, "cache") or {}
        with ThreadPoolExecutor(8) as ex:
            old.update(zip((f.relative_to(ws).as_posix() for f in new), ex.map(_entry, new)))
        write_json(_record_file(ws, "cache"), {"component": "cache", "at": dt.datetime.now().isoformat(timespec="seconds"), "files": old})


# ---------------------------------------------------------------- what may go
class Plan:
    """remove: {file: (size, SHA-256 that it must still have at the moment of deletion)}"""

    def __init__(self, ws: Path):
        self.ws, self.remove, self.keep, self.unproven, self._ask = ws, {}, {}, [], {}

    def verify(self, p: Path, digest: str, otherwise: str):
        self._ask[p] = (digest, otherwise)

    def stay(self, p: Path, why: str):
        self.keep[p] = why

    def settle(self):
        """Read every candidate and compare its content with the record."""
        with ThreadPoolExecutor(8) as ex:
            got = ex.map(_digest, self._ask)
            for (p, (want, otherwise)), have in zip(self._ask.items(), got):
                if have == want:
                    self.remove[p] = (os.stat(_long(p)).st_size, want)
                else:
                    self.stay(p, otherwise if have else "it cannot be read")
        self._ask = {}

    @property
    def size(self) -> int:
        return sum(n for n, _ in self.remove.values())


def _digest(p: Path) -> str | None:
    try:
        return sha256(_long(p))
    except OSError:
        return None


def _blocked(ws: Path, p: Path) -> str | None:
    """A last check before a file is deleted: inside the workspace, not in the user's folders, not behind a link."""
    try:
        rel = p.relative_to(ws)
    except ValueError:
        return "it is outside the workspace"
    if ".." in rel.parts or not rel.parts:
        return "it is outside the workspace"
    if rel.parts[0].casefold() in MINE:
        return "it is in a folder for your own work"
    q = ws
    for part in rel.parts:
        q = q / part
        if is_link(q):
            return "it is behind a link"
    return None


def plan_component(plan: Plan, cid: str, c: dict) -> None:
    ws, rec = plan.ws, load_record(plan.ws, cid)
    pinned = {ws / f["dest"]: f["sha256"] for v in ([c, *c.get("variants", {}).values()]) for f in v.get("files", [])} if c["kind"] in ("file", "files") else {}
    if c["kind"] == "file" and c.get("sha256"):
        pinned[ws / c["dest"]] = c["sha256"]
    links: list[Path] = []
    for root in roots(ws, cid, c):
        if any(is_link(p) for p in [root, *root.parents][:len(root.relative_to(ws).parts)]):
            plan.stay(root, "a link; PromptFrame does not follow or remove links")
            continue
        if rec is None and not pinned:
            if root.exists():
                plan.unproven.append(cid)
                plan.stay(root, "installed before PromptFrame kept ownership records")
            continue
        for f in walk(root, links):
            e = (rec or {}).get(f.relative_to(ws).as_posix())
            if e is not None:
                plan.verify(f, e[2], "changed after the installation")
            elif f in pinned:
                plan.verify(f, pinned[f], "not the file that PromptFrame downloads")
            else:
                plan.stay(f, "not installed by PromptFrame")
    for p in links:
        plan.stay(p, "a link; PromptFrame does not follow or remove links")


def plan_shared(plan: Plan, comps: dict) -> None:
    """downloads, logs, cache and temp: folders that the studio shares with whatever the user put there."""
    ws, links = plan.ws, []
    known = {f["url"].rsplit("/", 1)[-1]: f["sha256"] for c in comps.values() for v in [c, *c.get("variants", {}).values()] for f in [v, *v.get("files", [])]
             if f.get("url") and f.get("sha256")} | {UV_ZIP[0]: UV_ZIP[1]}
    written, cache = _written(ws), load_record(ws, "cache") or {}
    for d in ("downloads", "logs", "cache", "temp"):
        for f in walk(ws / d, links):
            rel = f.relative_to(ws).as_posix()
            if d == "downloads" and f.parent == ws / d and f.name in known:
                plan.verify(f, known[f.name], "not the file that PromptFrame downloads")
            elif rel in written:
                plan.verify(f, written[rel], "changed after PromptFrame wrote it")
            elif rel in cache:
                plan.verify(f, cache[rel][2], "changed after the installation")
            elif d == "downloads" and f.suffix == ".part" and f.stem in known:
                plan.stay(f, "an unfinished download; it cannot be verified")
            else:
                plan.stay(f, "no record that PromptFrame wrote it")
    for p in links:
        plan.stay(p, "a link; PromptFrame does not follow or remove links")


def _remove(p: Path, digest: str) -> str | None:
    """Take the file out of its place, read it once more, and delete it only if it is still the recorded one. Otherwise put it back."""
    aside = p.with_name(f"{p.name}.{uuid.uuid4().hex[:8]}.ai-studio-check")
    os.replace(_long(p), _long(aside))  # from now on nobody can exchange it under its old name
    try:
        if not is_link(aside) and _digest(aside) == digest:
            os.chmod(_long(aside), 0o600)
            os.unlink(_long(aside))
            return None
    except OSError as ex:
        why = str(ex.strerror or ex)
    else:
        why = "it changed after the plan was made"
    if p.exists():
        return f"{why}; it is now called {aside.name}"
    os.replace(_long(aside), _long(p))
    return why


def execute(plan: Plan) -> dict[Path, str]:
    """Delete exactly the planned files, one by one, then the folders that became empty. Returns what could not be deleted."""
    failed, folders = {}, set()
    for p, (_, digest) in plan.remove.items():
        if why := _blocked(plan.ws, p):
            failed[p] = why
            continue
        try:
            if why := _remove(p, digest):
                failed[p] = why
                continue
        except FileNotFoundError:
            pass
        except OSError as ex:
            failed[p] = str(ex.strerror or ex)
            continue
        folders.update(q for q in p.parents if plan.ws in q.parents)
    _prune(folders)
    return failed


def _prune(folders) -> None:
    for d in sorted(folders, key=lambda q: -len(q.parts)):
        try:
            if not is_link(d):
                os.rmdir(_long(d))  # refuses a folder that still holds something
        except OSError:
            pass


def move_away(ws: Path, cid: str, places: list[Path]) -> Path:
    """Move files to kept/ inside the workspace. Nothing is deleted."""
    dest = ws / "kept" / f"{cid}-{dt.datetime.now():%Y%m%d-%H%M%S}"
    for p in places:
        if why := _blocked(ws, p):
            raise StudioError(f"{p} was not moved: {why}")
        q = dest / p.relative_to(ws)
        os.makedirs(_long(q.parent), exist_ok=True)
        os.replace(_long(p), _long(q))
    _prune({q for p in places for q in p.parents if ws in q.parents})
    return dest


def set_aside(ws: Path, cid: str, c: dict) -> Path | None:
    """Make room for a new version: remove the unchanged old files; move files that the user added or changed to kept/."""
    plan = Plan(ws)
    plan_component(plan, cid, c)
    plan.settle()
    failed = execute(plan)
    if failed:
        raise StudioError(f"could not replace {cid}; a program may still be using it:\n       " + "\n       ".join(f"{p}: {w}" for p, w in list(failed.items())[:5]))
    rest = {p: w for p, w in plan.keep.items() if p.exists() and not is_link(p)}
    if any(is_link(p) for p in roots(ws, cid, c)):
        raise StudioError(f"the folder of {cid} is a link to another place. Nothing there was changed; remove the link yourself first.")
    if not rest:
        return None
    return move_away(ws, cid, [*rest])


def dependents(cid: str, state: dict) -> list[str]:
    """Installed components that stop working without this one."""
    from installer import catalog
    comps, hit = catalog.components(), {cid}
    while more := {i for i in state["components"] if i in comps and i not in hit and hit & set(comps[i].get("requires") or [])}:
        hit |= more
    return sorted(hit - {cid})
