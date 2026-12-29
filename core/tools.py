"""Tool lookup, the isolated child-process environment, and process helpers. Standard library only."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from core.paths import CACHE, ENGINES, ENVS, LOGS, MODELS, ROOT, STATE, TEMP, TOOLS, WORKSPACE

# HyperFrames sub-commands that need an account, upload something, bill something or change the pinned version.
HF_BLOCKED = {"cloud", "lambda", "cloudrun", "billing", "templates", "share", "publish", "update", "upgrade", "skills",
              "events", "usage", "open", "login", "auth", "feedback", "avatars", "telemetry", "browser"}
# Sub-commands that work with local files only. Everything else may contact a server, so it needs --allow-online each time.
HF_LOCAL = {"init", "preview", "present", "render", "lint", "check", "validate", "beats", "audio", "inspect", "keyframes", "snapshot", "media-treatment",
            "normalize-audio", "grade-compare", "compare", "diff", "measure", "info", "compositions", "timeline", "history", "docs", "benchmark", "doctor", "clean",
            "catch-up", "help"}
HF_ONLINE = {"add": "downloads a block from the HyperFrames registry", "catalog": "reads the HyperFrames registry", "capture": "opens a website and saves parts of it",
             "tts": "may download a speech model or use an online voice", "transcribe": "may download a speech model", "remove-background": "may download a model",
             "models": "downloads models", "reverse": "registers the run with HeyGen"}


class StudioError(SystemExit):
    """An expected failure with a message that says what to do next."""

    def __init__(self, msg: str, code: int = 1):
        print(f"ERROR: {msg}", file=sys.stderr)
        super().__init__(code)
        self.msg = msg


def load_state() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"components": {}, "reuse": {}}


def move(src: Path, dst: Path, patience: float = 30) -> None:
    """os.replace that waits while Windows (antivirus, indexer) still holds a file that was just written."""
    end = time.time() + patience
    while True:
        try:
            return os.replace(src, dst)
        except PermissionError:
            if time.time() > end:
                raise
            time.sleep(0.3)


_job = None


def tie_children() -> None:
    """End every child process when this one ends, also when it is killed (Windows job object, kill on close).
    Without it a stopped setup would leave downloads running that write to the same files as the next setup."""
    global _job
    if os.name != "nt" or _job:
        return
    import ctypes
    from ctypes import wintypes as w

    class Basic(ctypes.Structure):
        _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("LimitFlags", w.DWORD), ("c", ctypes.c_size_t), ("d", ctypes.c_size_t),
                    ("e", w.DWORD), ("f", ctypes.c_size_t), ("g", w.DWORD), ("h", w.DWORD)]

    class Extended(ctypes.Structure):
        _fields_ = [("Basic", Basic), ("io", ctypes.c_uint64 * 6), ("mem", ctypes.c_size_t * 4)]

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = k.GetCurrentProcess.restype = w.HANDLE
    k.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
    k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    info = Extended()
    info.Basic.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    job = k.CreateJobObjectW(None, None)
    if job and k.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)) and k.AssignProcessToJobObject(job, k.GetCurrentProcess()):
        _job = job  # stays open until this process ends; if Windows refuses, everything works without it


def write_json(path: Path, data) -> None:
    """Write through a temporary file so an interruption never leaves half a JSON file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    move(tmp, path)


def _venv(name: str) -> Path:
    return ENVS / name / "Scripts" / "python.exe"


# tool -> (path, component that installs it)
def _table() -> dict:
    reuse = load_state().get("reuse", {})
    node = Path(reuse.get("node") or TOOLS / "node" / "node.exe")
    ffmpeg = Path(reuse.get("ffmpeg") or TOOLS / "ffmpeg" / "bin" / "ffmpeg.exe")
    return {
        "python": (Path(sys.executable), "python"),
        "uv": (TOOLS / "uv" / "uv.exe", "python"),
        "node": (node, "node"),
        "ffmpeg": (ffmpeg, "ffmpeg"),
        "ffprobe": (ffmpeg.with_name("ffprobe.exe"), "ffmpeg"),
        "chrome": (TOOLS / "chrome" / "chrome-headless-shell.exe", "chrome"),
        "hyperframes": (ENGINES / "hyperframes" / "node_modules" / "hyperframes" / "bin" / "hyperframes.mjs", "hyperframes"),
        "media_python": (_venv("media"), "media-env"),
        "whisper": (TOOLS / "whisper" / "whisper-cli.exe", "whisper"),
        "kokoro_model": (MODELS / "kokoro" / "kokoro-v1.0.onnx", "kokoro-model"),
        "kokoro_voices": (MODELS / "kokoro" / "voices-v1.0.bin", "kokoro-voices"),
        "whisper_en": (MODELS / "whisper" / "ggml-base.en.bin", "whisper-model-en"),
        "whisper_multi": (MODELS / "whisper" / "ggml-base.bin", "whisper-model-multi"),
        "vision_python": (_venv("vision"), "vision-env"),
        "piper": (ENVS / "piper" / "Scripts" / "piper.exe", "piper-env"),
        "rhubarb": (TOOLS / "rhubarb" / "rhubarb.exe", "rhubarb"),
        "blender": (TOOLS / "blender" / "blender.exe", "blender"),
        "comfy_python": (ENGINES / "comfyui" / "python_embeded" / "python.exe", "comfyui"),
        "manim_python": (_venv("manim"), "manim"),
        "remotion": (ENGINES / "remotion" / "node_modules" / "@remotion" / "cli" / "remotion-cli.js", "remotion"),
    }


