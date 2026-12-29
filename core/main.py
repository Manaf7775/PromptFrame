"""PromptFrame command layer. Run `studio help` for the commands, `studio <command> -h` for options."""
from __future__ import annotations

import argparse
import json
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.dont_write_bytecode = True

from core import manifest as mf  # noqa: E402
from core import tools  # noqa: E402
from core.paths import ENGINES, ENVS, EXPORTS, LOGS, MODELS, PROJECTS, ROOT, TEMP, WORKSPACE, show  # noqa: E402
from core.tools import StudioError, need, run, tool  # noqa: E402

VERSION = "0.1.0-alpha"
QUIET = ("uninstall", "doctor", "status", "packs", "test", "capabilities", "budget", "events")  # commands that neither need the tools for long nor write media
HELP = """PromptFrame: from prompt to production.

Set up
  setup [--minimal|--standard|--full]   install what a profile needs (shows sizes and licences first)
  doctor [--hashes]                     check hardware, tools, models and disk space
  engines [install|remove <id>]         engines and extensions: what is installed, what is optional
  models [install|remove|verify <id>]   voices, speech recognition and image models
  packs [enable|disable <name>]         optional extra skills for Claude Code
  test [--unit|--functional]            automated tests of this installation
  update                                bring installed components to the versions this release pins
  uninstall [<id>|--all] [--dry-run]    remove downloaded tools and models; your files and videos stay

Direct a production (Claude Code runs these for you)
  capabilities [--json] [--probe]       what this computer can do: tools, models, kinds of film, what is missing
  plan <project> --kind K [...]         choose template, engine, skills, reviews and budget; creates the project
  next <project> [--done STAGE]         the next job as one card: what to read, write and check
  budget <project> [--extend "..."]     previews and repair rounds used; one more round if the user wants it
  events <project>                      what ran, how long it took and what was reused

Make videos
  demo <name>                           build a sample film: stickman, explainer, podcast, motion-graphics
  new <project> [--template T]          start a production
  status <project>                      stage table and the next stage
  stage <project> <stage> <status>      record a stage; "done" needs proof that its result exists
  produce <project> [--preview-only]    voice, 3D plate, soundtrack and render; repeats only what changed
  voice | plate | soundtrack | render <project>    one step
  validate <video>                      technical check of a finished file
  qa <project>                          text, sources, scene specification, waivers; writes production/QA.md
  review <project> [--packet]           sheets of real frames to look at before `stage review|qa done`; packet for an independent reviewer
  frames <video> <out.png>              contact sheet of real frames

Tools
  hf <args>        HyperFrames CLI            blender <script.py>   Blender in the background
  music | mix      audio tools                encode | concat | mux joining and encoding
  lipsync          mouth shapes from speech   image | comfy         local image generation
  manim | remotion optional engines           py <env> <script>     run a script in a studio environment
"""


# ---------------------------------------------------------------- doctor
def _ver(cmd) -> tuple[bool, str]:
    try:
        p = subprocess.run([str(c) for c in cmd], env=tools.node_env(), capture_output=True, text=True, timeout=90, encoding="utf-8",
                           errors="replace")
    except (OSError, subprocess.TimeoutExpired) as ex:
        return False, str(ex)[:90]
    lines = [ln.strip() for ln in (p.stdout + "\n" + p.stderr).splitlines() if ln.strip()]
    if p.returncode == 0 and "-c" in map(str, cmd) and p.stdout.strip():  # our own check prints its answer last, after library chatter
        return True, p.stdout.strip().splitlines()[-1].strip()[:80]
    return p.returncode == 0, (lines[0][:80] if lines else "")


def _probes() -> dict:
    return {
        "node": lambda: _ver([tool("node"), "--version"]),
        "ffmpeg": lambda: _ver([tool("ffmpeg"), "-hide_banner", "-version"]),
        "chrome": lambda: _ver([tool("chrome"), "--version"]),
        "hyperframes": lambda: _ver([tool("node"), tool("hyperframes"), "--version"]),
        "media-env": lambda: _ver([tool("media_python"), "-c", "import kokoro_onnx,soundfile,scipy,PIL;print('imports ok')"]),
        "whisper": lambda: _ver([tool("whisper"), "--help"]),
        "blender": lambda: _ver([tool("blender"), "--version"]),
        "rhubarb": lambda: _ver([tool("rhubarb"), "--version"]),
        "piper-env": lambda: _ver([tool("piper"), "--help"]),
        "vision-env": lambda: _ver([tool("vision_python"), "-c", "import cv2,scenedetect,skimage;print('imports ok')"]),
        "comfyui": lambda: _ver([tool("comfy_python"), "-s", "-c", "import torch;print('torch',torch.__version__,'gpu',torch.cuda.is_available())"]),
        "manim": lambda: _ver([tool("manim_python"), "-c", "import manim;print('manim',manim.__version__)"]),
        "remotion": lambda: _ver([tool("node"), tool("remotion"), "versions"]),
    }


