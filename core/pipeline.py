"""Production steps: new, voice, plate, soundtrack, render, produce, demo.

Every step records a fingerprint of its inputs. `studio produce` therefore repeats only what changed, and continues
after a crash, a closed window or a power cut at the step that was running.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import time
from pathlib import Path

from core import director, events, media
from core import manifest as mf
from core import quality as quality_checks
from core import review, sound, specs
from core.paths import ENGINES, EXAMPLES, EXPORTS, PREVIEWS, PRESETS, PROJECTS, ROOT, SFX, SHARED, TEMP, TEMPLATES, show
from core.tools import StudioError, external_links, hf, log_file, move, need, run, write_json

AUDIO = ROOT / "integrations" / "audio"
TEXT = ROOT / "integrations" / "transcription"


def _hit(proj: Path, step: str, what="") -> None:
    print(f"{step}: up to date" + (f": {what}" if what else ""))
    events.log(proj, "step", stage=step, cache="hit", seconds=0.0)


# ---------------------------------------------------------------- new
def templates() -> list[str]:
    return sorted(p.name for p in TEMPLATES.iterdir() if (p / "index.html").exists())


def _slug(s: str) -> str:
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,59}", s) or re.fullmatch(r"con|prn|aux|nul|(com|lpt)\d", s):  # Windows device names
        raise StudioError(f"project name {s!r}: use lower-case letters, digits and hyphens, for example  coffee-explainer")
    return s


def new(slug: str, fmt: str | None, template: str | None, prompt: str = "", overlay: Path | None = None) -> Path:
    proj = PROJECTS / _slug(slug)
    if (proj / "production" / "manifest.json").exists():
        print(f"Project exists: {show(proj)} (nothing overwritten).")
        return proj
    template = template or "blank"
    src = TEMPLATES / template
    if not (src / "index.html").exists():
        raise StudioError(f"unknown template {template!r}. Templates: {', '.join(templates())}")
    formats = json.loads((src / "meta.json").read_text(encoding="utf-8")).get("formats", ["vertical"])
    fmt = fmt or formats[0]
    if fmt not in formats:
        raise StudioError(f"template {template} supports: {', '.join(formats)}. For {fmt}, use --template blank and build the scenes for that size.")
    preset = json.loads((PRESETS / f"{fmt}.json").read_text(encoding="utf-8"))
    need("hyperframes")
    tmp = PROJECTS / f".{slug}.new"  # build beside the target, rename when complete
    if tmp.exists():
        shutil.rmtree(tmp)
    shutil.copytree(src, tmp, ignore=shutil.ignore_patterns("TEMPLATE.md"))
    if overlay:
        shutil.copytree(overlay, tmp, dirs_exist_ok=True, ignore=shutil.ignore_patterns("example.json", "README.md"))
        html = (tmp / "index.html").read_text(encoding="utf-8")
        for f in (tmp / "compositions").glob("*.html"):  # template scenes that the demo does not use
            if f"compositions/{f.name}" not in html:
                f.unlink()
    for d in ("assets/vendor", "assets/audio", "assets/images", "assets/fonts", "compositions", "production"):
        (tmp / d).mkdir(parents=True, exist_ok=True)
    shutil.copytree(SHARED, tmp / "assets" / "shared", dirs_exist_ok=True, ignore=shutil.ignore_patterns("*.md"))
    nm = ENGINES / "hyperframes" / "node_modules"
    for f in ("gsap/dist/gsap.min.js", "three/build/three.module.js", "three/build/three.core.js"):
        shutil.copy2(nm / f, tmp / "assets" / "vendor" / Path(f).name)
    if template == "blank":
        for f in (tmp / "index.html", *(tmp / "compositions").glob("*.html")):
            s = f.read_text(encoding="utf-8")
            for k, v in (("{{WIDTH}}", preset["width"]), ("{{HEIGHT}}", preset["height"])):
                s = s.replace(k, str(v))
            f.write_text(s, encoding="utf-8")
    write_json(tmp / "production" / "manifest.json", {"slug": slug, "created": mf.now(), "format": fmt, "preset": preset, "template": template,
                                                      "prompt": prompt, "status": "scaffolded", **({"example": overlay.name} if overlay else {})})
    if not (tmp / "production" / "scene_specs.json").exists():
        write_json(tmp / "production" / "scene_specs.json", {"scenes": []})
    if not (tmp / "production" / "SOURCES.md").exists():
        (tmp / "production" / "SOURCES.md").write_text(quality_checks.SOURCES_STUB, encoding="utf-8")
    move(tmp, proj)
    mf.save(proj, mf.load(proj))
    print(f"Created {show(proj)} ({preset['width']}x{preset['height']} @ {preset['fps']} fps, template {template}).\nNext stage: brief")
    return proj


# ---------------------------------------------------------------- narration timing -> scene timing
def root_duration(proj: Path) -> float:
    html = (proj / "index.html").read_text(encoding="utf-8")
    m = re.search(r'data-composition-id="main"[^>]*?data-duration="([\d.]+)"', html, re.S)
    if not m:
        raise StudioError("cannot find the root data-duration in index.html (the element with data-composition-id=\"main\")")
    return float(m.group(1))


def fit_scenes(proj: Path) -> dict:
    """Scenes whose data-composition-id equals a narration segment id start just before that segment is spoken and end
    where the next one starts. Also updates the total length, full-length tracks, window.SCENES and window.SEGMENTS."""
    tim = json.loads((proj / "production" / "narration.timing.json").read_text(encoding="utf-8"))
    idx = proj / "index.html"
    html, meta = idx.read_text(encoding="utf-8"), mf.meta(proj)
    lead, tail = float(meta.get("scene_lead", 0.25)), float(meta.get("tail", 1.2))
    old_total = f"{root_duration(proj):g}"
    segs = [g for g in tim["segments"] if re.search(rf'<div[^>]*data-composition-id="{re.escape(g["id"])}"', html)]
    total = round(max(tim["duration"] + tail, tim["segments"][-1]["end"] + tail), 2)
    starts = [0.0] + [round(max(0.0, g["start"] - lead), 2) for g in segs[1:]]
    html = re.sub(rf'data-duration="{re.escape(old_total)}(?:\.0+)?"', f'data-duration="{total:g}"', html)
    times = {}
    for i, g in enumerate(segs):
        st, en = starts[i], (starts[i + 1] if i + 1 < len(segs) else total)
        times[g["id"]] = [st, round(en, 2)]
        tag = re.search(rf'<div[^>]*data-composition-id="{re.escape(g["id"])}"[^>]*>', html, re.S).group(0)
        fixed = re.sub(r'data-start="[\d.]+"', f'data-start="{st:g}"', tag)
        fixed = re.sub(r'data-duration="[\d.]+"', f'data-duration="{round(en - st, 2):g}"', fixed)
        html = html.replace(tag, fixed)
    keep = ("id", "speaker", "start", "end", "card")
    seg_list = [{k: g[k] for k in keep if k in g} for g in tim["segments"]]
    js = lambda v: json.dumps(v, ensure_ascii=False).replace("</", "<\\/")  # noqa: E731 - safe inside <script>
    html = re.sub(r"window\.SCENES = \{.*?\};", lambda _: f"window.SCENES = {js(times)};", html, flags=re.S)
    html = re.sub(r"/\*segments\*/.*?/\*end\*/", lambda _: f"/*segments*/ window.SEGMENTS = {js(seg_list)}; window.TOTAL = {total:g}; /*end*/",
                  html, flags=re.S)
    idx.write_text(html, encoding="utf-8")
    write_json(proj / "production" / "scene_times.json", {"total": total, "scenes": times})
    print(f"  scenes fitted to the voice: {total:g} s in total" + "".join(f", {k} {v[0]:g}-{v[1]:g}" for k, v in times.items()))
    return times


def sync_scenes(proj: Path) -> bool:
    """Wipes read their times from window.SCENES in index.html. An edit of that file can lose the table or leave old times in it; then the cuts
    stay, their sounds stay, and the wipes are gone or late. So the table is made again from the scenes whenever the two differ."""
    state, idx = specs.wipes(proj), proj / "index.html"
    if state == "lost":
        print("transitions: index.html does not show compositions/wipes.html, so every scene change is a hard cut and gets no automatic sound.\n"
              "  If the wipes are wanted, copy their element from the index.html of the template. If not, delete compositions/wipes.html")
    if state != "shown" or not (want := specs.scene_table(proj)):
        return False
    html = idx.read_text(encoding="utf-8")
    old = re.search(r"window\.SCENES\s*=\s*(\{.*?\})\s*;", html, re.S)
    try:
        have = json.loads(old.group(1)) if old else {}
        if have.keys() == want.keys() and all(abs(a - b) <= 0.02 for i in want for a, b in zip(have[i][:2], want[i][:2], strict=True)) and all(have[i][2:] == want[i][2:] for i in want):
            return False
    except (ValueError, TypeError, KeyError):
        pass  # written by hand in another form
    table = f"window.SCENES = {json.dumps(want, ensure_ascii=False)};".replace("</", "<\\/")
    if old:
        html = html[:old.start()] + table + html[old.end():]
    else:
        at = re.search(r"</head>|<div[^>]*data-composition-id=", html)
        html = f"{html[:at.start()]}<script>{table}</script>\n{html[at.start():]}"
    idx.write_text(html, encoding="utf-8")
    print(f"transitions: the scene table was {'out of date' if old else 'missing'} and was made again from the scenes, so the wipes fit the cuts")
    return True


# ---------------------------------------------------------------- voice
SILENT_CAPTIONS = """<template>
  <!-- Made by the studio: this film has no narration, so there is nothing to caption. `studio voice` replaces this file. -->
  <div id="root" data-composition-id="captions" data-width="{width}" data-height="{height}"></div>
  <script>
    const tl = gsap.timeline({{ paused: true }});
    tl.to({{}}, {{ duration: 0.01 }}, 0);
    window.__timelines["captions"] = tl;
  </script>
