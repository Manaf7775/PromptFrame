"""What a viewer can really see. core/appearance.mjs measures the finished picture; this module turns the numbers into findings.

Thresholds (docs/QUALITY.md explains them):
  letters   contrast ratio of WCAG 2.x. Large text and graphics need 3:1 there, small text 4.5:1. Captions below 3:1 stop the film
            when that lasts, whatever the rest of the scene looks like; a short dip goes to a reviewer, or only into the report when closer looks show that it is a passing one.
            Other text stops it below 2:1 (nobody can read that) and goes to a reviewer below the WCAG value.
  objects   a pixel counts as visible when it differs from what is behind it by a contrast of 1.5:1 or by 0.15 in OKLab.
An intended exception is written on the element:  data-visibility-exempt="<reason>"  It is listed as a waiver and never disappears.
Not measured: whether a picture is beautiful, clear or fits the story. That is said to the reviewer, not guessed here.
"""
from __future__ import annotations

from statistics import median

LARGE = 0.034  # of the short side: about 24 CSS pixels on a phone that shows the film full screen
CAPTION, UNREADABLE, WCAG_LARGE, WCAG_SMALL = 3.0, 2.0, 3.0, 4.5
SOLID = 0.9  # letters that are still fading in are not judged
NEXT = 0.6  # two looks at most this far apart (seconds) follow each other
SUSTAINED = 0.4  # caption words that cannot be read for so long stop the film; the usual scene change takes less
OFTEN = 0.5  # the same for several shorter stretches of one scene together
NEAR = 0.2  # a dip is known to be short when the looks so close to it were fine
WHOLE = 0.2  # a caption word that is on screen at least so long and never readable
LONG = 1.0  # other text that is unreadable for a while, but not always
TEXT_FIX = "change the colour of the letters or of what is behind them, or put the text on a panel"
GONE, FAINT = 0.12, 0.35  # share of an object that can be seen
ENOUGH = 0.0015  # of the picture: that much visible area is enough to notice an object, whatever share of it that is
LIGHT = {"dark": (0.0, 0.25), "dim": (0.05, 0.5), "bright": (0.35, 1.0)}  # mean relative luminance of a scene


def _scene_at(t: float, times: dict) -> str:
    return next((i for i, (s, d) in times.items() if s <= t < s + d), "")


def _span(ts: list[float]) -> str:
    return f"{min(ts):g} s" if min(ts) == max(ts) else f"{min(ts):g}-{max(ts):g} s"


def _runs(ts: list[float], bad: set[float]) -> list[list[float]]:
    """Stretches of looks that follow each other and are all bad."""
    res, last = [], None
    for t in ts:
        if t in bad:
            if last is not None and t - last <= NEXT:
                res[-1].append(t)
            else:
                res.append([t])
        last = t if t in bad else None
    return res


