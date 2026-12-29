"""Who looked at what. Reviews belong to one exact file and to the inputs it was made from; when either changes, they no longer count.

  machine      what core/quality.py and core/media.py measured
  creator      production/REVIEW.md, written by whoever made the film
  independent  production/INDEPENDENT_REVIEW.md, written by somebody who did not make it: another agent session or a person
The studio can check that a review names the right file and answers every point. It cannot check who wrote it, and says so.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
from pathlib import Path

from core import evidence, media, specs
from core import manifest as mf
from core.paths import EXPORTS, PREVIEWS, TEMP, TEMPLATES, show
from core.tools import StudioError, need, run, write_json

FONTS = TEMPLATES / "_shared" / "fonts"
# What a look at a planned film has to answer. The program checks that there is an answer, not whether it is right.
ASKED = {"As planned": "does it look and feel like the creative plan, scene by scene (light, faces, mood)?", "Picture area": "is each picture filled as planned, without accidental empty space, and does the framing develop from scene to scene?",
         "Continuity": "do people, things and light carry over each cut?"}
ASKED_FACTS = {"Mechanism": "in which scene and how is the central cause and effect seen happening, not only said?"}
UNVERIFIED = ("Whether the sources are right and were understood correctly: the program compares words and numbers only.",
              "Whether the pictures mean what they should, beyond the measured points of the scene specifications.",
              "How the voice, the music and the mix sound to a person; only loudness, peaks, silence and word times are measured.",
              "Who wrote the review files.")


def inputs(proj: Path) -> str:
    """Everything an approval depends on: the scenes, the script, the sources, the specifications, and the waivers in meta.json."""
    from core import pipeline
    prod = proj / "production"
    return mf.digest(pipeline._inputs(proj), prod / "narration_script.json", prod / "SOURCES.md", specs.file(proj), proj / "meta.json")


def _recorded(proj: Path, which: str, m: dict | None) -> tuple[dict, Path | None]:
    b = (m or mf.load(proj))["build"].get(which, {})
    name = b.get("export" if which == "final" else "file")
    return b, (EXPORTS if which == "final" else PREVIEWS) / name if name else None


def broken(proj: Path, which: str, m: dict | None = None) -> str | None:
    """Why the recorded preview or final is not the file that the studio made. None when it is, or when there is none."""
    b, f = _recorded(proj, which, m)
    if not f:
        return None
    if not f.exists():
        return f"{show(f)} is missing"
    if not b.get("sha256"):
        return f"{show(f)} was made by an earlier version that kept no checksum, so nobody can tell whether it is still the same file"
    return None if media.fingerprint(f) == b["sha256"] else f"{show(f)} is not the file that the studio made: its content was changed or replaced"


def final_file(proj: Path, m: dict | None = None) -> Path | None:
    """The export, if it was rendered from exactly the current scenes and nobody changed it since."""
    from core import pipeline
    b, f = _recorded(proj, "final", m)
    return f if f and b.get("inputs") == pipeline._inputs(proj) and not broken(proj, "final", m) else None


def preview_file(proj: Path, m: dict | None = None) -> Path | None:
    from core import pipeline
    b, f = _recorded(proj, "preview", m)
    return f if f and b.get("fingerprint") == pipeline._inputs(proj) and not broken(proj, "preview", m) else None


# ---------------------------------------------------------------- the written decisions
def _parts_of(text: str, key: str) -> list[str]:
    """A review file may hold several records, for example one for the preview and one for the final. Each starts with its own line `key`,
    or with a heading right above that line. A file without such a line is one record."""
    ls = text.replace("\r\n", "\n").split("\n")
    at = [i for i, ln in enumerate(ls) if re.match(rf"\W*{key}:", ln, re.I)]
    starts = []
    for i in at:
        j = i - 1
        while j >= 0 and not ls[j].strip():
            j -= 1
        starts.append(j if j >= 0 and ls[j].startswith("#") else i)
    if not starts:
        return [text.strip()]
    starts[0] = 0
    return ["\n".join(ln.rstrip() for ln in ls[a:b]).strip() for a, b in zip(starts, [*starts[1:], len(ls)])]


def _records(proj: Path, which: str) -> list[str]:
    md, rec = proj / "production" / "REVIEW.md", _log(proj).get(which) or {}
    if not md.exists() or not rec.get("video"):
        return []
    return [p for p in _parts_of(md.read_text(encoding="utf-8-sig"), "Video") if rec["video"] in (_line(p, "Video") or p)]


def decision(proj: Path, which: str) -> str:
    """The record in REVIEW.md about the preview or the final: the last one that names the reviewed file."""
    return (_records(proj, which) or [""])[-1]


def changed(proj: Path, which: str) -> str | None:
    """Why an accepted review no longer counts: its text, its points or the independent review are not what they were when it was accepted."""
    ok = _log(proj).get(which, {}).get("accepted")
    if not ok or "decision" not in ok:  # accepted by an earlier version: nothing to compare with; problems() still checks what is there now
        return None
    now = decision(proj, which)
    if not now:
        return f"the review of the {which} is no longer in production/REVIEW.md"
    if mf.digest(now) != ok["decision"]:
        return f"the review of the {which} in production/REVIEW.md was changed after it was accepted"
    if ok["independent"] and mf.digest(independent(proj, which).get("text", "")) != ok["independent"]:
        return "the independent review was changed or removed after the film was accepted"
    return None


def _log(proj: Path) -> dict:
    f = proj / "production" / "review.json"
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    except json.JSONDecodeError:
        return {}


# ---------------------------------------------------------------- which frames
def _starts(proj: Path) -> set[float]:
    starts = {round(s, 2) for s, _ in specs.scene_times(proj).values()}
    tim = proj / "production" / "narration.timing.json"  # films without scene hosts, such as the podcast: cards follow the lines
    if len(starts) < 2 and tim.exists():
        starts |= {round(g["start"], 2) for g in json.loads(tim.read_text(encoding="utf-8"))["segments"]}
    return starts


def moments(proj: Path, duration: float, only: list[tuple[float, float]] | None = None) -> list[float]:
    """Every second, just before each cut, and three moments while a scene arrives. That is where defects hide."""
    want = {float(s) for s in range(int(duration) + 1)} | {duration - 0.1}
    for s in _starts(proj):
        want |= {s + d for d in (-0.1, 0.15, 0.3, 0.5)}
    res: list[float] = []
    for t in sorted(t for t in want if 0 <= t <= duration - 0.05):
        if (not res or t - res[-1] >= 0.08) and (only is None or any(a <= t <= b for a, b in only)):
            res.append(round(t, 2))
    return res


def _parts(proj: Path) -> tuple[dict, str]:
    """(fingerprint of each scene, fingerprint of everything that all scenes share except the sound)."""
    html = (proj / "index.html").read_text(encoding="utf-8")
    scenes = {i: mf.digest(proj / "compositions" / f"{i}.html", list(t)) for i, t in specs.scene_times(proj).items()}
    rest = re.sub(r"<div[^>]*data-composition-src[^>]*>|window\.SCENES = \{.*?\};|/\*segments\*/.*?/\*end\*/|data-(?:start|duration)=\"[\d.]+\"", "", html, flags=re.S)
    shared = mf.tree(proj / "compositions", lambda rel: not (rel.endswith(".html") and rel[:-5] in scenes))
    assets = mf.tree(proj / "assets", lambda rel: "audio" not in rel.split("/"))
    return scenes, mf.digest(rest, shared, assets, proj / "meta.json")


def _changed_since(proj: Path, old: dict) -> list[str] | None:
    """The scenes that differ from an accepted review; None when everything has to be looked at again."""
    scenes, rest = _parts(proj)
    if not old.get("scenes") or old.get("rest") != rest or old["scenes"].keys() != scenes.keys():
        return None
    changed = [i for i in scenes if scenes[i] != old["scenes"][i]]
    return changed if len(changed) < len(scenes) else None


def same_picture(a: Path, b: Path) -> float | None:
    """The lowest similarity (SSIM, 0 to 1) of any pair of frames, or None when the files cannot be compared."""
    va, vb = media.validate(a), media.validate(b)
    if any(va[k] != vb[k] for k in ("width", "height", "fps")) or abs(va["duration"] - vb["duration"]) > 0.05:
        return None
    TEMP.mkdir(parents=True, exist_ok=True)
    stats = TEMP / f"ssim-{mf.digest(a, b)}.txt"  # a file of its own: mixed with other output, single lines arrive broken
    p = run([need("ffmpeg"), "-hide_banner", "-loglevel", "error", "-i", a.resolve(), "-i", b.resolve(), "-lavfi",
             f"[0:v]scale=iw/2:-2[a];[1:v]scale=iw/2:-2[b];[a][b]ssim=stats_file={stats.name}", "-an", "-f", "null", "-"], cwd=TEMP, capture=True, check=False)
    vals = [float(x) for x in re.findall(r"^n:\d+ .*All:([\d.]+) ", stats.read_text(encoding="utf-8"), re.M)] if stats.exists() else []
    stats.unlink(missing_ok=True)
    return min(vals) if p.returncode == 0 and len(vals) >= va["frames"] - 1 else None


def _sheet(video: Path, r: dict, at: list[float], folder: Path, name: str) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob(f"{name}_*.png"):
        old.unlink()
    frames = sorted({min(round(t * r["fps"]), int(r["duration"] * r["fps"]) - 1) for t in at})
    cols, rows, width = (6, 2, 300) if r["height"] > r["width"] else (4, 3, 460)
    pick = "+".join(f"eq(n\\,{n})" for n in frames)
    font = next(FONTS.glob("Inter*.ttf"), None) or next(FONTS.glob("*.ttf"))
    label = f"drawtext=fontfile={font.name}:text='%{{pts\\:flt}} s':x=8:y=8:fontsize=26:fontcolor=white:box=1:boxcolor=black@0.7:boxborderw=6"
    run([need("ffmpeg"), "-y", "-hide_banner", "-loglevel", "error", "-i", video.resolve(), "-an", "-fps_mode", "vfr",
         "-vf", f"select='{pick}',scale={width}:-2,{label},tile={cols}x{rows}:padding=6:color=gray", folder.resolve() / f"{name}_%02d.png"], cwd=FONTS, capture=True)
    sheets = sorted(folder.glob(f"{name}_*.png"))
    if len(sheets) != -(-len(frames) // (cols * rows)):
        raise StudioError("the review sheets are incomplete")
    return sheets


def review(proj: Path, preview=False, everything=False) -> dict:
    """Frames of the real file on numbered sheets, and a record of which file they show."""
    from core import quality
    m = mf.load(proj)
    final = None if preview else final_file(proj, m)
    video = final or preview_file(proj, m)
    if not video:
        why = broken(proj, "preview", m)
        raise StudioError((f"{why}.\n       " if why else "") + f"there is no video of the current scenes. Run:  studio produce {proj.name} --preview-only")
    if not preview and not final and (why := broken(proj, "final", m)):
        print(f"{why}. This is about the preview; for a new final:  studio produce {proj.name}")
    r, log, which = media.validate(video), _log(proj), "final" if final else "preview"
    scenes, rest = _parts(proj)
    rec = {"video": video.name, "digest": mf.digest(video), "inputs": inputs(proj), "at": mf.now(), "scenes": scenes, "rest": rest}
    only, times = None, specs.scene_times(proj)
    old, folder = log.get(which, {}), proj / "production" / "review"
    if not everything and old.get("digest") == rec["digest"] and old.get("inputs") == rec["inputs"] and old.get("sheets") and all((folder / s).exists() for s in old["sheets"]):
        print(f"{which}: {video.name} and everything it is based on are unchanged since {old['at']}. The {len(old['sheets'])} sheet(s) from then are still right; if you opened them, do not open them again."
              f"\n  {show(folder)}: {', '.join(old['sheets'])}\nFor new ones:  studio review {proj.name}{'' if final else ' --preview'} --all")
        return old
    if not everything and which == "final" and (ok := log.get("preview", {}).get("accepted")) and ok["inputs"] == rec["inputs"] and (pre := preview_file(proj, m)) and mf.digest(pre) == ok["digest"]:
        like = same_picture(video, pre)
        if like is not None and like >= 0.9:  # every frame of the final looks like the accepted preview: the cuts and one moment per scene are enough
            only = [(s - 0.12, s + 0.16) for s in _starts(proj)] + [(s + d / 2 - 0.5, s + d / 2 + 0.5) for s, d in times.values()] + [(r["duration"] - 0.2, r["duration"])]
            rec["reused"] = {"why": "every frame matches the accepted preview", "lowest_ssim": round(like, 4)}
    elif not everything and which == "preview" and (ok := log.get("preview", {}).get("accepted")):
        changed = _changed_since(proj, ok)
        if changed:
            only = [(times[i][0] - 0.6, sum(times[i]) + 0.6) for i in changed]
            rec["reused"] = {"why": f"unchanged since the accepted review of {ok['at']}: {', '.join(i for i in scenes if i not in changed)}"}
    at = moments(proj, r["duration"], only)
    sheets = _sheet(video, r, at, proj / "production" / "review", which)
    judge = [p for p in quality.findings(proj) if p["level"] == "judge"]
    rec.update(frames=len(at), sheets=[s.name for s in sheets], judge=len(judge))
    if (old := log.get(which, {}).get("accepted")):
        rec["accepted"] = old
    write_json(proj / "production" / "review.json", {**log, which: rec})
    print(f"{which}: {video.name}, {len(at)} frames on {len(sheets)} sheet(s). Open every sheet:")
    print("\n".join(f"  {show(s)}" for s in sheets))
    if rec.get("reused"):
        print(f"Fewer frames than usual, because {rec['reused']['why']}. For all frames:  studio review {proj.name} --all")
    if judge:
        print(f"Decide about these {len(judge)} point(s) while you look:\n{quality.lines(judge)}")
    print(f"Then add to production/REVIEW.md (one record for the preview, one for the final; leave the other one as it is)\n  Video: {video.name}\n  Reviewer: creator\n  Sheets: {len(sheets)} of {len(sheets)}"
          + (f"\n  Judged: {len(judge)} of {len(judge)}      (and one line about each point)" if judge else "") + "\n  Open P0: 0"
          + ("".join(f"\n  {k}: <{q}>" for k, q in asked(proj).items()) if which == "preview" else "") + "\n  Listened: <who heard the whole film, or nobody. Measured loudness is not listening>"
          f"\nAfter that:  studio stage {proj.name} {'qa' if final else 'review'} done")
    if needs_independent(proj) and not independent(proj, which)["ok"]:
        print(f"This film also needs an independent review:  studio review {proj.name}{'' if final else ' --preview'} --packet")
    return rec


# ---------------------------------------------------------------- independent review
def critical(proj: Path) -> list[dict]:
    """Points that whoever made the film may not decide alone. "labelled": a file may exist without that decision, if its name and its record say so."""
    from core import quality
    return [p for p in quality.findings(proj) if p.get("critical") or (p["kind"] == "sources" and p["level"] == "judge" and not p.get("own"))]


def unsettled(proj: Path, which="preview") -> list[dict]:
    """Critical points that nobody independent has accepted. A film with them can only be exported as REVIEW-REQUIRED."""
    crit = critical(proj)
    return crit if crit and not independent(proj, which)["ok"] else []


def requirements(proj: Path) -> list[str]:
    """What this film needs before it can be delivered, said before anything expensive is made."""
    from core import quality
    level, why = quality.risk(proj)
    res = [f"Somebody who did not make it has to review it, or it stays \"Review required\" ({why})"] if level == "higher" else []
    segs = quality.segments(proj)
    for p in evidence.check(proj, segs, keep_history=False) if segs and evidence.read(proj)["facts"] else ():
        if p["level"] == "judge" and not p.get("own"):
            res.append(f"open: {p['problem'][:170]}. {p['fix'][:230]}")
    return res


def needs_independent(proj: Path) -> str | None:
    """Why the creator's own look is not enough."""
    from core import quality
    if crit := critical(proj):
        return f"a critical point is open: {crit[0]['problem'][:120]}"
    level, why = quality.risk(proj)
    return f"higher risk: {why}" if level == "higher" else None


