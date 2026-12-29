"""Release gates of a production: covered text, leftover template text, sources, and proof for each stage.

A final render and the stage "delivered" are refused while a problem is open. The rules check what a program can check.
They cannot tell whether a source is right or whether somebody really looked at the frames.

core/evidence.py  sources and statements     core/specs.py  what a scene is meant to show     core/review.py  who looked at what
"""
from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from pathlib import Path

from core import manifest as mf
from core import appearance, creative, events, evidence, media, sound, specs
from core.evidence import SOURCES_STUB, norm  # noqa: F401 - SOURCES_STUB is used by the pipeline
from core.paths import ROOT, TEMP, TEMPLATES, show
from core.tools import StudioError, need, node_env, run, write_json

PROBE = ROOT / "core" / "probe.mjs"
# Stages that only the build commands may mark as done, and stages that a finished film cannot leave out
BUILT = {"voice": "studio voice", "check": "studio produce", "preview": "studio produce", "final": "studio produce", "validate": "studio produce"}
REQUIRED = {"brief", "scenes", "check", "preview", "review", "final", "validate", "qa", "licences"}
FILES = {"brief": "BRIEF.md", "concept": "CONCEPT.md", "storyboard": "STORYBOARD.md", "licences": "ASSETS.md"}

def _problem(kind: str, text: str, fix: str, scene: str = "", at: float | None = None, level="stop", critical=False, **more) -> dict:
    """more: element, expected, measured, tolerance - what a repair needs to know without reading this program."""
    return {"kind": kind, "scene": scene, "at": at, "problem": text, "fix": fix, "level": level, **({"critical": True} if critical else {}), **more}


IF = "only if you change the scene"
RERENDER = {"sources": "only if you change the script", "waiver": IF, "specification changed": IF}


def _finish(p: dict) -> dict:
    """The same fields on every finding, and a name that stays the same while the problem does."""
    p.setdefault("element", "")
    name = p["element"] or re.sub(r"[\d.,:%]+", "", p["problem"])[:80]
    return {"id": f"{p['kind'].replace(' ', '-')}-{mf.digest(p['kind'], p['scene'], name)[:4]}", **p, "rerender": RERENDER.get(p["kind"], "yes" if p["level"] == "stop" else IF)}


def segments(proj: Path) -> list[dict]:
    """The narration, unless the film is silent (neither captions nor a sound track in index.html)."""
    f, idx = proj / "production" / "narration_script.json", proj / "index.html"
    if idx.exists() and not re.search(r"compositions/captions\.html|assets/audio/mix\.wav", idx.read_text(encoding="utf-8")):
        return []
    from core import director
    if (plan := director.load(proj)) and "narration" not in plan["capabilities"]:
        return []  # what is left of the template's script is not spoken
    try:
        return json.loads(f.read_text(encoding="utf-8-sig")).get("segments") or [] if f.exists() else []
    except json.JSONDecodeError:
        return []


# ---------------------------------------------------------------- leftover template text
class _Blocks(HTMLParser):
    """The text of each block element, the way a viewer reads it: inline tags do not split it."""
    INLINE = {"b", "i", "em", "strong", "span", "br", "tspan", "small", "u", "mark", "sup", "sub", "a"}
    MUTE = {"script", "style"}

    def __init__(self):
        super().__init__()
        self.found, self.cur, self.mute = [], "", 0

    def _flush(self):
        self.found.append(self.cur)
        self.cur = ""

    def handle_starttag(self, tag, attrs):
        self.mute += tag in self.MUTE
        if tag not in self.INLINE:
            self._flush()

    def handle_endtag(self, tag):
        self.mute -= tag in self.MUTE
        if tag not in self.INLINE:
            self._flush()

    def handle_data(self, data):
        if not self.mute:
            self.cur += data


def block_texts(html: str) -> set[str]:
    p = _Blocks()
    p.feed(html)
    p._flush()
    return {n for t in p.found if len((n := norm(t)).split()) >= 2}


PLACEHOLDER = re.compile(r"lorem ipsum|\byour first scene\b|\byour (?:text|title|headline|logo|caption|name|message) here\b|\bplaceholder text\b"
                         r"|\breplace this text\b|\{\{.*?\}\}|\bTODO\b", re.I)