</template>
"""


def without_voice(proj: Path) -> None:
    """A film without narration: its scene times are the ones in index.html, and nothing of an earlier voice stays in the picture."""
    print("voice: skipped, the film has no narration")
    prod, cap, pre = proj / "production", proj / "compositions" / "captions.html", mf.preset(proj)
    left = [f for f in (prod / "words.json", prod / "narration.timing.json", prod / "captions.srt", prod / "captions.vtt") if f.exists()]
    if left:  # the film had a voice before; its files are kept, but no longer used
        aside = prod / "unused-voice"
        aside.mkdir(exist_ok=True)
        for f in [*left, *([cap] if cap.exists() else [])]:
            to = aside / f.name
            move(f, _free(to) if to.exists() else to)
        print(f"  the files of the earlier voice are in {show(aside)}")
    if not cap.exists() and "compositions/captions.html" in (proj / "index.html").read_text(encoding="utf-8"):
        cap.write_text(SILENT_CAPTIONS.format(width=pre["width"], height=pre["height"]), encoding="utf-8")
    times = {"total": root_duration(proj), "scenes": {i: v[:2] for i, v in specs.scene_table(proj).items()}}
    f = prod / "scene_times.json"
    if not f.exists() or json.loads(f.read_text(encoding="utf-8")) != times:
        write_json(f, times)


def _script(proj: Path) -> tuple[Path, dict]:
    f = proj / "production" / "narration_script.json"
    if not f.exists():
        raise StudioError(f"missing {show(f)}: write the narration first (stage: script)")
    try:
        data = json.loads(f.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as ex:
        raise StudioError(f"{show(f)} is not valid JSON: {ex}")
    segs = data.get("segments") or []
    ids = [s.get("id") for s in segs]
    if not segs or any(not s.get("id") or not str(s.get("text", "")).strip() for s in segs) or len(set(ids)) != len(ids):
        raise StudioError(f"{show(f)}: every segment needs a unique \"id\" and a \"text\"")
    return f, data


def voice(proj: Path, lang=None, engine=None, voice_name=None, speed=None, style=None, fit=True, force=False) -> bool:
    script, data = _script(proj)
    m = mf.load(proj)
    # options given once are remembered, so `studio produce` repeats them
    opt = {**m.get("voice", {}), **{k: v for k, v in (("lang", lang), ("engine", engine), ("voice", voice_name), ("speed", speed),
                                                     ("style", style)) if v}}
    m["voice"] = opt
    mf.save(proj, m)
    lang = data.get("lang") or opt.get("lang") or "en"
    meta, preset = mf.meta(proj), mf.preset(proj)
    cap = meta.get("captions", {})
    prod, wav = proj / "production", proj / "assets" / "audio" / "narration.wav"
    out = proj / "compositions" / "captions.html"
    fp = mf.digest(script, opt, cap, meta.get("scene_lead"), meta.get("tail"), preset, *sorted(AUDIO.glob("narrate.py")), *sorted(TEXT.glob("*.py")))
    if not force and mf.fresh(proj, "voice", fp, wav, prod / "words.json", out):
        _hit(proj, "voice")
        return False
    print("voice: narration, word timing, captions")
    need("kokoro_model"), need("whisper")
    if not lang.lower().startswith("en"):
        need("whisper_multi")
    py = need("media_python")
    with mf.Step(proj, "voice", fp):
        cmd = [py, AUDIO / "narrate.py", "--script", script, "--out", wav, "--lang", lang, "--engine", opt.get("engine", "auto"),
               "--speed", opt.get("speed", "1.05"), "--lead-in", "0.15"]
        if opt.get("voice"):
            cmd += ["--voice", opt["voice"]]
        if data.get("speakers"):
            cmd += ["--stems"]
        run(cmd)
        timing = json.loads(Path(str(wav) + ".timing.json").read_text(encoding="utf-8"))
        cards = {s["id"]: s["card"] for s in data["segments"] if "card" in s}
        for g in timing["segments"]:
            if g["id"] in cards:
                g["card"] = cards[g["id"]]
        write_json(prod / "narration.timing.json", timing)
        run([py, TEXT / "word_timings.py", "--wav", wav, "--script", script, "--out", prod / "words.json",
             "--srt", prod / "captions.srt", "--vtt", prod / "captions.vtt", "--lang", lang])
        cmd = [py, TEXT / "build_captions.py", "--words", prod / "words.json", "--out", out, "--width", preset["width"],
               "--height", preset["height"], "--top", cap.get("top") or preset.get("caption_top", 1240), "--lang", lang]
        if opt.get("style") or cap.get("style"):
            cmd += ["--style", opt.get("style") or cap["style"]]
        for k in ("ink", "accent", "size", "font", "max_words"):
            if cap.get(k):
                cmd += ["--" + k.replace("_", "-"), cap[k]]
        run(cmd)
        if fit:
            fit_scenes(proj)
    mf.set_stage(proj, "voice", "done", f"lang={lang} engine={opt.get('engine', 'auto')}")
    return True


# ---------------------------------------------------------------- Blender plate
def lipsync(wav: Path, out: Path, dialog: Path | None = None, lang: str = "en") -> int:
    cmd = [need("rhubarb"), "-q", "-f", "json", "-o", out, "--extendedShapes", "GHX", "-r", "pocketSphinx" if lang.startswith("en") else "phonetic"]
    run([*cmd, *(["-d", dialog] if dialog else []), wav], capture=True)
    return len(json.loads(Path(out).read_text(encoding="utf-8"))["mouthCues"])


def plate(proj: Path, engine=None, scale=None, seconds=0.0, force=False) -> bool:
    """Lip-sync each speaker, render <project>/blender/plate.py frame by frame, encode assets/video/plate.mp4.
    Finished frames are kept, so an interrupted render continues with the first missing frame."""
    script = proj / "blender" / "plate.py"
    if not script.exists():
        raise StudioError(f"{proj.name} has no Blender plate (blender/plate.py)")
    tim = proj / "production" / "narration.timing.json"
    if not tim.exists() and director.narrated(proj):
        raise StudioError("run `studio voice` first; the plate is timed to the narration")
    m = mf.load(proj)
    opt = {**{"engine": "EEVEE", "scale": 0.5}, **m.get("plate", {}), **{k: v for k, v in (("engine", engine), ("scale", scale)) if v}}
    m["plate"] = opt
    mf.save(proj, m)
    t = json.loads(tim.read_text(encoding="utf-8")) if tim.exists() else {"segments": []}
    lib = sorted((ROOT / "engines" / "blender" / "scripts").glob("*.py"))
    scenes = proj / "production" / "scene_times.json"
    fp = mf.digest(script, tim, scenes, mf.meta(proj).get("blender"), opt, seconds, *lib)
    out, frames = proj / "assets" / "video" / "plate.mp4", proj / "renders" / "plate"
    if not force and mf.fresh(proj, "plate", fp, out):
        _hit(proj, "plate")
        return False
    print(f"plate: Blender {opt['engine']} at {float(opt['scale']):g}x size")
    blender = need("blender")
    with mf.Step(proj, "plate", fp):
        for sp in {g.get("speaker") for g in t["segments"] if g.get("speaker")}:
            wav = proj / "assets" / "audio" / f"narration.{sp}.wav"
            if not wav.exists():
                continue
            cues, dialog = proj / "production" / f"lipsync_{sp}.json", proj / "production" / f"lipsync_{sp}.txt"
            dialog.write_text(" ".join(g["text"] for g in t["segments"] if g.get("speaker") == sp), encoding="utf-8")
            print(f"  lip sync {sp}: {lipsync(wav, cues, dialog, t.get('lang', 'en'))} mouth shapes", flush=True)
        key = frames / "fingerprint.txt"
        if frames.exists() and (force or not key.exists() or key.read_text() != fp):
            shutil.rmtree(frames)  # frames of an older version of this scene
        frames.mkdir(parents=True, exist_ok=True)
        key.write_text(fp)
        done = sorted(frames.glob("f_*.png"), key=lambda p: p.stat().st_mtime)
        for p in done[-2:]:  # the newest files may be half-written after a crash
            p.unlink()
        if len(done) > 2:
            print(f"  continuing: {len(done) - 2} finished frames kept", flush=True)
        t0 = time.time()
        log = log_file(f"plate_{proj.name}")
        run([blender, "-b", "--factory-startup", "--python-exit-code", "1", "-P", script, "--", proj, opt["engine"], opt["scale"], seconds], log=log)
        n = len(list(frames.glob("f_*.png")))
        want = re.search(r"PLATE (\{.*\})", log.read_text(encoding="utf-8", errors="replace"))
        want = json.loads(want.group(1))["frames"] if want else 0
        if not n or n != want:
            raise StudioError(f"Blender wrote {n} of {want} frames (log: {show(log)}). Run the same command to continue.")
        tmp = out.with_name("plate.partial.mp4")
        media.encode(frames / "f_%04d.png", tmp, crf="17")
        move(tmp, out)
    # the picture as a whole is judged by the quality gate in render()
    print(f"  {n} frames in {time.time() - t0:.0f} s")
    return True


# ---------------------------------------------------------------- soundtrack
def find_sfx(name: str, proj: Path | None = None) -> Path | None:
    p = Path(name)
    cands = [p] if p.is_absolute() else [*([proj / name, proj / "assets" / "sfx" / name] if proj else []), SFX / name,
                                         *(SFX / f"{name}{e}" for e in (".ogg", ".wav", ".mp3"))]
    return next((c for c in cands if c.is_file()), None)


def sfx_file(name: str, proj: Path | None = None) -> Path:
    hit = find_sfx(name, proj)
    if not hit:
        raise StudioError(f"sound effect not found: {name}. Available: {', '.join(sorted(f.stem for f in SFX.rglob('*.ogg')))[:600]}")
    return hit


def soundtrack(proj: Path, style="", bpm="", sfx=(), hits="", risers="", music_db="", target="-14", seed="7", no_voice=False,
               music_file="", force=False) -> bool:
    """Music bed + narration + sound effects -> assets/audio/mix.wav, ducked and mastered."""
    m, meta = mf.load(proj), mf.meta(proj)
    mus, given = meta.get("music", {}), {"style": style, "bpm": bpm, "sfx": list(sfx), "hits": hits, "risers": risers, "music_db": music_db,
                                         "music_file": music_file}
    opt = {**m.get("soundtrack", {}), **{k: v for k, v in given.items() if v}}
    m["soundtrack"] = opt
    mf.save(proj, m)
    dur = root_duration(proj)
    audio = proj / "assets" / "audio"
    audio.mkdir(parents=True, exist_ok=True)
    nar, mix = audio / "narration.wav", audio / "mix.wav"
    no_voice = no_voice or nar.exists() and not director.narrated(proj)
    planned = sound.plan(proj, specs.scene_times(proj), opt.get("sfx", []), dur)
    cues, quiet = [f"{Path(f).stem}@{at}" for f, at in sound.arguments(planned)], not planned["policy"]["music"]
    own = [Path(f) for f, _ in sound.arguments(planned) if Path(f).is_relative_to(proj)]
    fp = mf.digest(nar, dur, opt, mus, cues, target, seed, no_voice, AUDIO / "make_music.py", AUDIO / "mix_audio.py", *own, *(["no music"] if quiet else []))
    if not force and mf.fresh(proj, "soundtrack", fp, mix):
        if (old := sound.load(proj)) and (old["policy"], old["left_out"]) != (planned["policy"], planned["left_out"]):
            sound.record(proj, planned, json.loads((audio / "mix.wav.json").read_text(encoding="utf-8")))  # other words, the same sounds
        _hit(proj, "soundtrack")
        return False
    if quiet and (no_voice or not nar.exists()) and not cues:
        raise StudioError("the storyboard wants neither music nor effects, and there is no voice. For a silent film remove the audio element from index.html")
    print("soundtrack: music, ducking, sound effects, loudness")
    py = need("media_python")
    with mf.Step(proj, "soundtrack", fp):
        music = Path(opt["music_file"]) if opt.get("music_file") else audio / "music.wav"
        if quiet:
            pass
        elif not opt.get("music_file"):
            cmd = [py, AUDIO / "make_music.py", music, "--duration", f"{dur:.2f}", "--style", opt.get("style") or mus.get("style", "cinematic"), "--seed", seed]
            for k in ("bpm", "hits", "risers"):
                v = opt.get(k) or (mus.get("bpm") if k == "bpm" else "")
                cmd += [f"--{k}", v] if v else []
            run(cmd, capture=True)
        elif not music.is_absolute():
            music = proj / music
        tmp = audio / "mix.partial.wav"
        cmd = [py, AUDIO / "mix_audio.py", "--out", tmp, "--duration", f"{dur:.2f}", "--target", target]
        if not quiet:
            cmd += ["--music", music, "--music-db", opt.get("music_db") or str(mus.get("db", -10))]
        if nar.exists() and not no_voice:
            cmd += ["--voice", nar]
        for f, at in sound.arguments(planned):
            cmd += ["--sfx", f"{f}@{at}"]
        run(cmd, capture=True)
        move(tmp, mix)
        rep = Path(str(tmp) + ".json")
        r = json.loads(rep.read_text(encoding="utf-8"))
        r["out"] = "assets/audio/mix.wav"
        write_json(audio / "mix.wav.json", r)
        rep.unlink()
        heard = sound.record(proj, planned, r)
    mf.set_stage(proj, "assets", "done", f"soundtrack {dur:.1f} s")
    print(f"  {r['lufs_integrated']} LUFS, peak {r['true_peak_dbtp']} dBTP, {sound.summary(heard)}")
    told = set()
    for x in sound.compare(heard, specs.scene_times(proj)):
        print(f"  {x['what']}: {x['text']}" + (f". Fix: {x['fix']}" if x["level"] != "note" and x["what"] not in told else ""))
        told.add(x["what"])
    return True


# ---------------------------------------------------------------- render
def _inputs(proj: Path) -> str:
    return mf.digest(proj / "index.html", proj / "compositions", proj / "assets")


def check(proj: Path) -> None:
    if links := external_links(proj):
        raise StudioError("the scenes load files from the internet, so a render would not work offline and would contact other servers:\n"
                          + "\n".join(f"       {x}" for x in links[:6]) + "\n       Save the files in assets/ (check the licence first) and use the local path.")
    log = log_file(f"check_{proj.name}")
    p = hf(["check"], cwd=proj, check=False, log=log)
    lines = [ln.strip() for ln in p.stdout.splitlines() if re.search(r"error\(s\)|Check (passed|failed)|✗|\bERROR\b", ln)]
    print("  " + "\n  ".join(lines[:20] or p.stdout.strip().splitlines()[-3:]))
    warned = [ln.strip() for ln in p.stdout.splitlines() if ln.lstrip().startswith("⚠")]
    for ln in warned[:8]:  # a bare count gets ignored
        print("  " + (ln if len(ln) <= 200 else ln[:199] + "…"))
    if len(warned) > 8:
        print(f"  … and {len(warned) - 8} more in {show(log)}")
    if p.returncode:
        mf.set_stage(proj, "check", "failed", show(log))
        raise StudioError(f"the scene check found errors; fix them in compositions/ and run again (log: {show(log)})")
    mf.set_stage(proj, "check", "done")


def checked(proj: Path, fp: str, force=False) -> None:
    """The layout check of the engine, once per state of the scenes."""
    if not force and mf.fresh(proj, "check", fp) and mf.load(proj)["stages"]["check"]["status"] == "done":
        return _hit(proj, "check")
    print("check: layout, timing, contrast")
    with mf.Step(proj, "check", fp):
        check(proj)


def _free(f: Path, mark="v") -> Path:
    """The first unused name beside f: film_v2.mp4, film_v3.mp4 ..."""
    n = 2
    while (g := f.with_name(f"{f.stem}_{mark}{n}{f.suffix}")).exists():
        n += 1
    return g


def _spare(f: Path, sha256: str | None) -> None:
    """Before a file is written again: when its content is not what the studio recorded, somebody may have edited it, so it is kept under another name."""
    if f.exists() and (not sha256 or media.fingerprint(f) != sha256):
        kept = f.with_name(f"{f.stem}_kept{f.suffix}")
        kept = _free(f, "kept") if kept.exists() else kept
        move(f, kept)
        print(f"  {show(f)} is not the file that the studio recorded. It is kept as {kept.name}")


def _render_to(proj: Path, quality: str, dest: Path, pre: dict, json_out=None, purpose="delivery") -> dict:
    """Render to a temporary name, validate, then move into place: a file in previews/ or exports/ is always complete."""
    tmp = TEMP / f"{proj.name}.{os.getpid()}.partial.mp4"
    tmp.unlink(missing_ok=True)
    log = log_file(f"render_{proj.name}")
    t0 = time.time()
    try:
        hf(["render", "-q", quality, "-f", str(pre["fps"]), "-o", tmp], cwd=proj, log=log)
        if purpose == "development" or dest.parent == PREVIEWS and purpose == "delivery":
            director.after_preview(proj)  # the whole film was drawn, whether it turns out valid or not
        r = media.validate(tmp, pre["width"], pre["height"], pre["fps"], expected=root_duration(proj), captions=proj, rules=mf.meta(proj).get("validation"),
                           no_audio=not re.search(r"<(?:audio|video)\b", (proj / "index.html").read_text(encoding="utf-8")))
        dest.parent.mkdir(parents=True, exist_ok=True)
        target = dest if r["pass"] else PREVIEWS / f"{dest.stem}_rejected.mp4"
        if not r["pass"] and target.exists():
            target = _free(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        move(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)
    r.update(file=show(target), purpose=purpose, render_seconds=round(time.time() - t0, 1))
    if json_out:
        write_json(json_out, r)
    print(f"  {show(target)}: {media.summary(r)}  ({r['render_seconds']:.0f} s)")
    for w in r["warnings"]:
        print(f"  Look at this: {w}")
    if not r["pass"]:
        raise StudioError(f"the video failed validation, so it was not put in {dest.parent.name}/ (kept as {show(target)}; log: {show(log)})")
    return r


def _measure_first(proj: Path, fp: str, anyway: bool) -> None:
    """Most defects can be measured in the scenes. Finding them there costs no drawing and no preview; the same measurement serves the preview."""
    director.begin(proj, fp)
    stops = quality_checks.problems(proj)
    if not stops:
        return
    director.note_open(proj, len(stops))
    if anyway:
        print(f"{len(stops)} open problem(s) are known; the preview is drawn all the same, because --draw-anyway asks for it")
        return
    quality_checks.report(proj)
    raise StudioError(f"no preview was drawn: {len(stops)} problem(s) can be seen without one, and it would have counted against the budget.\n"
                      f"       Fix all of them, then run the same command again. To see the scenes now:  studio look {proj.name}\n"
                      "       If the user wants the draft with these problems:  add --draw-anyway")


def render(proj: Path, name=None, preview_only=False, quality="delivery", overwrite=False, force=False, purpose="delivery", anyway=False) -> Path:
    """Preview -> quality gate -> accepted review -> final in exports/.
    purpose "development", "sample" or "test" renders in full quality without a review. Those files go to previews/, carry the purpose
    in their name and can never become the final of a production."""
    pre = mf.preset(proj)
    sync_scenes(proj)
    quality_checks.refresh(proj)
    name = name or proj.name
    if not re.fullmatch(r"[\w][\w .-]{0,79}", name):
        raise StudioError(f"export name {name!r}: use letters, digits, spaces, dots, hyphens and underscores")
    if not (proj / "assets" / "audio" / "mix.wav").exists() and "assets/audio/mix.wav" in (proj / "index.html").read_text(encoding="utf-8"):
        raise StudioError("assets/audio/mix.wav is missing: run `studio soundtrack` first (or `studio produce` for every step)")
    fp = _inputs(proj)
    preview = PREVIEWS / f"{proj.name}_preview.mp4"  # independent of the export name, so naming the export does not render it again
    approved = not preview_only and purpose == "delivery" and review.preview_file(proj) == preview and not review.preview_accepted(proj)
    if purpose != "delivery":
        return _unreviewed(proj, name, quality, pre, fp, purpose, force)
    if (force and not approved) or review.preview_file(proj) != preview:  # the reviewed file stays the one that was reviewed
        director.before_preview(proj)
        for w in review.requirements(proj):  # said before the slow part, not after it
            print(f"Before delivery: {w}")
        checked(proj, fp, force)
        _measure_first(proj, fp, anyway)
        print("preview: fast draft")
        _spare(preview, mf.load(proj)["build"].get("preview", {}).get("sha256"))
        with mf.Step(proj, "preview", fp) as step:
            _render_to(proj, "draft", preview, pre)
            step.made = {"file": preview.name, "sha256": media.fingerprint(preview)}
        m = mf.load(proj)
        for s in ("review", "qa", "delivered"):  # they were about an older film
            m["stages"][s] = {"status": "pending"}
        mf.save(proj, m)
        mf.set_stage(proj, "preview", "done", show(preview))
    else:
        _hit(proj, "preview")
        if mf.load(proj)["stages"]["preview"]["status"] != "done":  # it was changed for a while, and is the recorded file again
            mf.set_stage(proj, "preview", "done", show(preview))
    if stops := quality_checks.report(proj):
        director.note_open(proj, len(stops))
        if not preview_only:
            raise StudioError("no final render while these problems are open. Fix them, then run the same command again.")
    elif mf.load(proj)["stages"]["scenes"]["status"] != "done":
        mf.set_stage(proj, "scenes", "done", "no open problem found by the program", quality_checks.stage_inputs(proj, "scenes"))
    if preview_only:
        return preview
    open_points = review.unsettled(proj)
    if open_points and not name.endswith("_REVIEW-REQUIRED"):
        name = f"{name}_REVIEW-REQUIRED"  # nobody can take this file for a checked one
    if why := review.preview_accepted(proj):
        raise StudioError("the preview is ready, but nobody has accepted it yet, so there is no final render:\n" + "\n".join(f"       - {w}" for w in why)
                          + f"\n       Preview: {show(preview)}\n       When the review is accepted, run the same command again."
                          "\n       Only for trying things out:  add --dev  (goes to previews/, cannot be delivered)", 4)
    inputs, fp = fp, mf.digest(fp, quality, name)
    last, same = mf.load(proj)["build"].get("final", {}), None if force else review.final_file(proj)
    if same and last["fingerprint"] == fp:
        _hit(proj, "final", show(same))
        if mf.load(proj)["stages"]["final"]["status"] != "done":  # it was changed for a while, and is the recorded file again
            mf.set_stage(proj, "final", "done", show(same))
            mf.set_stage(proj, "validate", "done", "the recorded file is back")
        return same
    if why := review.broken(proj, "final"):
        print(f"{why}. It is left alone; the new export gets a name of its own")
    final = EXPORTS / f"{name}.mp4"
    if final.exists() and overwrite:
        _spare(final, last.get("sha256") if last.get("export") == final.name else None)
    elif final.exists():  # earlier exports are never replaced silently
        final = _free(final)
    made = {"export": final.name, "inputs": inputs, "quality": quality}
    if same and last.get("quality") == quality and same != final:
        print(f"final: {same.name} shows exactly these scenes in this quality, so it is copied instead of drawn again")
        with mf.Step(proj, "final", fp) as step:
            TEMP.mkdir(parents=True, exist_ok=True)
            part = TEMP / f"{proj.name}.{os.getpid()}.copy.mp4"
            shutil.copy2(same, part)
            move(part, final)
            step.made = {**made, "sha256": media.fingerprint(final)}
            r = media.validate(final, pre["width"], pre["height"], pre["fps"], expected=root_duration(proj), captions=proj, rules=mf.meta(proj).get("validation"))
    else:
        print(f"final: {quality} render" + (f", marked REVIEW-REQUIRED because {len(open_points)} critical point(s) are open" if open_points else ""))
        with mf.Step(proj, "final", fp) as step:
            r = _render_to(proj, quality, final, pre, proj / "production" / "validation.json")
            step.made = {**made, "sha256": media.fingerprint(final)}
    m = mf.load(proj)
    for s in ("qa", "delivered"):
        m["stages"][s] = {"status": "pending"}
    mf.save(proj, m)
    mf.set_stage(proj, "final", "done", show(final))
    mf.set_stage(proj, "validate", "done", media.summary(r))
    return final


def _unreviewed(proj, name, quality, pre, fp, purpose, force) -> Path:
    if force or not mf.fresh(proj, "preview", fp):  # the preview of the same scenes was made after a passed check
        checked(proj, fp, force)
    open_ones = quality_checks.report(proj)
    if open_ones and purpose == "sample":
        raise StudioError("a sample film must not have open problems.")
    out, key = PREVIEWS / f"{name}_{purpose}.mp4", mf.digest(fp, quality)
    sha = mf.load(proj)["build"].get(purpose, {}).get("sha256")
    if not force and mf.fresh(proj, purpose, key, out) and sha and media.fingerprint(out) == sha:
        _hit(proj, purpose, show(out))
        return out
    if purpose == "development":
        director.before_preview(proj)
    print(f"{purpose} render: {quality} quality, NOT reviewed" + (f", {len(open_ones)} open problem(s)" if open_ones else ""))
    _spare(out, sha)
    with mf.Step(proj, purpose, key) as step:
        _render_to(proj, quality, out, pre, proj / "production" / f"validation_{purpose}.json", purpose)
        step.made = {"sha256": media.fingerprint(out)}
    return out


def prepare(proj: Path, force=False) -> None:
    """Voice, plate and soundtrack; what is up to date is skipped, and so is what the film does not have."""
    spoken = director.narrated(proj)
    if spoken:
        voice(proj, force=force)
    else:
        without_voice(proj)
    sync_scenes(proj)
    if (proj / "blender" / "plate.py").exists():
        plate(proj, force=force)
    if spoken or "assets/audio/mix.wav" in (proj / "index.html").read_text(encoding="utf-8"):
        soundtrack(proj, force=force)
    else:
        print("soundtrack: skipped, index.html plays no sound")


def produce(proj: Path, name=None, preview_only=False, force=False, quality="delivery", purpose="delivery", anyway=False) -> Path:
    """Every mechanical step in order; anything already up to date is skipped."""
    stopped = mf.interrupted(proj)
    if stopped:
        print(f"The last run stopped during: {stopped}. Continuing from there.")
        events.log(proj, "recovery", stage=stopped)
    t0 = time.time()
    prepare(proj, force)
    out = render(proj, name, preview_only, quality, force=force, purpose=purpose, anyway=anyway)
    print(f"\nFinished in {time.time() - t0:.0f} s: {out}")
    return out


# ---------------------------------------------------------------- demos
def demos() -> dict:
    return {f.parent.name: json.loads(f.read_text(encoding="utf-8")) for f in sorted(EXAMPLES.glob("*/example.json"))}


def demo(name: str, preview_only=False) -> Path:
    known = demos()
    if name not in known:
        raise StudioError(f"unknown demo {name!r}. Demos: {', '.join(known)}")
    ex = known[name]
    if ex.get("needs"):
        for t in ex["needs"]:
            need(t)
    proj = new(f"demo-{name}", ex.get("format"), ex["template"], ex["prompt"], overlay=EXAMPLES / name)
    return produce(proj, f"demo-{name}", preview_only, purpose="delivery" if preview_only else "sample")