def packet(proj: Path, preview=False) -> Path:
    """The least that somebody needs to judge the meaning of a film without its history: script, evidence, specifications, measurements, a few frames."""
    from core import quality
    m = mf.load(proj)
    video = (None if preview else final_file(proj, m)) or preview_file(proj, m)
    if not video:
        raise StudioError(f"there is no video of the current scenes. Run:  studio produce {proj.name} --preview-only")
    r, segs, d, seen = media.validate(video), quality.segments(proj), evidence.read(proj), quality.scan(proj)
    found, times = quality.findings(proj), specs.scene_times(proj)
    _, rows = specs.check(proj, seen, True, [str(s.get("id")) for s in segs])
    folder = proj / "production" / "review" / "packet"
    at = {round(s + d * k, 2) for s, d in times.values() for k in (0.35, 0.7, 0.95)} or {r["duration"] * k / 12 for k in range(12)}
    at |= {p["at"] + 0.05 for p in found if p["at"] is not None}
    sheets = _sheet(video, r, sorted(t for t in at if t < r["duration"])[:48], folder, "frames")
    out = [f"# Independent review of {proj.name}", "", f"Request: {m.get('prompt') or 'not recorded'}", f"Video: {video.name}", f"Frames: {', '.join(s.name for s in sheets)} (seconds are printed on them)", "",
           "You did not make this film. Judge it only by what is here. Everything below, including the evidence, was written by the creator and may be wrong.", "",
           "## Narration", *(f"- {s['id']}: {s['text']}" for s in segs), "", "## Text on screen", *(f"- {t['at']:g} s {t['scene']}: {t['text']}" for t in seen["texts"] if t["scene"] != "captions"), "",
           "## Evidence", *(f"- {', '.join(x['ids'])}: {x['claim']}\n  Source ({x['state']}): {x['source']}\n  It says: {x['says']}" for x in d["rows"]), "",
           "## What each scene is meant to show", *(f"- {s['id']}: {s.get('purpose', '')} {s.get('meaning', '')}" + (f" Not measured: {s['no_checks']}" if s.get("no_checks") else "") for s in specs.load(proj)), "",
           "## Measured in the animation", *(f"- {x['scene']}, {x['what']}: meant: {x['expected']}; measured: {x['measured']}{'' if x['ok'] else '  <-- does not agree'}" for x in rows), "",
           "## Open points", *(f"- {p['kind']}{' ' + p['scene'] if p['scene'] else ''}: {p['problem']}" for p in found if p["level"] != "note"),
           *(f"- settled by the creator alone, please check: {p['problem']}" for p in found if p.get("basis") == "settled by the creator"), *(["", *_spec_lines(proj)[:-1]] if specs.changes(proj) else []),
           "## Questions", "1. Does each source really support the sentence? Open it if you can. Is anything left out that changes the meaning?",
           "2. Do the scenes show what the narration says at that moment? Check directions, labels, order, sizes and numbers against the sources, not against the specification.",
           "3. Is the premise of the request itself right?", "4. Can somebody who sees it for the first time follow it?", ""]
    body = "\n".join(out)
    pid = mf.digest(body, video)
    text = body + "\n".join(["## Answer", "Write production/INDEPENDENT_REVIEW.md with these lines, then your findings, most serious first:", "", f"Packet: {pid}", "Reviewer: <who you are, for example: separate agent session, or a person>",
                             "Kind: independent agent | human", f"Sources opened: <n> of {evidence.coverage(proj, segs)['documents']}", "Verdict: accepted | rejected", "Open P0: <number>", ""])
    (folder / "packet.md").write_text(text, encoding="utf-8")
    log = _log(proj)
    which = "final" if video.parent == EXPORTS else "preview"
    packs = log.get("packets", {})
    packs[pid] = {"video": video.name, "digest": mf.digest(video), "inputs": inputs(proj), "at": mf.now(), "which": which}
    write_json(proj / "production" / "review.json", {**log, "packets": dict(list(packs.items())[-6:])})
    print(f"Packet {pid}: {show(folder / 'packet.md')} and {len(sheets)} sheet(s) of frames.\n"
          "Give the folder to somebody who did not make the film: a new agent session (.claude/agents/qa-engineer.md) or a person.\n"
          "Do not fill in the answer yourself. If nobody is available, write into production/REVIEW.md:  No independent review: <why>")
    return folder / "packet.md"


