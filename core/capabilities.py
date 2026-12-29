"""What this computer can do right now. Built from the installer's catalogue, its records and the hardware detection; nothing is assumed from a folder that merely exists.

  tested       installed, and it answered when it was last tried on this computer with this version (`studio doctor`, `studio capabilities --probe`)
  installed    recorded by the installer with the pinned version, and its files are there
  outdated     installed in another version than this release pins
  available    can be installed; size and licence are listed
  unavailable  not possible here
"""
from __future__ import annotations

import json
import os
import re
from functools import lru_cache
from pathlib import Path

from core import tools
from core.paths import ENGINES, ROOT, TEMPLATES, WORKSPACE

READY = ("tested", "installed")
TESTED = "cache/studio/tested.json"


@lru_cache
def rules() -> dict:
    return json.loads((ROOT / "config" / "director.json").read_text(encoding="utf-8"))


def language(lang: str) -> tuple[list[str] | None, str]:
    """(components that narration in this language needs, remark). None: no voice exists here."""
    base = lang.lower().split("-")[0]
    for k, comps in rules()["languages"].items():
        if base in k.split():
            return comps, rules()["language_notes"].get(k, "")
    return None, f"there is no local voice for the language {lang}"


# ---------------------------------------------------------------- components
def remember(results: dict[str, bool]) -> None:
    """Record which components answered, with their version."""
    from installer import catalog
    f, old = WORKSPACE / TESTED, tested()
    from core.manifest import now
    for i, ok in results.items():
        old[i] = {"version": catalog.components()[i]["version"], "ok": ok, "at": now()}
    from installer.ownership import writing
    f.parent.mkdir(parents=True, exist_ok=True)
    with writing(f, WORKSPACE):
        tools.write_json(f, old)


