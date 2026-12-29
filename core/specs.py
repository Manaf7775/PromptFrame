"""Scene specifications: what each scene is meant to show, written before it is animated, and measured afterwards.

production/scene_specs.json names the objects of a scene and what they do: which label belongs to which object, which way something
turns and how far, what is left of what, which bar is how many times longer. core/probe.mjs measures the real animation, and this
module compares the two. It measures geometry. It does not understand pictures: whether the specification itself is right, and
whether a viewer understands the scene, is the reviewer's work.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from core import manifest as mf
from core.tools import StudioError, write_json

NOT_SCENES = {"main", "captions", "wipes"}
STUB = {"scenes": []}
CHECKS = ("labels", "motion", "arrows", "positions", "values", "flows")


def file(proj: Path) -> Path:
    return proj / "production" / "scene_specs.json"


def scene_times(proj: Path) -> dict[str, tuple[float, float]]:
    """{scene id: (start, duration)} from index.html, without captions and wipes."""
    f, res = proj / "index.html", {}
    for tag in re.findall(r"<div[^>]*data-composition-src[^>]*>", f.read_text(encoding="utf-8") if f.exists() else "", re.S):
        g = {k: v for k, v in re.findall(r'data-(composition-id|start|duration)="([^"]*)"', tag)}
        if {"composition-id", "start", "duration"} <= g.keys() and g["composition-id"] not in NOT_SCENES:
            res[g["composition-id"]] = (float(g["start"]), float(g["duration"]))
    return res


def hard_cuts(proj: Path) -> set[str]:
    """Scenes that begin with a hard cut on purpose: data-cut="hard" on their element in index.html."""
    f = proj / "index.html"
    tags = re.findall(r"<div[^>]*data-composition-src[^>]*>", f.read_text(encoding="utf-8") if f.exists() else "", re.S)
    return {m.group(1) for t in tags if re.search(r'data-cut="hard"', t) and (m := re.search(r'data-composition-id="([^"]*)"', t))}


def wipes(proj: Path) -> str:
    """shown | lost (compositions/wipes.html is there, but index.html does not show it) | none"""
    f = proj / "index.html"
    html = re.sub(r"<!--.*?-->", "", f.read_text(encoding="utf-8"), flags=re.S) if f.exists() else ""
    if "compositions/wipes.html" in html:
        return "shown"
    return "lost" if (proj / "compositions" / "wipes.html").exists() else "none"


def scene_table(proj: Path) -> dict[str, list]:
    """What window.SCENES has to say, worked out from the scenes themselves: {scene: [start, end]}, and a third value "hard" for a hard cut.
    Layers beneath several scenes and overlays inside a running scene are no scene changes."""
    times, hard = scene_times(proj), hard_cuts(proj)
    under = layers(times)
    main = {i: (s, s + d) for i, (s, d) in times.items() if i not in under}
    rows = {i: v for i, v in main.items() if not any(j != i and a < v[0] - 0.05 and b > v[0] + 0.6 for j, (a, b) in main.items())}
    return {i: [round(s, 2), round(e, 2), *(["hard"] if i in hard else [])] for i, (s, e) in sorted(rows.items(), key=lambda r: r[1])}


def layers(times: dict) -> set[str]:
    """Compositions that run beneath at least two other scenes, such as a drawing that stays while titles change."""
    def under(i):
        s, d = times[i]
        return sum(j != i and s <= a + 0.05 and a + b <= s + d + 0.05 for j, (a, b) in times.items()) >= 2
    return {i for i in times if under(i)}


def load(proj: Path) -> list[dict]:
    f = file(proj)
    if not f.exists():
        return []
    try:
        d = json.loads(f.read_text(encoding="utf-8-sig"))
        scenes = d["scenes"]
        assert isinstance(scenes, list) and all(isinstance(s, dict) and s.get("id") for s in scenes)
        for s in scenes:
            assert isinstance(s.get("objects", {}), dict) and all(isinstance(s.get(k, []), list) for k in CHECKS)
        return scenes
    except (json.JSONDecodeError, KeyError, AssertionError, TypeError) as ex:
        raise StudioError(f"production/scene_specs.json is not valid ({ex or 'see docs/QUALITY.md for the format'})")


# ---------------------------------------------------------------- what became of a specification
def reasons(proj: Path) -> dict[str, dict]:
    """{scene: {why, source}} from "changes" in scene_specs.json: the creator's explanation of a changed specification."""
    try:
        got = json.loads(file(proj).read_text(encoding="utf-8-sig")).get("changes", [])
        return {str(c.get("scene")): {"why": str(c.get("why", "")), "source": str(c.get("source", ""))} for c in got if isinstance(c, dict)}
    except (OSError, json.JSONDecodeError, AttributeError):
        return {}


NAMES = ("object", "names", "left_of", "right_of", "above", "below", "follows", "around", "from", "to", "stops_at", "shown_by")  # fields that hold the name of an object
LISTS = ("opposite", "ratio", "through", "not_through")
RELATIONS = ("left_of", "right_of", "above", "below", "x", "y", "rotation", "visible")
WEAK = ("removed", "changed", "weaker")


def meaning(old: str, new: str, thing: str = "") -> str:
    """Do two wordings of a label or a name say the same?  same | shortened | unclear | changed. "glass top" and "Glass top" do. Another number, a lost
    "not" or "almost", or "colder" for "hotter" does not. For anything else, such as "wheel" for "rotor", the program cannot know.
    shortened: one is the other with words left out or added: "glass" for "glass top" is harmless, "heat" for "heat loss" is not, so somebody looks.
    thing: the name of the object that both label. A shorter or longer label that is simply its name says the same."""
    from core import evidence as ev
    if ev.norm(old) == ev.norm(new):
        return "same"
    a, b = ev.content(old), ev.content(new)
    if sorted(v for v, _, _ in ev.numbers(old, units_only=False)) != sorted(v for v, _, _ in ev.numbers(new, units_only=False)):
        return "changed"
    turns = set().union(*ev.OPPOSITE)

    def tone(t):
        words = {w.casefold() for w in ev.WORD.findall(t)}
        return len(ev.NEGATION.findall(t)) % 2, {k for k, _ in ev.absolute(t)}, bool(ev.HEDGE.search(t)), words & turns
    if tone(old) != tone(new):
        return "changed"
    if a and b and a == b:
        return "unclear" if ev.reordered(old, new) else "same"
    if not (a and b and (a < b or b < a)):
        return "unclear"
    return "same" if b == ev.content(thing) else "shortened"