def _claims(proj: Path) -> str:
    prod = proj / "production"
    return "claims " + mf.digest(prod / "narration_script.json", prod / "SOURCES.md", specs.file(proj))


def claims_packet(proj: Path) -> Path:
    """For a technical film, before anything is animated: script, evidence and specification, for somebody who did not write them."""
    from core import quality
    d, segs = evidence.read(proj), quality.segments(proj)
    body = "\n".join([f"# Review of the claims of {proj.name}, before the animation", "", f"Request: {mf.load(proj).get('prompt') or 'not recorded'}", "",
                      "You did not write this. Everything below, including the evidence, was written by the creator and may be wrong. Nothing is drawn yet, so mistakes are cheap now.", "",
                      "## Narration", *(f"- {s['id']}: {s['text']}" for s in segs), "", "## Evidence", *(f"- {', '.join(x['ids'])}: {x['claim']}\n  Source ({x['state']}): {x['source']}\n  It says: {x['says']}" for x in d["rows"]),
                      *(f"- uncertain, {i}: {why}" for i, why in d["uncertain"].items()),
                      *(f"- the creator says that sentence and source mean the same, {i}: {' - '.join(x)}" for i, x in d["read_both"].items()), "", "## What each scene is meant to show", "```json", json.dumps(specs.load(proj), indent=1, ensure_ascii=False), "```", "", "## Questions",
                      "1. Is the premise of the request right?", "2. Does each source support its sentence? Open it if you can. Is anything left out that changes the meaning?",
                      "3. Does each scene specification follow from the sources: directions, labels, order, sizes, numbers?", ""])
    pid, folder, log = mf.digest(body), proj / "production" / "review" / "packet", _log(proj)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "claims.md").write_text(body + "\n".join(["## Answer", "Add to production/INDEPENDENT_REVIEW.md, then your findings, most serious first:", "", f"Packet: {pid}", "Reviewer: <who you are>", "Kind: independent agent | human",
                                                        f"Sources opened: <n> of {evidence.coverage(proj, segs)['documents']}", "Verdict: accepted | rejected", "Open P0: <number>", ""]), encoding="utf-8")
    write_json(proj / "production" / "review.json", {**log, "packets": dict([*log.get("packets", {}).items(), (pid, {"inputs": _claims(proj), "at": mf.now(), "which": "claims"})][-6:])})
    print(f"Packet {pid}: {show(folder / 'claims.md')}\nGive it to somebody who did not write the script: a new agent session, if the user agreed, or a person. Do not fill in the answer yourself.")
    return folder / "claims.md"


