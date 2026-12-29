"""The creative plan: a few lines in STORYBOARD.md (or BRIEF.md, CONCEPT.md) that have to exist before anything is animated.

A storyboard says some things about the whole film and others about one scene. Both use the same words, for example "Sound:". Which one a
line is follows from where it stands: under a scene heading, in a bullet below a scene, or in the row of a scene table it belongs to that
scene and overrides the decision for the whole film there. Everywhere else it belongs to the film.

The program checks that each decision was made and that the measured light fits the planned one. Whether the ideas are good stays a judgement.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from core import specs
from core.appearance import LIGHT

FIELDS = {
    "Audience": "who watches, and what they know already", "Hook": "what is seen and heard in the first second", "Emotion": "what the viewer should feel, and where it turns",
    "Hierarchy": "what the eye sees first, second, third", "Composition": "how each scene fills the picture and how the framing changes between scenes; which empty space is meant",
    "Expressions": "faces and body language per scene", "Light": "<scene id> dark|dim|bright for every scene, then the mood", "Camera": "zoom, pan, cut; or none and why",
    "Sound": "music mood; effects: none, on cuts, or which one at which event; silence", "Continuity": "what stays the same from scene to scene, and what carries over the cut",
    "Ending": "payoff, and what the viewer should do or decide"}
FACTS = {"Mechanism": "the central cause and effect, and in which scene it is seen happening"}
MAY_BE_NONE = {"Expressions", "Camera", "Sound"}
WHOLE_FILM = {"Audience", "Hook", "Ending", "Mechanism"}  # said once, even when it stands below a scene
# Other words for the same decision. "part": the line adds to the field instead of replacing it
SAME = {"lighting": "Light", "audio": "Sound", "sound design": "Sound", "camera movement": "Camera", "camera work": "Camera", "expression": "Expressions", "framing": "Composition"}
PART = {"effects": "effects", "sound effects": "effects", "sfx": "effects", "music": "music", "silence": "silence"}
FILES = ("BRIEF.md", "CONCEPT.md", "STORYBOARD.md")  # the latest file wins

TIME = r"\d+(?::\d\d)?(?:[.,]\d+)?\s*s?\s*(?:-|–|—|to|bis)\s*\d+(?::\d\d)?(?:[.,]\d+)?\s*(?:s|sec|seconds)?"
SCENE = re.compile(r"\b(?:scene|shot|szene|beat)\s*#?(\d+)\b", re.I)
NONE = re.compile(r"(?:none|off|no|kein\w*|not needed|n/a)\b\W*(.*)", re.I | re.S)


def fields(facts: bool) -> dict[str, str]:
    return {**FIELDS, **(FACTS if facts else {})}


def _field(name: str) -> tuple[str, str] | None:
    """("Sound", "") for "Audio", ("Sound", "effects") for "SFX", None for anything else."""
    n = re.sub(r"[^\w ]+", " ", name).strip()
    k = n.casefold()
    if n.capitalize() in {**FIELDS, **FACTS}:
        return n.capitalize(), ""
    return (SAME[k], "") if k in SAME else ("Sound", PART[k]) if k in PART else None


def _known(proj: Path, apart=False) -> list[str]:
    """The names that scenes have or will have, in order. A layer below other scenes comes last: "Scene 1" never means it.
    apart: only the scenes that follow each other, without layers and without scenes of a template that the script does not have."""
    times = specs.scene_times(proj)
    under = specs.layers(times)
    ids = [i for i in times if i not in under]
    try:
        segs = json.loads((proj / "production" / "narration_script.json").read_text(encoding="utf-8-sig")).get("segments") or []
    except (OSError, json.JSONDecodeError, AttributeError):
        segs = []
    said = [str(s.get("id")) for s in segs if isinstance(s, dict)]
    if apart:
        return ids if not said or set(said) & set(ids) else said
    return list(dict.fromkeys([*(ids if not said or set(said) & set(ids) else []), *said, *ids, *under]))


def _who(title: str, known: list[str]) -> str:
    """Which scene a heading or a table cell means: its id, or "scene 3" when the project does not know that scene yet."""
    plain = re.sub(rf"[(\[]?\s*{TIME}\s*[)\]]?", " ", title).strip(" #*_`:-–—|.()[]")
    low = plain.casefold()
    for i in known:
        if low == i.casefold():
            return i
    words = re.findall(r"[\w-]+", low)
    for i in known:
        if i.casefold() in words and not re.fullmatch(r"(?:scene|shot|\d+)", i, re.I):
            return i
    n = SCENE.search(plain) or re.fullmatch(r"(\d+)", plain)
    if n and 0 < int(n.group(1)) <= len(known):
        return known[int(n.group(1)) - 1]
    return re.sub(r"\s+", " ", low) or "?"


def _is_scene(title: str, known: list[str], below: bool) -> bool:
    """Does this heading open a scene? below: it is a sub-heading of a section named "Scenes"."""
    plain = title.strip(" #*_`:-–—.")
    if _field(plain):
        return False
    if SCENE.search(plain) or re.search(rf"[(\[–—-]\s*{TIME}\s*[)\]]?\s*$", plain):
        return True
    return below or re.sub(r"\W+$", "", plain).casefold() in {i.casefold() for i in known}


def _add(into: dict, key: tuple[str, str], value: str) -> None:
    name, part = key
    value = value.strip().strip("|").strip()
    if not value:
        return
    if part:
        old = re.sub(rf"(?:; )?{part}: [^;]*", "", into.get(name, "")).strip("; ")
        into[name] = f"{old}; {part}: {value}" if old else f"{part}: {value}"
    else:
        into[name] = value


def _cells(ln: str) -> list[str]:
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", re.sub(r"(?<!\\)\|\s*$", "", ln.strip()[1:]))]


def parse(text: str, known: list[str]) -> tuple[dict[str, str], dict[str, dict[str, str]]]:
    """(decisions for the whole film, {scene: decisions for that scene}). Tables, headings, bullets and plain lines are all fine."""
    film: dict[str, str] = {}
    scenes: dict[str, dict[str, str]] = {}
    here: str | None = None       # the scene that the lines belong to
    depth, group = 0, 0           # level of the heading that opened the scene; level of a heading "Scenes"
    told = False                  # the scene was told in one line, "Scene 1: a door stands ...": only bullets and indented lines still belong to it
    header: list[str] | None = None
    listing: tuple[str, str] | None = None  # "Sound:" with nothing behind it, or a heading "Sound": the lines below are its value
    more: list[str] = []

    def put(key, value):
        if here is None:
            _add(film, key, value)
        elif key[0] not in WHOLE_FILM:
            _add(scenes.setdefault(here, {}), key, value)
        elif key[0] not in film:
            _add(film, key, value)

    def flush():
        nonlocal listing, more
        if listing and more:
            put(listing, "; ".join(more))
        listing, more = None, []
    for ln in re.sub(r"<!--.*?-->", "", text, flags=re.S).splitlines():
        s = ln.strip()
        if s.startswith("|"):
            flush()
            cells = _cells(s)
            if all(set(c) <= set("-: ") for c in cells):
                continue
            if header is None:
                header = [c.casefold() for c in cells]
                if not re.fullmatch(r"(?:scene|shot|szene|id|#|no\.?|nr\.?)(?: ?id)?", header[0].strip(" *_`")):
                    header = ["\0"] * len(cells)  # a table of keys and decisions
                else:
                    continue
            if header[0] == "\0":
                if len(cells) >= 2 and (k := _field(cells[0])):
                    put(k, cells[1])
                continue
            who = _who(cells[0], known)
            got = scenes.setdefault(who, {})
            for name, c in zip(header[1:], cells[1:]):
                if (k := _field(name)) and c not in ("", "-", "–", "—"):
                    _add(got, k, c)
            continue
        header = None
        if not s:
            if more:
                flush()
            continue
        h = re.match(r"(#{1,6})\s+(.*)", s)
        bold = re.fullmatch(r"(?:[-*+]\s+|\d+[.)]\s+)?(?:\*\*|__)(.+?)(?:\*\*|__)\W*(.*)", s)
        title, level = (h.group(2), len(h.group(1))) if h else (None, 7)
        if title is None and (bold and _is_scene(f"{bold.group(1)} {bold.group(2)}".strip(), known, False) or re.match(r"(?:[-*+]\s+|\d+[.)]\s+)?(?:scene|shot|szene)\s*#?\d+\b", s, re.I)
                              or re.fullmatch(rf"(?:[-*+]\s+)?[\w-]+\s*[(\[]?\s*{TIME}\s*[)\]]?\s*:?", s)):
            title = re.sub(r"^(?:[-*+]|\d+[.)])\s+", "", s)
        if title is not None:
            flush()
            if h and here is not None and level > depth and not _is_scene(title, known, False):
                k = _field(title)  # a sub-heading inside a scene
                listing = k
                continue
            if h and group and level <= group:
                group = 0
            if _is_scene(title, known, bool(group) and level > group):
                first, _, rest = title.partition(":")
                told = not h and not bold and (len(rest.split()) >= 3 or bool(re.search(r"\w[.!?]$", rest.strip())))
                here, depth = _who(title if not rest or not SCENE.search(first) else (rest if _who(rest, known) in known else first), known), level
                scenes.setdefault(here, {})
                continue
            if h:
                here, depth, told = None, 0, False
                k = _field(title.partition(":")[0])
                if k and title.partition(":")[2].strip():
                    _add(film, k, title.partition(":")[2])
                else:
                    listing = k
                if re.fullmatch(r"\W*(?:the )?(?:scenes?|shots?|shot ?list|szenen|scene by scene)\W*", title, re.I):
                    group = level
                continue
        if told and here is not None and not re.match(r"\s|[-*+>]\s", ln):
            flush()
            here, told = None, False
        m = re.match(r"(?:[-*+>]\s+|\d+[.)]\s+)*(?:\*\*|__|\*|_)?([^\W\d_][\w ]{1,28}?)(?:\*\*|__|\*|_)?\s*:(?:\*\*|__|\*|_)?\s*(.*)$", s)
        k = _field(m.group(1)) if m else None
        if k and not (listing and listing[0] == "Sound" and k[0] == "Sound" and k[1]):
            flush()
            if m.group(2).strip():
                put(k, m.group(2))
            else:
                listing = k
            continue
        if listing:
            more.append(re.sub(r"^(?:[-*+>]|\d+[.)])\s+", "", s))
    flush()
    return film, scenes


def plan(proj: Path) -> tuple[dict[str, str], dict[str, dict[str, str]]]:
    """(film, scenes) of all three files together."""
    film: dict[str, str] = {}
    scenes: dict[str, dict[str, str]] = {}
    known = _known(proj)
    for name in FILES:
        f = proj / "production" / name
        if f.exists():
            a, b = parse(f.read_text(encoding="utf-8-sig"), known)
            film.update(a)
            for i, v in b.items():
                scenes.setdefault(i, {}).update(v)
    return film, scenes


def read(proj: Path) -> dict[str, str]:
    """The decisions for the whole film. A field that every scene decides for itself counts as decided for the film."""
    film, scenes = plan(proj)
    each = _known(proj, apart=True) or list(scenes)
    for k in FIELDS:
        if k not in film and scenes and all(scenes.get(i, {}).get(k) for i in each):
            film[k] = "; ".join(f"{i}: {v[k]}" for i, v in scenes.items())
    return film


def of_scene(proj: Path, scene: str, field: str) -> str:
    """What counts in this scene: its own line, or else the decision for the film."""
    film, scenes = plan(proj)
    return scenes.get(scene, {}).get(field) or film.get(field, "")


def light(proj: Path) -> dict[str, str]:
    """{scene: dark | dim | bright} from the line "Light:"; a scene may override it with a line or a table cell of its own."""
    film, scenes = plan(proj)
    text = film.get("Light", "")
    res = {i: w.casefold() for i, w in re.findall(r"([\w-]+)\s*[:=]?\s+(dark|dim|bright)\b", text, re.I) if not re.fullmatch(r"scenes?|all|every|each|others?|else|is|are|and|then|the|a|very", i, re.I)}
    if m := re.search(r"\b(?:all|every|each|other|others|else)\b(?: \w+){0,3}?\s*[:=]?\s*(dark|dim|bright)\b|\b(dark|dim|bright) (?:in|for) (?:all|every|each)\b", text, re.I):
        res = {**{i: (m.group(1) or m.group(2)).casefold() for i in specs.scene_times(proj)}, **res}
    for i, v in scenes.items():
        if m := re.search(r"\b(dark|dim|bright)\b", v.get("Light", ""), re.I):
            res[i] = m.group(1).casefold()
    return res


def missing(proj: Path, facts: bool) -> list[str]:
    """What the plan does not decide yet."""
    got, scenes, res = read(proj), plan(proj)[1], []
    for k, about in fields(facts).items():
        v = got.get(k, "")
        none = NONE.match(v)
        if none and k in MAY_BE_NONE and len(none.group(1).split()) >= 2:
            continue
        if len(v.split()) < 3 or v.startswith("<") or none and re.match(r"none\b", v, re.I):
            some = [i for i, d in scenes.items() if d.get(k)]
            res.append(f"{k}: {about}" + (f". So far only {', '.join(some)} says it; add a line {k}: for the whole film above the scenes" if some and not v else ""))
    times = specs.scene_times(proj)
    need = [i for i in times if i not in specs.layers(times)]
    if (got.get("Light") or any(v.get("Light") for v in scenes.values())) and need and (left := [i for i in need if i not in light(proj)]):
        res.append(f"Light: say {', '.join(LIGHT)} for {', '.join(left)}")
    return res
