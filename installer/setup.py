"""The guided installer behind `studio setup`, `models`, `engines`, `update` and `uninstall`.

Everything goes into the workspace folder. No admin rights, no PATH or registry changes, nothing paid, nothing signed in.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import uuid
import zipfile
from pathlib import Path

from core import locks, tools
from core.manifest import now
from core.paths import CACHE, DOWNLOADS, ENVS, LOCAL, LOGS, ROOT, STATE, TEMP, TOOLS, WORKSPACE
from core.tools import StudioError, load_state, write_json
from installer import catalog, hardware, ownership
from installer.download import DownloadError, fetch_all, human

MARGIN = 2 * 10**9  # working space for projects and temporary files
UV = {"kind": "archive", "dest": "tools/uv", "check": "uv.exe"}  # fetched by bootstrap.cmd, not part of the catalogue


def installed(cid: str, state=None) -> bool:
    c = catalog.components()[cid]
    rec = (state or load_state())["components"].get(cid)
    if not rec or rec.get("version") != c["version"]:
        return False
    if c["kind"] == "files":
        return all((WORKSPACE / f["dest"]).exists() for f in c["files"])
    dest = WORKSPACE / c["dest"]
    return dest.exists() if c["kind"] == "file" else (dest / c["check"]).exists()


def _record(cid: str, c: dict) -> None:
    st = load_state()
    st.setdefault("components", {})[cid] = {"version": c["version"], "at": now(), **({"variant": c["variant"]} if c.get("variant") else {})}
    write_json(STATE, st)


def _rmtree(p: Path) -> None:
    """Remove a scratch folder that this process made itself (never anything outside the workspace or behind a link)."""
    if ownership.is_link(p):
        raise StudioError(f"refusing to delete {p}: it is a link")
    p = p.resolve()
    if WORKSPACE not in p.parents:
        raise StudioError(f"refusing to delete {p}: it is outside the workspace")

    def retry(fn, path, _exc):
        os.chmod(path, 0o700)
        fn(path)
    if p.exists():
        shutil.rmtree(p, onexc=retry)


# ---------------------------------------------------------------- install steps
def _unpack(cid: str, c: dict, archive: Path) -> None:
    """Unpack next to the target and rename at the end, so a stopped unpack can never look finished."""
    dest = WORKSPACE / c["dest"]
    note = ownership.journal(WORKSPACE, cid)  # names the scratch folder, so that only our own one is ever cleared
    token = note.read_text(encoding="utf-8").strip() if note.exists() else ""
    if not re.fullmatch("[0-9a-f]{12}", token):
        token = uuid.uuid4().hex[:12]
        note.parent.mkdir(parents=True, exist_ok=True)
        note.write_text(token, encoding="utf-8")
    tmp = dest.with_name(f"{dest.name}.unpacking-{token}")
    _rmtree(tmp)
    tmp.mkdir(parents=True)
    if archive.suffix == ".zip":
        with zipfile.ZipFile(archive) as z:
            root = tmp.resolve()
            for m in z.namelist():
                if not (root / m).resolve().is_relative_to(root):
                    raise StudioError(f"{archive.name} contains an unsafe path; not unpacked")
            z.extractall("\\\\?\\" + str(root) if os.name == "nt" else root)
    else:  # .7z: the tar.exe of Windows reads it
        tar = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "tar.exe"
        p = subprocess.run([str(tar), "-xf", str(archive), "-C", str(tmp)], capture_output=True, text=True, errors="replace")
        if p.returncode:
            raise StudioError(f"could not unpack {archive.name}: {p.stderr.strip()[-300:]}")
    src = tmp
    for _ in range(c.get("strip", 0)):
        kids = list(src.iterdir())
        src = kids[0] if len(kids) == 1 and kids[0].is_dir() else src
    if not (src / c["check"]).exists():
        raise StudioError(f"{archive.name} does not contain {c['check']}")
    if dest.exists():
        raise StudioError(f"{dest} still exists; not replaced")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tools.move(src, dest)
    _rmtree(tmp)


def _npm(cid: str, c: dict) -> None:
    dest = WORKSPACE / c["dest"]
    dest.mkdir(parents=True, exist_ok=True)
    for f in ("package.json", "package-lock.json"):
        shutil.copy2(ROOT / c["source"] / f, dest / f)
    node = Path(tools.need("node"))
    npm = node.parent / "node_modules" / "npm" / "bin" / "npm-cli.js"
    (CACHE / "npm").mkdir(parents=True, exist_ok=True)
    # npm ci installs exactly the lockfile and checks every package's integrity hash; package install scripts stay off
    tools.run([node, npm, "ci", "--omit=dev", "--ignore-scripts", "--no-audit", "--no-fund"], cwd=dest,
              log=LOGS / f"install_{cid}.log", environ=tools.node_env())


def _uv(cid: str, c: dict) -> None:
    e = tools.env()
    e["UV_PROJECT_ENVIRONMENT"] = str(WORKSPACE / c["dest"])
    # --frozen installs exactly uv.lock and checks every wheel's hash
    tools.run([tools.need("uv"), "sync", "--frozen", "--no-dev", "--no-install-project", "--project", ROOT / c["source"],
               "--python", Path(sys.base_prefix) / "python.exe"], log=LOGS / f"install_{cid}.log", environ=e)


def _download_path(f: dict, c: dict) -> Path:
    return WORKSPACE / f["dest"] if c["kind"] in ("file", "files") else DOWNLOADS / f["url"].rsplit("/", 1)[-1]


def install(ids: list[str], variant: str, keep_downloads: bool = False) -> None:
    comps = {i: catalog.resolve(i, variant) for i in ids}
    jobs = [(c["title"], f, _download_path(f, c)) for i, c in comps.items() for f in catalog.files_of(c)]
    if jobs:
        print(f"\nDownloading {len(jobs)} files (interrupt any time; the same command continues where it stopped)", flush=True)
        try:
            fetch_all(jobs)
        except DownloadError as ex:
            raise StudioError(f"a download failed:\n       {ex}\n       Finished files are kept. Check the connection and run the same command again.")
    print("\nInstalling", flush=True)
    for i, c in comps.items():
        print(f"  {c['title']} …", flush=True)
        started = ownership.journal(WORKSPACE, i)
        if c["kind"] not in ("file", "files") and (WORKSPACE / c["dest"]).exists() and (c["kind"] == "archive" or not started.exists()):
            _busy(f"Replacing {i}")
            if kept := ownership.set_aside(WORKSPACE, i, c):
                print(f"    files that you added or changed in {c['dest']} are now in {kept.relative_to(WORKSPACE).as_posix()}")
        started.parent.mkdir(parents=True, exist_ok=True)
        started.touch()
        if c["kind"] == "archive":
            arc = _download_path(catalog.files_of(c)[0], c)
            _unpack(i, c, arc)
            if not keep_downloads:
                arc.unlink(missing_ok=True)
        elif c["kind"] == "npm":
            with ownership.caching(WORKSPACE):
                _npm(i, c)
        elif c["kind"] == "uv":
            with ownership.caching(WORKSPACE):
                _uv(i, c)
        if i == "comfyui":
            _comfy_paths()
        ownership.record(WORKSPACE, i, ownership.roots(WORKSPACE, i, c))
        _record(i, c)
        tools.TABLE = tools._table()


def _comfy_paths() -> None:
    """ComfyUI reads the models from the workspace; the file is generated because it needs an absolute path."""
    f = WORKSPACE / "config" / "comfyui_model_paths.yaml"
    f.parent.mkdir(parents=True, exist_ok=True)
    base = (WORKSPACE / "models" / "image").as_posix().replace("'", "''")
    f.write_text(f"ai_studio:\n  base_path: '{base}/'\n  checkpoints: checkpoints\n  vae: vae\n  loras: loras\n"
                 "  upscale_models: upscaling\n  background_removal: background_removal\n", encoding="utf-8")


# ---------------------------------------------------------------- the plan people see before anything is downloaded
def plan(ids: list[str], variant: str) -> tuple[int, int]:
    dl = disk = 0
    print(f"\n  {'Component':<44}{'Version':<16}{'Download':>10}{'On disk':>10}   Licence")
    for i in ids:
        c = catalog.resolve(i, variant)
        dl += c["size"]
        disk += c["installed_mb"] * 10**6
        approx = "~" if c["kind"] in ("npm", "uv") else ""
        print(f"  {c['title'][:42]:<44}{c['version']:<16}{approx + human(c['size']):>10}{human(c['installed_mb'] * 1e6):>10}   {c['licence']}")
    print(f"\n  Total download about {human(dl)}; about {human(disk)} on disk afterwards.")
    archives = sum(catalog.resolve(i, variant)["size"] for i in ids if catalog.components()[i]["kind"] == "archive")
    return dl, disk + archives  # archives and their unpacked files exist side by side for a moment


def _ask(q: str) -> bool:
    try:
        return input(f"{q} [y/N] ").strip().lower() in ("y", "yes", "j", "ja")
    except EOFError:
        return False


def _confirm(ids, variant, yes: bool, accept_large: bool) -> None:
    large = [catalog.resolve(i, variant) for i in ids if catalog.resolve(i, variant)["size"] >= catalog.LARGE]
    tty = sys.stdin.isatty()
    if not yes:
        if not tty:
            raise StudioError("nothing was downloaded. Run the same command with --yes to accept this plan and the licences above.", 2)
        if not _ask("Download and install this, and accept the licences listed above?"):
            raise StudioError("cancelled; nothing was downloaded.", 2)
    if large and not accept_large:
        names = ", ".join(f"{c['title']} ({human(c['size'])}, {c['licence']})" for c in large)
        if not tty or not _ask(f"Large downloads: {names}. Continue?"):
            raise StudioError(f"large downloads need a separate yes: {names}\n       Add --accept-large to confirm, or choose a smaller profile.", 2)


def _lock():
    """One installer at a time per workspace. The system releases the lock when the process ends, however it ends."""
    WORKSPACE.mkdir(parents=True, exist_ok=True)
    f = locks.try_lock(WORKSPACE / ".setup.lock")
    if not f:
        raise StudioError("another studio setup is running in this workspace. Wait for it to finish.")
    return f


def _remember_workspace() -> None:
    """Tell the launchers where the workspace is (only needed when it is not <repo>/workspace)."""
    LOCAL.mkdir(exist_ok=True)
    (LOCAL / "python.txt").write_text(str(ENVS / "base" / "Scripts" / "python.exe"), encoding="utf-8")
    import locale
    enc = "oem" if os.name == "nt" else locale.getpreferredencoding(False)
    try:
        (LOCAL / "workspace.txt").write_bytes((str(WORKSPACE) + "\r\n").encode(enc, errors="strict"))
    except UnicodeEncodeError:
        (LOCAL / "workspace.txt").unlink(missing_ok=True)
        print("  Note: this folder name uses characters the Windows command prompt cannot store. Use Git Bash, or set "
              "AI_STUDIO_WORKSPACE before running studio.cmd.")


def setup(profile: str | None, extra=(), yes=False, accept_large=False, reuse=False, dry_run=False, gpu="auto", keep_downloads=False) -> None:
    hw = hardware.detect(WORKSPACE)
    print("PromptFrame setup\n")
    print(f"  Windows    {hw['os']}, {hw['arch']}")
    print(f"  Processor  {hw['cpu']} ({hw['threads']} threads), {hw['ram_gb']} GB RAM")
    print("  Graphics   " + ("; ".join(f"{g['name']} ({g['vram_gb']} GB)" for g in hw["gpus"]) or "no dedicated GPU found (fine for the Minimal profile)"))
    print(f"  Workspace  {WORKSPACE} ({hw['free_gb']} GB free)")
    if len(str(WORKSPACE)) > 110:
        print("  Warning: this folder path is long. If a tool reports a path error, use a shorter --workspace folder.")
    if hw["build"] and hw["build"] < 17134:
        raise StudioError("PromptFrame needs Windows 10 version 1803 or newer.")
    if hw["ram_gb"] < 7.5:
        print("  Warning: less than 8 GB RAM. Rendering may be slow or fail.")
    if profile is None and not extra:
        if not sys.stdin.isatty():
            raise StudioError("choose a profile: studio setup --minimal | --standard | --full", 2)
        print("\n  1  Minimal   motion graphics, explainers, stickman stories, narration, captions, rendering (start here)\n"
              "  2  Standard  Minimal + Blender 3D characters, lip sync, podcasts, German narration, video analysis\n"
              "  3  Full      experimental: Standard + local image generation, background removal, upscaling (needs a strong GPU)")
        try:
            profile = {"1": "minimal", "2": "standard", "3": "full", "": "minimal"}.get(input("\nProfile [1]: ").strip())
        except EOFError:
            profile = None
        if not profile:
            raise StudioError("no profile chosen; nothing was downloaded.", 2)
    variant = hw["image_variant"] if gpu == "auto" else gpu
    want = catalog.with_requirements([*(catalog.in_profile(profile) if profile else []), *extra])

    state = load_state()
    state.setdefault("reuse", {})
    found = {} if dry_run and not reuse else hardware.reusable()
    if reuse:
        for k, v in found.items():
            state["reuse"][k] = v["path"]
            print(f"  Reusing    {k} {v['version']} that is already on this PC")
    elif found and not all(installed(k, state) for k in found):
        print("  Tip        already on this PC and compatible: " + ", ".join(f"{k} {v['version']}" for k, v in found.items())
              + ". Add --reuse to use them instead of private copies.")
    todo = [i for i in want if not installed(i, state) and i not in state["reuse"]]
    if "comfyui" in todo:
        print(f"  Images     {hw['image_note']}")
    if not todo:
        if not dry_run:
            if reuse:
                write_json(STATE, state)
            _remember_workspace()
        print("\nEverything in this selection is already installed. Check it with:  studio doctor")
        return
    dl, need_bytes = plan(todo, variant)
    free = hw["free_gb"] * 2**30
    if need_bytes + MARGIN > free:
        raise StudioError(f"not enough disk space: about {human(need_bytes + MARGIN)} needed during setup, {human(free)} free.\n"
                          "       Free some space or choose another drive with --workspace \"D:\\PromptFrame Workspace\".")
    if dry_run:
        print("\nDry run: nothing was downloaded.")
        return
    _confirm(todo, variant, yes, accept_large)
    if why := ownership.unsafe_location(WORKSPACE):
        raise StudioError(f"{WORKSPACE} cannot be the workspace: {why}. Choose a new folder with --workspace.")
    lock = _lock()
    try:
        ownership.claim(WORKSPACE)
        if not state["components"] and not ownership.load_record(WORKSPACE, "uv"):
            ownership.record(WORKSPACE, "uv", [WORKSPACE / UV["dest"]])
        for d in (DOWNLOADS, TOOLS, ENVS, CACHE, TEMP, LOGS):
            d.mkdir(parents=True, exist_ok=True)
        if reuse:
            write_json(STATE, state)
            tools.TABLE = tools._table()
        install(todo, variant, keep_downloads)
        st = load_state()
        if profile:
            old = st.get("profile")
            st["profile"] = max([profile, old] if old else [profile], key=catalog.PROFILES.index)
        write_json(STATE, st)
        _remember_workspace()
    finally:
        lock.close()
    print("\nDone. Next steps:\n"
          "  1. studio doctor                 check the installation\n"
          "  2. studio demo motion-graphics   make a first video (about 17 seconds long)\n"
          "  3. Open this folder in Claude Code and describe the video you want.")


def _show_plan(p: ownership.Plan, details=20) -> None:
    groups: dict[str, list[int]] = {}
    for f, (n, _) in p.remove.items():
        parts = f.relative_to(p.ws).parts
        g = groups.setdefault("/".join(parts[:2]) if parts[0] in ("tools", "envs", "engines", "cache") and len(parts) > 2 else parts[0], [0, 0])
        g[0] += 1
        g[1] += n
    print("To delete (installed by PromptFrame and unchanged since):" if groups else "Nothing to delete.")
    for g, (n, size) in sorted(groups.items()):
        print(f"  {g:<32} {n:>7} file{'s' if n != 1 else ' '}  {human(size)}")
    if p.keep:
        print(f"To keep, because PromptFrame cannot prove that it owns them ({len(p.keep)}):")
        kept: dict[tuple, int] = {}
        for f, why in p.keep.items():  # large caches in one line, so that single files stay visible
            parts = f.relative_to(p.ws).parts
            kept[("/".join(parts[:2]) + "/…" if parts[0] in ("cache", "temp") and len(parts) > 2 else "/".join(parts), why)] = kept.get(
                ("/".join(parts[:2]) + "/…" if parts[0] in ("cache", "temp") and len(parts) > 2 else "/".join(parts), why), 0) + 1
        for (name, why), n in list(kept.items())[:details]:
            print(f"  {name}{f' ({n} files)' if n > 1 else ''}: {why}")
        if len(kept) > details:
            print(f"  … and {len(kept) - details} more places")
    print("Projects, previews and exports stay in any case.")


def _busy(action: str) -> None:
    """Refuse while a production, an installation or ComfyUI uses this workspace."""
    from core import manifest as mf
    now_running = locks.others(WORKSPACE)
    for f in WORKSPACE.glob("projects/*/production/manifest.json"):
        try:
            r = json.loads(f.read_text(encoding="utf-8")).get("running") or {}
            if r and int(r["pid"]) != os.getpid() and mf._alive(int(r["pid"])):
                now_running.append(f"the step {r.get('step')} of the project {f.parents[1].name} (process {r['pid']})")
        except (OSError, ValueError, KeyError, AttributeError):
            continue
    try:
        pid = int((WORKSPACE / "temp" / "comfyui.pid").read_text())
        if mf._alive(pid):
            now_running.append(f"ComfyUI (process {pid}); stop it with:  studio comfy stop")
    except (OSError, ValueError):
        pass
    if now_running:
        raise StudioError(f"{action} is not possible while this is running:\n" + "\n".join(f"       - {r}" for r in now_running)
                          + "\n       Nothing was changed. Wait until it has finished, or stop it, and run the command again.")


def uninstall(ids: list[str], everything: bool, yes: bool, dry_run=False, legacy=False) -> None:
    """Remove what the studio installed, file by file. What it cannot prove to own stays. Never touches the user's work."""
    comps = catalog.components()
    if bad := [i for i in ids if i not in comps]:
        raise StudioError(f"unknown component {', '.join(bad)}; see `studio engines` and `studio models`")
    ownership.verify(WORKSPACE)
    gate = locks.try_lock(WORKSPACE / locks.RECORDS / "uninstall.lock")  # from here on no other studio command starts work
    if not gate:
        raise StudioError("another uninstall is running in this workspace.")
    try:
        setup_lock = _lock()
        try:
            _busy("Uninstalling")
            _uninstall(ids, everything, yes, dry_run, legacy, comps)
        finally:
            setup_lock.close()
    finally:
        gate.close()