def template_text(proj: Path, seen: list[dict]) -> list[dict]:
    """Text on screen or in the narration that still comes from the template. `seen` is what the probe read in the picture."""
    m = mf.load(proj)
    keep = {norm(t.get("text", "") if isinstance(t, dict) else t) for t in mf.meta(proj).get("keep_text", [])}
    fix = "write the film's own text; if it is meant to stay, add {\"text\": \"...\", \"reason\": \"...\"} to \"keep_text\" in meta.json"
    res, base = [], TEMPLATES / str(m.get("template") or "-")
    shipped = {} if m.get("example") else {f.stem: block_texts(f.read_text(encoding="utf-8")) for f in base.glob("compositions/*.html")}
    for t in seen:
        n = norm(t["text"])
        if t["scene"] != "captions" and n not in keep and (PLACEHOLDER.search(t["text"]) or n in shipped.get(t["scene"], ())):
            res.append(_problem("template text", f'"{t["text"]}" comes from the template', fix, t["scene"], t["at"]))
    old = {norm(s.get("text", "")) for s in segments(base)} if shipped else set()
    for s in segments(proj):
        n = norm(s.get("text", ""))
        if n and n not in keep and (n in old or PLACEHOLDER.search(s["text"])):
            res.append(_problem("template text", f'the narration still says "{s["text"][:60]}"', fix, s.get("id", "")))
    return res


# ---------------------------------------------------------------- picture
def missing_files(proj: Path) -> list[str]:
    """Files that index.html refers to and that do not exist yet, so a check would be too early."""
    html = re.sub(r"<!--.*?-->", "", (proj / "index.html").read_text(encoding="utf-8"), flags=re.S)
    refs = re.findall(r'(?:\bsrc|data-composition-src|href)="((?:assets|compositions)/[^"?#]+)"', html)
    return [r for r in dict.fromkeys(refs) if not (proj / r).exists()]


def _scan_key(proj: Path) -> str:
    # Of the specification only the elements to measure count: other words or limits in it need no new measurement
    return mf.digest(proj / "index.html", proj / "compositions", proj / "assets", proj / "meta.json", proj / "production" / "narration_script.json",
                     specs.request(proj), PROBE, PROBE.with_name("appearance.mjs"), Path(__file__))


def measured(proj: Path) -> bool:
    """Do measurements of exactly the present scenes exist? Then asking for the problems costs no browser."""
    try:
        return json.loads((proj / "production" / "qa.json").read_text(encoding="utf-8")).get("fingerprint") == _scan_key(proj)
    except (OSError, json.JSONDecodeError):
        return False