TABLE = _table()


def tool(key: str) -> str | None:
    p = TABLE[key][0]
    return str(p) if p.exists() else None


def need(key: str) -> str:
    p, component = TABLE[key]
    if not p.exists():
        from installer.catalog import profile_of
        prof = profile_of(component)
        how = f"studio setup --{prof}" if prof else f"studio engines install {component}"
        raise StudioError(f"{component} is not installed, and this step needs it.\n       Install it with:  {how}")
    return str(p)


def env() -> dict:
    """Environment for child processes: only pinned tools first on PATH, all caches in the workspace, telemetry off."""
    e = {k: v for k, v in os.environ.items()
         if not k.upper().startswith(("HYPERFRAMES_", "PRODUCER_", "STUDIO_", "UV_", "NPM_CONFIG_", "PUPPETEER_", "VIRTUAL_ENV",
                                      "PYTHONPATH", "PYTHONHOME", "NODE_OPTIONS", "NODE_PATH"))
         and not k.upper().endswith(("_API_KEY", "_TOKEN", "_SECRET"))}  # tools never see keys, so no paid service can switch itself on
    TEMP.mkdir(parents=True, exist_ok=True)
    e.update({
        "STUDIO_ROOT": str(ROOT), "AI_STUDIO_WORKSPACE": str(WORKSPACE), "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "npm_config_cache": str(CACHE / "npm"), "npm_config_update_notifier": "false", "npm_config_fund": "false",
        "npm_config_audit": "false", "npm_config_userconfig": str(CACHE / "npmrc"),
        "UV_CACHE_DIR": str(CACHE / "uv"), "UV_PYTHON_INSTALL_DIR": str(TOOLS / "python"),
        "UV_PYTHON_BIN_DIR": str(TOOLS / "python-bin"), "UV_PYTHON_PREFERENCE": "only-managed",
        "UV_PYTHON_INSTALL_REGISTRY": "0", "UV_LINK_MODE": "copy", "UV_NO_CONFIG": "1",
        "HF_HOME": str(CACHE / "huggingface"), "HF_HUB_DISABLE_TELEMETRY": "1", "TORCH_HOME": str(CACHE / "torch"),
        "HYPERFRAMES_NO_TELEMETRY": "1", "HYPERFRAMES_TELEMETRY_DISABLED": "1", "DO_NOT_TRACK": "1",
        "HYPERFRAMES_NO_UPDATE_CHECK": "1", "HYPERFRAMES_SKIP_SKILLS": "1", "HYPERFRAMES_NO_AUTO_INSTALL": "1",
        "HYPERFRAMES_NO_OPTIONAL_INSTALL": "1", "HYPERFRAMES_NO_CAPTURE_DOTENV": "1", "REMOTION_DISABLE_TELEMETRY": "1",
        "HYPERFRAMES_CACHE_DIR": str(CACHE / "hyperframes"), "HYPERFRAMES_CONFIG_DIR": str(CACHE / "hyperframes-config"),
        "PUPPETEER_CACHE_DIR": str(CACHE / "puppeteer"), "PUPPETEER_SKIP_DOWNLOAD": "1",
        "TEMP": str(TEMP), "TMP": str(TEMP),
    })
    for key, var in (("ffmpeg", "HYPERFRAMES_FFMPEG_PATH"), ("ffprobe", "HYPERFRAMES_FFPROBE_PATH")):
        if tool(key):
            e[var] = tool(key)
    if tool("chrome"):
        e["HYPERFRAMES_BROWSER_PATH"] = e["PRODUCER_HEADLESS_SHELL_PATH"] = tool("chrome")
    dirs = [str(Path(tool(k)).parent) for k in ("node", "ffmpeg", "whisper", "rhubarb") if tool(k)]
    e["PATH"] = os.pathsep.join([*dirs, e.get("PATH", "")])
    return e


