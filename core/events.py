"""A local log of what a production did: production/events.jsonl, one line per event. Only the fields below; no texts, prompts, paths or keys."""
from __future__ import annotations

import json
from pathlib import Path

from core import manifest as mf

FIELDS = {"stage": str, "command": str, "seconds": float, "ok": bool, "cache": str, "counted": str, "previews": int, "repairs": int, "stop": int, "judge": int, "kinds": list,
          "engine": str, "workflow": str, "risk": str, "budget": str, "frames": int, "exit": int}


def log(proj: Path, event: str, **data) -> None:
    """Never fails: a log that cannot be written must not stop a production."""
    if bad := set(data) - set(FIELDS):
        raise ValueError(f"not a field of the event log: {', '.join(sorted(bad))}")
    row = {"at": mf.now(), "event": event, **{k: round(v, 2) if isinstance(v, float) else v for k, v in data.items() if v is not None}}
    try:
        if (proj / "production").is_dir():
            with open(proj / "production" / "events.jsonl", "a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError:
        pass


def read(proj: Path) -> list[dict]:
    res = []
    try:
        for ln in (proj / "production" / "events.jsonl").read_text(encoding="utf-8").splitlines():
            try:
                res.append(json.loads(ln))
            except json.JSONDecodeError:  # a line cut short by a crash
                continue
    except OSError:
        pass
    return res


def summary(proj: Path) -> dict:
    ev = read(proj)
    steps, cached = {}, {}
    for e in ev:
        if e["event"] == "step":
            (cached if e.get("cache") == "hit" else steps).setdefault(e["stage"], []).append(e.get("seconds", 0.0))
    return {"events": len(ev), "ran": {k: {"times": len(v), "seconds": round(sum(v), 1)} for k, v in steps.items()}, "reused": {k: len(v) for k, v in cached.items()},
            "commands": sum(e["event"] == "command" for e in ev), "command_seconds": round(sum(e.get("seconds", 0) for e in ev if e["event"] == "command"), 1),
            "failed_commands": sum(e["event"] == "command" and e.get("exit", 0) not in (0, None) for e in ev), "recoveries": sum(e["event"] == "recovery" for e in ev),
            "model_usage": "not recorded: Claude Code gives the studio no reliable numbers"}