def scan(proj: Path) -> dict:
    """Problems in the picture (cached in production/qa.json until the scenes change)."""
    fp = _scan_key(proj)
    cache = proj / "production" / "qa.json"
    if cache.exists():
        try:
            old = json.loads(cache.read_text(encoding="utf-8"))
            if old.get("fingerprint") == fp:
                return old
        except json.JSONDecodeError:
            pass
    if lacking := missing_files(proj):
        raise StudioError(f"the picture cannot be checked yet, because files are missing: {', '.join(lacking[:6])}\n       Run:  studio produce {proj.name} --preview-only")
    TEMP.mkdir(parents=True, exist_ok=True)
    out, ask = TEMP / f"probe-{proj.name}.json", TEMP / f"probe-{proj.name}-in.json"
    out.unlink(missing_ok=True)
    pre = mf.preset(proj)
    sf = pre.get("safe") or {}
    safe = {"top": sf["top"], "bottom": sf.get("bottom") or sf["bottom_text_limit"], "left": sf["left"], "right": sf["right"]} if sf else None
    write_json(ask, {"scenes": specs.request(proj), "safe": safe})
    run([need("node"), PROBE, Path(need("hyperframes")).parents[1] / "dist", proj, out, ask], capture=True, environ=node_env())
    r = json.loads(out.read_text(encoding="utf-8"))
    out.unlink()
    ask.unlink()
    problems = []
    for o in r["overlaps"]:
        how = ", ".join(f"{k} ({v})" for k, v in o["covers"].items())
        problems.append(_problem("covered text", f'"{o["text"][:50]}" is up to {o["worst"]:.0%} hidden until {o["end"]:g} s by {how}',
                                 "move one of them or change the timing; if it is meant, put data-layout-allow-occlusion=\"<reason>\" on the covering element",
                                 o["scene"], o["start"]))
    for c in r["collisions"]:
        problems.append(_problem("text over text", f'"{c["text"][:40]}" and "{c["other"][:40]}" lie over each other until {c["end"]:g} s', "move one of them, or let the first leave earlier", c["scene"], c["start"]))
    for c in r["cut"]:
        problems.append(_problem("cut off", f'"{c["text"][:50]}" is up to {c["worst"]:.0%} outside the picture until {c["end"]:g} s', "move it inside or make it smaller", c["scene"], c["start"]))
    for c in r["behind"]:
        weak = c["contrast"] < 2 and c["worst"] >= 0.25
        problems.append(_problem("artwork behind text", f'{c["by"]} runs behind "{c["text"][:50]}" until {c["end"]:g} s (up to {c["worst"]:.0%} of a word, contrast {c["contrast"]:g}:1)',
                                 "keep the artwork away from the text, or put the text on a panel", c["scene"], c["start"], "stop" if weak else "judge"))
    for sc in dict.fromkeys(c["scene"] for c in r["unsafe"]):
        cs = [c for c in r["unsafe"] if c["scene"] == sc]
        problems.append(_problem("safe area", f'{len(cs)} text(s) reach outside the safe area, by up to {max(c["worst"] for c in cs):.0f} px, for example "{cs[0]["text"][:40]}"',
                                 "buttons of the platform may cover them; move them inside", sc, cs[0]["start"], "judge"))
    res = {"fingerprint": fp, "at": mf.now(), "problems": problems + template_text(proj, r["texts"]),
           **{k: r[k] for k in ("moments", "aspect", "texts", "marks", "waived", "tracks", "paths", "seen")}}
    for t in (t for s in res["tracks"].values() for t in s.values() if t):
        for q in t:
            q.pop("raw", None)
            q.update({k: round(q[k], 4) for k in ("x", "y", "w", "h", "rot")})
    write_json(cache, res)
    return res


# ---------------------------------------------------------------- sources
def sources(proj: Path) -> list[dict]:
    """Findings about SOURCES.md and the narration that stop the film."""
    return [p for p in evidence.check(proj, segments(proj)) if p["level"] == "stop"]


# ---------------------------------------------------------------- waivers
SILENT = ("data-layout-allow-occlusion", "data-layout-allow-overlap", "data-layout-ignore")  # markers that also switch off a check of this module


def waivers(proj: Path, seen: dict | None = None) -> tuple[list[dict], list[dict]]:
    """(waivers, findings). Whoever makes the film may waive a rule, but never without a reason, and never invisibly."""
    seen = seen or scan(proj)
    res, found = [], []

    def add(rule, scope, reason, scene="", critical=False, effect=""):
        res.append({"rule": rule, "scope": scope, "scene": scene, "reason": reason, "critical": critical, "effect": effect})
        if len(reason.split()) < 3:
            found.append(_problem("waiver", f"{rule} on {scope} has no reason", 'write it into the value, for example  data-layout-allow-occlusion="the leaf passes in front on purpose"'
                                  if rule.startswith("data-") else 'write {"text": "...", "reason": "..."} in keep_text of meta.json', scene))
        elif critical:
            found.append(_problem("waiver", f"{scope}: {effect} ({reason})", "an independent reviewer or a person has to confirm this", scene, level="judge", critical=True))
    for rule in SILENT:
        for w in seen["marks"].get(rule, []):
            hits = [x for x in seen["waived"] if x["by"] == w["element"] and x["scene"] == w["scene"]] if rule == SILENT[0] else []
            hard = [x for x in hits if x["worst"] >= 0.5 and x["end"] - x["start"] >= 0.5]
            if w["element"] in ("#root", "main", f"#{w['scene']}"):
                found.append(_problem("waiver", f"{rule} covers the whole scene {w['scene']}", "put it on the one element that needs it", w["scene"]))
            text = "; ".join(f'"{x["text"][:40]}" up to {x["worst"]:.0%} hidden, {x["start"]:g}-{x["end"]:g} s' for x in (hard or hits)[:3])
            add(rule, w["element"], w["reason"], w["scene"], bool(hard), text or "no text was hidden")
    for k in mf.meta(proj).get("keep_text", []):
        t, why = (k.get("text", ""), k.get("reason", "")) if isinstance(k, dict) else (k, "")
        add("keep_text", f'"{t[:60]}"', why)
    for e in appearance.exempt(seen.get("seen")):
        add("data-visibility-exempt", e["element"], e["reason"], e["scene"], e["critical"], e["effect"])
    others = {r: len(v) for r, v in seen["marks"].items() if r not in SILENT}
    res += [{"rule": r, "scope": f"{n} element(s)", "scene": "", "reason": "layout check of HyperFrames only; the checks for text still apply", "critical": False, "effect": ""}
            for r, n in others.items()]
    return res, found