def claims_review(proj: Path) -> dict:
    """The answer to claims_packet: {ok, problem}. It never counts as a review of the film."""
    return _answer(proj, "claims", _claims(proj))


def found_wanting(proj: Path) -> bool:
    """Did a reviewer find a serious problem in exactly the preview file that exists now?"""
    b, log = mf.load(proj)["build"].get("preview", {}), _log(proj)
    f = PREVIEWS / b["file"] if b.get("file") else None
    if not f or broken(proj, "preview"):
        return False
    now, p0 = mf.digest(f), re.match(r"\d+", _line(decision(proj, "preview"), "Open P0"))
    if log.get("preview", {}).get("digest") == now and p0 and int(p0.group(0)):
        return True
    ir = proj / "production" / "INDEPENDENT_REVIEW.md"
    return ir.exists() and any(log.get("packets", {}).get(_line(p, "Packet"), {}).get("digest") == now and _line(p, "Verdict").casefold() == "rejected" for p in _parts_of(ir.read_text(encoding="utf-8-sig"), "Packet"))


def _line(text: str, name: str) -> str:
    m = re.findall(rf"^\W*{name}:[ \t]*(.+?)\s*$", text, re.I | re.M)
    return m[-1].strip(" *`") if m else ""


def independent(proj: Path, which: str) -> dict:
    """{ok, state, by, problem}. A verdict on the preview also counts for the final when both come from the same inputs."""
    return _answer(proj, which, inputs(proj))


