"""Reads installer/components.json: profiles, pinned downloads, licences."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

PROFILES = ["minimal", "standard", "full"]  # each one includes the previous
LARGE = 1_000_000_000  # downloads above this need their own confirmation


@lru_cache
def components() -> dict:
    data = json.loads((Path(__file__).parent / "components.json").read_text(encoding="utf-8"))
    return {c["id"]: c for c in data["components"]}


def profile_of(cid: str) -> str | None:
    return components().get(cid, {}).get("profile")


def in_profile(profile: str) -> list[str]:
    allowed = PROFILES[:PROFILES.index(profile) + 1]
    return [i for i, c in components().items() if c["profile"] in allowed]


def with_requirements(ids) -> list[str]:
    want = set()

    def add(i):
        if i not in want:
            want.add(i)
            for r in components()[i].get("requires", []):
                add(r)
    for i in ids:
        add(i)
    return [i for i in components() if i in want]  # catalogue order = install order


def resolve(cid: str, variant: str = "") -> dict:
    """Component with its GPU variant applied (ComfyUI only)."""
    c = dict(components()[cid])
    if "variants" in c:
        v = variant if variant in c["variants"] else "nvidia"
        c.update(c["variants"][v], variant=v)
    return c


def files_of(c: dict) -> list[dict]:
    """Downloads of a component that are fetched and SHA-256 checked by the installer itself."""
    if c["kind"] == "files":
        return c["files"]
    if c["kind"] in ("file", "archive"):
        return [{"url": c["url"], "sha256": c["sha256"], "size": c["size"], "dest": c["dest"]}]
    return []