# ---------------------------------------------------------------- all findings
def risk(proj: Path) -> tuple[str, str]:
    """How much a wrong picture or sentence would matter: ("higher" | "low", why). meta.json may raise it, never lower it."""
    man, d = mf.load(proj), evidence.read(proj)
    if m := evidence.EXPLAINS.search(man.get("prompt") or ""):
        return "higher", f'the request says "{m.group(0)}"'
    if man.get("template") == "explainer":
        return "higher", "it uses the explainer template"
    if any(r["state"] in ("opened", "search only", "calculation", "not recorded") for r in d["rows"]):
        return "higher", "it relies on facts from outside"
    from core import director
    if (planned := director.risk_of(proj)) in ("factual", "technical"):
        return "higher", f"the plan calls it {planned}"
    if mf.meta(proj).get("risk") == "higher":
        return "higher", "meta.json says so"
    return "low", "no explanation and no outside facts" if d["facts"] else "sources are undecided"


def _visible(proj: Path, seen: dict) -> list[dict]:
    scenes = specs.load(proj)
    names = {(s["id"], sel): n for s in scenes for n, sel in s.get("objects", {}).items()} | {(s["id"], a["selector"]): "arrow" for s in scenes for a in s.get("arrows", []) if a.get("selector")}
    return appearance.findings(seen.get("seen"), specs.scene_times(proj), names, creative.light(proj), _problem)


def findings(proj: Path) -> list[dict]:
    """Everything the studio noticed. level: stop = fix it first; judge = a reviewer decides; note = for the report."""
    seen, segs = scan(proj), segments(proj)
    found = [*seen["problems"], *_visible(proj, seen), *evidence.check(proj, segs), *evidence.screen(proj, seen["texts"], segs), *waivers(proj, seen)[1]]
    needed, ids = risk(proj)[0] == "higher", [str(s.get("id")) for s in segs]
    found += sound.findings(proj)
    spec, rows = specs.check(proj, seen, needed, ids)
    from core import review
    log = review._log(proj)
    count = [f"{w} accepted {log[w]['accepted']['at']}" for w in ("preview", "final") if log.get(w, {}).get("accepted")] + [f"independent packet {i}" for i in log.get("packets", {})]
    known = evidence.read(proj)["rows"]
    spec += specs.follow(proj, rows, needed, {*ids, *(r["source"] for r in known)}, count, seen, known)
    return sorted((_finish(p) for p in found + spec), key=lambda p: ("stop", "judge", "note").index(p["level"]))


def problems(proj: Path) -> list[dict]:
    """The findings that stop a final render."""
    return [p for p in findings(proj) if p["level"] == "stop"]


def lines(found: list[dict]) -> str:
    out, fix = [], ""
    for p in found:
        where = " ".join(x for x in (f"{p['at']:g} s" if p["at"] is not None else "", p["scene"]) if x)
        out.append(f"  - {p['kind']}{f' [{where}]' if where else ''}: {p['problem']}\n    Fix: {p['fix'] if p['fix'] != fix else 'as above'}" + (f"  ({p['id']}; new render: {p['rerender']})" if "id" in p else ""))
        fix = p["fix"]
    return "\n".join(out)