def cmd_doctor(a, _):
    from installer import catalog, hardware, setup
    hw, state = hardware.detect(WORKSPACE), tools.load_state()
    print(f"PromptFrame {VERSION}   workspace: {WORKSPACE}\n")
    print(f"  {hw['os']} · {hw['cpu']} · {hw['ram_gb']} GB RAM")
    print("  GPU: " + ("; ".join(f"{g['name']} ({g['vram_gb']} GB)" for g in hw["gpus"]) or "none found (not needed for Minimal)"))
    tests = _probes()
    prof = state.get("profile")
    wanted = set(catalog.in_profile(prof)) if prof else set()
    todo = [i for i in catalog.components() if i in wanted or i in state["components"] or i in state.get("reuse", {})]
    if not todo:
        raise StudioError("nothing is installed yet. Start with:  studio setup --minimal", 3)
    from concurrent.futures import ThreadPoolExecutor

    def one(i):
        here = i in state.get("reuse", {}) or setup.installed(i, state)
        if not here:
            old = state["components"].get(i)
            return i, "OLD" if old and old["version"] != catalog.components()[i]["version"] else "MISSING", ""
        ok, note = tests[i]() if i in tests else (True, "installed")
        return i, "OK" if ok else "ERROR", note + (" (reused from this PC)" if i in state.get("reuse", {}) else "")
    with ThreadPoolExecutor(6) as ex:
        rows = list(ex.map(one, todo))
    if a.hashes:
        bad = dict(setup.verify_models())
        rows = [(i, "DAMAGED" if bad.get(i) == "damaged" else s, "SHA-256 verified" if bad.get(i) == "ok" else n) for i, s, n in rows]
    print(f"\n  Profile: {prof or 'none'}")
    for i, s, n in rows:
        print(f"  {s:<8} {catalog.components()[i]['title'][:44]:<46} {n}")
    low = hw["free_gb"] < 5
    print(f"  {'LOW' if low else 'OK':<8} {'Free disk space':<46} {hw['free_gb']} GB")
    broken = [i for i, s, _ in rows if s != "OK"]
    from core import capabilities
    capabilities.remember({i: s == "OK" for i, s, _ in rows if i in tests and s in ("OK", "ERROR") and i not in state.get("reuse", {})})
    if broken:
        print("\nTo repair:  studio update" + (f"   (or: studio models install {' '.join(broken)})" if a.hashes else ""))
        sys.exit(1)
    print("\nEverything in this profile works." if prof else "\nInstalled components work.")


# ---------------------------------------------------------------- setup and components
def cmd_setup(a, _):
    from installer import setup
    chosen = [p for p in ("minimal", "standard", "full") if getattr(a, p)]
    if len(chosen) > 1:
        raise StudioError("choose one profile", 2)
    _known(a.add)
    setup.setup(chosen[0] if chosen else None, a.add, a.yes, a.accept_large, a.reuse, a.dry_run, a.gpu, a.keep_downloads)


def _known(ids):
    from installer import catalog
    bad = [i for i in ids if i not in catalog.components()]
    if bad:
        raise StudioError(f"unknown component: {', '.join(bad)}. Known: {', '.join(catalog.components())}")


def _components(a, models: bool):
    from installer import catalog, setup
    if a.action == "install":
        _known(a.ids)
        if not a.ids:
            raise StudioError("name at least one component", 2)
        state = tools.load_state()
        damaged = [i for i, s in setup.verify_models(a.ids) if s != "ok"] if models else []
        for i in damaged:
            state["components"].pop(i, None)
        if damaged:
            tools.write_json(tools.STATE, state)
        return setup.setup(None, a.ids, a.yes, a.accept_large)
    if a.action == "remove":
        if not a.ids:
            raise StudioError("name at least one component", 2)
        return setup.uninstall(a.ids, False, a.yes, a.dry_run)
    if a.action == "verify":
        res = setup.verify_models(a.ids)
        for i, s in res:
            print(f"  {s:<8} {i}")
        if not res:
            print("No models installed.")
        if bad := [i for i, s in res if s != "ok"]:
            print(f"\nRepair with:  studio models install {' '.join(bad)}")
        sys.exit(1 if any(s != "ok" for _, s in res) else 0)
    st = tools.load_state()
    print(f"  {'Status':<15}{'Id':<21}{'What it is':<46}{'Profile':<10} Licence")
    for i, c in catalog.components().items():
        if bool(c.get("model")) != models:
            continue
        s = "reused" if i in st.get("reuse", {}) else "installed" if setup.installed(i, st) else "not installed"
        print(f"  {s:<15}{i:<21}{c['title'][:44]:<46}{c['profile'] or 'optional':<10} {c['licence']}")
    print(f"\nInstall one:  studio {'models' if models else 'engines'} install <id>")


def cmd_engines(a, _):
    _components(a, False)


def cmd_models(a, _):
    _components(a, True)


