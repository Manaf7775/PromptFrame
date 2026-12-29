"""Which sound effects the film is meant to have, and which ones it got.

Three places can say something: STORYBOARD.md (the creative decision), "sfx" and "sfx_on_cuts" in meta.json (the cues), and the template
that meta.json was copied from. A decision counts more than a habit of the template. The result is production/sound_plan.json: every cue
with its scene, event, time, sound, level and what became of it, next to the cues that the mixer really received.

This compares plans with files and times. Whether an effect fits, or the mix sounds good, is for somebody who listens.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from core import creative, specs
from core import manifest as mf
from core.paths import SFX, TEMPLATES
from core.tools import write_json

# Words for sounds. The first word of a line is the family, and most of the families are also the name of a built-in sound.
# A word that is not here is simply not recognised; the reviewer still reads the storyboard.
FAMILIES = [ln.split() for ln in """whoosh swoosh swish woosh
swipe slide
click snap switch clack
tick tock ticking
pop plop
ding chime bell ping
bong gong
blip beep bleep
typing keyboard typewriter keystroke
computer
riser build-up
power-up
impact thud bang boom slam hit crash
soft-impact thump bump
dramatic-hit stinger
rewind
room-tone ambience ambiance
tap knock rap
hum buzz drone
sizzle hiss fizz crackle
splash drip bubble gurgle pour
rumble thunder
creak squeak
footstep footsteps steps
applause clap cheer
laugh laughter gasp scream
heartbeat
wind rain
glass shatter
engine motor
siren alarm horn
rattle rustle
zap spark static
tone jingle""".splitlines()]
FAMILY = {w: f[0] for f in FAMILIES for w in f}
WORDS = re.compile(r"(?<![\w-])(" + "|".join(sorted(map(re.escape, FAMILY), key=len, reverse=True)) + r")(?:s|es|ing|ed)?(?![\w-])", re.I)
ANY = r"(?:(?:(?:sound|audio)[ -]?)?(?:effects?|sfx|foley|effekte?|soundeffekte?)|sounds)"
EVERY = r"(?:(?:all|any|the|every|alle)\s+)*"
STOP = r"\b(?:disable|deactivate|mute|omit|skip|avoid)"  # "do not disable" is handled in _plain()
GONE = r"(?:none\b|off\b|disabled\b|deactivated\b|muted\b|deaktiviert\b|aus\b|not (?:used|wanted|needed|allowed)\b)"  # "effects are disabled"
OFF = re.compile(rf"\b(?:no|without|zero|kein\w*|ohne)\s+(?:any\s+|further\s+)?{ANY}\b|{STOP}\s+{EVERY}{ANY}\b|\b{ANY}\s*(?:[:=–-]|are|is)?\s*(?:{GONE}|no\b(?!\s+\w)|kein\w*)|\b(?:music|voice|narration)(?: and (?:voice|music|narration))? only\b|\b(?:only|just|nothing but) (?:the )?(?:music|voice|narration)\b|^\s*(?:none|silen(?:t|ce)|off)\b", re.I)
BUT = re.compile(r"\b(?:except|apart from|other than|besides|but|only|just|außer|bis auf)\b", re.I)
CLAUSE = re.compile(r"([,;.]|\b(?:but|except|apart from|other than|besides|aber|außer|bis auf)\b)", re.I)
AUTOMATIC = r"\bautomatic\b[^,;.]{0,20}\b(?:effects?|sounds?|sfx)\b"
CUTS = re.compile(rf"\b(?:on|at|with|per|between|for|during|bei)\b[^,;.]{{0,24}}\b(?:cuts?|scene changes?|transitions?|changes? of scene|each scene|every scene|wipes?|scenes|szenenwechsel)\b|\b(?:transition(?:al)?|scene[ -]change|wipe)[ -](?:sounds?|effects?|sfx|noises?|(?:wh|sw)oosh(?:es)?)\b|\bübergangs(?:geräusche?|effekte?|sounds?)\b|{AUTOMATIC}", re.I)
QUIET_CUTS = re.compile(rf"\b(?:silent|quiet) (?:cuts|transitions|scene changes)\b|\b(?:cuts|transitions|scene changes)\s*(?:[:=–-]|are|is|stay|remain)?\s*(?:{GONE}|silent\b|without (?:any )?(?:sounds?|{ANY})\b)", re.I)
NO_MUSIC = re.compile(r"\b(?:no|without|ohne|keine?)\s+(?:\w+\s+)?(?:music|musik)\b(?=\s*(?:[,;.)]|$))|\bmusic\s*[:=]?\s*(?:none|off)\b", re.I)
NOT_THIS = re.compile(r"\b(?:no|not(?! only)|without|never|kein\w*|ohne)\b[^,;.]*$", re.I)
NOT_THIS_WORD = re.compile(rf"{STOP}\s+{EVERY}$", re.I)  # directly before the word, because "skip" and "avoid" also happen in stories
WORD_GONE = re.compile(rf"^\s*(?:[:=–-]|are|is)\s*{GONE}|^\s*(?:disabled|deactivated|muted)\b", re.I)
CUT_EVENT = re.compile(r"\b(?:transition|scene[ -]change|change of scene|cut (?:in)?to|wipe)\b", re.I)
SAME_MOMENT = 0.12  # two equal sounds closer than this are heard as one, only louder


def file(proj: Path) -> Path:
    return proj / "production" / "sound_plan.json"


def family(name: str) -> str:
    stem = Path(name).stem.casefold().replace("_", "-")
    return FAMILY.get(stem) or next((FAMILY[w.casefold()] for w in WORDS.findall(stem.replace("-", " "))), stem)


def _plain(text: str) -> str:
    """One wording for switching off, so that "switch" is not taken for the sound of a switch."""
    noun = rf"(?:{ANY}|(?:transition(?:al)?|scene[ -]change|automatic)[ -]\w+|(?:wh|sw)oosh(?:es)?)"
    text = re.sub(rf"\b(?:turn|switch) off(?=\s+{EVERY}{noun}\b)", "disable", text, flags=re.I)
    text = re.sub(rf"\b(?:turn|switch) ({EVERY}{noun}) off\b", r"disable \1", text, flags=re.I)
    text = re.sub(rf"\b({noun}(?: are| is)?) (?:turned|switched) off\b", r"\1 disabled", text, flags=re.I)
    return re.sub(rf"\b(?:do not|don't|never) (?:disable|deactivate|mute|omit|skip) ", "keep ", text, flags=re.I)


def _allowed(text: str, m) -> bool:
    before = CLAUSE.split(text[:m.start()])[-1]
    return not (NOT_THIS.search(before) or NOT_THIS_WORD.search(before) or WORD_GONE.search(text[m.end():]))


def mentions(text: str) -> list[str]:
    """The sounds that a line asks for, without the ones that it rules out."""
    text = _plain(text)
    return list(dict.fromkeys(FAMILY[m.group(1).casefold()] for m in WORDS.finditer(text) if _allowed(text, m)))


def choices(text: str) -> list[list[str]]:
    """Like mentions(), but "thud/tick" and "a thud or a tick" are one wish that either sound fulfils."""
    text = _plain(text)
    hits, res, end = [m for m in WORDS.finditer(text) if FAMILY[m.group(1).casefold()] in mentions(text)], [], None
    for m in hits:
        k = FAMILY[m.group(1).casefold()]
        if res and re.fullmatch(r"\w*\s*(?:/|\bor\b|\boder\b)\s*(?:an? |the |eine? )?(?:\w+ )?", text[end:m.start()], re.I):
            res[-1].append(k)
        elif [k] not in res:
            res.append([k])
        end = m.end()
    return res


def ruled_out(text: str) -> list[str]:
    """The sounds that a line rules out by name: "no whoosh"."""
    text = _plain(text)
    return [k for k in dict.fromkeys(FAMILY[m.group(1).casefold()] for m in WORDS.finditer(text)) if k not in mentions(text)]


def _about_cuts(clause: str) -> bool | None:
    if QUIET_CUTS.search(clause):
        return False
    if not (m := CUTS.search(clause)):
        return None
    before, after = clause[:m.start()], clause[m.end():]
    return not (NOT_THIS.search(before) or re.search(r"\bnone\s*$", before, re.I) or re.search(STOP + r"\b", before, re.I) or re.match(rf"\s*(?:[:=–-]|are|is)?\s*{GONE}", after, re.I))


def on_cuts(text: str) -> bool | None:
    """Does the line want a sound on scene changes? None: it does not say."""
    said = [x for c in CLAUSE.split(_plain(text)) if (x := _about_cuts(c)) is not None]
    return any(said) if said else None


def wish(text: str) -> str:
    """What a "Sound:" line decides about effects: none | explicit | automatic | open (it says nothing about them).
    A clause that only rules out sounds on scene changes says nothing about the other effects; on_cuts() reports it."""
    text = "".join(c for c in CLAUSE.split(_plain(text)) if _about_cuts(c) is not False)
    if m := OFF.search(text):
        rest = f"{text[:m.start()]};{text[m.end():]}"
        return "explicit" if mentions(rest) and (BUT.search(rest) or not re.search(ANY, m.group(0), re.I)) else "none"
    named = mentions(text)
    if on_cuts(text):
        return "explicit" if len(named) > 1 else "automatic"
    return "explicit" if named else "open"


def policy(proj: Path) -> dict:
    """What was decided, before any cue is looked at. Everything after this works with these values and not with the words:
      film         none (disabled) | explicit | automatic | open (unspecified)      scenes  the same for scenes that decide themselves
      transitions  on | off | open: sounds on scene changes, apart from the other effects
      never        sounds that the film rules out by name; a scene that asks for one still gets it"""
    from core import director
    film, scenes = creative.plan(proj)
    text, p, meta = film.get("Sound", ""), director.load(proj), mf.meta(proj)
    cuts = on_cuts(text)
    res = {"film": wish(text) if text else "open", "why": f'STORYBOARD.md says "{text}"' if text else "nothing is said about effects", "said": text,
           "scenes": {i: w for i, v in scenes.items() if v.get("Sound") and (w := wish(v["Sound"])) != "open"}, "said_in": {i: v["Sound"] for i, v in scenes.items() if v.get("Sound")}, "music": not NO_MUSIC.search(text),
           "transitions": {True: "on", False: "off", None: "open"}[cuts], "never": ruled_out(text)}
    if res["film"] == "open" and p and "sfx" in p["request"].get("without", []):
        res.update(film="none", why="the plan was made without sfx")
    if res["film"] == "none":
        res["transitions"] = "off"
    base = TEMPLATES / str(mf.load(proj).get("template") or "-") / "meta.json"
    try:
        usual = json.loads(base.read_text(encoding="utf-8")).get("sfx_on_cuts")
    except (OSError, json.JSONDecodeError):
        usual = None
    cut = meta.get("sfx_on_cuts")
    # The sound on every cut is a habit of the template when meta.json still has the template's value and nobody asked for it
    in_scenes = {i: on_cuts(t) for i, t in res["said_in"].items()}
    res["quiet_into"] = [i for i, x in in_scenes.items() if x is False]
    lines = [text, *res["said_in"].values()]
    wanted = res["film"] != "none" and (cuts or any(in_scenes.values()))
    refused = cuts is False or bool(cut) and family(cut) in res["never"]
    named = [i for i, t in res["said_in"].items() if res["scenes"].get(i) == "explicit"]
    if res["film"] == "open" and named:  # the scenes decide, so the habit of the template no longer fills the silence
        res.update(film="explicit", why=f"the storyboard names effects in {', '.join(named)}", by_scene=True)
    res["on_cuts"] = {"sound": cut, "from": "the storyboard" if cut and wanted and not refused else "the template" if cut and cut == usual else "meta.json" if cut else "",
                      "use": bool(cut) and not refused and (wanted or res["film"] != "none" and not (cut == usual and res["film"] == "explicit"))}
    if cut and not res["on_cuts"]["use"] and res.get("by_scene") and (into := [i for i in named if family(cut) in mentions(res["said_in"][i])]):
        res["on_cuts"].update({"use": True, "from": "the storyboard", "into": into})  # "a soft whoosh in": the cut into that scene
    if wanted and not cut and not refused:
        clause = next(c for t in lines if on_cuts(t) for c in CLAUSE.split(_plain(t)) if _about_cuts(c))
        res["on_cuts"] = {"sound": next(iter(mentions(clause)), "whoosh"), "from": "the storyboard", "use": True}
    if refused and wanted and (into := [i for i, x in in_scenes.items() if x]):  # the film has none, but a scene asks for its own
        res["on_cuts"] = {"sound": next(iter(mentions(res["said_in"][into[0]])), cut or "whoosh"), "from": "the storyboard", "use": True, "into": into}
    return res


def _cue(origin, scene, event, at, inside, sound, db, needed=True, **more) -> dict:
    return {"origin": origin, "scene": scene, "event": event, "at": at, "in_scene": inside, "sound": sound, "db": db, "needed": needed, "status": "planned", **more}


def plan(proj: Path, times: dict[str, tuple[float, float]], commanded: list[str] | tuple = (), length: float | None = None) -> dict:
    """The cue plan. times: {scene: (start, duration)}. A cue that cannot be used stays in the plan and says why."""
    from core.pipeline import find_sfx
    from core.tools import StudioError
    pol, meta, cues = policy(proj), mf.meta(proj), []
    under = specs.layers(times)
    order = sorted((i for i in times if i not in under), key=lambda i: times[i][0])

    def at(t):
        return next((i for i in reversed(order) if times[i][0] <= t), "")
    if commanded:  # studio soundtrack --sfx: the whole list, instead of meta.json
        for c in commanded:
            name, _, rest = c.partition("@")
            t, _, db = rest.partition(":")
            try:
                cues.append(_cue("command", at(float(t)), "", float(t), None, name, float(db or 0)))
            except ValueError:
                raise StudioError(f"--sfx {c!r}: use NAME@SECONDS[:DB], for example  pop@3.2:-6", 2)
    else:
        if pol["on_cuts"]["use"]:
            # the sound that a template puts on its wipes makes no sense where no wipe is seen; what the storyboard asks for stays
            habit = pol["on_cuts"]["from"] == "the template"
            silent = set(order) if habit and specs.wipes(proj) == "lost" else specs.hard_cuts(proj) if habit else set()
            for i in order[1:]:
                if i in silent:
                    continue
                if pol["scenes"].get(i) == "none" or i in pol["quiet_into"] or i not in pol["on_cuts"].get("into", order):
                    continue
                cues.append(_cue(pol["on_cuts"]["from"], i, "scene change", round(max(0.0, times[i][0] - 0.3), 2), None, pol["on_cuts"]["sound"], -8.0, False))
        elif pol["on_cuts"]["from"] == "meta.json":
            cues.append(_cue("meta.json", "", "every scene change", None, None, pol["on_cuts"]["sound"], -8.0))
        for c in meta.get("sfx", []):
            i, inside = c.get("scene", ""), float(c.get("at", 0))
            q = _cue("meta.json", i, c.get("event", ""), None, inside, c.get("sound", ""), float(c.get("db", -6)), not c.get("optional"), **{k: c[k] for k in ("fallback", "for") if c.get(k)})
            cues.append(q)
            if i not in times:
                q.update(status="dropped", why=f"the film has no scene {i!r}")
            elif not 0 <= inside < times[i][1]:
                q.update(status="dropped", why=f"{inside:g} s is outside the scene, which is {times[i][1]:.2f} s long")
            else:
                q["at"] = round(times[i][0] + inside, 2)
    for q in cues:
        if q["status"] != "planned":
            continue
        asked = mentions(pol["said_in"].get(q["scene"], ""))
        if q["origin"] in ("meta.json", "command") and family(q["sound"]) not in asked and pol["scenes"].get(q["scene"], pol["film"]) != "none":
            here = ruled_out(pol["said_in"].get(q["scene"], ""))
            if (pol["transitions"] == "off" or q["scene"] in pol["quiet_into"]) and CUT_EVENT.search(q["event"]) or family(q["sound"]) in (*pol["never"], *here):
                what = f"no {family(q['sound'])}" if family(q["sound"]) in (*pol["never"], *here) else "no sounds on scene changes"
                q.update(status="refused", why=f'the storyboard says {what}: "{pol["said_in"].get(q["scene"]) if q["scene"] in pol["quiet_into"] or family(q["sound"]) in here else pol["said"]}"')
                continue
        if pol["scenes"].get(q["scene"], pol["film"]) == "none":
            q.update(status="refused", why="the storyboard says no effects" + (f" in {q['scene']}" if pol["scenes"].get(q["scene"]) == "none" else "") + f': "{pol["said_in"].get(q["scene"]) or pol["said"] or pol["why"]}"')
            continue
        if length is not None and q["at"] >= length:
            q.update(status="dropped", why=f"the film ends at {length:g} s")
            continue
        for name in (q["sound"], q.get("fallback")):
            hit = find_sfx(name, proj) if name else None
            if not hit:
                continue
            q["file"] = str(hit)
            if name != q["sound"]:
                q.update(status="substituted", uses=name, why=f"{q['sound']} is not available here; the documented fallback {name} is used")
            break
        if not q.get("file"):
            q.pop("file", None)
            q.update(status="unavailable", why=f"there is no sound {q['sound']!r}" + (f" and no {q['fallback']!r}" if q.get("fallback") else ""))
    return {"policy": pol, "cues": cues, "left_out": meta.get("sfx_left_out", [])}


def arguments(p: dict) -> list[tuple[str, str]]:
    """[(file, "SECONDS:DB")] for the mixer."""
    return [(q["file"], f"{q['at']:.2f}:{q['db']:g}") for q in p["cues"] if q.get("file")]


def mixed(report: dict) -> list[dict]:
    """The effects that the mixer says it used, from mix.wav.json."""
    res = []
    for s in report.get("sfx", []):
        if m := re.match(r"^(.*)@([\d.]+)(?::(-?[\d.]+))?$", s):
            res.append({"sound": Path(m.group(1)).stem, "file": Path(m.group(1)).name, "at": float(m.group(2)), "db": float(m.group(3) or 0)})
    return res


def record(proj: Path, p: dict, report: dict) -> dict:
    """Write down the plan and what the mixer received, without paths."""
    d = {"at": mf.now(), "policy": p["policy"], "cues": [{k: Path(v).name if k == "file" else v for k, v in q.items()} for q in p["cues"]], "left_out": p["left_out"], "mixed": mixed(report)}
    write_json(file(proj), d)
    return d


def load(proj: Path) -> dict | None:
    try:
        d = json.loads(file(proj).read_text(encoding="utf-8"))
        return d if {"policy", "cues", "mixed"} <= d.keys() else None
    except (OSError, json.JSONDecodeError):
        return None


def _when(q: dict) -> str:
    return (f"{q['at']:g} s" if q.get("at") is not None else f"{q['in_scene']:g} s into {q['scene'] or 'the scene'}" if q.get("in_scene") is not None else "")  + (f", {q['event']}" if q.get("event") else "")


def compare(d: dict, times: dict) -> list[dict]:
    """[{what, sound, scene, at, text, fix, level}] - missing, substituted, unintended, duplicated, refused or moved effects."""
    res, left = [], [dict(m) for m in d["mixed"]]

    def tell(what, q, text, fix, level="stop"):
        res.append({"what": what, "sound": q.get("sound", ""), "scene": q.get("scene", ""), "at": q.get("at"), "text": text, "fix": fix, "level": level})
    for q in d["cues"]:
        soft = "stop" if q["needed"] else "judge"
        if q["status"] == "refused":
            tell("contradiction", q, f"meta.json has the effect {q['sound']} ({_when(q)}), but {q['why']}. It was not mixed", "remove the cue, or change the line Sound: in STORYBOARD.md if the effect is wanted")
            continue
        if q["status"] == "dropped":
            tell("missing", q, f"the planned effect {q['sound']} ({_when(q)}) is not in the mix: {q['why']}", 'correct "scene" or "at" in meta.json', soft)
            continue
        if q["status"] == "unavailable":
            tell("missing", q, f"the planned effect {q['sound']} ({_when(q)}) is not in the mix: {q['why']}",
                 'choose another sound that fits the event, put a licensed file into assets/sfx/, name a "fallback", or write the effect into "sfx_left_out" with a reason', soft)
            continue
        name = Path(q["file"]).stem
        hit = next((m for m in left if m["sound"] == name and abs(m["at"] - q["at"]) <= 0.03), None)
        if hit is None:
            late = next((m for m in left if m["sound"] == name and abs(m["at"] - q["at"]) <= 1.0), None)
            if late:
                left.remove(late)
                tell("moved", q, f"{name} was planned at {q['at']:g} s and mixed at {late['at']:g} s", "studio soundtrack")
            else:
                tell("missing", q, f"the planned effect {name} ({_when(q)}) is not among the sounds that were mixed", "studio soundtrack", soft)
            continue
        left.remove(hit)
        if q["status"] == "substituted":
            tell("substituted", q, f"{q['why']} ({_when(q)})", "does the replacement fit what is seen?", "judge")
        elif q["origin"] == "the template":
            tell("automatic", q, f"{name} at {q['at']:g} s comes from the template, because the storyboard says nothing about effects", 'say it in the line Sound: ("effects none", or "a whoosh on scene changes")', "note")
    for m in left:
        scene = next((i for i, (s, n) in times.items() if s <= m["at"] < s + n), "")
        tell("unintended", {**m, "scene": scene}, f"{m['sound']} at {m['at']:g} s was mixed, but is not in the plan", "studio soundtrack")
    ms = sorted(d["mixed"], key=lambda m: m["at"])
    for i, a in enumerate(ms):
        if b := next((b for b in ms[i + 1:] if b["sound"] == a["sound"] and b["at"] - a["at"] <= SAME_MOMENT), None):
            tell("duplicated", {**a, "scene": ""}, f"{a['sound']} is mixed twice at {a['at']:g} s and {b['at']:g} s", "remove one of the two cues")
    return res + _promised(d)


def _promised(d: dict) -> list[dict]:
    """Effects that the words of the storyboard name and no cue provides. Words can be misread, so the reviewer decides."""
    pol, res = d["policy"], []
    used = [q for q in d["cues"] if q["status"] in ("planned", "substituted")]

    def have(kind, scene):
        for q in used:
            if (not scene or q["scene"] == scene) and (kind in (family(q["sound"]), family(q.get("uses", "") or "-")) or kind in mentions(f"{q.get('for', '')}, {q['event']}")):
                return True
        return any(isinstance(x, dict) and kind in (family(str(x.get("sound", ""))), *mentions(str(x.get("sound", "")))) and (not scene or x.get("scene", scene) == scene) and len(str(x.get("why", "")).split()) >= 2 for x in d["left_out"])
    asked = [("", ks) for ks in choices(pol["said"])] if pol["film"] in ("explicit", "automatic") else []
    in_scenes = [(i, ks) for i, t in pol["said_in"].items() if pol["scenes"].get(i, "none") != "none" for ks in choices(t)]
    named = {k for _, ks in in_scenes for k in ks}
    for scene, kinds in [*in_scenes, *(x for x in asked if not named & set(x[1]))]:
        if any(have(k, scene) for k in kinds):
            continue
        kind = " or ".join(kinds)
        said = pol["said_in"][scene] if scene else pol["said"]
        res.append({"what": "missing", "sound": kind, "scene": scene, "at": None, "level": "judge", "text": f'the storyboard asks for "{kind}"' + (f" in {scene}" if scene else "") + f' ("{said[:90]}"), and no cue provides it',
                    "fix": 'add the cue to "sfx" in meta.json (a stand-in says what it is: "for": "' + kinds[0] + '"), write it into "sfx_left_out": [{"sound": "' + kinds[0] + '", "why": "..."}], or change the storyboard'})
    return res


def findings(proj: Path) -> list[dict]:
    """The comparison as findings of the studio. Projects that were mixed by an earlier version have no plan on record, and nothing is claimed about them."""
    from core.quality import _problem
    d = load(proj)
    if not d or not (proj / "assets" / "audio" / "mix.wav").exists():
        return []
    return [_problem("sound", x["text"], x["fix"], x["scene"], x["at"], level=x["level"], element=x["sound"], expected="the cue plan", measured=x["what"], tolerance="0.03 s") for x in compare(d, specs.scene_times(proj))]


def ahead(proj: Path) -> list[str]:
    """The same, worked out before anything is mixed or drawn: for the job card."""
    times = specs.scene_times(proj)
    if not times:
        return []
    p = plan(proj, times, mf.load(proj).get("soundtrack", {}).get("sfx", ()))
    d = {**p, "mixed": [{"sound": Path(f).stem, "at": float(a.split(":")[0]), "db": 0.0} for f, a in arguments(p)]}
    return [f"sound{f' [{x["scene"]}]' if x['scene'] else ''}: {x['text']}. Fix: {x['fix']}" for x in compare(d, times) if x["level"] != "note"]


def summary(d: dict) -> str:
    n = len(d["mixed"])
    pol = d["policy"]
    cuts = "; none on scene changes" if pol.get("transitions") == "off" and pol["film"] != "none" else ""
    how = {"none": "effects are switched off", "open": "the storyboard says nothing about effects", "automatic": "an effect on scene changes", "explicit": "effects as planned"}[pol["film"]]
    return f"{n} sound effect{'' if n == 1 else 's'} ({how}{cuts})"