def report(proj: Path, quiet=False) -> list[dict]:
    """Print the findings, write production/QA.md, and return what stops the film."""
    from core import review
    found = findings(proj)
    stop, judge = ([p for p in found if p["level"] == k] for k in ("stop", "judge"))
    review.write_report(proj, found)
    events.log(proj, "findings", stop=len(stop), judge=len(judge), kinds=sorted({p["kind"] for p in stop + judge}))
    if quiet:
        return stop
    if stop:
        print(f"quality: {len(stop)} open problem(s). The final render waits until they are fixed.\n{lines(stop)}")
    else:
        print("quality: no open problem found by the program")
    if judge:  # what was printed before and did not change is counted, not repeated
        m = mf.load(proj)
        now = {p["id"]: mf.digest(p["problem"]) for p in judge}
        new = [p for p in judge if m.get("told", {}).get(p["id"]) != now[p["id"]]]
        print(f"quality: {len(judge)} point(s) that the program cannot decide; the reviewer has to" + (f". {len(judge) - len(new)} of them are unchanged since the last report" if len(new) < len(judge) else "") + (f":\n{lines(new)}" if new else ""))
        m["told"] = now
        mf.save(proj, m)
    ws = [w for w in waivers(proj)[0] if w["rule"] in SILENT or w["rule"] == "keep_text"]
    print(f"Waivers: {len(ws)}. Risk: {risk(proj)[0]}. Full report: {show(proj / 'production' / 'QA.md')}")
    return stop


# ---------------------------------------------------------------- stages
def _file_problem(proj: Path, stage: str) -> str | None:
    f = proj / "production" / FILES[stage]
    if not f.exists() or len(f.read_text(encoding="utf-8-sig").strip()) < 40:
        return f"production/{f.name} is missing or empty"
    return None


def stage_inputs(proj: Path, stage: str) -> str:
    """Fingerprint of what a stage was judged on. When it changes, the stage is open again."""
    from core import pipeline, review
    prod = proj / "production"
    if stage in FILES:
        return mf.digest(prod / FILES[stage])
    if stage == "script":
        return mf.digest(prod / "narration_script.json", prod / "SOURCES.md")
    if stage == "scenes":
        return mf.digest(pipeline._inputs(proj), specs.file(proj), proj / "meta.json")
    return review.inputs(proj) if stage in ("review", "qa", "delivered") else ""


def refresh(proj: Path) -> list[str]:
    """Reopen every stage whose inputs changed after it was approved. Stages recorded by earlier versions, without a fingerprint, are left alone."""
    m, opened = mf.load(proj), []
    if m["build"] and m.get("fingerprints") != mf.FORMAT:
        print("This project was built by an earlier version, whose fingerprints did not notice moved files. Every step is checked again once, and its approvals are open again. No file is deleted; "
              "earlier exports stay as they are.")
        m["fingerprints"] = mf.FORMAT
        mf.save(proj, m)
    for s, rec in m["stages"].items():
        if rec["status"] == "done" and rec.get("inputs") and rec["inputs"] != stage_inputs(proj, s):
            opened.append(s)
    from core import review
    for which, stages in (("preview", ("review",)), ("final", ("qa", "delivered"))):
        if (why := review.changed(proj, which)):
            print(f"{why[0].upper()}{why[1:]}.")
            opened += [s for s in stages if m["stages"][s]["status"] == "done" and s not in opened]
    for which, stages in (("preview", ("preview", "review", "qa", "delivered")), ("final", ("final", "validate", "qa", "delivered"))):
        if (why := review.broken(proj, which, m)) and (hit := [s for s in stages if m["stages"][s]["status"] == "done" and s not in opened]):
            print(f"{why}.")
            opened += hit
    if opened and m["stages"]["delivered"]["status"] == "done" and "delivered" not in opened:
        opened.append("delivered")
    for s in opened:
        m["stages"][s] = {"status": "pending", "at": mf.now(), "note": "open again: what it was based on changed"}
    if opened:
        m["status"] = f"{opened[0]}:pending"
        mf.save(proj, m)
        print(f"Open again, because what they were based on changed: {', '.join(opened)}")
        if (proj / "production" / "QA.md").exists() or (proj / "production" / "delivery.json").exists():
            review.outdate(proj, opened)
    return opened