def cmd_update(a, _):
    from installer import setup
    st = tools.load_state()
    if not st["components"]:
        raise StudioError("nothing is installed yet. Start with:  studio setup --minimal", 3)
    prof = st.get("profile")
    ids = [i for i in st["components"] if i in __import__("installer.catalog", fromlist=["x"]).components()]
    print("Update brings the installed components to the versions pinned in installer/components.json.\n"
          "To get a newer PromptFrame first, run:  git pull\n")
    setup.setup(prof, ids, a.yes, a.accept_large)


def cmd_uninstall(a, _):
    from installer import setup
    if not a.ids and not a.all:
        raise StudioError("name a component, or use --all to remove every downloaded tool and model", 2)
    setup.uninstall(a.ids, a.all, a.yes, a.dry_run, a.legacy)


def cmd_packs(a, _):
    """Copy an optional skill pack into .claude/skills (or remove the copies again)."""
    base, dest = ROOT / "packs", ROOT / ".claude" / "skills"
    packs = {p.name: sorted(s.parent.name for s in p.glob("*/SKILL.md")) for p in sorted(base.iterdir()) if p.is_dir()}
    if a.action == "list":
        for n, sk in packs.items():
            on = sum((dest / s / ".pack").exists() for s in sk)
            print(f"  {n:<16} {'enabled' if sk and on == len(sk) else 'off':<9} {len(sk)} skills: {', '.join(sk)}")
        return
    if a.name not in packs:
        raise StudioError(f"unknown pack; available: {', '.join(packs)}")
    for s in packs[a.name]:
        t = dest / s
        if a.action == "enable":
            if t.exists() and not (t / ".pack").exists():
                print(f"  skipped {s}: a skill with this name already exists")
                continue
            shutil.copytree(base / a.name / s, t, dirs_exist_ok=True)
            (t / ".pack").write_text(a.name, encoding="utf-8")
        elif (t / ".pack").exists():
            src = base / a.name / s
            mine = [f for f in t.rglob("*") if f.is_file() and f.name != ".pack"
                    and not ((o := src / f.relative_to(t)).is_file() and o.read_bytes() == f.read_bytes())]
            if mine:
                print(f"  kept {s}: you added or changed {', '.join(f.name for f in mine[:5])}")
                continue
            shutil.rmtree(t)
    print(f"Pack {a.name} {a.action}d (local copies in .claude/skills; do not commit them). Restart Claude Code to see the change.")


def cmd_test(a, rest):
    cmd = [sys.executable, "-X", "utf8", "-s", ROOT / "tests" / "run.py", *rest]
    sys.exit(run(cmd, check=False).returncode)


# ---------------------------------------------------------------- production
def cmd_new(a, _):
    from core import pipeline
    pipeline.new(a.project, a.format, a.template, a.prompt or "")


def cmd_capabilities(a, _):
    from core import capabilities
    if a.probe:
        from concurrent.futures import ThreadPoolExecutor
        comps = capabilities.components()
        tests = {i: t for i, t in _probes().items() if comps[i]["state"] in (*capabilities.READY, "broken")}
        with ThreadPoolExecutor(6) as ex:
            capabilities.remember(dict(zip(tests, ex.map(lambda t: t()[0], tests.values()))))
    r = capabilities.report(a.lang)
    print(json.dumps(r, indent=1, ensure_ascii=False) if a.json else capabilities.show(r))


def cmd_plan(a, _):
    from core import director
    def ls(v):
        return [x.strip() for y in v for x in y.split(",") if x.strip()]
    given = {"kinds": ls(a.kind), "platform": a.platform, "format": a.format, "seconds": a.seconds, "lang": a.lang, "style": a.style, "needs": ls(a.need), "optional": ls(a.optional), "without": ls(a.without),
             "risk": a.risk, "template": a.template, "budget": a.budget, "accept_fallback": ls(a.accept_fallback)}
    p = director.plan(a.project, given, a.prompt or "", a.dry_run, a.revise or "", a.lower_risk or "", a.early_review or "")
    print(json.dumps(p, indent=1, ensure_ascii=False) if a.json else director.show_plan(p, a.project))
    if p["status"] != "ready":
        print("\nNothing was created or installed. " + ("Ask the user, install or accept the substitute, then run the same command again." if p["status"] == "ask" else "Change the request, then run the command again."), file=sys.stderr)
        sys.exit(3 if p["status"] == "ask" else 2)
    if not a.json and not a.dry_run:
        print(f"Next: studio next {a.project}")


def cmd_next(a, _):
    from core import director, quality
    proj = mf.project(a.project)
    note = quality.record_done(proj, a.done, a.note or "") if a.done else ""
    print(json.dumps({**({"recorded": note} if note else {}), **director.next_job(proj)}, indent=1, ensure_ascii=False))


def cmd_budget(a, _):
    from core import director
    proj = mf.project(a.project)
    b = director.extend(proj, a.extend) if a.extend else director.budget(proj)
    print(json.dumps(b, indent=1) if b else "This project has no plan, so nothing is counted or limited.")


def cmd_events(a, _):
    from core import events
    print(json.dumps(events.summary(mf.project(a.project)), indent=1))