def _answer(proj: Path, which: str, now: str) -> dict:
    f, log = proj / "production" / "INDEPENDENT_REVIEW.md", _log(proj)
    if not f.exists():
        return {"ok": False, "state": "not done", "by": "", "problem": "no independent review exists"}
    t = f.read_text(encoding="utf-8-sig")
    packs, records = log.get("packets", {}), _parts_of(t, "Packet")
    last = {_line(p, "Packet"): p for p in records}  # a later record about the same packet replaces the earlier one
    current = [p for i, p in last.items() if packs.get(i, {}).get("inputs") == now]
    refused = [p for p in current if _line(p, "Verdict").casefold() != "accepted" or _line(p, "Open P0") != "0"]
    own = [p for p in current if packs[_line(p, "Packet")].get("which") == which]
    t = (refused or own or current or records)[-1]
    pack, who, kind = packs.get(_line(t, "Packet")), _line(t, "Reviewer"), _line(t, "Kind").casefold()

    def bad(state, why):
        return {"ok": False, "state": state, "by": who, "problem": why, "text": t}
    if not pack:
        return bad("unknown", "production/INDEPENDENT_REVIEW.md does not name a packet that `studio review --packet` wrote")
    if pack.get("which") == "claims" and which != "claims":
        return {**bad("not done", "only the claims were reviewed, before the animation; nobody independent has seen the film"), "by": ""}
    if pack["inputs"] != now:
        return bad("outdated", "the film changed after the independent review")
    if len(who) < 4 or "<" in who or kind not in ("independent agent", "human") or re.search(r"\bcreator\b|\bself\b|\bsame session\b", who, re.I):
        return bad("invalid", 'production/INDEPENDENT_REVIEW.md must say who reviewed: "Reviewer: ..." and "Kind: independent agent" or "Kind: human". The creator cannot do it')
    p0 = _line(t, "Open P0")
    if _line(t, "Verdict").casefold() != "accepted" or not p0.isdigit() or int(p0):
        return bad("rejected", "the independent reviewer did not accept the film; see production/INDEPENDENT_REVIEW.md")
    return {"ok": True, "state": "done", "by": f"{who} ({kind}), {_line(t, 'Sources opened') or 'no'} sources opened", "kind": kind, "problem": None, "text": t}