def node_env() -> dict:
    """Node tools also get a private home folder, so nothing is read from or written to the user's profile."""
    e = env()
    home = CACHE / "home"
    for d in (home / "AppData" / "Local", home / "AppData" / "Roaming"):
        d.mkdir(parents=True, exist_ok=True)
    e.update({"USERPROFILE": str(home), "HOME": str(home), "LOCALAPPDATA": str(home / "AppData" / "Local"),
              "APPDATA": str(home / "AppData" / "Roaming")})
    return e


def run(cmd, cwd=None, check=True, capture=False, log=None, environ=None):
    """Run a child process. With `log`, output goes to the log file and the last lines are shown on failure."""
    cmd = [str(c) for c in cmd]
    environ = environ or env()
    if cmd[0] in (sys.executable, str(_venv("media")), str(_venv("vision"))):
        environ = {**environ, "PYTHONPATH": str(ROOT)}  # studio scripts import core.paths; other engines must not see it
    if not (capture or log):
        p = subprocess.run(cmd, cwd=cwd, env=environ)
    else:
        p = subprocess.run(cmd, cwd=cwd, env=environ, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                           encoding="utf-8", errors="replace")
        if log:
            from installer.ownership import writing
            Path(log).parent.mkdir(parents=True, exist_ok=True)
            with writing(Path(log), WORKSPACE), open(log, "a", encoding="utf-8") as f:
                f.write(f"$ {subprocess.list2cmdline(cmd)}\n{p.stdout}\n")
    if check and p.returncode:
        if p.stdout:
            print("\n".join(p.stdout.strip().splitlines()[-25:]))
        raise StudioError(f"{Path(cmd[0]).stem} stopped with exit code {p.returncode}" + (f" (log: {log})" if log else ""))
    return p


def external_links(proj: Path) -> list[str]:
    """Files that the scenes would load from another server."""
    res = []
    for f in [proj / "index.html", *sorted((proj / "compositions").glob("*.html"))]:
        if f.exists():
            t = re.sub(r"<!--.*?-->", "", f.read_text(encoding="utf-8", errors="replace"), flags=re.S)
            for u in re.findall(r"""(?:\b(?:src|poster|data-composition-src|xlink:href)\s*=\s*["']?|<link\b[^>]*\bhref\s*=\s*["']?|<image\b[^>]*\bhref\s*=\s*["']?|url\(\s*["']?|@import\s+["']|\bfetch\(\s*["']|\bimport\s*\(?\s*["']|\bfrom\s+["'])((?:https?:)?//[^\s"')>]+)""", t, re.I):
                res.append(f"{f.name}: {u[:100]}")
    return res


def hf(args, cwd=None, **kw):
    """The pinned local HyperFrames CLI. Offline unless the caller passes --allow-online, which needs the user's yes."""
    args = [str(a) for a in args]
    online = "--allow-online" in args
    args = [a for a in args if a != "--allow-online"]
    if args and args[0] in HF_BLOCKED:
        raise StudioError(f"`hyperframes {args[0]}` is blocked: it needs an account, uploads data or changes the pinned version.")
    if args and not args[0].startswith("-") and args[0] not in HF_LOCAL and "--help" not in args and "-h" not in args:
        why = HF_ONLINE.get(args[0], "is not on the list of commands that are known to work offline")
        if not online:
            raise StudioError(f"`hyperframes {args[0]}` {why}. The studio works offline by default, so nothing was started.\n       Ask the user first. After their yes:  studio hf --allow-online "
                              + subprocess.list2cmdline(args))
        print(f"online, with permission: `hyperframes {args[0]}` {why}")
    environ = node_env()
    if args and args[0] == "check":
        environ["CI"] = "1"  # otherwise HyperFrames keeps a browser running for five minutes, which locks the project folder
    return run([need("node"), need("hyperframes"), *args], cwd=cwd, environ=environ, **kw)


def log_file(name: str) -> Path:
    import datetime as dt
    LOGS.mkdir(parents=True, exist_ok=True)
    return LOGS / f"{name}_{dt.datetime.now():%Y%m%d_%H%M%S}.log"