def _renamed(x: dict, names: dict[str, str]) -> dict:
    """The same check with the present names of its objects."""
    return {k: names.get(v, v) if k in NAMES and isinstance(v, str) else [names.get(i, i) if isinstance(i, str) else i for i in v] if k in LISTS and isinstance(v, list) else v for k, v in x.items()}


def _title(kind: str, x: dict) -> str:
    who = {"labels": x.get("text") or x.get("selector"), "motion": x.get("object") or " and ".join(map(str, x.get("opposite", []))), "arrows": x.get("selector"), "positions": x.get("object"),
           "values": " against ".join(map(str, x.get("ratio", []))), "flows": x.get("shown_by")}[kind]
    how = {"motion": "turn" if x.get("rotates") or x.get("opposite") else "move", "positions": next((r for r in RELATIONS if r in x), "")}.get(kind, "")
    return f"{kind}: {who}" + (f" {how}" if how else "")


def _fits(kind: str, x: dict, y: dict, gone) -> bool:
    """Is y the present version of the check x, whatever its limits and wording say? Object names are already the present ones."""
    if kind == "labels":
        same_text = bool(x.get("text")) and str(x["text"]).casefold() == str(y.get("text", "")).casefold()
        if x.get("selector") and x["selector"] == y.get("selector"):
            return True
        return y.get("names") == x.get("names") and (same_text or bool(x.get("selector")) and gone(x["selector"]))
    if kind == "motion":
        return (x.get("object"), x.get("opposite"), bool(x.get("rotates"))) == (y.get("object"), y.get("opposite"), bool(y.get("rotates")))
    if kind == "positions":
        return x.get("object") == y.get("object") and next((r for r in RELATIONS if r in x), "") == next((r for r in RELATIONS if r in y), "")
    if kind == "values":
        return x.get("ratio") == y.get("ratio")
    k = "selector" if kind == "arrows" else "shown_by"
    if x.get(k) == y.get(k):
        return True
    return gone(x.get(k)) and {f: v for f, v in x.items() if f != k} == {f: v for f, v in y.items() if f != k}


def _limits(kind: str, x: dict, y: dict) -> list[tuple[str, str]]:
    """[(what kind of change, text)] between two versions of one check."""
    res = []
    for f in sorted({*x, *y} - {"object", "ratio", "opposite", "note"}):
        a, b = x.get(f), y.get(f)
        if a == b:
            continue
        said = f"{f} {json.dumps(a, ensure_ascii=False)} became {json.dumps(b, ensure_ascii=False)}"
        if kind == "labels" and f == "text" and a and b:
            res.append(({"same": "reworded"}.get(k := meaning(a, b, str(y.get("names", ""))), k), said))
        elif f in ("selector", "shown_by") and a and b:
            res.append(("renamed", said))  # _fits() has made sure that it is the same thing under another name
        elif f == "by" and a is not None and b is not None and x.get("moves") and float(b) > float(a):
            continue
        elif f == "tolerance" and (x.get("moves") or b is not None and float(b) < float(a if a is not None else 10 if x.get("rotates") else 0.05)):
            continue  # a movement has a least distance and no tolerance
        elif f in ("x", "y", "rotation") and a and b and b[0] >= a[0] and b[1] <= a[1]:
            continue
        elif f in ("through", "not_through") and set(a or []) <= set(b or []):
            continue
        elif a is None and f != "tolerance":
            continue  # one more demand
        else:
            res.append(("weaker" if f in ("by", "tolerance", "x", "y", "rotation") else "changed", said))
    return res


def differences(old: dict, new: dict | None, gone=lambda selector: False) -> tuple[list[dict], dict]:
    """(what changed, the baseline for the next comparison). Each change is {kind, text, terms, check}:
      reworded   another wording that says the same          renamed   the same element or object under another name
      shortened  words left out or added; the creator looks
      unclear    another wording; a reader has to decide     changed   it names, measures or says something else now
      weaker     a looser limit                              removed   nothing asks for it any more (follow() looks whether it moved)
    gone(selector): the drawing no longer has that element. A name or selector that stays the same never hides a changed meaning.
    The baseline keeps the first wording, so that many small steps cannot lead away from it unnoticed."""
    if new is None:
        return [{"kind": "removed", "text": "the whole specification was removed", "terms": " ".join(old.get("objects", {})), "check": None}], old
    res, names, was, objs = [], {}, old.get("objects", {}), new.get("objects", {})

    def tell(kind, text, terms="", check=None):
        res.append({"kind": kind, "text": text, "terms": f"{terms}", "check": check})
    for n, sel in was.items():
        if n in objs:
            if objs[n] != sel:
                tell("renamed" if gone(sel) else "changed", f"{n} is now measured on {objs[n]} instead of {sel}", n)
        elif m := next((m for m, x in objs.items() if x == sel and m not in was), None):
            names[n] = m
            tell({"same": "reworded"}.get(k := meaning(n, m), k), f"the object {n} is now called {m}", n)
        else:
            tell("removed", f"the object {n} was removed", n, ("objects", n))
    back = {m: n for n, m in names.items()}
    base = {**json.loads(json.dumps(old)), **{k: new[k] for k in ("purpose", "meaning", "mechanism") if k in new}}
    base["objects"] = {**was, **{n: s for n, s in objs.items() if n not in was and n not in back}}
    for kind in CHECKS:
        left, keep = list(new.get(kind, [])), []
        for x in old.get(kind, []):
            now = _renamed(x, names)
            fits = sorted((y for y in left if _fits(kind, now, y, gone)), key=lambda y: len(_limits(kind, now, y)))
            terms = " ".join(str(v) for k, v in x.items() if k in NAMES or k == "text") + " " + " ".join(str(i) for k in LISTS for i in x.get(k, []))
            if not fits:
                tell("removed", f"the check of {_title(kind, x)} was removed", terms, (kind, x))
                keep.append(x)
                continue
            left.remove(fits[0])
            diffs = _limits(kind, now, fits[0])
            for how, text in diffs:
                tell(how, f"{_title(kind, x)}: {text}", terms)
            keep.append(x if diffs else _renamed(fits[0], back))
        for kind_, y in [(kind, y) for y in left if kind == "labels" and y.get("text")]:
            if any(x.get("text") and y is not x and x.get("names") != y.get("names") and str(x["text"]).casefold() == str(y["text"]).casefold() for x in new[kind_]):
                tell("changed", f'two labels say "{y["text"]}", for {" and ".join(str(x.get("names")) for x in new[kind_] if str(x.get("text", "")).casefold() == str(y["text"]).casefold())}', y["text"])
        base[kind] = keep + [_renamed(y, back) for y in left]
    for lost in sorted(set(old.get("claims", [])) - set(new.get("claims", []))):
        tell("removed", f"it no longer belongs to the claim {lost}", lost, ("claims", lost))
    base["claims"] = list(dict.fromkeys([*old.get("claims", []), *new.get("claims", [])]))
    if new.get("no_checks") and not any(new.get(k) for k in CHECKS) and any(old.get(k) for k in CHECKS):
        tell("removed", "nothing is measured any more", "", ("everything", None))
    return res, {k: v for k, v in base.items() if v or k in old or k in new}