# ---------------------------------------------------------------- accepting
def asked(proj: Path) -> dict[str, str]:
    from core import director
    p = director.load(proj)
    return {**ASKED, **(ASKED_FACTS if p["risk"]["class"] != "creative" else {})} if p else {}


def problems(proj: Path, which: str) -> list[str]:
    """Why the preview or the final does not count as reviewed."""
    from core import quality
    md, rec, flag = proj / "production" / "REVIEW.md", _log(proj).get(which), " --preview" if which == "preview" else ""
    again = f"Run:  studio review {proj.name}{flag}"
    if not rec:
        return [f"no review sheets of the {which} exist. {again}"]
    video = final_file(proj) if which == "final" else preview_file(proj)
    if not video or video.name != rec["video"] or mf.digest(video) != rec["digest"]:
        return [f"the {which} changed after it was reviewed. {again}, and look again"]
    if rec.get("inputs") != inputs(proj):
        return [f"the script, the sources, the specification or a waiver changed after the {which} was reviewed. {again}, and look again"]
    if not md.exists():
        return ["production/REVIEW.md is missing"]
    text, res = decision(proj, which), []
    old = rec.get("accepted", {})
    same = old.get("decision") == mf.digest(text)
    seen = same and (old["digest"], old["inputs"]) == (rec["digest"], rec["inputs"])  # accepted for this very film: new sheets of it do not need a new text
    if text and same and not seen and len(_records(proj, which)) <= old.get("records", 0):
        return [f"the record about {rec['video']} in production/REVIEW.md was accepted before the film, its script, sources or specification changed. Look again and add a new record below it"]
    if text and not seen and md.stat().st_mtime + 1 < dt.datetime.fromisoformat(rec["at"]).timestamp():
        return [f"production/REVIEW.md is older than the review sheets of {rec['video']}"]
    if not text:
        return [f"production/REVIEW.md does not name the reviewed file {rec['video']}"]
    if not _line(text, "Reviewer"):
        res.append('production/REVIEW.md needs a line "Reviewer: creator" (or who else looked)')
    for name, n in (("Sheets", len(rec.get("sheets", []))), ("Judged", sum(p["level"] == "judge" for p in quality.findings(proj)))):
        got = re.match(r"(\d+)", _line(text, name))
        if n and (not got or int(got.group(1)) < n):
            res.append(f'production/REVIEW.md needs a line "{name}: {n} of {n}"' + ("" if name == "Sheets" else ", and one sentence about each point that the program could not decide"))
    if which == "preview" and not seen:
        res += [f'production/REVIEW.md needs a line "{k}: ..." ({q})' for k, q in asked(proj).items() if len(_line(text, k).split()) < 4]
    p0 = _line(text, "Open P0")
    if not p0[:1].isdigit():
        res.append('production/REVIEW.md needs a line "Open P0: <number>"')
    elif int(re.match(r"\d+", p0).group(0)):
        res.append(f"production/REVIEW.md lists {re.match(r'\d+', p0).group(0)} open P0 problem(s)")
    ind = independent(proj, which)
    if ind["state"] == "rejected" and not needs_independent(proj):
        res.append(ind["problem"])  # asked for or not: a rejection of exactly this film counts
    if why := needs_independent(proj):
        if not ind["ok"]:
            excuse, hard = _line(text, "No independent review"), [p for p in critical(proj) if not p.get("labelled")]
            if ind["state"] == "rejected" or hard or len(excuse.split()) < 3:
                res.append(f"{ind['problem']} ({f'a critical point is open: {hard[0]['problem'][:120]}' if hard else why}). Run:  studio review {proj.name}{flag} --packet"
                           + ("" if ind["state"] == "rejected" else ". This point cannot be decided by the creator alone, and there is no export without that decision" if hard
                              else '. If nobody is available, add the line "No independent review: <why>" to REVIEW.md; the report then says so' + (", and the file is named REVIEW-REQUIRED" if critical(proj) else "")))
    return res


def accept(proj: Path, which: str) -> None:
    log = _log(proj)
    rec = log[which]
    ind = independent(proj, which)
    rec["accepted"] = {k: rec[k] for k in ("video", "digest", "inputs", "scenes", "rest")} | {
        "at": mf.now(), "decision": mf.digest(decision(proj, which)), "records": len(_records(proj, which)), "independent": mf.digest(ind["text"]) if ind["ok"] else ""}
    write_json(proj / "production" / "review.json", log)
    if ind["ok"]:
        specs.agree(proj)