def _captions(ws: list[dict], times: dict, p) -> tuple[list[dict], list[dict]]:
    """(findings, doubtful stretches). Each word counts for itself and time is kept: a stretch that nobody can read is not hidden by good words before and after it."""
    at: dict[float, list] = {}
    word: dict[tuple, list] = {}
    tone: dict[tuple, list] = {}
    for w in ws:
        at.setdefault(w["t"], []).append(w)
        word.setdefault((w["element"], w["text"], w.get("i", w["w"])), []).append(w)
        if not w.get("more") and w["n"] >= 12:
            tone.setdefault((_scene_at(w["t"], times), w["color"]), []).append(w)
    lost = {id(w) for v in word.values() if all(x["c"] < CAPTION for x in v) and max(x["t"] for x in v) - min(x["t"] for x in v) >= WHOLE for w in v}  # never readable while it is there
    color = {id(w) for v in tone.values() if len(v) >= 2 and median(x["c"] for x in v) < CAPTION for w in v if w["c"] < CAPTION}
    ts, runs = sorted(at), {}
    for r in _runs(ts, {t for t, v in at.items() if any(w["c"] < CAPTION for w in v)}):
        runs.setdefault(_scene_at(r[0], times), []).append((r, [w for t in r for w in at[t] if w["c"] < CAPTION]))
    stop, weak = [], []

    def brief(r):
        """Closer looks right before and right after it were fine: a passing dip, and nothing to decide."""
        i, j = ts.index(r[0]), ts.index(r[-1])
        return i > 0 and j + 1 < len(ts) and max(r[0] - ts[i - 1], ts[j + 1] - r[-1]) <= NEAR and r[-1] - r[0] <= NEAR
    for scene, rs in runs.items():
        long = [x for x in rs if x[0][-1] - x[0][0] >= SUSTAINED or any(id(w) in lost or id(w) in color for w in x[1])]
        if not long and sum(r[-1] - r[0] for r, _ in rs) >= OFTEN:
            long = rs

        def say(r, bad):
            names = list(dict.fromkeys(w["w"] for w in sorted(bad, key=lambda w: w["t"])))
            lo, hi = min(w["c"] for w in bad), max(w["c"] for w in bad)
            return ", ".join(f'"{n}"' for n in names[:5]) + (f" and {len(names) - 5} more" if len(names) > 5 else "") + f" in {', '.join(list(dict.fromkeys(w['color'] for w in bad))[:2])}: contrast {lo:g}:1" + (f" to {hi:g}:1" if hi - lo >= 0.1 else "") + f" ({_span(r)})"

        def more(rs):
            return {"element": "captions", "expected": f"contrast {CAPTION:g}:1 or more for every word", "measured": f"{min(w['c'] for _, b in rs for w in b):g}:1", "tolerance": f"stretches below {SUSTAINED:g} s are a hint, not a stop"}
        if long:
            stop.append(p("unreadable text", "caption words cannot be read: " + "; ".join(say(*x) for x in long[:4]) + (f"; and {len(long) - 4} more stretches" if len(long) > 4 else ""),
                          'change the background here, or the colour of the words, or give captions a ground of their own:  "captions": {"style": "panel"}  in meta.json, then studio voice', scene, long[0][0][0], **more(long)))
        weak += [(scene, f"caption words {say(*x)}", min(w["c"] for w in x[1]), x[0], more([x])) for x in rs if x not in long and not brief(x[0])]
        if passing := [say(*x) for x in rs if x not in long and brief(x[0])]:
            stop.append(p("weak text", f"caption words are unreadable for a moment, as in a scene change: {'; '.join(passing[:3])}", "nothing, unless it looks wrong", scene, rs[0][0][0], "note", **more(rs)))
    return stop, weak