def cmd_status(a, _):
    if not a.project:
        rows = sorted((p for p in PROJECTS.glob("*/production/manifest.json")), key=lambda p: -p.stat().st_mtime)
        from core import review
        for p in rows:
            m = mf.load(p.parents[1])
            step = mf.next_stage(m)
            why = None if step else review.broken(p.parents[1], "final", m)
            print(f"  {p.parents[1].name:<34} next: {step or ('delivered' if not why else 'not finished any more: ' + why)}")
        if not rows:
            print("No projects yet.")
        return
    proj = mf.project(a.project)
    from core import quality
    quality.refresh(proj)
    m = mf.load(proj)
    for s in mf.STAGES:
        st = m["stages"][s]
        print(f"  {s:<11} {st['status']:<8} {st.get('at', ''):<20} {st.get('note', '')}")
    print(f"Project: {proj}\nFiles:   {proj.parent.parent / 'previews'} and {proj.parent.parent / 'exports'}")
    if mf.interrupted(proj):
        print(f"Interrupted during: {mf.interrupted(proj)}. Continue with:  studio produce {proj.name}")
    from core import director
    if b := director.budget(proj):
        print(f"Budget:  {b['profile']}, {b['previews']['used']} of {b['previews']['of']} previews, {b['repair_rounds']['used']} of {b['repair_rounds']['of']} repair rounds")
    print(f"Next stage: {mf.next_stage(m) or 'none, delivered'}")
    if m["build"].get("preview") or m["build"].get("final"):
        from core import review
        try:
            d = review.delivery(proj)
            f = proj / "production" / "delivery.json"
            if f.exists() and json.loads(f.read_text(encoding="utf-8")).get("label") != d["label"]:
                review.write_report(proj, quality.findings(proj))  # what the records say is what is shown here
            print(f"State: {d['label']}: {d['meaning']}" + (f" ({d['why']})" if d["why"] else ""))
        except StudioError as ex:
            print(f"State: unknown: {ex.msg}")


def cmd_stage(a, _):
    from core import quality
    quality.set_stage(mf.project(a.project), a.name, a.status, " ".join(a.note))
    print(f"{a.name}: {a.status}")


def cmd_qa(a, _):
    from core import quality
    proj = mf.project(a.project)
    stop = quality.report(proj, quiet=a.json)
    if a.json:
        from core import review
        found = quality.findings(proj)
        print(json.dumps({"stop": stop, "judge": [p for p in found if p["level"] == "judge"], "risk": quality.risk(proj)[0], "reviews": review.state(proj),
                          "waivers": len(quality.waivers(proj)[0]), "report": show(proj / "production" / "QA.md")}, indent=1, ensure_ascii=False))
    sys.exit(1 if stop else 0)


def cmd_review(a, _):
    from core import review
    proj = mf.project(a.project)
    review.claims_packet(proj) if a.claims else review.packet(proj, a.preview) if a.packet else review.review(proj, a.preview, a.all)


def cmd_look(a, _):
    from core import look
    look.look(mf.project(a.project), a.scene, a.all)


def cmd_voice(a, _):
    from core import pipeline
    from core import director
    proj = mf.project(a.project)
    if (p := director.load(proj)) and "narration" not in p["capabilities"]:
        raise StudioError(f'the plan of {proj.name} has no narration, so there is no voice to make. If the user wants one:  studio plan {proj.name} --need narration --revise "<their words>"')
    pipeline.voice(proj, a.lang, a.engine, a.voice, a.speed, a.style, not a.no_fit, force=True)


def cmd_plate(a, _):
    from core import pipeline
    pipeline.plate(mf.project(a.project), a.engine, a.scale, a.seconds, a.force)


def cmd_soundtrack(a, _):
    from core import pipeline
    pipeline.soundtrack(mf.project(a.project), a.style, a.bpm, a.sfx, a.hits, a.risers, a.music_db, a.target, a.seed, a.no_voice, a.music, force=True)


def cmd_render(a, _):
    from core import pipeline
    pipeline.render(mf.project(a.project), a.name, a.preview_only, a.quality, a.overwrite, a.force, "development" if a.dev else "delivery", a.draw_anyway)


def cmd_produce(a, _):
    from core import pipeline
    pipeline.produce(mf.project(a.project), a.name, a.preview_only, a.force, a.quality, "development" if a.dev else "delivery", a.draw_anyway)


def cmd_demo(a, _):
    from core import pipeline
    if not a.name:
        for n, d in pipeline.demos().items():
            print(f"  {n:<17} {d['title']}  (profile: {d['profile']})")
        return
    pipeline.demo(a.name, a.preview_only)


def cmd_validate(a, _):
    from core import media
    r = media.validate(Path(a.video), a.width, a.height, a.fps, a.min_duration, a.json, a.no_audio)
    print(json.dumps(r, indent=2))
    sys.exit(0 if r["pass"] else 1)


