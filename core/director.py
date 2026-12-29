"""The Production Director: which route a film takes, what comes next, and when to stop and ask.

It is a small program without a model. Claude turns the request into the fields below; the Director checks them against config/director.json and this
computer, and reads the next job from the files of the project. It never writes, draws or judges, and never marks a judgement as passed.

  production/plan.json       the route: request, resolved plan, decisions of the user, history
  production/manifest.json   "budget": previews and repair rounds used, extensions
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from core import capabilities as cap
from core import creative, events, evidence
from core import manifest as mf
from core.paths import PROJECTS, TEMPLATES, show
from core.tools import StudioError, write_json

LEVELS = ["creative", "factual", "technical"]
VERSION = 1
FIELDS = {"intent": "", "kinds": [], "platform": "", "format": "", "seconds": 0, "lang": "en", "style": "", "needs": [], "optional": [], "without": [], "risk": "", "template": "",
          "budget": "standard", "accept_fallback": []}


def file(proj: Path) -> Path:
    return proj / "production" / "plan.json"


def load(proj: Path) -> dict | None:
    f = file(proj)
    if not f.exists():
        return None
    try:
        p = json.loads(f.read_text(encoding="utf-8"))
        if p.get("version", 0) > VERSION:
            raise StudioError(f"{show(f)} was written by a newer PromptFrame")
        return p
    except json.JSONDecodeError as ex:
        raise StudioError(f"{show(f)} is not valid JSON ({ex}). Correct it, or plan again with `studio plan`.")


def narrated(proj: Path) -> bool:
    """Is anything spoken? The plan decides. A project without a plan is silent only when it has neither a script nor captions."""
    if p := load(proj):
        return "narration" in p["capabilities"]
    html = (proj / "index.html").read_text(encoding="utf-8") if (proj / "index.html").exists() else ""
    return (proj / "production" / "narration_script.json").exists() or "compositions/captions.html" in html


# ---------------------------------------------------------------- the route
def _known(what: str, values, allowed) -> None:
    if bad := [v for v in values if v not in allowed]:
        raise StudioError(f"unknown {what}: {', '.join(bad)}. Known: {', '.join(allowed)}", 2)


def _uniq(*lists) -> list:
    return list(dict.fromkeys(x for ls in lists for x in ls))


def resolve(request: dict, inv: dict | None = None) -> dict:
    """Request -> plan. The same request on the same computer always gives the same plan.
    status: ready | ask (somebody has to decide first) | impossible (the request contradicts itself, or cannot be done here)"""
    r, q = cap.rules(), {**FIELDS, **{k: v for k, v in request.items() if v not in (None, "", [], 0)}}
    q["kinds"] = _uniq(q["kinds"])
    if not q["kinds"]:
        raise StudioError("say what kind of film it is, one or more:\n" + "\n".join(f"  --kind {k:<16} {v['about']}" for k, v in r["kinds"].items()), 2)
    _known("kind", q["kinds"], r["kinds"])
    _known("capability", _uniq(q["needs"], q["optional"], q["without"]), r["capabilities"])
    _known("platform", [q["platform"]] if q["platform"] else [], r["platforms"])
    _known("format", [q["format"]] if q["format"] else [], r["formats"])
    _known("risk", [q["risk"]] if q["risk"] else [], LEVELS)
    _known("budget", [q["budget"]], r["budgets"])
    order = [k for k in r["kinds"] if k in q["kinds"]]  # the table is ordered: what shapes the film most comes first
    inv = inv or cap.inventory(q["lang"])
    caps = inv["capabilities"]
    conflicts, warnings, questions, fallbacks = [], [], [], []

    # -- format
    plat = r["platforms"].get(q["platform"], {})
    fmt = q["format"] or plat.get("format") or ""
    if q["format"] and plat and q["format"] != plat["format"]:
        conflicts.append(f"{q['platform']} needs the format {plat['format']}, but {q['format']} was asked for")
    if q["template"]:
        _known("template", [q["template"]], sorted(p.parent.name for p in TEMPLATES.glob("*/index.html")))
        made_for = json.loads((TEMPLATES / q["template"] / "meta.json").read_text(encoding="utf-8")).get("formats", ["vertical"])
        if fmt and fmt not in made_for:
            conflicts.append(f"the template {q['template']} exists only as {', '.join(made_for)}, not as {fmt}")
        fmt = fmt or made_for[0]
    fmt = fmt or "vertical"

    # -- what the film needs
    both = [n for n in q["without"] if n in q["needs"]]
    conflicts += [f"{n} is both wanted and excluded" for n in both]
    conflicts += [f"a film of the kind {k} needs {n}, which was excluded" for k in order for n in r["kinds"][k].get("always", []) if n in q["without"]]
    needs = [n for n in _uniq(["video"], *(r["kinds"][k]["needs"] for k in order), q["needs"], q["optional"]) if n not in q["without"]]
    for n in list(needs):
        for other in r["capabilities"][n].get("requires", []):
            if other in q["without"]:
                if n in q["needs"]:
                    conflicts.append(f"{n} needs {other}, which was excluded")
                needs = [x for x in needs if x != n]
    length = q["seconds"] or sum(r["formats"][fmt].get("comfortable", [40, 80])) // 2 - (8 if fmt == "vertical" else 0)
    if q["seconds"] and not r["limits"]["shortest"] <= q["seconds"] <= r["limits"]["longest"]:
        conflicts.append(f"{q['seconds']} s is outside {r['limits']['shortest']} to {r['limits']['longest']} s ({r['limits']['note']})")
    elif plat.get("longest") and length > plat["longest"]:
        conflicts.append(f"{q['platform']} takes at most {plat['longest']} s, but {length} s were asked for")
    elif (nice := r["formats"][fmt].get("comfortable")) and not nice[0] <= length <= nice[1]:
        warnings.append(f"{length} s is unusual for this format; {nice[0]} to {nice[1]} s work best")

    # -- what is there, what replaces it, what has to be asked
    pending = list(needs)
    while pending:
        n = pending.pop(0)
        if n not in needs or caps[n]["state"] in cap.READY or (caps[n]["state"] == "available" and not caps[n]["missing"]):
            continue
        rule, c = r["capabilities"][n], caps[n]
        fb, wanted = rule.get("fallback"), n in q["needs"] or n in q["accept_fallback"] or any(n in r["kinds"][k]["needs"] for k in order)
        size = cap.install_size(c["missing"]) if c["state"] == "available" and c["missing"] else None
        entry = {"missing": n, "why": c["note"] if c["state"] == "unavailable" else f"not installed: {', '.join(c['missing'])}", "install": size and {k: size[k] for k in ("command", "download_mb", "disk_mb", "licences")}}
        if n in q["optional"]:
            entry.update(used="left out", quality="it was optional")
        elif fb and all(caps[u]["state"] in cap.READY for u in fb.get("use", [])):
            entry.update(used=", ".join(fb.get("use", [])) or "a simpler version", quality=fb["quality"])
            if fb.get("ask") and n not in q["accept_fallback"]:
                questions.append({"about": n, "question": f"{rule['about']}: {entry['why']}. " + (f"Install it ({size['download_mb']} MB download, {size['disk_mb']} MB on disk)" if size else "It cannot be installed here")
                                  + f", or go on without it? Without it: {fb['quality']}.", "install": size and size["command"], "accept": f"--accept-fallback {n}"})
        elif size:
            questions.append({"about": n, "question": f"{rule['about']} is needed and there is no substitute: {entry['why']}. Install it ({size['download_mb']} MB download, {size['disk_mb']} MB on disk, licences: {', '.join(size['licences'])})?",
                              "install": size["command"], "accept": None})
            fallbacks.append({**entry, "used": None, "quality": "no substitute"})
            continue
        else:
            conflicts.append(f"{n} is not possible here and has no substitute: {entry['why']}")
            continue
        fallbacks.append(entry)
        drop = {n, *(fb or {}).get("drop", [])} if n not in q["optional"] else {n}
        needs = _uniq([x for x in needs if x not in drop], (fb or {}).get("use", []) if n not in q["optional"] else [])
        if wanted and n not in q["optional"] and size and size["disk_mb"] / 1000 > inv["hardware"]["free_gb"] - 2:
            warnings.append(f"installing {n} would need {size['disk_mb']} MB, and only {inv['hardware']['free_gb']} GB are free")
    slow = [c["note"] for n in needs if (c := caps[n])["note"] and c["state"] in cap.READY]
    warnings += slow

    # -- template, and the skill that belongs to it
    template = q["template"]
    if not template:
        for t in _uniq(*(r["kinds"][k]["templates"] for k in order), ["blank"]):
            fits = fmt in json.loads((TEMPLATES / t / "meta.json").read_text(encoding="utf-8")).get("formats", ["vertical"])
            if fits and all(n in needs for n in r["templates"][t].get("needs", [])):
                template = t
                break
    elif lacking := [n for n in r["templates"].get(template, {}).get("needs", []) if n not in needs]:
        conflicts.append(f"the template {template} needs {', '.join(lacking)}")
    own = r["templates"].get(template, {})

    # -- risk: the highest of what was said, what the kinds and the template demand, and what the words of the request show
    reasons = [(q["risk"], "the request was classified so")] if q["risk"] else []
    reasons += [(r["kinds"][k].get("risk", "creative"), f"films of the kind {k} do") for k in order] + [(own.get("risk", "creative"), f"the template {template} explains something")]
    if m := evidence.EXPLAINS.search(q["intent"]):
        reasons.append(("factual", f'the request says "{m.group(0)}"'))
    risk, why = max(reasons, key=lambda x: LEVELS.index(x[0]))
    if q["risk"] and risk != q["risk"]:
        warnings.append(f"the risk is {risk}, not {q['risk']}, because {why}")
    if risk == "factual" and not q["risk"]:
        warnings.append(f"nobody classified the risk. If the film {r['risk']['technical']['about']}, plan it again with --risk technical")
    rule = r["risk"][risk]

    # -- skills
    must = _uniq(["video"], *(r["kinds"][k]["skills"] for k in order), [own["skill"]] if own.get("skill") else [], r["formats"][fmt].get("skills", []), ["hyperframes", "review-video"],
                 [r["capabilities"][n]["skill"] for n in needs if r["capabilities"][n].get("skill") and (r["capabilities"][n].get("engine") or n == "narration")])
    if "characters-3d" in fallbacks_of(fallbacks):
        must = [s for s in must if s != "blender-scene"]
    maybe = [s for s in _uniq([r["capabilities"][n]["skill"] for n in needs if r["capabilities"][n].get("skill")], ["storyboard", "sound-design", "thumbnail"]) if s not in must]
    have = cap.skills()
    if gone := [s for s in must if have.get(s, {}).get("state") != "active"]:
        conflicts.append(f"the skill(s) {', '.join(gone)} are missing in .claude/skills")
    engines = _uniq(["hyperframes"], [r["capabilities"][n]["engine"] for n in needs if r["capabilities"][n].get("engine")])

    # -- stages that this film does not need
    skip = dict(rule.get("leave_out", {})) if q["budget"] != "high" else {}
    if "narration" not in needs:
        skip.update(script="the film has no narration", voice="the film has no narration")
    comps = _uniq(*((cap.language(q["lang"])[0] or []) if r["capabilities"][n].get("by_language") else r["capabilities"][n].get("components", []) for n in needs))
    return {
        "version": VERSION, "status": "impossible" if conflicts else "ask" if questions else "ready",
        "intent": q["intent"], "category": order, "platform": q["platform"] or None, "format": fmt, "aspect_ratio": r["formats"][fmt]["aspect"], "duration": length,
        "words": round(length * r["words_per_second"]) if "narration" in needs else 0, "language": q["lang"], "style": q["style"] or None, "capabilities": needs,
        "risk": {"class": risk, "why": why}, "template": template, "engines": engines, "skills": must, "optional_skills": maybe,
        "rules": [x for k in order for x in r["kinds"][k].get("rules", [])],
        "review": {"creator": "preview and final", "independent": rule.get("independent_review", "not needed"), "early": bool(rule.get("early_review")),
                   "note": "ask the user before anybody else reviews; it uses more of their Claude plan" if rule.get("independent_review") else ""},
        "skill_use": {"required": [s for s in must if s not in r["essentials"]], "in_the_cards": [s for s in must if s in r["essentials"]], "only_when_needed": maybe},
        "dependencies": {i: inv["components"][i]["state"] for i in comps}, "fallbacks": fallbacks, "leave_out": skip, "budget": {"profile": q["budget"], **r["budgets"][q["budget"]]},
        "conflicts": conflicts, "questions": questions, "warnings": _uniq(warnings), "request": q}


def fallbacks_of(fallbacks: list[dict]) -> set[str]:
    return {f["missing"] for f in fallbacks if f["used"]}


# ---------------------------------------------------------------- plan a project
def plan(slug: str, given: dict, prompt: str = "", dry_run=False, revise: str = "", lower_risk: str = "", early_review: str = "") -> dict:
    """Make or change the plan of a project, and create the project when the plan is ready. Existing projects keep their template and format."""
    from core import pipeline
    given = {k: v for k, v in given.items() if v not in (None, "", [], 0)}
    proj = PROJECTS / pipeline._slug(slug) if not Path(slug).is_dir() else mf.project(slug)
    there = (proj / "production" / "manifest.json").exists()
    old, m = (load(proj), mf.load(proj)) if there else (None, None)
    if old and not (given or revise or early_review):
        return old
    base = dict(old["request"]) if old else {}
    if there:  # what a finished scaffold fixes
        fixed = {"template": m.get("template") or "blank", "format": m.get("format", "vertical")}
        if bad := [f"{k} {given[k]}" for k in fixed if given.get(k) and given[k] != fixed[k]]:
            raise StudioError(f"{proj.name} already exists with template {fixed['template']} and format {fixed['format']}; {', '.join(bad)} needs a new project")
        base.update(fixed, intent=base.get("intent") or m.get("prompt") or "")
        base.setdefault("budget", "standard")
        if not old and not given.get("kinds"):
            given["kinds"] = [_kind_of(fixed["template"])]
    if prompt:
        base["intent"] = f"{base['intent']} | {prompt}" if base.get("intent") and prompt not in base["intent"] else base.get("intent") or prompt
    if there and given.get("platform") and cap.rules()["platforms"].get(given["platform"], {}).get("format") not in (None, base["format"]):
        raise StudioError(f"{proj.name} is {base['format']}; {given['platform']} needs a new project")
    for new, stored in (("needs", "without"), ("without", "needs"), ("without", "optional")):  # the newest wish wins over an older one
        if given.get(new) and base.get(stored):
            base[stored] = [x for x in base[stored] if x not in given[new]]
    p = resolve({**base, **given})
    if old:
        before, now = old["risk"]["class"], p["risk"]["class"]
        if LEVELS.index(now) < LEVELS.index(before):
            if len(lower_risk.split()) < 3:
                raise StudioError(f'the risk of {proj.name} would drop from {before} to {now}. That never happens silently. If it is right:  --lower-risk "<why>"')
        p["decisions"], p["history"] = old.get("decisions", {}), old.get("history", [])
        p["history"].append({"at": mf.now(), "change": revise or ", ".join(f"{k}={v}" for k, v in given.items()) or early_review, "risk": f"{before} -> {now}" + (f": {lower_risk}" if before != now and lower_risk else "")})
    p.setdefault("decisions", {})
    p.setdefault("history", [{"at": mf.now(), "change": "planned" if not there else "planned for a project that existed before"}])
    if early_review:
        verdict, _, why = early_review.partition(" ")
        if verdict not in ("yes", "no") or (verdict == "no" and len(why.split()) < 2):
            raise StudioError('--early-review yes, or --early-review "no <what the user said>"', 2)
        p["decisions"]["early_review"] = {"answer": verdict, "why": why, "at": mf.now()}
    if dry_run or p["status"] == "impossible" or (p["status"] == "ask" and not there):
        return p
    if not there:
        proj = pipeline.new(slug, p["format"], p["template"], p["intent"])
    else:
        m["prompt"] = p["intent"]
        mf.save(proj, m)
    m = mf.load(proj)
    if revise:  # a wish of the user, not a repair: a new round of work with its own budget. The film is finished again only after new reviews
        b = m.get("budget", {})
        m["budget"] = {"previews": 0, "repairs": 0, "extended": 0, "before": [*b.get("before", []), {k: b.get(k, 0) for k in ("previews", "repairs", "extended")} | {"until": mf.now(), "then": revise}]}
        for s in ("brief", "delivered"):
            m["stages"][s] = {"status": "pending", "at": mf.now(), "note": f"revision: {revise[:80]}"}
    for s, why in p["leave_out"].items():
        if m["stages"][s]["status"] == "pending":
            m["stages"][s] = {"status": "skipped", "at": mf.now(), "note": why}
    if p["language"] != "en":
        m["voice"] = {**m.get("voice", {}), "lang": p["language"]}
    mf.save(proj, m)
    write_json(file(proj), p)
    events.log(proj, "plan", workflow="+".join(p["category"]), engine="+".join(p["engines"]), risk=p["risk"]["class"], budget=p["budget"]["profile"])
    return p


def _kind_of(template: str) -> str:
    return next((k for k, v in cap.rules()["kinds"].items() if v["templates"][0] == template and k != "footage"), "general")


def risk_of(proj: Path) -> str | None:
    p = load(proj)
    return p["risk"]["class"] if p else None


# ---------------------------------------------------------------- budget
def budget(proj: Path) -> dict | None:
    """What was used and what is left. None: the project has no plan, so nothing is limited."""
    p = load(proj)
    if not p:
        return None
    b, lim = mf.load(proj).get("budget", {}), p["budget"]
    more = b.get("extended", 0)
    return {"profile": lim["profile"], "previews": {"used": b.get("previews", 0), "of": lim["previews"] + more}, "repair_rounds": {"used": b.get("repairs", 0), "of": lim["repair_rounds"] + more}, "extended": more}


def _was_wanting(proj: Path) -> bool:
    """Did the last preview have an open problem? Then the next one is a repair round."""
    from core import review
    return bool(mf.load(proj).get("budget", {}).get("open")) or review.found_wanting(proj)


def before_preview(proj: Path) -> None:
    """Refuse a full preview that the budget does not cover. Nothing is lost: files, approvals and finished steps stay."""
    b = budget(proj)
    if not b:
        return
    out = [f"{b[k]['used']} of {b[k]['of']} {name}" for k, name, counts in (("previews", "full previews", True), ("repair_rounds", "repair rounds", _was_wanting(proj))) if counts and b[k]["used"] >= b[k]["of"]]
    if out:
        events.log(proj, "budget-exhausted", previews=b["previews"]["used"], repairs=b["repair_rounds"]["used"])
        raise StudioError(f"the budget of this production ({b['profile']}) is used up: {', '.join(out)}. No new preview was made, and nothing counts as approved.\n"
                          f"       Everything is kept. Tell the user what is still open:  studio next {proj.name}\n"
                          f'       If they want to go on, one more round:  studio budget {proj.name} --extend "<what the user said>"', 5)


def begin(proj: Path, state: str) -> None:
    """A new attempt at a preview. It counts as a repair round when the one before was wanting, whether its problems were found by measuring
    or in the drawn film. So measuring first saves drawings, and never gives a production more rounds."""
    if not load(proj):
        return
    m = mf.load(proj)
    b = {"previews": 0, "repairs": 0, "extended": 0, **m.get("budget", {})}
    if b.get("tried") == state:
        return
    b["repairs"] += _was_wanting(proj)
    b.pop("open", 0)
    b["tried"] = state
    m["budget"] = b
    mf.save(proj, m)


def count_look(proj: Path, state: str) -> None:
    """Looks are cheap to compute, but every one is read by Claude. They have a limit of their own; it adds nothing to the other two."""
    p = load(proj)
    if not p:
        return
    m = mf.load(proj)
    b = {"previews": 0, "repairs": 0, "extended": 0, **m.get("budget", {})}
    most = cap.rules()["budgets"][p["budget"]["profile"]]["looks"] + b["extended"]
    if b.get("looked") == state:
        return
    if b.get("looks", 0) >= most:
        raise StudioError(f"{most} of {most} looks are used. Fix what is known, then go on with the preview:  studio produce {proj.name} --preview-only", 5)
    b.update(looks=b.get("looks", 0) + 1, looked=state)
    m["budget"] = b
    mf.save(proj, m)


def after_preview(proj: Path) -> None:
    if not load(proj):
        return
    m = mf.load(proj)
    b = {"previews": 0, "repairs": 0, "extended": 0, **m.get("budget", {})}
    b["previews"] += 1
    if "tried" not in b:  # drawn without begin(): a development render
        b["repairs"] += _was_wanting(proj)
        b.pop("open", 0)
    b.pop("tried", None)
    m["budget"] = b
    mf.save(proj, m)


def note_open(proj: Path, n: int) -> None:
    """Remember that the current preview is wanting (open problems, open P0, a rejection), until the next preview is made."""
    m = mf.load(proj)
    if load(proj) and m.get("budget") and (m["budget"].get("previews") or m["budget"].get("tried")) and n and not m["budget"].get("open"):
        m["budget"]["open"] = n
        mf.save(proj, m)


def extend(proj: Path, words: str) -> dict:
    if len(words.split()) < 2:
        raise StudioError('say what the user decided:  --extend "<their words>"', 2)
    if not load(proj):
        raise StudioError(f"{proj.name} has no plan, so it has no budget either")
    m = mf.load(proj)
    b = {"previews": 0, "repairs": 0, "extended": 0, **m.get("budget", {})}
    b["extended"] += 1
    b.setdefault("extensions", []).append({"at": mf.now(), "why": words})
    m["budget"] = b
    mf.save(proj, m)
    return budget(proj)


# ---------------------------------------------------------------- what comes next
ORDER = ["brief", "concept", "script", "voice", "storyboard", "scenes", "review", "final", "qa", "licences", "delivered"]


def outcomes(proj: Path) -> list[dict]:
    """What the plan promises and a program can see: [{what, ok, fix}]. That a skill was opened proves nothing, so it is not asked."""
    from core import quality, review
    p = load(proj)
    if not p:
        return []
    html, meta, segs = (proj / "index.html").read_text(encoding="utf-8"), mf.meta(proj), quality.segments(proj)
    need, seconds, times = p["capabilities"], p["request"].get("seconds"), proj / "production" / "scene_times.json"
    res = []

    def want(what, ok, fix):
        res.append({"what": what, "ok": bool(ok), "fix": fix})
    if "narration" in need:
        want("spoken narration", segs, "write production/narration_script.json, or plan again with --without narration")
    if "captions" in need and segs:
        want("captions", "compositions/captions.html" in html, "keep the captions composition in index.html, or plan again with --without captions")
    if "music" in need:
        want("soundtrack", "assets/audio/mix.wav" in html, "keep the audio element in index.html, or plan again with --without music")
    if "sfx" in need and "sfx" in p["request"].get("needs", []):  # asked for, not only usual for this kind of film
        from core import sound, specs
        heard = sound.arguments(sound.plan(proj, specs.scene_times(proj), mf.load(proj).get("soundtrack", {}).get("sfx", ()))) if times.exists() else meta.get("sfx") or meta.get("sfx_on_cuts") or mf.load(proj).get("soundtrack", {}).get("sfx")
        want("sound effects", heard, 'add "sfx" to meta.json and say in the line Sound: what is heard, or plan again with --without sfx')
    if seconds and times.exists() and (m := re.search(r'data-composition-id="main"[^>]*data-duration="([\d.]+)"|data-duration="([\d.]+)"[^>]*data-composition-id="main"', html)):
        got = float(m.group(1) or m.group(2))
        want(f"about {seconds} s long", abs(got - seconds) <= max(3, 0.25 * seconds), f"it is {got:.0f} s; shorten or lengthen the script, or plan again with the length that the user accepts")
    if "interactive" in p["category"] and segs:
        want("a question at the end", "?" in segs[-1].get("text", ""), "let the last sentence ask the audience")
    return res


def missing_outcomes(proj: Path) -> list[str]:
    return [f"the plan promises {o['what']}, but the film has none of it or not that. Fix: {o['fix']}" for o in outcomes(proj) if not o["ok"]]


AUTOMATIC = ("voice", "check", "preview", "final", "validate")  # a command makes them and records them itself


def next_job(proj: Path) -> dict:
    """The next job as one small card, and whom the production waits for.
    waits_for  command | work | evidence | review | independent review | user | budget | nothing"""
    j = _job(proj)
    stage, asks, evidence_ = j["stage"], j.pop("asks", False), j.pop("needs_evidence", False)
    waits = ("nothing" if stage == "finished" else "budget" if asks == "budget" else "user" if asks else "evidence" if evidence_ else
             {"early-review": "independent review", "review": "review", "qa": "review", "voice": "command", "preview": "command", "final": "command"}.get(stage, "work"))
    if waits == "command" and j.get("problems"):
        waits = "work"
    st = {s: x["status"] for s, x in mf.load(proj)["stages"].items()}
    done = [s for s in mf.STAGES if st.get(s) == "done"]
    ready = {k: v for k, v in (("by_command", [s for s in done if s in AUTOMATIC]), ("by_you", [s for s in done if s not in AUTOMATIC])) if v}
    head = {k: j.pop(k) for k in ("project", "folder", "stage") if k in j}
    return {**head, "waits_for": waits, **({"already_done": ready} if ready and stage != "finished" else {}), **j}


def _job(proj: Path) -> dict:
    from core import quality, review
    r, stopped = cap.rules(), mf.interrupted(proj)
    quality.refresh(proj)
    m, p = mf.load(proj), load(proj)
    if p and p["status"] == "ask":
        p = resolve(p["request"]) | {k: p[k] for k in ("decisions", "history")}  # perhaps it was installed meanwhile
    st, b = {s: m["stages"][s]["status"] for s in mf.STAGES}, budget(proj)
    skip = p["leave_out"] if p else {}

    def job(stage, objective="", blocking=None, problems=None, command=None, more_read=(), **state):
        d = r["jobs"].get(stage, {})
        note = r["job_notes"].get(stage)
        guide = [f"templates/{m['template']}/TEMPLATE.md"] if stage in ("script", "scenes") and m.get("template") else []
        read = [f for f in _uniq(more_read, d.get("read", [])) if (proj / f).exists()]
        mine = [s for s in (p["skills"] if p else ["hyperframes", "review-video"]) if stage in r["skill_stages"].get(s, [])]
        short = {s: e[stage] for s in _uniq(mine, ["sound-design"] if p and "sfx" in p["capabilities"] else []) if stage in (e := r["essentials"].get(s, {}))}  # what this stage needs of a skill stands in the card
        rest = [s for s in mine if s not in short]
        skills = [f".claude/skills/{s}/SKILL.md" for s in rest if stage != "repair"] + guide
        look_up = [f".claude/skills/{s}/SKILL.md" for s in [*short, *(rest if stage == "repair" else [])]]  # a repair follows the scenes, whose guides were read there
        limits = _uniq(*short.values(), p["rules"] if p and stage in ("concept", "script", "storyboard") else [])
        facts = bool(p) and p["risk"]["class"] != "creative"
        ahead = review.requirements(proj) if stage in ("script", "voice", "storyboard", "claims", "scenes") else []
        return {"project": proj.name, "folder": str(proj), "stage": stage, "objective": objective or d.get("goal", ""), "follow": ([f".claude/skills/video/stages/{note}.md"] if note else []) + skills,
                **({"look_up": look_up} if look_up else {}),
                "read": read, "write": d.get("write", []), **({"constraints": limits} if limits else {}), "accept": d.get("accept", []),
                **({"creative_plan": creative.fields(facts)} if p and stage == "storyboard" else {}), **({"before_delivery": ahead[:4]} if ahead else {}),
                **({"problems": problems} if problems else {}), "command": (command or d.get("command", "")).replace("{p}", proj.name) or f"studio next {proj.name} --done {stage}",
                "risk": p["risk"]["class"] if p else quality.risk(proj)[0], "budget": b and {k: f"{b[k]['used']} of {b[k]['of']} used" for k in ("previews", "repair_rounds")},
                **({"film": {k: p[k] for k in ("category", "duration", "words", "language", "aspect_ratio", "template", "style")}} if p and stage in ("brief", "concept", "script", "storyboard") else {}),
                **({"recover": r["recover"][stage].replace("{p}", proj.name)} if stage in r["recover"] else {}), "blocking": blocking or [], **state}
    if p and p["status"] != "ready":
        return job("decision", "Ask the user, then plan again", [*p["conflicts"], *(q["question"] for q in p["questions"])], command=f"studio plan {proj.name} " + (p["questions"][0]["accept"] or "" if p["questions"] else ""), asks=True)
    if stopped:
        return job("preview" if stopped != "final" else "final", f"The last run stopped during: {stopped}. Run it again; finished parts are kept", command="studio produce {p}" + ("" if stopped == "final" else " --preview-only"))
    for s in ORDER[:5]:
        if st[s] in ("done", "skipped") or s in skip:
            continue
        failed = m["stages"][s].get("note") if st[s] == "failed" else None
        refused = _script_problems(proj) if s == "script" else None
        return job(s, blocking=[failed] if failed else None, problems=refused, needs_evidence=bool(refused))
    early = _early(proj, p)
    if early and not m["build"].get("preview"):
        return job(**{"stage": "early-review", **early})
    video = review.preview_file(proj, m)
    if not m["build"].get("preview"):
        ahead = _cheap(proj, p)
        if quality.measured(proj) and (stops := quality.problems(proj)):  # `studio look` or a refused preview measured exactly these scenes
            return _budgeted(proj, job, "repair", b, problems=[*_listed(proj, stops), *ahead[:2]], wanting=_was_wanting(proj))
        return job("scenes", problems=ahead[:6], more_read=["production/scene_specs.json"] if quality.risk(proj)[0] == "higher" else [])
    if not video:  # what the files alone already show costs no preview to find out
        known = _known_without_preview(proj, quality.risk(proj)[0] == "higher")
        why = review.broken(proj, "preview", m)
        return _budgeted(proj, job, "repair" if known else "preview", b, problems=[*([why] if why else []), *known[:8]], wanting=_was_wanting(proj))
    stops = quality.problems(proj)
    if stops:
        note_open(proj, len(stops))
        return _budgeted(proj, job, "repair", b, problems=_listed(proj, stops), wanting=True)
    if why := review.preview_accepted(proj):
        ind = review.independent(proj, "preview")
        p0 = re.match(r"\d+", review._line(review.decision(proj, "preview"), "Open P0"))
        if ind["state"] == "rejected" or (p0 and int(p0.group(0))):
            note_open(proj, 1)
            return _budgeted(proj, job, "repair", b, problems=why, more_read=["production/REVIEW.md", "production/INDEPENDENT_REVIEW.md"] if ind["state"] == "rejected" else ["production/REVIEW.md"], wanting=True)
        ask = _ask_reviewer(proj, "preview")
        return job("review", problems=why, blocking=ask, asks=bool(ask) and _own_part_done(proj, "preview"))
    final = review.final_file(proj, m)
    if not final or st["final"] != "done" or st["validate"] != "done":
        why = review.broken(proj, "final", m)
        return job("final", problems=[f"{why}. It stays where it is; the new export gets another name"] if why else None)
    if st["qa"] != "done":
        ask = _ask_reviewer(proj, "final")
        return job("qa", problems=review.problems(proj, "final"), blocking=ask, asks=bool(ask) and _own_part_done(proj, "final"))
    if st["licences"] != "done":
        return job("licences")
    if st["delivered"] != "done":
        return job("delivered", problems=[x for x in quality.missing_proof(proj, "delivered")][:8])
    d = review.delivery(proj)
    return {"project": proj.name, "stage": "finished", "objective": "Nothing is left to do", "film": str(final), "state": d["label"], "meaning": d["meaning"], "why": d["why"], "blocking": [],
            "command": f'studio plan {proj.name} --revise "<what the user wants changed>"'}


def _listed(proj: Path, stops: list[dict]) -> list[str]:
    return [_short(x) for x in stops[:8]] + ([f"and {len(stops) - 8} more: studio qa {proj.name}"] if len(stops) > 8 else [])


def _cheap(proj: Path, p: dict | None) -> list[str]:
    """What plans and files show before anything is drawn: promises without a counterpart, sounds that cannot be mixed, a mechanism that nobody planned."""
    from core import sound, specs
    res = missing_outcomes(proj)
    if not p:
        return res
    try:
        return res + sound.ahead(proj) + (specs.unplanned_mechanism(proj) if p["risk"]["class"] == "technical" else [])
    except StudioError as ex:
        return [*res, ex.msg]


def _own_part_done(proj: Path, which: str) -> bool:
    """Has the creator looked already, so that only the question about the independent review is left?"""
    from core import review
    t = review.decision(proj, which)
    return bool(re.match(r"\d+", review._line(t, "Open P0") or "")) and bool(review._line(t, "Video"))


def _short(x: dict) -> str:
    where = " ".join(t for t in (f"{x['at']:g} s" if x["at"] is not None else "", x["scene"], x.get("element", "") if x.get("element") != x["scene"] else "") if t)
    more = "".join(f". {k.capitalize()}: {x[k]}" for k in ("expected", "measured", "tolerance") if x.get(k) not in (None, "", "none") and str(x[k])[:40] not in x["problem"])
    return f"{x['kind']}{f' [{where}]' if where else ''}: {x['problem']}{more}. Fix: {x['fix']}" + (". Only the record changes: no new preview" if x["kind"] == "sources" and x.get("basis") == "missing evidence" else "")


def _script_problems(proj: Path) -> list[str]:
    from core import quality
    segs = quality.segments(proj)
    return [_short(x) for x in evidence.check(proj, segs, keep_history=False) if x["level"] == "stop"][:8] if segs and evidence.read(proj)["facts"] else []


def _budgeted(proj, job, stage, b, problems=None, more_read=(), wanting=False) -> dict:
    """A job that ends in a new preview. Without budget left it becomes a question for the user; nothing is approved instead."""
    spent = b and (b["previews"]["used"] >= b["previews"]["of"] or (wanting and b["repair_rounds"]["used"] >= b["repair_rounds"]["of"]))
    if not spent:
        return job(stage, problems=problems, more_read=more_read)
    return job(stage, "Stop here and tell the user what is still wrong. They decide whether to go on", problems=problems, more_read=more_read, command=f'studio budget {proj.name} --extend "<what the user said>"',
               blocking=[f"the budget ({b['profile']}) is used up: {b['previews']['used']} of {b['previews']['of']} previews, {b['repair_rounds']['used']} of {b['repair_rounds']['of']} repair rounds. The film is not approved"], asks="budget")


def _known_without_preview(proj: Path, needs_spec: bool) -> list[str]:
    """Problems of claims, sources and specification. They need no picture, so they are current even when the last preview is not."""
    from core import quality, specs
    segs = quality.segments(proj)
    found = [_short(x) for x in evidence.check(proj, segs, keep_history=False) if x["level"] == "stop"] + missing_outcomes(proj)
    try:
        specs.follow(proj, None, needs_spec, set(), [])  # from now on, a specification that is lowered is noticed
        return found + [_short(x) for x in specs.check(proj, {}, needs_spec, [str(s.get("id")) for s in segs], drawn=False)[0] if x["level"] == "stop"]
    except StudioError:
        return [*found, "production/scene_specs.json cannot be read"]


def _early(proj: Path, p: dict | None) -> dict | None:
    """Technical films: somebody else reads claims and specification before the animation, if the user agrees."""
    from core import review
    if not p or p["risk"]["class"] == "creative":
        return None
    if found := _known_without_preview(proj, True):
        return {"stage": "claims", "problems": found[:8], "needs_evidence": any(f.startswith("sources") for f in found)}
    if not p["review"]["early"]:
        return None
    said = p["decisions"].get("early_review")
    if not said:
        return {"asks": True, "blocking": ["Ask the user: should a separate Claude session, or a person, check the facts and the scene plan before the animation? It finds mistakes when they are cheap, and a session uses more of their Claude plan"],
                "command": f'studio plan {proj.name} --early-review yes   (or "no <what the user said>")'}
    if said["answer"] == "no":
        return None
    state = review.claims_review(proj)
    if state["ok"]:
        return None
    return {"objective": "Hand the packet to somebody who did not write the script, and wait for the answer", "problems": [state["problem"]], "command": "studio review {p} --claims"}


def _ask_reviewer(proj: Path, which: str) -> list[str]:
    from core import review
    why = review.needs_independent(proj)
    if not why or review.independent(proj, which)["ok"] or review._line(review.decision(proj, which), "No independent review"):
        return []
    return [f"An independent review is recommended ({why}). Ask the user whether a separate Claude session (uses more of their plan) or a person should do it: studio review {proj.name}"
            + (" --preview" if which == "preview" else "") + " --packet. If not, REVIEW.md gets the line  No independent review: <why>"]


# ---------------------------------------------------------------- for people
def show_plan(p: dict, name: str) -> str:
    out = [f"{name}: {' + '.join(p['category'])}, {p['aspect_ratio']}{' for ' + p['platform'] if p['platform'] else ''}, about {p['duration']} s, {p['language']}", f"  Status    {p['status']}",
           f"  Risk      {p['risk']['class']} ({p['risk']['why']})", f"  Route     template {p['template']}, {' + '.join(p['engines'])}", f"  Skills    {', '.join(p['skills'])}",
           f"  Budget    {p['budget']['profile']}: {p['budget']['previews']} full previews, {p['budget']['repair_rounds']} repair rounds", f"  Review    independent: {p['review']['independent']}" + ("; claims and specification before the animation" if p["review"]["early"] else "")]
    out += [f"  Instead   {f['missing']}: {f['used']} ({f['quality']})" + (f"; to install: {f['install']['command']}, {f['install']['download_mb']} MB" if f["install"] else "") for f in p["fallbacks"] if f["used"]]
    out += [f"  Note      {w}" for w in p["warnings"]] + [f"  CONFLICT  {c}" for c in p["conflicts"]] + [f"  ASK       {q['question']}" for q in p["questions"]]
    return "\n".join(out)