def tested() -> dict:
    try:
        return json.loads((WORKSPACE / TESTED).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def components() -> dict[str, dict]:
    from installer import catalog, setup
    state, seen, res = tools.load_state(), tested(), {}
    for i, c in catalog.components().items():
        t = seen.get(i, {})
        if i in state.get("reuse", {}):
            s = "installed"
        elif setup.installed(i, state):
            s = "installed"
        else:
            s = "outdated" if i in state["components"] else "available" if os.name == "nt" else "unavailable"
        if s == "installed" and t.get("version") == c["version"]:
            s = "tested" if t["ok"] else "broken"
        size = c.get("size") or max((v.get("size", 0) for v in c.get("variants", {}).values()), default=0) or sum(f["size"] for f in c.get("files", []))
        res[i] = {"title": c["title"], "state": s, "profile": c["profile"] or "optional", "download_mb": round(size / 1e6), "installed_mb": c.get("installed_mb") or 0, "licence": c["licence"],
                  "model": bool(c.get("model"))}
    return res


def install_size(ids) -> dict:
    """What installing these would mean: every missing requirement included."""
    from installer import catalog
    have = components()
    want = [i for i in catalog.with_requirements(ids) if have[i]["state"] not in READY]
    return {"components": want, "download_mb": sum(have[i]["download_mb"] for i in want), "disk_mb": sum(have[i]["installed_mb"] for i in want),
            "licences": sorted({have[i]["licence"] for i in want}), "command": f"studio engines install {' '.join(want)}" if want else ""}


# ---------------------------------------------------------------- what they add up to
def _hardware_note(kind: str | None, hw: dict) -> tuple[str, str]:
    """("ok" | "slow" | "no", why)"""
    if kind == "3d" and not hw["gpus"]:
        return "slow", "no graphics card was found: Blender renders with the processor, which is slow (plate --engine CYCLES)"
    if kind == "images" and hw["image_variant"] == "cpu":
        return "no", hw["image_note"]
    return "ok", ""


def inventory(lang: str = "en", hw: dict | None = None, comps: dict | None = None) -> dict:
    """Everything the Director plans with. Tests pass their own hardware and components."""
    from installer import hardware
    hw, comps = hw or hardware.detect(WORKSPACE), comps or components()
    caps = {}
    for name, c in rules()["capabilities"].items():
        need, note = (language(lang) if c.get("by_language") else (c.get("components", []), c.get("note", "")))
        if need is None:
            caps[name] = {"state": "unavailable", "about": c["about"], "missing": [], "note": note}
            continue
        missing = [i for i in need if comps[i]["state"] not in READY]
        hard, why = _hardware_note(c.get("hardware"), hw)
        worst = "unavailable" if hard == "no" or any(comps[i]["state"] == "unavailable" for i in missing) else "available" if missing else "tested" if all(comps[i]["state"] == "tested" for i in need) else "installed"
        caps[name] = {"state": worst, "about": c["about"], "missing": missing, "note": "; ".join(x for x in (why, note) if x)}
    for name, c in rules()["capabilities"].items():
        if lacking := [r for r in c.get("requires", []) if caps[r]["state"] not in READY]:
            if caps[name]["state"] in READY:
                caps[name].update(state="available", note=f"needs {', '.join(lacking)}")
    return {"hardware": hw, "components": comps, "capabilities": caps}


def skills() -> dict[str, dict]:
    """Skills that Claude Code loads here. Packs that are only stored in packs/ are not active."""
    res = {}
    for f in sorted((ROOT / ".claude" / "skills").glob("*/SKILL.md")):
        if re.match(r"---\nname: [\w-]+\ndescription: ", f.read_text(encoding="utf-8")):
            res[f.parent.name] = {"state": "active", **({"pack": (f.parent / ".pack").read_text(encoding="utf-8")} if (f.parent / ".pack").exists() else {})}
    for f in sorted((ROOT / "packs").glob("*/*/SKILL.md")):
        res.setdefault(f.parent.name, {"state": "stored, not active", "pack": f.parts[-3]})
    return res


def report(lang: str = "en") -> dict:
    inv, r = inventory(lang), rules()
    caps, hw, state = inv["capabilities"], inv["hardware"], tools.load_state()
    known = {"hyperframes", "comfyui", "remotion", "manim"}
    stray = sorted(d.name for d in ENGINES.iterdir() if d.is_dir() and (d.name not in known or inv["components"][d.name]["state"] not in (*READY, "outdated"))) if ENGINES.is_dir() else []
    flows = {}
    for k, v in r["kinds"].items():
        lacking = [n for n in ["video", *v["needs"]] if caps[n]["state"] not in READY]
        flows[k] = {"about": v["about"], "ready": not lacking, "missing": lacking, "tested_by_this_project": v["tested"]}
    engines = {"hyperframes": caps["video"]["state"], "blender": caps["characters-3d"]["state"], "comfyui": caps["images"]["state"], "manim": caps["maths"]["state"], "remotion": caps["react-video"]["state"]}
    limits = [c["note"] for c in caps.values() if c["note"]]
    return {
        "profile": state.get("profile"), "language": lang, "hardware": {k: hw[k] for k in ("os", "cpu", "ram_gb", "gpus", "free_gb", "image_variant")},
        "engines": engines, "capabilities": caps, "workflows": flows, "templates": {f.parent.name: json.loads(f.read_text(encoding="utf-8"))["formats"] for f in sorted(TEMPLATES.glob("*/meta.json"))},
        "models": {i: c["state"] for i, c in inv["components"].items() if c["model"]}, "components": inv["components"], "missing_from_profile": _profile_gaps(state, inv["components"]),
        "optional": [i for i, c in inv["components"].items() if c["profile"] == "optional"], "skills": skills(), "found_but_not_installed_by_the_studio": stray,
        "offline": "everything that is installed works without a connection; installing needs one", "accounts_and_keys": "none; tools never receive keys",
        "limitations": list(dict.fromkeys([*limits, "tested on one Windows 11 computer only", "no generated video clips", "nobody can hear the mix except you"]))}


def _profile_gaps(state: dict, comps: dict) -> list[str]:
    from installer import catalog
    return [i for i in catalog.in_profile(state["profile"]) if comps[i]["state"] not in READY] if state.get("profile") else []


def show(r: dict) -> str:
    out = [f"Profile: {r['profile'] or 'nothing installed'}.  GPU: {', '.join(g['name'] for g in r['hardware']['gpus']) or 'none found'}.  Free: {r['hardware']['free_gb']} GB", "", "Can do" + (f" ({r['language']})" if r["language"] != "en" else "")]
    for n, c in r["capabilities"].items():
        out.append(f"  {c['state']:<12}{n:<18}{c['about']}" + (f"  [missing: {', '.join(c['missing'])}]" if c["missing"] else "") + (f"  ({c['note']})" if c["note"] else ""))
    out += ["", "Kinds of film"] + [f"  {'ready' if f['ready'] else 'not ready':<12}{n:<18}{f['about']}" + (f"  [missing: {', '.join(f['missing'])}]" if f["missing"] else "") for n, f in r["workflows"].items()]
    if r["found_but_not_installed_by_the_studio"]:
        out += ["", f"In the engines folder, but not installed by the studio and not used: {', '.join(r['found_but_not_installed_by_the_studio'])}"]
    return "\n".join([*out, "", f"Offline: {r['offline']}. Accounts and keys: {r['accounts_and_keys']}.", '"tested" means that it answered on this computer; `studio capabilities --probe` tries everything again.'])