def cmd_frames(a, _):
    from core import media
    media.contact_sheet(Path(a.video), Path(a.out), a.every, a.cols, a.height)
    print(a.out)


# ---------------------------------------------------------------- single tools
def cmd_hf(a, rest):
    cwd = mf.project(a.project) if a.project else Path.cwd()
    if [r for r in rest if r != "--allow-online"][:1] != ["check"]:
        sys.exit(tools.hf(rest, cwd=cwd, check=False).returncode)
    if (cwd / "index.html").exists() and (cwd / "production").is_dir():
        from core import quality
        if lacking := quality.missing_files(cwd):  # the check would report errors that are none
            raise StudioError(f"too early for the scene check: {', '.join(lacking[:4])} do(es) not exist yet. Run:  studio produce {cwd.name} --preview-only   (it makes them and then checks)")
    p = tools.hf(rest, cwd=cwd, check=False, capture=True)  # leave out hundreds of progress lines
    out = [ln for ln in p.stdout.splitlines() if not ln.startswith("[hyperframes] check:")]
    if len(out) > 60 and "--json" not in rest:
        log = tools.log_file("hf_check")
        log.write_text("\n".join(out), encoding="utf-8")
        out = [*out[:45], f"  … {len(out) - 55} more lines in {show(log)}", *out[-10:]]
    print("\n".join(out))
    sys.exit(p.returncode)


def cmd_blender(a, rest):
    rest = rest[1:] if rest[:1] == ["--"] else rest
    cmd = [need("blender"), "-b", *([] if a.no_factory else ["--factory-startup"]), *([a.blend] if a.blend else []),
           "--python-exit-code", "1", "-P", a.script, "--", *rest]
    sys.exit(run(cmd, check=False).returncode)


def cmd_encode(a, _):
    from core import media
    media.encode(a.pattern, a.out, a.fps, a.crf, a.start, a.alpha or "")
    print(a.out)


def cmd_concat(a, _):
    from core import media
    media.concat(a.out, a.inputs, a.width, a.height, a.fps)
    print(a.out)


def cmd_mux(a, _):
    from core import media
    media.mux(a.video, a.audio, a.out)
    print(a.out)


def cmd_lipsync(a, _):
    from core import pipeline
    print(json.dumps({"out": a.out, "cues": pipeline.lipsync(Path(a.wav), Path(a.out), a.dialog, a.lang)}))


def _script_cmd(env_key, script):
    def f(_a, rest):
        sys.exit(run([need(env_key), ROOT / script, *rest], check=False).returncode)
    return f


def cmd_py(a, rest):
    exe = {"media": "media_python", "vision": "vision_python", "manim": "manim_python"}[a.env]
    script = Path(a.script)
    script = script if script.exists() else ROOT / a.script
    sys.exit(run([need(exe), script, *rest], check=False).returncode)


def cmd_manim(a, _):
    out = Path(a.media_dir).resolve() if a.media_dir else WORKSPACE / "renders" / "manim"
    run([need("manim_python"), "-m", "manim", "render", f"-q{a.quality}", "--fps", a.fps, "--media_dir", out,
         *(["-r", a.resolution] if a.resolution else []), Path(a.file).resolve(), a.scene], cwd=TEMP)
    print(f"media dir: {out}")


def cmd_remotion(a, _):
    """Sources live in engines/remotion/src; they are copied next to node_modules in the workspace for the render."""
    cli, eng = need("remotion"), ENGINES / "remotion"
    src = Path(a.src).resolve() if a.src else ROOT / "engines" / "remotion" / "src"
    shutil.copytree(src, eng / "src", dirs_exist_ok=True)
    for f in ("tsconfig.json", "remotion.config.ts"):
        shutil.copy2(ROOT / "engines" / "remotion" / f, eng / f)
    run([need("node"), cli, "render", "src/index.ts", a.comp, Path(a.out).resolve(), "--browser-executable", need("chrome"),
         *(["--props", a.props] if a.props else [])], cwd=eng, environ=tools.node_env())