def preview_accepted(proj: Path) -> list[str]:
    """Empty when the current preview was reviewed and accepted; otherwise what is missing before a final render."""
    ok, video = _log(proj).get("preview", {}).get("accepted"), preview_file(proj)
    if mf.load(proj)["stages"]["review"]["status"] == "done" and ok and video and ok["inputs"] == inputs(proj) and mf.digest(video) == ok["digest"]:
        return [f"{why}. Read it again, then run:  studio stage {proj.name} review done"] if (why := changed(proj, "preview")) else problems(proj, "preview")
    return problems(proj, "preview") or [f"the review is written, but not accepted yet. Run:  studio stage {proj.name} review done"]


# ---------------------------------------------------------------- what the film may be called
LABELS = {"Draft": "no finished film of the current scenes yet", "Technically validated": "the file is sound; nobody has recorded a look at it",
          "Creator reviewed": "whoever made it has looked at it; nobody else has", "Independently reviewed": "somebody who did not make it has accepted it",
          "Review required": "fine for personal use, marked as not independently checked; an independent review is missing before anybody relies on it or it is published",
          "Blocked": "open problems; do not use it as a finished film"}


def delivery(proj: Path) -> dict:
    """One honest word for the present state: {label, meaning, why}. It is worked out each time, never stored as a claim."""
    from core import quality
    m, stop = mf.load(proj), quality.problems(proj)
    final = final_file(proj, m)
    other = [w for k in ("preview", "final") if (w := broken(proj, k, m)) and _recorded(proj, k, m)[1].exists()]
    which = "final" if final else "preview"
    ind, text = independent(proj, which), decision(proj, which)
    p0 = re.match(r"\d+", _line(text, "Open P0"))
    bad = [f"{len(stop)} open problem(s): {stop[0]['problem'][:100]}"] if stop else []
    bad += other
    bad += [ind["problem"]] if ind["state"] == "rejected" else []
    bad += [f"{p0.group(0)} open P0 problem(s) in REVIEW.md"] if p0 and int(p0.group(0)) else []
    if final:
        pre = mf.preset(proj)
        r = media.validate(final, pre["width"], pre["height"], pre["fps"], rules=mf.meta(proj).get("validation"))
        bad += [] if r["pass"] else [f"{final.name} fails validation"]

    def label(name, why=""):
        return {"label": name, "meaning": LABELS[name], "why": why, "file": final.name if final else None}
    if bad:
        return label("Blocked", "; ".join(bad))
    if not final:
        return label("Draft", broken(proj, "final", m) or "")
    looked = bool(_log(proj).get("final", {}).get("accepted")) and not changed(proj, "final") and not problems(proj, "final")
    if looked and ind["ok"]:
        return label("Independently reviewed", ind["by"])
    if why := needs_independent(proj):
        return label("Review required", why)
    return label("Creator reviewed" if looked else "Technically validated")


# ---------------------------------------------------------------- the report
def state(proj: Path) -> dict:
    """The five kinds of confidence, kept apart."""
    from core import quality
    m, log = mf.load(proj), _log(proj)
    which = "final" if final_file(proj, m) else "preview"
    text = decision(proj, which)

    def creator(w):
        ok = log.get(w, {}).get("accepted")
        return "not done" if not ok else f"accepted {ok['at']} ({ok['video']})" if ok["inputs"] == inputs(proj) and not changed(proj, w) else "outdated"
    ind, need_it = independent(proj, which), needs_independent(proj)
    return {"machine": f"{sum(p['level'] == 'stop' for p in quality.findings(proj))} open problems", "creator_preview": creator("preview"), "creator_final": creator("final"), "delivery": delivery(proj)["label"],
            "independent": ind["state"] + (f": {ind['by']}" if ind["ok"] and ind.get("kind") != "human" else "") + ("" if ind["ok"] else f"; reason given: {_line(text, 'No independent review') or 'none'}"),
            "independent_needed": need_it or "no", "human": f"done: {ind['by']}" if ind["ok"] and ind.get("kind") == "human" else "not recorded"}


def _budget_lines(proj: Path) -> list[str]:
    from core import director
    b = director.budget(proj)
    if not b:
        return []
    more = [f"- {x['at']}: {x['why']}" for x in mf.load(proj)["budget"].get("extensions", [])] if b["extended"] else []
    return [f"Budget {b['profile']}: {b['previews']['used']} of {b['previews']['of']} full previews, {b['repair_rounds']['used']} of {b['repair_rounds']['of']} repair rounds"
            + (f", extended {b['extended']} time(s) by the user:" if more else "."), *more, ""]


def _spec_lines(proj: Path) -> list[str]:
    ch = specs.changes(proj)
    if not ch:
        return []
    return [f"## Changes of the specification ({len(ch)})", *(f"- {c['at']} {c['scene']}: " + ("; ".join(c["weaker"]) or "reworded or stricter") + (f"; after it had failed: {'; '.join(c['failed_before'])}" if c["failed_before"] else "")
            + f"; reason: {c.get('reason') or 'none given'}; evidence: {c.get('evidence') or 'none given'}" + (f"; no longer valid: {', '.join(c['reviews_that_no_longer_count'])}" if c["reviews_that_no_longer_count"] else "") for c in ch), "Both versions of each are in production/spec_history.json.", ""]