def _words(seen: dict, times: dict, short: int, p) -> list[dict]:
    solid = [w for w in seen["words"] if w["a"] >= SOLID and w["exempt"] is None]
    res, doubt = _captions([w for w in solid if w["scene"] == "captions"], times, p)
    weak: dict[str, list] = {}
    for scene, what, c, ts, more in doubt:
        weak.setdefault(scene, []).append((what, c, ts, more))
    groups: dict[tuple, list] = {}
    single: dict[tuple, list] = {}
    for w in solid:
        if w["scene"] != "captions" and w["n"] >= 12 and not w.get("more"):
            groups.setdefault((w["scene"], w["element"], w["color"], w["text"]), []).append(w)
            single.setdefault((w["scene"], w["element"], w["text"]), {}).setdefault((w.get("i", 0), w["w"]), []).append(w)
    told = set()
    for (scene, element, _, text), ws in groups.items():
        c, ts = median(w["c"] for w in ws), [w["t"] for w in ws]
        need = WCAG_LARGE if ws[0]["size"] >= LARGE * short else WCAG_SMALL
        if c >= need or len(set(ts)) < 2:
            continue
        more = {"element": element, "expected": f"contrast {need:g}:1 or more", "measured": f"{c:g}:1", "tolerance": "none"}
        told.add((scene, element, text))
        if c < UNREADABLE:
            res.append(p("unreadable text", f'"{text[:50]}" cannot be read: contrast {c:g}:1 against what is behind it ({_span(ts)})', TEXT_FIX, scene, min(ts), **more))
        else:
            weak.setdefault(scene, []).append((f'"{text[:50]}"', c, ts, more))
    for (scene, element, text), by in single.items():  # one word, or one stretch of time, that the middle value of the whole line would hide
        if (scene, element, text) in told:
            continue
        for (_, name), ws in by.items():
            ws.sort(key=lambda w: w["t"])
            bad = [w for w in ws if w["c"] < UNREADABLE]
            run = max(_runs([w["t"] for w in ws], {w["t"] for w in bad}), key=lambda r: r[-1] - r[0], default=[])
            never = len(bad) == len(ws) and len(run) >= 2
            if not never and (not run or run[-1] - run[0] < LONG):
                continue
            c = min(w["c"] for w in bad)
            more = {"element": element, "expected": f"contrast {UNREADABLE:g}:1 or more", "measured": f"{c:g}:1", "tolerance": "none" if never else f"less than {LONG:g} s"}
            if never:
                res.append(p("unreadable text", f'"{name}" in "{text[:50]}" cannot be read: contrast {c:g}:1 against what is behind it ({_span(run)})', TEXT_FIX, scene, run[0], **more))
            else:
                weak.setdefault(scene, []).append((f'"{name}" in "{text[:40]}" for a while ({_span(run)})', c, run, more))
    for scene, ls in weak.items():
        ls.sort(key=lambda x: x[1])
        res.append(p("weak text", "; ".join(w if "contrast" in w else f"{w}: {c:g}:1" for w, c, _, _ in ls[:4]) + (f"; and {len(ls) - 4} more" if len(ls) > 4 else ""),
                     "can it be read on a phone? If not, raise the contrast", scene, min(ls[0][2]), "judge", **ls[0][3]))
    return res


def _lines(seen: dict, p) -> list[dict]:
    """A thin line that runs through letters, such as the leader line of another label."""
    hits: dict[tuple, dict] = {}
    for w in seen["words"]:
        if w["scene"] != "captions" and not w.get("more") and w["a"] >= SOLID and w["exempt"] is None and 0.02 <= w["cross"] <= 0.15:
            hits.setdefault((w["scene"], w["element"]), {}).setdefault(w["t"], w)
    by: dict[str, list] = {}
    for (scene, element), at in hits.items():
        if len(at) >= 2:
            by.setdefault(scene, []).append((element, next(iter(at.values())), at))
    return [p("line through text", f"something thin runs behind {', '.join(repr(w['text'][:40]) for _, w, _ in ls[:4])}", "let the line end before the text, or move the text",
              scene, min(ls[0][2]), "judge", element=ls[0][0], expected="nothing behind the letters", measured=f"{ls[0][1]['cross']:.0%} of the middle of a word", tolerance="2%") for scene, ls in by.items()]