def missing_proof(proj: Path, stage: str) -> list[str]:
    """Why this stage may not be marked as done."""
    from core import review
    if stage in FILES:
        from core import director
        plan = director.load(proj) if stage == "storyboard" else None
        gaps = [f"the creative plan does not say yet  {g}" for g in creative.missing(proj, plan["risk"]["class"] != "creative")] if plan else []
        return [p for p in [_file_problem(proj, stage)] if p] + gaps
    if stage == "script":
        return ([] if segments(proj) else ["production/narration_script.json has no segments"]) + [f"{p['problem']} ({p['fix']})" for p in sources(proj)]
    if stage == "scenes":
        return [f"{p['kind']}: {p['problem']}" for p in problems(proj) if p["kind"] != "sources"]
    if stage in ("review", "qa"):
        from core import director
        return (director.missing_outcomes(proj) if stage == "review" else []) + review.problems(proj, "preview" if stage == "review" else "final")
    if stage != "delivered":
        return []
    m = mf.load(proj)
    res = [f"stage {s} is {st}" for s in mf.STAGES[:-1] if (st := m["stages"][s]["status"]) not in ("done", "skipped") or (st == "skipped" and s in REQUIRED)]
    res += [p for s in FILES if m["stages"][s]["status"] == "done" for p in [_file_problem(proj, s)] if p]
    final = review.final_file(proj, m)
    if not final:
        return [*res, "no final video of the current scenes in exports/"]
    pre = mf.preset(proj)
    r = media.validate(final, pre["width"], pre["height"], pre["fps"], rules=mf.meta(proj).get("validation"))
    if not r["pass"]:
        res.append(f"{final.name} fails validation: {', '.join(k for k, ok in r['checks'].items() if not ok)}")
    from core import director
    res += [*director.missing_outcomes(proj), *review.problems(proj, "final")]
    return res + [f"{p['kind']}: {p['problem']}" for p in problems(proj)]


def record_done(proj: Path, stage: str, note: str = "") -> str:
    """`studio next --done`: like set_stage, but a stage that is already on record, by whatever made it, is no mistake and costs nothing. Returns what to say about it."""
    refresh(proj)
    if mf.load(proj)["stages"][stage]["status"] == "done":
        return f"{stage} was already recorded" + (f" by `{BUILT[stage]}`; this stage never needs --done" if stage in BUILT else "")
    if stage in BUILT:
        raise StudioError(f"{stage} is not done yet. Run:  {BUILT[stage]} {proj.name}{' --preview-only' if stage in ('check', 'preview') else ''}   It records the stage itself, so no --done is needed")
    set_stage(proj, stage, "done", note)
    return f"{stage} is done"


def set_stage(proj: Path, stage: str, status: str, note: str = "") -> None:
    """`studio stage`: a stage is done when its result exists, not when somebody says so."""
    if stage not in mf.STAGES:
        raise StudioError(f"unknown stage {stage!r}; stages: {', '.join(mf.STAGES)}")
    refresh(proj)
    if status == "done" and stage in BUILT:
        raise StudioError(f"`{BUILT[stage]}` records the stage {stage} itself, when it has succeeded")
    if status == "skipped":
        if stage in REQUIRED | {"delivered"}:
            raise StudioError(f"the stage {stage} cannot be skipped")
        if not note:
            raise StudioError(f'say why the stage is skipped:  studio stage {proj.name} {stage} skipped "<reason>"')
    if status == "done" and (why := missing_proof(proj, stage)):
        raise StudioError(f"{stage} is not done:\n" + "\n".join(f"  - {w}" for w in why))
    if status == "done" and stage in ("review", "qa"):
        from core import review
        review.accept(proj, "preview" if stage == "review" else "final")
    mf.set_stage(proj, stage, status, note, stage_inputs(proj, stage) if status == "done" else "")
    if stage in ("review", "qa", "licences", "delivered"):  # the report describes the present state, not the one before this decision
        from core import review
        if review.preview_file(proj) or review.final_file(proj):
            try:
                review.write_report(proj, findings(proj))
            except StudioError:  # the decision stands; an old report must not pass for a new one
                review.outdate(proj, [stage])
                print(f"The report could not be written again yet. Later:  studio qa {proj.name}")
    if (stage, status) == ("delivered", "done"):
        from core import review
        d = review.delivery(proj)
        print(f"{d['label']}: {d['meaning']}" + (f" ({d['why']})" if d["why"] else ""))