def _port_open(port=8188):
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def cmd_comfy(a, _):
    pid_file = TEMP / "comfyui.pid"
    if a.action == "status":
        print("ComfyUI: running on 127.0.0.1:8188" if _port_open() else "ComfyUI: stopped")
    elif a.action == "start":
        exe = need("comfy_python")
        if _port_open():
            raise StudioError("port 8188 is already in use, probably by another ComfyUI. Close it, then run this again.")
        variant = tools.load_state()["components"].get("comfyui", {}).get("variant", "")
        from installer import hardware
        cpu = a.cpu or hardware.detect(WORKSPACE)["image_variant"] == "cpu"
        LOGS.mkdir(parents=True, exist_ok=True)
        log = LOGS / "comfyui.log"
        args = [exe, "-s", "ComfyUI/main.py", "--listen", "127.0.0.1", "--port", "8188", "--disable-auto-launch", "--extra-model-paths-config",
                str(WORKSPACE / "config" / "comfyui_model_paths.yaml"), "--output-directory", str(WORKSPACE / "cache" / "comfyui-output"),
                "--temp-directory", str(TEMP / "comfyui"), *(["--cpu"] if cpu else [])]
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        print(f"Starting ComfyUI ({'CPU, slow' if cpu else variant}) …", flush=True)
        with open(log, "w", encoding="utf-8") as lf:
            p = subprocess.Popen(args, cwd=ENGINES / "comfyui", env=tools.env(), stdin=subprocess.DEVNULL, stdout=lf, stderr=subprocess.STDOUT,
                                 creationflags=flags)
        pid_file.write_text(str(p.pid))
        t0 = time.time()
        while not _port_open():
            if p.poll() is not None or time.time() - t0 > 300:
                pid_file.unlink(missing_ok=True)
                raise StudioError(f"ComfyUI did not start (log: {show(log)})")
            time.sleep(2)
        print(f"ComfyUI runs on http://127.0.0.1:8188 ({time.time() - t0:.0f} s). Stop it with:  studio comfy stop")
    elif not pid_file.exists():
        print("ComfyUI was not started by the studio; nothing to stop.")
    else:
        pid = int(pid_file.read_text())
        if mf._alive(pid):
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
        pid_file.unlink()
        print("ComfyUI stopped.")


def cmd_image(a, rest):
    if not _port_open():
        raise StudioError("ComfyUI is not running. Start it with `studio comfy start`, and stop it afterwards.")
    sys.exit(run([sys.executable, ROOT / "integrations" / "image" / "comfy_generate.py", *rest], check=False).returncode)