def weakened(old: dict, new: dict | None) -> list[str]:
    """What the new version of a scene specification no longer demands. Stricter, reworded or renamed parts are not listed."""
    return [d["text"] for d in differences(old, new)[0] if d["kind"] in WEAK]


def _drawn(proj: Path):
    """gone(selector): is there no element with this id or class in the scenes any more? Other selectors are never called gone."""
    html = "".join(f.read_text(encoding="utf-8", errors="replace") for f in [proj / "index.html", *sorted((proj / "compositions").glob("*.html"))] if f.exists())

    def gone(sel):
        m = re.fullmatch(r"([#.])([\w-]+)", str(sel or ""))
        if not m:
            return False
        name = re.escape(m.group(2))
        return not re.search(rf'\bid=["\']{name}["\']' if m.group(1) == "#" else rf'\bclass=["\'][^"\']*(?<![\w-]){name}(?![\w-])', html)
    return gone


def _later(when, first: float, last: float):
    """A moment of one scene, counted from the start of another one."""
    return round(last if when in (None, "end") else first if when == "start" else first + float(when), 3)


def _moved(proj: Path, i: str, old: dict, lost: list[dict], now: dict[str, dict], seen: dict | None, gone) -> None:
    """A demand that left its scene may still be made elsewhere: in a layer that is on screen at the same time, or in the scene that took over
    the claim. In a layer the original demand is measured again at its original time. Changes the entries of lost in place."""
    times = scene_times(proj)
    if i not in times:
        return
    s, d = times[i]
    where = {}
    for j, t in now.items():
        if j != i and j in times:
            a, b = times[j]
            under = a <= s + 0.1 and s + d <= a + b + 0.1
            if under or old.get("claims") and set(old["claims"]) <= set(t.get("claims", [])):
                where[j] = under
    for x in (x for x in lost if x["kind"] == "removed" and x["check"] and x["check"][0] in ("objects", *CHECKS)):
        kind, what = x["check"]
        for j, under in where.items():
            t, objs = now[j], now[j].get("objects", {})

            def same(n):
                a, b = old.get("objects", {}).get(n), objs.get(n)
                return b is not None and (a == b or a is None or gone(a))
            if kind == "objects":
                if same(what):
                    x.update(kind="moved", text=f"the object {what} is now watched in {j}")
                    break
                continue
            used = {str(v) for k, v in what.items() if k in NAMES and v in old.get("objects", {})} | {n for k in LISTS for n in what.get(k, []) if n in old.get("objects", {})}
            plain = {k: v for k, v in what.items() if k not in ("at", "from", "to") or kind == "flows"}
            hit = next((y for y in t.get(kind, []) if _fits(kind, what, y, gone)
                        and not any(h in (*WEAK, "unclear") for h, _ in _limits(kind, plain, {k: v for k, v in y.items() if k not in ("at", "from", "to") or kind == "flows"}))), None)
            if not hit or not all(same(n) for n in used):
                continue
            if under and seen and seen.get("tracks", {}).get(j) and kind != "flows":
                a = times[j][0]
                shifted = {**what, **{k: _later(what.get(k), s - a + 0.05, s - a + d - 0.1) for k in ("at",) if kind in ("labels", "positions", "values")},
                           **{k: _later(what.get(k, k_), s - a + 0.05, s - a + d - 0.1) for k, k_ in (("from", "start"), ("to", "end")) if kind in ("motion", "arrows")}}
                shifted.update({k: hit[k] for k in ("selector", "text") if k in hit})
                rows = compare({"id": j, "objects": objs, kind: [shifted]}, seen["tracks"][j], seen.get("paths", {}).get(j, {}), seen.get("aspect") or 1.0)
                if wrong := [r for r in rows if not r["ok"]]:
                    x.update(kind="changed", text=f"the check of {_title(kind, what)} moved to {j}, but while {i} is on screen it does not hold there: {wrong[0]['measured']} instead of {wrong[0]['expected']}")
                    break
                x.update(kind="moved", text=f"the check of {_title(kind, what)} is now made in {j}, and was measured there while {i} is on screen: it holds")
            else:
                x.update(kind="moved", text=f"the check of {_title(kind, what)} is now made in {j}")
            break
    to = {j for j in where if any(x["kind"] == "moved" for x in lost)}
    for x in lost:
        if x["check"] and x["check"][0] == "claims" and any(x["check"][1] in now[j].get("claims", []) for j in to):
            x.update(kind="moved", text=f"the claim {x['check'][1]} is now shown in {next(j for j in to if x['check'][1] in now[j].get('claims', []))}")
    if not any(x["kind"] in WEAK and x["check"] and x["check"][0] in CHECKS for x in lost):
        lost[:] = [x for x in lost if not (x["check"] and x["check"][0] == "everything")]