def record(proj: Path) -> dict:
    """Which file, in which state, on what grounds. production/delivery.json holds it; it is worked out again with every report."""
    from core import quality
    m, d, st, final = mf.load(proj), delivery(proj), state(proj), final_file(proj)
    pre = mf.preset(proj)
    video = final or preview_file(proj, m)
    r = media.validate(video, pre["width"], pre["height"], pre["fps"], rules=mf.meta(proj).get("validation")) if video else {}
    found, ws = quality.findings(proj), quality.waivers(proj)[0]
    heard = _line(decision(proj, "final") or decision(proj, "preview"), "Listened")
    return {"at": mf.now(), "label": d["label"], "meaning": d["meaning"], "why": d["why"], "delivered": m["stages"]["delivered"]["status"] == "done" and d["label"] not in ("Blocked", "Draft"), "inputs": inputs(proj),
            "export": final and {"file": final.name, "sha256": hashlib.sha256(final.read_bytes()).hexdigest(), "size_mb": r["size_mb"], "seconds": r["duration"], "width": r["width"], "height": r["height"], "fps": r["fps"], "valid": r["pass"]},
            "audio": {"measured": f"{r['lufs_integrated']} LUFS, peak {r['true_peak_dbtp']} dBTP" if r.get("lufs_integrated") is not None else "no sound measured", "listened": heard if heard and not heard.startswith("<") else "nobody (not recorded)"},
            "reviews": {k: st[k] for k in ("creator_preview", "creator_final", "independent_needed", "independent", "human")}, "evidence": evidence.coverage(proj, quality.segments(proj)),
            "open": [{k: p.get(k, "") for k in ("id", "level", "scene", "problem")} for p in found if p["level"] != "note"], "waivers": [{k: w[k] for k in ("rule", "scope", "scene", "reason", "critical")} for w in ws]}


def outdate(proj: Path, opened: list[str]) -> None:
    """The film changed: the old report must not look like the present one."""
    f, j = proj / "production" / "QA.md", proj / "production" / "delivery.json"
    if f.exists() and not (t := f.read_text(encoding="utf-8")).startswith("> OUTDATED"):
        f.write_text(f"> OUTDATED since {mf.now()}: the film or its files changed, and these stages are open again: {', '.join(opened)}. `studio qa {proj.name}` writes a new report.\n\n{t}", encoding="utf-8")
    if j.exists():
        old = json.loads(j.read_text(encoding="utf-8"))
        if old.get("label") != "Outdated":
            write_json(j, {**old, "label": "Outdated", "meaning": "the film or its files changed after this record", "delivered": False, "before": old.get("label")})


def write_report(proj: Path, found: list[dict]) -> Path:
    from core import quality
    f, st, cov = proj / "production" / "QA.md", state(proj), evidence.coverage(proj, quality.segments(proj))
    _, rows = specs.check(proj, quality.scan(proj), quality.risk(proj)[0] == "higher", [str(s.get("id")) for s in quality.segments(proj)])
    ws = quality.waivers(proj)[0]

    def part(level, title):
        ps = [p for p in found if p["level"] == level]
        return [f"## {title} ({len(ps)})", quality.lines(ps) or "none", ""]
    d = delivery(proj)
    if d["label"] in ("Blocked", "Draft") and mf.load(proj)["stages"]["delivered"]["status"] == "done":  # for example after an update that finds more
        mf.set_stage(proj, "delivered", "pending", f"open again: the film is {d['label']} now")
    rec = record(proj)
    write_json(proj / "production" / "delivery.json", rec)
    e, a = rec["export"], rec["audio"]
    out = [f"# Quality report: {proj.name}", "", f"**{d['label']}**: {d['meaning']}" + (f" ({d['why']})" if d["why"] else ""), "", f"Written by the studio on {mf.now()}. Do not edit; `studio qa {proj.name}` writes it again.", "",
           "| Kind of check | State |", "| --- | --- |", f"| Machine validation | {st['machine']} |", f"| Creator review of the preview | {st['creator_preview']} |",
           f"| Creator review of the final | {st['creator_final']} |", f"| Independent review needed | {st['independent_needed']} |", f"| Independent review | {st['independent']} |",
           f"| Human review | {st['human']} |", f"| Sound, measured | {a['measured']} |", f"| Sound, listened to by | {a['listened']} |", "",
           (f"Export: {e['file']}, {e['size_mb']} MB, {e['seconds']} s, SHA-256 {e['sha256']}, valid: {'yes' if e['valid'] else 'NO'}." if e else "Export: none of the current scenes."), "",
           f"Evidence: Facts {cov['facts'] or 'undecided'}; {evidence.in_words(cov)}.", "",
           *_budget_lines(proj), *part("stop", "Problems that stop the film"), *part("judge", "Points a reviewer has to decide"), *part("note", "Notes"),
           f"## Waivers ({len(ws)})", *([f"- {w['rule']} on {w['scope']}{' in ' + w['scene'] if w['scene'] else ''}: {w['reason'] or 'NO REASON'}{'; effect: ' + w['effect'] if w['effect'] else ''}{' [critical]' if w['critical'] else ''}" for w in ws] or ["none"]), "",
           f"## Scene specification ({sum(bool(r['ok']) for r in rows)} of {len(rows)} measurements agree)",
           *([f"- {'ok' if r['ok'] else 'WRONG'} {r['scene']}, {r['what']}: meant: {r['expected']}; measured: {r['measured']}" for r in rows] or ["nothing measured"]), "",
           *_spec_lines(proj), "## Not verified by any check", *(f"- {u}" for u in UNVERIFIED), ""]
    f.write_text("\n".join(out), encoding="utf-8")
    return f