# ---------------------------------------------------------------- arguments
def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="studio", add_help=False)
    sp = ap.add_subparsers(dest="cmd", metavar="command")

    def cmd(name, fn, own_help=True, **kw):
        p = sp.add_parser(name, add_help=own_help, **kw)
        p.set_defaults(fn=fn, strict=own_help)
        return p

    def consent(p):
        p.add_argument("--yes", action="store_true", help="accept the shown plan and licences without asking")
        p.add_argument("--accept-large", action="store_true", help="also accept downloads above 1 GB")

    p = cmd("setup", cmd_setup)
    for k, h in (("minimal", "motion graphics, stickman, explainers, narration, captions"), ("standard", "Minimal + Blender, lip sync, German voice, analysis"),
                 ("full", "experimental: Standard + local image generation")):
        p.add_argument(f"--{k}", action="store_true", help=h)
    p.add_argument("--add", action="append", default=[], metavar="ID", help="also install an optional component (see `studio engines`)")
    p.add_argument("--workspace", metavar="DIR", help="where tools, models and videos go (default: workspace/ in this folder)")
    p.add_argument("--reuse", action="store_true", help="use a compatible Node.js or FFmpeg that is already installed")
    p.add_argument("--gpu", choices=["auto", "amd", "nvidia", "intel", "cpu"], default="auto", help="ComfyUI build to install")
    p.add_argument("--dry-run", action="store_true", help="show the plan only")
    p.add_argument("--keep-downloads", action="store_true", help="keep the downloaded archives")
    consent(p)
    p = cmd("doctor", cmd_doctor)
    p.add_argument("--hashes", action="store_true", help="also verify the SHA-256 of every model file")
    for n, fn in (("engines", cmd_engines), ("models", cmd_models)):
        p = cmd(n, fn)
        p.add_argument("action", nargs="?", default="list", choices=["list", "install", "remove", *(["verify"] if n == "models" else [])])
        p.add_argument("ids", nargs="*")
        p.add_argument("--dry-run", action="store_true", help="with remove: show what would be deleted")
        consent(p)
    p = cmd("packs", cmd_packs)
    p.add_argument("action", nargs="?", default="list", choices=["list", "enable", "disable"])
    p.add_argument("name", nargs="?")
    consent(cmd("update", cmd_update))
    p = cmd("uninstall", cmd_uninstall)
    p.add_argument("ids", nargs="*")
    p.add_argument("--all", action="store_true", help="every downloaded tool and model")
    p.add_argument("--dry-run", action="store_true", help="show what would be deleted and what stays")
    p.add_argument("--legacy", action="store_true", help="also move the folders of components without an ownership record to kept/; deletes nothing there")
    p.add_argument("--yes", action="store_true", help="delete without asking")
    cmd("test", cmd_test, own_help=False)

    p = cmd("new", cmd_new)
    p.add_argument("project")
    p.add_argument("--template")
    p.add_argument("--format", choices=["vertical", "youtube", "square", "cinema4k"])
    p.add_argument("--prompt")
    p = cmd("capabilities", cmd_capabilities)
    p.add_argument("--json", action="store_true")
    p.add_argument("--lang", default="en", help="language of the narration")
    p.add_argument("--probe", action="store_true", help="start every installed tool once and remember whether it answers")
    p = cmd("plan", cmd_plan)
    p.add_argument("project")
    p.add_argument("--prompt", help="the words of the user")
    p.add_argument("--kind", action="append", default=[], help="educational, story, interactive, podcast, product, motion-graphics, footage, general; several are possible")
    p.add_argument("--platform", help="reels, tiktok, shorts, youtube, feed, cinema, presentation")
    p.add_argument("--format", help="vertical, youtube, square, cinema4k")
    p.add_argument("--seconds", type=int, default=0)
    p.add_argument("--lang", help="language of the narration, for example de")
    p.add_argument("--style", help="creative style in a few words")
    p.add_argument("--risk", help="creative, factual or technical; the studio may raise it")
    p.add_argument("--need", action="append", default=[], help="a capability the film must have, for example diagrams, images, maths, product-3d")
    p.add_argument("--optional", action="append", default=[], help="a capability that may be left out")
    p.add_argument("--without", action="append", default=[], help="a capability the user does not want, for example narration")
    p.add_argument("--template")
    p.add_argument("--budget", help="fast, standard or high")
    p.add_argument("--accept-fallback", action="append", default=[], metavar="CAPABILITY", help="the user accepts the substitute that the plan described")
    p.add_argument("--revise", help="what the user wants changed in an existing film; starts a new budget")
    p.add_argument("--early-review", metavar="ANSWER", help='"yes", or "no <what the user said>": check the claims before the animation')
    p.add_argument("--lower-risk", metavar="WHY", help="needed when a changed plan would lower the risk")
    p.add_argument("--dry-run", action="store_true", help="show the plan, create nothing")
    p.add_argument("--json", action="store_true")
    p = cmd("next", cmd_next)
    p.add_argument("project")
    p.add_argument("--done", metavar="STAGE", choices=mf.STAGES, help="first record this stage as done")
    p.add_argument("--note")
    p = cmd("budget", cmd_budget)
    p.add_argument("project")
    p.add_argument("--extend", metavar="WORDS", help="one more preview and repair round, with what the user said")
    cmd("events", cmd_events).add_argument("project")
    cmd("status", cmd_status).add_argument("project", nargs="?")
    p = cmd("stage", cmd_stage)
    p.add_argument("project")
    p.add_argument("name", choices=mf.STAGES)
    p.add_argument("status", choices=["pending", "done", "skipped", "failed"])
    p.add_argument("note", nargs="*")
    p = cmd("qa", cmd_qa)
    p.add_argument("project")
    p.add_argument("--json", action="store_true", help="the findings as JSON")
    p = cmd("review", cmd_review)
    p.add_argument("project")
    p.add_argument("--preview", action="store_true", help="the preview, although a final video exists")
    p.add_argument("--all", action="store_true", help="all frames, also of scenes that did not change since the accepted review")
    p.add_argument("--packet", action="store_true", help="write the folder for an independent reviewer")
    p.add_argument("--claims", action="store_true", help="before the animation: script, evidence and specification for somebody who did not write them")
    p = cmd("look", cmd_look)
    p.add_argument("project")
    p.add_argument("--scene", action="append", default=[], help="only this scene; may be repeated")
    p.add_argument("--all", action="store_true", help="photograph unchanged scenes again")
    p = cmd("voice", cmd_voice)
    p.add_argument("project")
    p.add_argument("--lang")
    p.add_argument("--engine", choices=["auto", "kokoro", "piper"])
    p.add_argument("--voice")
    p.add_argument("--speed")
    p.add_argument("--style", choices=["bold", "pop", "box", "clean", "ink", "panel"], help="caption style")
    p.add_argument("--no-fit", action="store_true", help="do not retime the scenes to the narration")
    p = cmd("plate", cmd_plate)
    p.add_argument("project")
    p.add_argument("--engine", choices=["EEVEE", "CYCLES"])
    p.add_argument("--scale", type=float)
    p.add_argument("--seconds", type=float, default=0.0, help="only the first N seconds")
    p.add_argument("--force", action="store_true")
    p = cmd("soundtrack", cmd_soundtrack)
    p.add_argument("project")
    p.add_argument("--style", default="", choices=["", "cinematic", "energetic", "calm", "tech"])
    for k in ("bpm", "hits", "risers", "music-db"):
        p.add_argument(f"--{k}", default="")
    p.add_argument("--music", default="", help="your own licensed music file instead of the generated bed")
    p.add_argument("--sfx", action="append", default=[], help="NAME_OR_FILE@SECONDS[:GAIN_DB], for example whoosh@2.4:-6")
    p.add_argument("--target", default="-14")
    p.add_argument("--seed", default="7")
    p.add_argument("--no-voice", action="store_true")
    for n, fn in (("render", cmd_render), ("produce", cmd_produce)):
        p = cmd(n, fn)
        p.add_argument("project")
        p.add_argument("--name", help="file name in exports/ (default: the project name)")
        p.add_argument("--preview-only", action="store_true")
        p.add_argument("--quality", default="delivery", choices=["draft", "looks", "delivery"])
        p.add_argument("--force", action="store_true", help="repeat steps that are up to date")
        p.add_argument("--dev", action="store_true", help="full quality without a review, for trying things out; goes to previews/ and cannot be delivered")
        p.add_argument("--draw-anyway", action="store_true", help="draw the preview although problems were measured; it counts in the budget")
        if n == "render":
            p.add_argument("--overwrite", action="store_true", help="replace an earlier export with the same name")
    p = cmd("demo", cmd_demo)
    p.add_argument("name", nargs="?")
    p.add_argument("--preview-only", action="store_true")
    p = cmd("validate", cmd_validate)
    p.add_argument("video")
    p.add_argument("--json")
    p.add_argument("--min-duration", type=float, default=0.5)
    p.add_argument("--no-audio", action="store_true", help="silent intermediate clip")
    for k in ("width", "height", "fps"):
        p.add_argument(f"--{k}", type=int, default=0)
    p = cmd("frames", cmd_frames)
    p.add_argument("video")
    p.add_argument("out")
    p.add_argument("--every", type=float, default=1.0)
    p.add_argument("--cols", type=int, default=6)
    p.add_argument("--height", type=int, default=480)

    cmd("hf", cmd_hf, own_help=False).add_argument("--project")
    p = cmd("blender", cmd_blender, own_help=False)
    p.add_argument("script")
    p.add_argument("--blend")
    p.add_argument("--no-factory", action="store_true")
    p = cmd("encode", cmd_encode)
    p.add_argument("pattern")
    p.add_argument("out")
    for k, d in (("fps", "30"), ("crf", "16"), ("start", "1")):
        p.add_argument(f"--{k}", default=d)
    p.add_argument("--alpha", choices=["webm", "prores"])
    p = cmd("concat", cmd_concat)
    p.add_argument("out")
    p.add_argument("inputs", nargs="+")
    for k, d in (("width", 1080), ("height", 1920), ("fps", 30)):
        p.add_argument(f"--{k}", type=int, default=d)
    p = cmd("mux", cmd_mux)
    for k in ("video", "audio", "out"):
        p.add_argument(k)
    p = cmd("lipsync", cmd_lipsync)
    p.add_argument("wav")
    p.add_argument("out")
    p.add_argument("--dialog")
    p.add_argument("--lang", default="en")
    cmd("music", _script_cmd("media_python", "integrations/audio/make_music.py"), own_help=False)
    cmd("mix", _script_cmd("media_python", "integrations/audio/mix_audio.py"), own_help=False)
    cmd("thumbnail", _script_cmd("media_python", "integrations/vision/make_thumbnail.py"), own_help=False)
    cmd("analyze", _script_cmd("vision_python", "integrations/vision/analyze_video.py"), own_help=False)
    cmd("image", cmd_image, own_help=False)
    p = cmd("comfy", cmd_comfy)
    p.add_argument("action", choices=["start", "stop", "status"])
    p.add_argument("--cpu", action="store_true")
    p = cmd("py", cmd_py, own_help=False)
    p.add_argument("env", choices=["media", "vision", "manim"])
    p.add_argument("script")
    p = cmd("manim", cmd_manim)
    p.add_argument("file")
    p.add_argument("scene")
    p.add_argument("--quality", default="h", choices=["l", "m", "h", "p", "k"])
    p.add_argument("--fps", default="30")
    p.add_argument("--resolution", help="W,H for example 1080,1920")
    p.add_argument("--media-dir")
    p = cmd("remotion", cmd_remotion)
    p.add_argument("comp")
    p.add_argument("out")
    p.add_argument("--src", help="folder with index.ts (default: engines/remotion/src)")
    p.add_argument("--props")
    return ap