def cited(why: dict, terms: str, sources: list[dict]) -> tuple[bool, str]:
    """Does the source that is named for a lowered demand speak about it? (yes or no, what it says or what is wrong with it).
    Naming any source is not enough. Whether it really justifies the change stays for somebody else to decide."""
    from core import evidence as ev
    name = why["source"].strip()
    mine = [r for r in sources if name and (any(i in re.split(r"[,;\s]+", name) for i in r["ids"]) or ev.norm(name) in ev.norm(r["source"]) or ev.norm(r["source"]) in ev.norm(name))]
    if not mine:
        return False, "it names no source of production/SOURCES.md"
    read = [r for r in mine if r["state"] in ("opened", "supplied", "calculation", "file")]
    if not read:
        return False, f"nobody opened that source ({mine[0]['state']})"
    about = ev.content(terms)
    hits = [(about & ev.content(s), s) for r in read for s in ev.sentences(r["says"])]
    best = max(hits, key=lambda h: len(h[0]), default=(set(), ""))
    if not best[0]:
        words = dict.fromkeys(w for w in ev.WORD.findall(terms) if w.casefold() not in ev.STOP and len(w) > 1)
        return False, f"the recorded words of that source say nothing about {', '.join(list(words)[:5]) or 'it'}"
    return True, best[1]


