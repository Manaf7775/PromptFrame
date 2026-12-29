"""The production manifest (<project>/production/manifest.json): stages, build fingerprints, interruption marker."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import time
import unicodedata
from pathlib import Path

from core.paths import PRESETS, PROJECTS
from core.tools import StudioError, write_json

STAGES = ["brief", "concept", "script", "voice", "storyboard", "assets", "scenes", "check",
          "preview", "review", "final", "validate", "qa", "licences", "delivered"]


def now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def project(name: str) -> Path:
    q = Path(name)
    for c in (q, PROJECTS / q):
        if (c / "index.html").exists() or (c / "production").is_dir():
            return c.resolve()
    known = sorted(p.name for p in PROJECTS.glob("*") if p.is_dir())
    raise StudioError(f"project not found: {name}" + (f"\n       Projects: {', '.join(known)}" if known else
                                                      "\n       Create one with:  studio new <name> --template motion-graphics"))


def load(proj: Path) -> dict:
    p = proj / "production" / "manifest.json"
    if p.exists():
        try:
            m = json.loads(p.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as ex:
            raise StudioError(f"{p} is not valid JSON ({ex}). Fix it, or delete it to start a new stage table.")
    else:
        m = {"slug": proj.name, "format": "vertical"}
    st = m.setdefault("stages", {})
    for s in STAGES:
        st.setdefault(s, {"status": "pending"})
    m.setdefault("build", {})
    return m


def save(proj: Path, m: dict) -> None:
    if not m.get("build"):
        m["fingerprints"] = FORMAT  # nothing was built yet, so nothing of an older format exists
    write_json(proj / "production" / "manifest.json", m)


def set_stage(proj: Path, name: str, status: str, note: str = "", inputs: str = "") -> None:
    if name not in STAGES:
        raise StudioError(f"unknown stage {name!r}; stages: {', '.join(STAGES)}")
    m = load(proj)
    m["stages"][name] = {"status": status, "at": now(), **({"note": note} if note else {}), **({"inputs": inputs} if inputs else {})}
    m["status"] = "delivered" if (name, status) == ("delivered", "done") else f"{name}:{status}"
    save(proj, m)


def next_stage(m: dict) -> str | None:
    return next((s for s in STAGES if m["stages"][s]["status"] not in ("done", "skipped")), None)


def preset(proj: Path) -> dict:
    m = load(proj)
    if isinstance(m.get("preset"), dict):
        return m["preset"]
    return json.loads((PRESETS / f"{m.get('format', 'vertical')}.json").read_text(encoding="utf-8"))


def meta(proj: Path) -> dict:
    f = proj / "meta.json"
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    except json.JSONDecodeError as ex:
        raise StudioError(f"{f} is not valid JSON: {ex}")


# ---------------------------------------------------------------- build steps: skip what is up to date, notice interruptions
FORMAT = 2  # of the fingerprints. 1 (before 27 Dec 2026) did not notice a file that moved to another folder


def _content(p: Path) -> str:
    try:
        with open(p, "rb") as f:
            return hashlib.file_digest(f, "sha256").hexdigest()
    except FileNotFoundError:
        return "missing"


def tree(folder: Path, only=lambda rel: True) -> list[list[str]]:
    """[[path inside the folder, content]] of every file, in a fixed order. Paths have "/" and no drive or parent folder, so a copy of the project elsewhere gives the same list.
    A link counts as what it leads to, because that is what a render shows; one that leads nowhere or back to a folder above it is listed as such and not followed."""
    res = []

    def walk(d: Path, rel: str, above: tuple):
        for e in os.scandir(d):
            name, p = f"{rel}{unicodedata.normalize('NFC', e.name)}", Path(e.path)
            if p.is_dir():
                real = os.path.realpath(p)
                if real in above:
                    res.append([name, "loop"])
                else:
                    walk(p, f"{name}/", (*above, real))
            elif only(name):
                res.append([name, _content(p) if p.exists() else "missing"])
    if folder.is_dir():
        walk(folder, "", (os.path.realpath(folder),))
    return sorted(res)


def digest(*items) -> str:
    """Fingerprint of files, folders and plain values. A file counts with its name, a folder with the place of each file inside it. One JSON list, so no two sets of items look alike."""
    parts = [["value", it] if not isinstance(it, Path) else ["folder", tree(it)] if it.is_dir() else ["file", unicodedata.normalize("NFC", it.name), _content(it)] for it in items]
    return hashlib.sha256(json.dumps([FORMAT, parts], sort_keys=True, default=str).encode()).hexdigest()[:20]


def _alive(pid: int) -> bool:
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    import ctypes
    k = ctypes.windll.kernel32
    k.OpenProcess.restype = ctypes.c_void_p
    h = k.OpenProcess(0x1000, False, pid)
    if not h:
        return False
    code = ctypes.c_ulong()
    k.GetExitCodeProcess(ctypes.c_void_p(h), ctypes.byref(code))
    k.CloseHandle(ctypes.c_void_p(h))
    return code.value == 259


class Step:
    """`with Step(proj, "voice", fingerprint) as s:` records a running step; a crash leaves the marker for the next run."""

    def __init__(self, proj: Path, name: str, fingerprint: str = ""):
        self.proj, self.name, self.fp = proj, name, fingerprint
        self.made: dict = {}  # what the step made: saved together with its fingerprint, so a crash cannot separate them

    def __enter__(self):
        m = load(self.proj)
        r = m.get("running")
        if r and r.get("pid") != os.getpid() and _alive(int(r.get("pid", 0))):
            raise StudioError(f"another studio process (pid {r['pid']}) is working on this project: {r['step']}. Wait for it to finish.")
        m["running"] = {"step": self.name, "pid": os.getpid(), "at": now()}
        self.t0 = time.time()
        save(self.proj, m)
        return self

    def __exit__(self, exc_type, exc, tb):
        m = load(self.proj)
        m.pop("running", None)
        if exc_type is None and self.fp:
            m["build"][self.name] = {"fingerprint": self.fp, "at": now(), **self.made}
        save(self.proj, m)
        from core import events
        events.log(self.proj, "step", stage=self.name, cache="miss", ok=exc_type is None, seconds=time.time() - self.t0)
        return False


def fresh(proj: Path, name: str, fingerprint: str, *outputs: Path) -> bool:
    return load(proj)["build"].get(name, {}).get("fingerprint") == fingerprint and all(o.exists() for o in outputs)


def interrupted(proj: Path) -> str | None:
    r = load(proj).get("running")
    return r["step"] if r and not _alive(int(r.get("pid", 0))) else None
