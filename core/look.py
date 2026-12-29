"""`studio look`: a cheap look at the drawn scenes before a whole preview is rendered.

It photographs a few poses of each scene with the engine that renders the film, and measures the scenes with the checks that a preview
gets anyway. Both results are kept: a scene that did not change is not photographed again, and `studio produce` uses the same measurement.
It is the creator's own look. It approves nothing, it is no preview, and it never counts as an independent review.
"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from statistics import median

from core import manifest as mf
from core import review, specs
from core.paths import show
from core.tools import StudioError, hf, need, run, write_json

ARRIVED, LEAVES = 0.7, 0.35  # seconds after a scene starts, and before it ends, when its picture normally stands still
MOST = 5                      # poses per scene
EMPTY = 0.2                   # an empty band is mentioned from this share of the picture height on; that is a remark, not a limit
QUESTIONS = ("Mute it: can somebody who has never heard of the subject say what happens?", "Does each picture show what its sentence says, at that moment?",
             "Are all things there that the explanation or the story needs, and is the decisive action seen while it happens?", "Is the drawing consistent: arrows, order, contact, inside and outside?",
             "What does the eye meet first? Is that the subject, large enough for a phone?", "Do framing, scale or place of the subject change when the content does, or do all scenes look like one slide?",
             "Is every empty area meant?")


def _folder(proj: Path) -> Path:
    return proj / "production" / "look"


def poses(proj: Path) -> dict[str, list[tuple[float, str]]]:
    """{scene: [(film time, why)]}: opening, middle, the moments that the specification names, and the last state."""
    times, res = specs.scene_times(proj), {}
    under, plans = specs.layers(times), {s["id"]: s for s in specs.load(proj)}
    order = sorted((i for i in times if i not in under), key=lambda i: times[i][0]) or list(times)

    def named(spec):
        for kind in specs.CHECKS:
            for x in spec.get(kind, []):
                yield from (float(x[k]) for k in ("at", "from", "to", "since", "until") if isinstance(x.get(k), (int, float)) and not isinstance(x.get(k), bool))
    for i in order:
        s, d = times[i]
        want = [(s + min(ARRIVED, d * 0.3), "opening"), (s + max(0.1, d - LEAVES), "end")]
        want += [(s + t, "named moment") for t in named(plans.get(i, {}))] + [(times[j][0] + t, "named moment") for j in under for t in named(plans.get(j, {}))]
        want += [(s + d * 0.55, "middle")] + ([(s + d * 0.75, "effect")] if plans.get(i, {}).get("mechanism") else [])
        if i == order[0]:
            want.insert(0, (s, "first frame"))
        got: list[tuple[float, str]] = []
        for t, why in want:  # the important ones come first
            if s <= t < s + d and all(abs(t - g) >= 0.4 for g, _ in got) and len(got) < MOST:
                got.append((round(t, 2), why))
        res[i] = sorted(got)
    return res


def _keys(proj: Path, want: dict) -> dict[str, str]:
    """What a photograph of a scene depends on."""
    times = specs.scene_times(proj)
    parts, rest = review._parts(proj)
    under = {i: parts[i] for i in specs.layers(times)}
    return {i: mf.digest(parts[i], rest, under, want[i]) for i in want}


def _name(t: float) -> str:
    return f"at-{t:g}s.png"


def _sheets(folder: Path, shots: list[tuple[str, float, str]], size: tuple[int, int]) -> list[Path]:
    """Numbered sheets with scene, time and pose on every picture."""
    cols, rows, width = (6, 2, 300) if size[1] > size[0] else (4, 3, 460)
    seq = folder / "seq"
    shutil.rmtree(seq, ignore_errors=True)
    seq.mkdir(parents=True)
    for old in folder.glob("look_*.png"):
        old.unlink()
    for n, (_, t, _) in enumerate(shots):
        shutil.copyfile(folder / "frames" / _name(t), seq / f"p_{n:03d}.png")
    font = next(review.FONTS.glob("Inter*.ttf"), None) or next(review.FONTS.glob("*.ttf"))
    text = ",".join(f"drawtext=fontfile={font.name}:text='{re.sub(r'[^\w .-]', ' ', f'{i} {t:g} s  {why}')}':enable='eq(n,{n})':x=8:y=8:fontsize=20:fontcolor=white:box=1:boxcolor=black@0.7:boxborderw=6" for n, (i, t, why) in enumerate(shots))
    for k in range(0, len(shots), cols * rows):
        n = min(cols * rows, len(shots) - k)
        run([need("ffmpeg"), "-y", "-hide_banner", "-loglevel", "error", "-framerate", "1", "-i", (seq / "p_%03d.png").resolve(), "-vf",
             f"scale={width}:-2,{text},trim=start_frame={k}:end_frame={k + n},tile={min(cols, n)}x{-(-n // cols)}:padding=6:color=gray", "-frames:v", "1", folder.resolve() / f"look_{k // (cols * rows) + 1:02d}.png"], cwd=review.FONTS, capture=True)
    shutil.rmtree(seq, ignore_errors=True)
    return sorted(folder.glob("look_*.png"))


def space(proj: Path, seen: dict) -> list[str]:
    """Which part of the height stays empty in each scene. A remark for the creator: empty space may be exactly right."""
    times, res, all_of = specs.scene_times(proj), [], {}
    under = specs.layers(times)
    for i, (s, d) in times.items():
        fs = [f["empty"] for f in (seen.get("seen") or {}).get("frames", []) if s + 0.4 <= f["t"] < s + d - 0.2 and f.get("empty")]
        if i not in under and fs:
            a, b = median(f[0] for f in fs), median(f[1] for f in fs)
            all_of[i] = (a, b)
            if b - a >= EMPTY:
                res.append(f"{i}: nothing is drawn between {a:.0%} and {b:.0%} of the height")
    if len(all_of) >= 3 and max(a for a, _ in all_of.values()) + EMPTY <= min(b for _, b in all_of.values()):
        res.append("the same part stays empty in every scene. The safe area limits text, not the picture: a larger subject, a ground or a setting may run through it")
    return res


def look(proj: Path, scenes: list[str] | None = None, everything=False) -> dict:
    """Photograph what changed, measure everything, and say what the creator has to look at."""
    from core import director, pipeline, quality
    want = poses(proj)
    if not want:
        raise StudioError("index.html has no scenes yet")
    if scenes and (wrong := [s for s in scenes if s not in want]):
        raise StudioError(f"no scene {', '.join(wrong)}; scenes: {', '.join(want)}")
    if lacking := [f for f in quality.missing_files(proj) if not f.startswith("assets/audio/") and f != "compositions/captions.html"]:
        raise StudioError(f"the scenes refer to files that do not exist: {', '.join(lacking[:6])}")
    pipeline.prepare(proj)
    want = poses(proj)  # the voice may just have moved the scenes
    folder, keys = _folder(proj), _keys(proj, want)
    try:
        old = json.loads((folder / "look.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        old = {"scenes": {}}
    fresh = [i for i in want if old["scenes"].get(i, {}).get("key") == keys[i] and all((folder / "frames" / _name(t)).exists() for t, _ in want[i])]
    todo = [i for i in (scenes or want) if everything or i not in fresh]
    if todo or old.get("inputs") != pipeline._inputs(proj):
        director.count_look(proj, pipeline._inputs(proj))
    if todo:
        at = sorted({t for i in todo for t, _ in want[i]})
        for t in at:
            (folder / "frames" / _name(t)).unlink(missing_ok=True)
        hf(["snapshot", "--output", (folder / "frames").resolve(), "--keep", "--no-end", "--at", ",".join(f"{t:g}" for t in at)], cwd=proj, capture=True)
        if gone := [t for t in at if not (folder / "frames" / _name(t)).exists()]:
            raise StudioError(f"no picture was made at {', '.join(f'{t:g} s' for t in gone[:5])}")
        used = {_name(t) for ps in want.values() for t, _ in ps}
        for f in (folder / "frames").glob("at-*.png"):
            if f.name not in used:
                f.unlink()
        pre = mf.preset(proj)
        sheets = _sheets(folder, [(i, t, why) for i in todo for t, why in want[i]], (pre["width"], pre["height"]))
    else:
        sheets = [folder / s for s in old.get("sheets", []) if (folder / s).exists()]
    found, seen = quality.findings(proj), quality.scan(proj)
    stop, judge = ([p for p in found if p["level"] == k] for k in ("stop", "judge"))
    rec = {"at": mf.now(), "by": "creator, before the preview; not a review", "inputs": pipeline._inputs(proj), "sheets": [s.name for s in sheets], "photographed": todo, "unchanged": [i for i in fresh if i not in todo],
           "scenes": {i: {"key": keys[i] if i in todo or i in fresh else "", "at": [t for t, _ in want[i]]} for i in want}, "stop": len(stop), "judge": len(judge), "space": space(proj, seen)}
    write_json(folder / "look.json", rec)
    if todo:
        print(f"look: {sum(len(want[i]) for i in todo)} poses of {', '.join(todo)} on {len(sheets)} sheet(s). Open:\n" + "\n".join(f"  {show(s)}" for s in sheets))
    else:
        print("look: no scene changed since the last look; its sheets are still right, do not open them again")
    if todo and rec["unchanged"]:
        print(f"  unchanged and not shown again: {', '.join(rec['unchanged'])}")
    print("\n".join(["Ask yourself:", *(f"  {n}. {q}" for n, q in enumerate(QUESTIONS, 1))]) if todo else "", end="\n" if todo else "")
    for r in rec["space"]:
        print(f"  Space: {r}")
    print(f"measured: {len(stop)} problem(s) that would stop the preview" + (f"\n{quality.lines(stop)}" if stop else "") + (f"\n{len(judge)} point(s) for the later review" if judge else ""))
    print(f"This was your own look, not a review. Correct everything in one go, then:  studio produce {proj.name} --preview-only")
    return rec