def main() -> None:
    if len(sys.argv) < 2 or sys.argv[1] in ("help", "-h", "--help"):
        print(HELP)
        return
    if sys.argv[1] in ("version", "--version"):
        print(f"PromptFrame {VERSION}")
        return
    if sys.argv[1] not in QUIET and "--dry-run" not in sys.argv and "remove" not in sys.argv[2:3]:
        from core import locks
        try:
            locks.working(WORKSPACE, sys.argv[1])
        except BlockingIOError as ex:
            raise StudioError(f"{ex}. Wait for it to finish.")
    if sys.argv[1] != "comfy":  # the ComfyUI server is meant to keep running after `studio comfy start`
        tools.tie_children()
    ap = parser()
    a, rest = ap.parse_known_args()
    if rest and a.strict:
        ap.error(f"unrecognized arguments: {' '.join(rest)}")
    t0, code = time.time(), 0
    try:
        a.fn(a, rest)
    except SystemExit as ex:
        code = ex.code if isinstance(ex.code, int) else int(bool(ex.code))
        raise
    except KeyboardInterrupt:
        print("\nStopped. Run the same command again to continue.", file=sys.stderr)
        code = 130
        sys.exit(130)
    finally:
        if getattr(a, "project", None) and (PROJECTS / a.project / "production").is_dir():
            from core import events
            events.log(PROJECTS / a.project, "command", command=a.cmd, seconds=time.time() - t0, exit=code)


if __name__ == "__main__":
    main()