def _history(proj: Path) -> dict:
    try:
        return json.loads((proj / "production" / "spec_history.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"scenes": {}, "changes": []}


def follow(proj: Path, rows: list[dict] | None, needed: bool, claims_known: set[str], accepted: list[str], seen: dict | None = None, sources: list[dict] | None = None) -> list[dict]:
    """Record every change of a specification in production/spec_history.json, and find the ones that demand less than before.
    rows: the measurements of the current version, or None before anything is drawn. needed: the film states facts.
    seen: what the probe measured, to test demands that moved to another scene. sources: the rows of SOURCES.md.
    A scene that failed is corrected by changing the scene. When its specification is lowered instead, somebody else has to agree."""
    from core.quality import _problem as p
    now, h, why, found = {s["id"]: s for s in load(proj)}, _history(proj), reasons(proj), []
    before, gone = json.dumps(h, sort_keys=True), _drawn(proj)
    for i in dict.fromkeys([*h["scenes"], *now]):
        s, rec = now.get(i), h["scenes"].get(i)
        if rows is not None and i not in scene_times(proj):
            if s is None:
                h["scenes"].pop(i, None)  # the film lost the scene, not only its specification
            continue
        if s is None and not rec["measured"]:
            h["scenes"].pop(i)  # planned differently before anything was drawn
            continue
        if rec is None:
            rec = h["scenes"][i] = {"original": s, "last": s, "measured": False, "failed": []}
        diffs, base = differences(rec["original"], s, gone)
        if s is not None:
            _moved(proj, i, rec["original"], diffs, now, seen, gone)
        less, r = [x["text"] for x in diffs if x["kind"] in WEAK], why.get(i, {"why": "", "source": ""})
        other = {k: [x["text"] for x in diffs if x["kind"] in k] for k in (("unclear",), ("shortened",), ("reworded", "renamed", "moved"))}
        if s != rec["last"]:
            h["changes"].append({"scene": i, "at": mf.now(), "before": rec["last"], "after": s, "weaker": less, "other": [f"{x['kind']}: {x['text']}" for x in diffs if x["kind"] not in WEAK], "failed_before": rec["failed"], "measured_before": rec["measured"],
                                 "reviews_that_no_longer_count": accepted})
            rec["last"] = s
        for c in h["changes"]:
            if c["scene"] == i and c["after"] == rec["last"]:
                c.update(reason=r["why"], evidence=r["source"])
        if less and rec["measured"]:
            fact = needed and bool(rec["original"].get("claims"))
            text = f"the specification of {i} demands less than before" + (f", after it was measured as wrong ({'; '.join(rec['failed'][:2])})" if rec["failed"] else "") + f": {'; '.join(less[:4])}"
            more = {"element": i, "expected": "the original specification, or a source that shows it was wrong", "measured": f"{len(less)} weaker demand(s)", "tolerance": "none"}
            named = bool(r["source"].strip()) and (not fact or any(c and c in r["source"] for c in claims_known))
            fits, note = cited(r, " ".join(x["terms"] for x in diffs if x["kind"] in WEAK), sources) if fact and named and sources is not None else (True, "")
            how = 'correct the scene and restore the specification; or explain it in scene_specs.json:  "changes": [{"scene": "' + i + '", "why": "...", "source": "<segment id or address from SOURCES.md>"}]'
            if len(r["why"].split()) < 4 or (fact and not named):
                found.append(p("specification changed", text, how, i, **more))
            elif not fits:
                found.append(p("specification changed", f'{text}. The reason names "{r["source"]}", but {note}', how + ". The source has to speak about what was lowered", i, **more))
            elif fact or rec["failed"]:
                found.append(p("specification changed", f'{text}. Reason given: "{r["why"]}" ({r["source"] or "no source"}' + (f', which says: "{note[:160]}"' if note else "") + ")", "somebody who did not make the film decides whether the new demand is right", i, level="judge", critical=True, labelled=True, **more))
            else:
                found.append(p("specification changed", f'{text}. Reason given: "{r["why"]}"', "nothing to do", i, level="note", **more))
        elif not rec["measured"]:
            rec["original"] = s  # nothing was measured yet
        else:
            rec["original"] = base  # it demands at least as much
        if rec["measured"]:
            fact = needed and bool(rec["original"].get("claims"))
            if ls := other[("unclear",)]:
                found.append(p("specification changed", f"another wording in the specification of {i}: {'; '.join(ls[:4])}", "does it still mean the same?", i, level="judge", element=f"{i} wording", expected="the same meaning", measured="other words", tolerance="none",
                               **({"critical": True, "labelled": True} if fact else {})))
            if ls := other[("shortened",)]:
                found.append(p("specification changed", f"a label or name in the specification of {i} became shorter or longer: {'; '.join(ls[:4])}", "does it still say what it has to say?", i, level="judge", element=f"{i} label", expected="the same meaning", measured="fewer or more words", tolerance="none"))
            if ls := other[("reworded", "renamed", "moved")]:
                found.append(p("specification changed", f"the specification of {i} asks for the same in another way: {'; '.join(ls[:6])}", "nothing to do", i, level="note", element=f"{i} names", expected="the same demands", measured=f"{len(ls)} renamed, reworded or moved", tolerance="none"))
        if rows is not None:
            wrong = [f"{x['what']}: {x['measured']} instead of {x['expected']}" for x in rows if x["scene"] == i and not x["ok"]]
            if any(x["scene"] == i for x in rows):
                rec["measured"] = True
            if not less:
                rec["failed"] = wrong
    if json.dumps(h, sort_keys=True) != before:
        write_json(proj / "production" / "spec_history.json", h)
    return found


def agree(proj: Path) -> None:
    """Somebody else accepted the film with its present specification: from now on that is the one to keep."""
    h = _history(proj)
    for i, rec in h["scenes"].items():
        rec["original"] = rec["last"]
    if h["scenes"]:
        write_json(proj / "production" / "spec_history.json", h)


def changes(proj: Path) -> list[dict]:
    return _history(proj)["changes"]


def request(proj: Path) -> list[dict]:
    """What the probe has to measure."""
    times, res = scene_times(proj), []
    for s in load(proj):
        if s["id"] in times:
            st, du = times[s["id"]]
            sels = [*s.get("objects", {}).values(), *(x["selector"] for x in s.get("labels", []) if x.get("selector"))]
            objs = s.get("objects", {})
            flows = {objs.get(f.get("shown_by"), f.get("shown_by")): [objs[n] for n in [f.get("from"), f.get("to"), f.get("stops_at"), *f.get("through", []), *f.get("not_through", [])] if n in objs] for f in s.get("flows", []) if f.get("shown_by")}
            drawn = [*(a["selector"] for a in s.get("arrows", []) if a.get("selector")), *flows]
            named = [lb["leader"] for lb in s.get("labels", []) if lb.get("leader")]
            look = [x for x in dict.fromkeys([*s.get("objects", {}).values(), *drawn]) if x not in [lb.get("selector") for lb in s.get("labels", [])]]
            under = [j for j, (a, b) in times.items() if j != s["id"] and a <= st + 0.1 and a + b >= st + du - 0.1]
            res.append({"id": s["id"], "start": st, "duration": du, **({"layers": under} if under else {}), "objects": list(dict.fromkeys([*sels, *drawn])), "look": look, "paths": list(dict.fromkeys([*drawn, *named])), **({"flows": flows} if flows else {})})
    return res


def _at(track: list[dict], when) -> dict:
    if when in (None, "end"):
        shown = [p for p in track if p["a"] >= 0.5]
        return (shown or track)[-1]
    if when == "start":
        return next((p for p in track if p["a"] >= 0.5), track[0])
    return min(track, key=lambda p: abs(p["t"] - float(when)))


def _gap(a: dict, b: dict, aspect: float) -> float:
    dx = max(0.0, abs(a["x"] - b["x"]) - (a["w"] + b["w"]) / 2) * aspect
    dy = max(0.0, abs(a["y"] - b["y"]) - (a["h"] + b["h"]) / 2)
    mid = (((a["x"] - b["x"]) * aspect) ** 2 + (a["y"] - b["y"]) ** 2) ** 0.5
    return (dx * dx + dy * dy) ** 0.5 + 0.05 * mid  # the centres decide between equally close objects


def _turn(deg: float) -> str:
    return "does not turn" if abs(deg) < 3 else f"turns {abs(deg):.0f}° {'clockwise' if deg > 0 else 'counterclockwise'}"


def _leader(lb, tracks, paths, objs, aspect, add) -> None:
    """A leader line starts at its label and ends at the object that the label names."""
    line, mine, thing = paths.get(lb["leader"]), tracks.get(lb.get("selector")), tracks.get(objs.get(lb.get("names"), ""))
    if not line or not mine or not thing:
        return add("has a leader line to its object", "line, label or object not found, or the line is not an SVG path", False)

    def off(q, t):  # distance of a point from a box, in picture heights
        return (max(0.0, abs(q[0] - t["x"]) - t["w"] / 2) ** 2 * aspect ** 2 + max(0.0, abs(q[1] - t["y"]) - t["h"] / 2) ** 2) ** 0.5
    a, b, ends = _at(mine, lb.get("at")), _at(thing, lb.get("at")), (line["from"], line["to"])
    label, target = min(((off(x, a), off(y, b)) for x, y in (ends, ends[::-1])), key=sum)
    add("the leader line joins label and object", f"it ends {label:.1%} from the label and {target:.1%} from the object", label <= 0.04 and target <= 0.02, "4% and 2% of the picture height")


def _box(q: dict, t: dict, aspect: float) -> float:
    """Gap between the boxes of two objects, in picture heights. 0: they touch."""
    return (max(0.0, abs(q["x"] - t["x"]) - (t["w"] + q["w"]) / 2) ** 2 * aspect ** 2 + max(0.0, abs(q["y"] - t["y"]) - (t["h"] + q["h"]) / 2) ** 2) ** 0.5


def _journey(t: list[dict], others: dict[str, list[dict]], m: dict, aspect: float) -> dict | None:
    """The way of a thing that moves, in the same form as the way of a drawn arrow. The other objects count with their boxes."""
    a, b = _at(t, m.get("since", "start"))["t"], _at(t, m.get("until", "end"))["t"]
    way = [q for q in t if a <= q["t"] <= b and q["a"] >= 0.3]
    if len(way) < 2:
        return None
    # between two looks it is taken to go straight, so that a fast thing does not jump over a thin one
    fine = []
    for p, q in zip(way, way[1:]):
        n = min(200, 1 + int(max(abs(q["x"] - p["x"]) * aspect, abs(q["y"] - p["y"])) / 0.004))
        fine += [{**p, **{c: p[c] + (q[c] - p[c]) * k / n for c in "txy"}} for k in range(n)]
    way = [*fine, way[-1]]
    run = [0.0]
    for q, o in zip(way[1:], way):
        run.append(run[-1] + (((q["x"] - o["x"]) * aspect) ** 2 + (q["y"] - o["y"]) ** 2) ** 0.5)
    if run[-1] < 0.01:
        return None
    near, through = {}, {}
    for sel, tr in others.items():
        off = [_box(q, _at(tr, q["t"]), aspect) for q in way]
        near[sel], parts = [off[0], off[-1]], []
        for k, d in enumerate(off):
            u = run[k] / run[-1]
            if d == 0:
                if parts and k and off[k - 1] == 0:
                    parts[-1][1] = u
                else:
                    parts.append([u, u])
        through[sel] = parts
    return {"near": near, "through": through, "length": run[-1]}


AT = 0.03  # an arrow "starts at" an object when it begins no further away than this share of the picture height


def _flow(f: dict, spec: dict, tracks: dict, paths: dict, aspect: float, add) -> None:
    """Something goes from one thing to another: a drawn arrow, or an object that moves. Where it starts and ends, and what it crosses."""
    objs = spec.get("objects", {})
    by = f.get("shown_by", "")
    sel, what = objs.get(by, by), by + "".join(f" {k.replace('_', ' ')} {f[k]}" for k in ("from", "to", "stops_at") if f.get(k))
    want = [n for n in [f.get("from"), f.get("to"), f.get("stops_at"), *f.get("through", []), *f.get("not_through", [])] if n]
    if unknown := [n for n in want if not tracks.get(objs.get(n, ""))]:
        return add(what, "its objects are in the scene", f"not found: {', '.join(unknown)}", False, element=sel)
    line, t = paths.get(sel), tracks.get(sel)
    moves = t and _journey(t, {objs[n]: tracks[objs[n]] for n in want}, f, aspect)
    if line and not line.get("head") and (not line.get("line", True) or moves and moves["length"] >= 0.05):
        line = None  # a shape, or a thing without an arrow head that travels: its movement is the way, not its outline
    if line:
        if line.get("a", 1) < 0.5 and max((q["a"] for q in t or []), default=1) < 0.5:
            return add(what, "is visible", "never visible", False, element=sel)
        way, exact = line, True
        if "near" not in line:
            return add(what, "can be followed", "it was never clearly visible, so its way was not measured", False, element=sel)
    else:
        way, exact = moves, False
        if not way:
            return add(what, "goes from one place to another", "not found" if not t else "it is no drawn line and does not move", False, element=sel)
    tol = f"{AT:.0%} of the picture height" + ("" if exact else ", measured with boxes")

    def ends(n, k):
        return way["near"][objs[n]][k]

    def parts(n):  # a touch of a few pixels is no crossing
        return [q for q in way["through"][objs[n]] if (q[1] - q[0]) * way["length"] >= 0.004 or q[0] <= 0.01 or q[1] >= 0.99]
    if n := f.get("from"):
        add(what, f"starts at {n}", f"starts {ends(n, 0):.1%} away from it" + (f"; it ends there, so it points the wrong way" if ends(n, 1) <= AT < ends(n, 0) else ""), ends(n, 0) <= AT, tol, sel)
    if n := f.get("to"):
        add(what, f"ends at {n}", f"ends {ends(n, 1):.1%} away from it", ends(n, 1) <= AT, tol, sel)
    if n := f.get("stops_at"):
        out = [q for q in parts(n) if q[1] < 0.98]
        ok = ends(n, 1) <= AT and not out
        add(what, f"stops at {n}", f"goes through {n} and out again" if out else f"stops {ends(n, 1):.1%} away from it" if not ok else "stops there", ok, tol, sel)
    def holds(n, m):  # n is drawn around m, for example a vessel around what is in it
        a, b = _at(tracks[objs[n]], "end"), m and _at(tracks[objs[m]], "end")
        return bool(b) and n != m and abs(a["x"] - b["x"]) + b["w"] / 2 <= a["w"] / 2 + 0.005 and abs(a["y"] - b["y"]) + b["h"] / 2 <= a["h"] / 2 + 0.005
    for n in f.get("through", []):
        ps = parts(n)
        ok = any(q[0] > 0.005 or q[1] < 0.995 for q in ps) and (n == f.get("to") or not ps or ps[-1][1] < 0.995 or holds(n, f.get("to"))) and (n == f.get("from") or not ps or ps[0][0] > 0.005 or holds(n, f.get("from")))
        add(what, f"passes through {n}", "never touches it" if not ps else "passes through it" if ok else f"{'starts' if ps[0][0] <= 0.005 else 'ends'} inside it", ok, "none" if exact else "measured with boxes", sel)
    for n in f.get("not_through", []):
        ps = parts(n)
        add(what, f"does not touch {n}", "stays clear of it" if not ps else f"runs through it, {ps[0][0]:.0%} to {ps[0][1]:.0%} of the way", not ps, "none" if exact else "measured with boxes", sel)


def compare(spec: dict, tracks: dict, paths: dict, aspect: float) -> list[dict]:
    """[{what, expected, measured, ok}] for one scene. ok is None when it could not be measured."""
    res, objs = [], spec.get("objects", {})

    def add(what, expected, measured, ok, tolerance="none", element="", at=None):
        res.append({"scene": spec["id"], "what": what, "expected": expected, "measured": measured, "ok": ok, "tolerance": str(tolerance), "element": element or objs.get(what, ""), "at": at})

    def track(name):
        t = tracks.get(objs.get(name, name))
        if not t:
            add(f"object {name}", "is in the scene", f"nothing matches {objs.get(name, name)!r}", False)
        return t or None

    def net(name, m):
        t = track(name)
        return t and _at(t, m.get("to", "end"))["rot"] - _at(t, m.get("from", "start"))["rot"]

    for lb in spec.get("labels", []):
        t = tracks.get(lb.get("selector"))
        what = f'label "{lb.get("text", lb.get("selector"))}"'
        if lb.get("leader"):
            _leader(lb, tracks, paths, objs, aspect, lambda *x: add(what, *x, element=lb["leader"]))
        if not t or max(p["a"] for p in t) < 0.5:
            add(what, "is visible", "never visible" if t else "not found", False)
            continue
        p = _at(t, lb.get("at"))
        shown = re.sub(r"\W+", " ", t[-1].get("text") or "").casefold().strip()
        if lb.get("text") and shown and re.sub(r"\W+", " ", lb["text"]).casefold().strip() not in shown:
            add(what, lb["text"], t[-1]["text"], False)
        others = {n: _at(tr, p["t"]) for n in objs if (tr := tracks.get(objs[n])) and objs[n] != lb.get("selector")}
        others = {n: q for n, q in others.items() if q["a"] >= 0.3}
        if lb.get("names") not in others:
            add(what, f"names {lb.get('names')}", "that object is not visible at the same time", False)
        elif len(others) == 1:
            add(what, f"belongs to {lb['names']}", "the only object in the specification", True)
        else:
            near = min(others, key=lambda n: _gap(p, others[n], aspect))
            add(what, f"is closest to {lb['names']}", f"closest to {near}", near == lb["names"])
    for m in spec.get("motion", []):
        if m.get("opposite"):
            a, b = m["opposite"][:2]
            ra, rb = net(a, m), net(b, m)
            if ra is not None and rb is not None:
                add(f"{a} and {b}", "turn in opposite directions", f"{a} {_turn(ra)}, {b} {_turn(rb)}", abs(ra) >= 3 and abs(rb) >= 3 and ra * rb < 0)
        elif m.get("rotates"):
            r = net(m.get("object"), m)
            if r is None:
                continue
            want, by, tol = m["rotates"], m.get("by"), float(m.get("tolerance", 10))
            ok = abs(r) < 3 if want == "none" else abs(r) >= 3 and (r > 0) == (want == "clockwise") and (by is None or abs(abs(r) - float(by)) <= tol)
            add(m["object"], "does not turn" if want == "none" else f"turns {str(by) + '° ' if by is not None else ''}{want}", _turn(r), ok, f"{tol:g}°" if by is not None else "3°", at=_at(t, m.get("to", "end"))["t"] if (t := tracks.get(objs.get(m["object"], m["object"]))) else None)
        elif m.get("moves"):
            t = track(m.get("object"))
            if not t:
                continue
            a, b = _at(t, m.get("from", "start")), _at(t, m.get("to", "end"))
            dx, dy = (b["x"] - a["x"]) * aspect, b["y"] - a["y"]
            along = {"right": dx, "left": -dx, "down": dy, "up": -dy}.get(m["moves"])
            if along is None:
                add(m["object"], f"moves {m['moves']}", "unknown direction; use up, down, left or right", False)
                continue
            got = "does not move" if max(abs(dx), abs(dy)) < 0.01 else f"moves {'right' if dx > 0 else 'left'}" if abs(dx) > abs(dy) else f"moves {'down' if dy > 0 else 'up'}"
            least = max(0.01, float(m.get("by", 0)) * 0.7)
            add(m["object"], f"moves {m['moves']} by at least {least:.1%} of the picture height" + (f" (70% of by {float(m['by']):g})" if m.get("by") else ""),
                got + (f" by {max(abs(dx), abs(dy)):.1%}" if got != "does not move" else ""), along >= least and along >= 0.7 * max(abs(dx), abs(dy)), "30% of by", at=b["t"])
    for a in spec.get("arrows", []):
        p = paths.get(a.get("selector"))
        what = f"arrow {a.get('selector')}"
        if not p:
            add(what, "is a drawn path", "not found, or not an SVG path", False)
            continue
        if a.get("follows"):
            r = net(a["follows"], a)
            if r is not None:
                same = (p["sweep"] > 0) == (r > 0) and abs(abs(p["sweep"]) - abs(r)) <= max(25, 0.2 * abs(r))
                add(what, f"shows that {a['follows']} {_turn(r)}", f"the arrow {_turn(p['sweep'])}", same)
        if a.get("direction"):
            add(what, a["direction"], _turn(p["sweep"]), abs(p["sweep"]) >= 10 and (p["sweep"] > 0) == (a["direction"] == "clockwise"))
        if a.get("around") and p.get("center"):
            t = track(a["around"])
            if t:
                q = _at(t, "end")
                off = (((p["center"][0] - q["x"]) * aspect) ** 2 + (p["center"][1] - q["y"]) ** 2) ** 0.5
                add(what, f"runs around the centre of {a['around']}", f"its centre is {off * 100:.0f}% of the picture height away", off <= max(0.025, q["h"] * 0.25))
        if a.get("points"):
            dx, dy = (p["to"][0] - p["from"][0]) * aspect, p["to"][1] - p["from"][1]
            got = ("right" if dx > 0 else "left") if abs(dx) > abs(dy) else ("down" if dy > 0 else "up")
            add(what, f"points {a['points']}", f"points {got}", got == a["points"])
    for s in spec.get("positions", []):
        t = track(s.get("object"))
        if not t:
            continue
        p = _at(t, s.get("at", "end"))
        for rel, ax, sign in (("left_of", "x", -1), ("right_of", "x", 1), ("above", "y", -1), ("below", "y", 1)):
            if s.get(rel) and (o := track(s[rel])):
                q = _at(o, s.get("at", "end"))
                add(s["object"], f"is {rel.replace('_', ' ')} {s[rel]}", f"{ax}: {p[ax]:.2f} against {q[ax]:.2f}", (p[ax] - q[ax]) * sign > 0.005)
        for k, got in (("x", p["x"]), ("y", p["y"]), ("rotation", (p["rot"] + 180) % 360 - 180)):
            if s.get(k):
                add(s["object"], f"{k} between {s[k][0]} and {s[k][1]}", f"{got:.2f}", s[k][0] <= got <= s[k][1])
        if "visible" in s:
            when = s.get("at", "end")
            shown = t[-1]["a"] if when in (None, "end") else t[0]["a"] if when == "start" else p["a"]
            add(s["object"], ("is visible" if s["visible"] else "is gone") + ("" if when in (None, "end") else " at the start" if when == "start" else f" at {when:g} s"), f"opacity {shown:.1f}", shown >= 0.5 if s["visible"] else shown < 0.1)
    for f in spec.get("flows", []):
        _flow(f, spec, tracks, paths, aspect, add)
    for n in (spec.get("mechanism") or {}).get("keep_visible", []):
        if t := track(n):
            seen = [q for q in t if q["a"] >= 0.5]
            gap = [q["t"] for q in t if seen and seen[0]["t"] <= q["t"] <= t[-1]["t"] - 0.6 and (q["a"] < 0.5 or not (0 <= q["x"] <= 1 and 0 <= q["y"] <= 1))]
            add(n, "stays in view once it is there", "never visible" if not seen else f"gone or outside the picture at {gap[0]:g} s" if gap else "stays in view", bool(seen) and not gap, "the last 0.6 s of the scene are free", at=gap[0] if gap else None)
    for v in spec.get("values", []):
        if not v.get("ratio"):
            continue
        a, b = (track(n) for n in v["ratio"][:2])
        if a and b:
            side = {"width": "w", "height": "h"}.get(v.get("side", "width"), "w")
            x, y = _at(a, v.get("at"))[side], _at(b, v.get("at"))[side]
            got = x / y if y else float("inf")
            add(f"{v['ratio'][0]} against {v['ratio'][1]}", f"{v['is']} times as {'wide' if side == 'w' else 'high'}", f"{got:.2f} times",
                abs(got - float(v["is"])) <= float(v.get("tolerance", 0.05)) * float(v["is"]))
    return res


def continuity(scenes: list[dict], tracks: dict) -> list[str]:
    """Hints for the reviewer: the same thing in another colour, or a neighbouring scene that shows none of the same things."""
    res, apart = [], []
    for a, b in zip(scenes, scenes[1:]):
        oa, ob = a.get("objects", {}), b.get("objects", {})
        shared = [n for n in oa if n in ob]
        if oa and ob and not shared:
            apart.append(f"{a['id']} and {b['id']}")
        for n in shared:
            ta, tb = tracks.get(a["id"], {}).get(oa[n]), tracks.get(b["id"], {}).get(ob[n])
            ca, cb = (ta or [{}])[-1].get("color"), (tb or [{}])[-1].get("color")
            if ca and cb and sum(abs(x - y) for x, y in zip(ca, cb)) > 150:
                res.append(f"{n} has another colour in {b['id']} than in {a['id']}")
    if apart:
        res.append(f"no common object in {', '.join(apart)}: can a viewer follow the change?")
    return res


MECHANISM = {"initiates": "the object that starts it", "affects": "the object that changes because of it", "before": "what is seen before", "after": "what is seen afterwards", "source": "the segment whose evidence shows it"}


def _mechanism(s: dict, segments: list[str], times: dict, p) -> list[dict]:
    """What was planned about cause and effect in this scene. Geometry can be measured; whether it is good science cannot, and is asked."""
    m, res = s.get("mechanism"), []
    if m is None:
        return []
    if not isinstance(m, dict):
        return [p("specification", f'"mechanism" of {s["id"]} has to be an object with the keys {", ".join(MECHANISM)}', "docs/QUALITY.md explains it", s["id"])]
    if lack := [f"{k} ({v})" for k, v in MECHANISM.items() if not str(m.get(k, "")).strip()]:
        res.append(p("specification", f"the mechanism of {s['id']} does not say: {', '.join(lack)}", "decide it from the sources, before you draw", s["id"]))
    if unknown := [m[k] for k in ("initiates", "affects") if m.get(k) and m[k] not in s.get("objects", {})] + [n for n in m.get("keep_visible", []) if n not in s.get("objects", {})]:
        res.append(p("specification", f"the mechanism of {s['id']} names things that are not among its objects: {', '.join(unknown)}", 'add them to "objects"', s["id"]))
    if m.get("source") and segments and not any(i in re.split(r"[,;\s]+", str(m["source"])) for i in segments):
        res.append(p("specification", f"the mechanism of {s['id']} rests on {m['source']!r}, which is no narration segment", "name the segment whose row in SOURCES.md shows it", s["id"]))
    eye = [str(x) for x in m.get("by_eye", [])] if isinstance(m.get("by_eye"), list) else [str(m["by_eye"])] if m.get("by_eye") else []
    if not s.get("flows") and not s.get("motion") and not eye:
        eye = [f"that {m.get('initiates', 'the cause')} acts on {m.get('affects', 'the effect')}, because no flow or motion measures it"]
    start = times.get(s["id"], (None,))[0]
    if eye:
        res.append(p("mechanism", f"not measured in {s['id']}: {'; '.join(eye)}", "compare the picture with the source, not with the specification", s["id"], start, level="judge", element=f"{s['id']} by eye"))
    if m.get("uncertain"):
        res.append(p("mechanism", f"the creator is not certain about {s['id']}: {m['uncertain']}", "somebody who knows the subject decides", s["id"], start, level="judge", element=f"{s['id']} uncertain"))
    return res


def unplanned_mechanism(proj: Path) -> list[str]:
    """For a technical film, before anything is drawn: at least one scene says what causes what."""
    scenes = load(proj)
    if not scenes or any(s.get("mechanism") for s in scenes):
        return []
    return [f'no scene of scene_specs.json has a "mechanism": in the scene that shows the central cause and effect, say {", ".join(f"{k} ({v})" for k, v in MECHANISM.items())}, and measure its way with "flows" (docs/QUALITY.md)']


def check(proj: Path, probe: dict, required: bool, segments: list[str], drawn=True) -> tuple[list[dict], list[dict]]:
    """(findings, measurements). drawn=False: only what can be said before the animation exists; the scenes may still be those of the template."""
    from core.quality import _problem as p
    scenes, times, found, rows = load(proj), scene_times(proj) if drawn else {}, [], []
    ids = {s["id"] for s in scenes}
    kind, how = "specification", "docs/QUALITY.md explains production/scene_specs.json"
    if required:
        if times:
            for i in times.keys() - ids:
                found.append(p(kind, f"the scene {i} has no specification", f"say what it is meant to show and what can be measured ({how})", i))
        elif not scenes:
            found.append(p(kind, "this film states facts, but production/scene_specs.json is missing", how))
    for i in ids - times.keys() if times else ():
        found.append(p(kind, f"the specification names a scene that the film does not have: {i}", "use the scene ids of index.html", i))
    aspect = probe.get("aspect") or 1.0
    for s in scenes:
        start = times.get(s["id"], (None,))[0]
        for k in ("purpose", "meaning"):
            if len(str(s.get(k, ""))) < 8:
                found.append(p(kind, f'the specification of {s["id"]} does not say its "{k}"', how, s["id"]))
        if unknown := [c for c in s.get("claims", []) if c not in segments]:
            found.append(p(kind, f"{s['id']} refers to narration segments that do not exist: {', '.join(unknown)}", "use the current segment ids", s["id"]))
        if not any(s.get(k) for k in CHECKS):
            why = str(s.get("no_checks", ""))
            found.append(p(kind, f"nothing in {s['id']} is measured" + (f": {why}" if why else ""),
                           "a reviewer compares the picture with the specification" if why else 'add labels, motion, arrows, positions or values; or  "no_checks": "<why>"', s["id"], start,
                           level="judge" if len(why) >= 8 else "stop"))
        found += _mechanism(s, segments, times, p)
        if s["id"] not in times:
            continue
        got = compare(s, probe.get("tracks", {}).get(s["id"], {}), probe.get("paths", {}).get(s["id"], {}), aspect)
        rows += got
        found += [p(kind, f"{r['what']}: meant: {r['expected']}; measured: {r['measured']}", "correct the scene. Change the specification only when the sources show that it is wrong",
                    s["id"], round(start + (r["at"] or 0), 2), element=r["element"], expected=r["expected"], measured=r["measured"], tolerance=r["tolerance"]) for r in got if not r["ok"]]
    found += [p(kind, h, "decide while looking at the film", level="judge") for h in continuity([s for s in scenes if s["id"] in times], probe.get("tracks", {}))]
    return found, rows