def _uninstall(ids, everything, yes, dry_run, legacy, comps) -> None:
    state = load_state()
    chosen = list(comps) if everything else ids
    p = ownership.Plan(WORKSPACE)
    for i in chosen:
        ownership.plan_component(p, i, comps[i])
    if everything:
        ownership.plan_component(p, "uv", UV)
        ownership.plan_shared(p, comps)
    p.settle()
    _show_plan(p)
    if not everything:
        for i in ids:
            if need_it := [d for d in ownership.dependents(i, state) if d not in ids]:
                print(f"WARNING: {', '.join(need_it)} will stop working without {i}.")
            if (prof := comps[i].get("profile")) and state.get("profile") and catalog.PROFILES.index(prof) <= catalog.PROFILES.index(state["profile"]):
                print(f"WARNING: {i} belongs to your {state['profile']} profile. Productions that need it will stop until it is installed again.")
    if p.unproven:
        print(f"No ownership record: {', '.join(p.unproven)}. These were installed by an earlier version, so nothing\n"
              + ("  proves which files are the studio's. --legacy moves their folders to kept/ and deletes nothing; look there and delete them yourself." if legacy else
                 "  proves which files are the studio's. They stay. With --legacy their folders are moved to kept/ for you to look at; nothing is deleted."))
    if dry_run:
        print("\nDry run: nothing was deleted.")
        return
    move = [i for i in dict.fromkeys(p.unproven)] if legacy else []
    if not p.remove and not move:
        return
    if not yes and not (sys.stdin.isatty() and _ask("Delete the listed files" + (", and move the unproven folders?" if move else "?"))):
        raise StudioError("nothing was deleted (look with --dry-run, confirm with --yes).", 2)
    failed = ownership.execute(p)
    for i in move:
        c = UV if i == "uv" else comps[i]
        places = [r for r in ownership.roots(WORKSPACE, i, c) if r.exists()]
        print(f"Moved, not deleted: {i} is now in {ownership.move_away(WORKSPACE, i, places).relative_to(WORKSPACE).as_posix()}")
    for i in [*chosen, "uv"]:
        c = UV if i == "uv" else comps[i]
        if (i in p.unproven and i not in move) or any(f.is_relative_to(r) for r in ownership.roots(WORKSPACE, i, c) for f in failed):
            continue
        if i in chosen:
            state["components"].pop(i, None)
        if i in chosen or everything:
            ownership._record_file(WORKSPACE, i).unlink(missing_ok=True)
    write_json(STATE, state)
    if everything and not state["components"] and not failed:
        STATE.unlink(missing_ok=True)
        (WORKSPACE / locks.RECORDS / "written.jsonl").unlink(missing_ok=True)
    print(f"\nRemoved {len(p.remove) - len(failed)} files ({human(sum(n for f, (n, _) in p.remove.items() if f not in failed))})." + (f" Kept {len(p.keep)}, see above." if p.keep else ""))
    if everything:
        print(f"The small private Python that runs this command stays in:\n  {TOOLS / 'python'}\n  {ENVS / 'base'}\n"
              "To finish, move your videos out of workspace/exports and delete the PromptFrame folder by hand.")
    if failed:
        raise StudioError(f"{len(failed)} files were not deleted (in use, or changed meanwhile):\n       " + "\n       ".join(f"{f}: {w}" for f, w in list(failed.items())[:10]))


def verify_models(ids=None) -> list[tuple[str, str]]:
    """Full SHA-256 check of installed model files: [(id, 'ok' | 'missing' | 'damaged')]."""
    from installer.download import sha256
    out = []
    for i, c in catalog.components().items():
        if not c.get("model") or (ids and i not in ids) or i not in load_state()["components"]:
            continue
        res = "ok"
        for f in catalog.files_of(c):
            p = WORKSPACE / f["dest"]
            res = "missing" if not p.exists() else "damaged" if sha256(p) != f["sha256"] else res
        out.append((i, res))
    return out