def _objects(seen: dict, names: dict, p) -> list[dict]:
    res, by = [], {}
    for o in seen["objects"]:
        by.setdefault((o["scene"], o["selector"]), []).append(o)
    frame = seen["size"][0] * seen["size"][1]
    for (scene, sel), all_of in by.items():
        os_ = [o for o in all_of if not o.get("off") and o.get("shape", 0) >= 30]
        listed = names.get((scene, sel))
        who, element = (f"{listed} ({sel})", sel) if listed else (all_of[0].get("name", sel),) * 2
        if all_of[0].get("exempt") is not None:
            continue
        if not os_:  # nothing changes when it is hidden: it is outside the picture, covered, or not painted
            res.append(p("invisible object", f"{who} is never painted inside the picture, although it is switched on", "check its position, size, colour and order", scene, all_of[0]["t"], "stop" if listed else "judge",
                         element=element, expected="visible while it is switched on", measured="no pixel changes when it is removed", tolerance="none"))
            continue

        def share(o):
            return 1.0 if o["seen"] >= ENOUGH * frame else o["seen"] / o["shape"]
        gone = [o for o in os_ if share(o) < GONE]
        faint = [o for o in os_ if share(o) < FAINT]
        more = {"element": element, "expected": f"at least {FAINT:.0%} of it differs from what is behind it", "measured": f"{median(share(o) for o in os_):.0%}", "tolerance": f"below {GONE:.0%} counts as invisible"}
        fix = "give it a colour or an outline that differs from the background, or move it to another layer"
        if len(gone) * 2 >= len(os_):
            res.append(p("invisible object", f"{who} blends into what is behind it in {len(gone)} of {len(os_)} moments ({_span([o['t'] for o in gone])})", fix, scene, gone[0]["t"], "stop" if listed else "judge", **more))
        elif len(faint) * 3 >= len(os_):
            res.append(p("faint object", f"{who} is hard to see in {len(faint)} of {len(os_)} moments ({_span([o['t'] for o in faint])})", fix, scene, faint[0]["t"], "judge", **more))
    return res


def _light(seen: dict, times: dict, planned: dict, p) -> list[dict]:
    res = []
    for scene, want in planned.items():
        if scene not in times or want not in LIGHT:
            continue
        s, d = times[scene]
        got = [f["light"] for f in seen["frames"] if s + 0.4 <= f["t"] < s + d - 0.2]
        lo, hi = LIGHT[want]
        if got and not lo <= (m := median(got)) <= hi:
            res.append(p("light", f"{scene} was planned {want}, but the picture is {'brighter' if m > hi else 'darker'} than that", "change the light of the scene, or the plan if the mood is meant to be another", scene, s + 0.4, "judge",
                         element=scene, expected=f"mean luminance {lo:g} to {hi:g}", measured=f"{m:.2f}", tolerance="included"))
    return res


def findings(seen: dict | None, times: dict, names: dict, planned: dict, p) -> list[dict]:
    """names: {(scene, selector): object name} from the scene specification; planned: {scene: dark | dim | bright}; p makes a finding."""
    if not seen:
        return []
    res = [*_words(seen, times, min(seen["size"]), p), *_lines(seen, p), *_objects(seen, names, p), *_light(seen, times, planned, p)]
    for x in seen.get("apart", []):
        res.append(p("object leaves its place", f"{x['name']} becomes {x['ratio']:g} times as large and moves {x['travel']:.0%} of the picture height away while it does", "scale it around its own centre (transformOrigin), unless it is meant to fly",
                     x["scene"], x["at"], "judge", element=x["name"], expected="it stays where it belongs while it grows", measured=f"{x['travel']:.0%} of the height", tolerance="its own size"))
    return res


def exempt(seen: dict | None) -> list[dict]:
    """[{scene, element, reason, effect, critical}] for data-visibility-exempt."""
    res: dict[tuple, dict] = {}
    for w in (seen or {}).get("words", []):
        if w["exempt"] is not None and w["a"] >= SOLID and w["n"] >= 12:
            r = res.setdefault((w["scene"], w["element"], w["exempt"]), {"low": 99.0, "critical": False})
            r["low"] = min(r["low"], w["c"])
            r["critical"] = r["critical"] or w["scene"] == "captions" and w["c"] < CAPTION
    for o in (seen or {}).get("objects", []):
        if o.get("exempt") is not None:
            r = res.setdefault((o["scene"], o["selector"], o["exempt"]), {"low": 99.0, "critical": False})
            r["critical"] = r["critical"] or bool(o.get("listed")) and o.get("seen", 0) < GONE * max(1, o.get("shape", 0))
    return [{"scene": s, "element": e, "reason": why, "critical": r["critical"], "effect": f"lowest contrast {r['low']:g}:1" if r["low"] < 99 else "visibility of the object not judged"} for (s, e, why), r in res.items()]
