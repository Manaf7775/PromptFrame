"""Hardware and software detection without admin rights or extra packages. Reads only; sends nothing anywhere."""
from __future__ import annotations

import ctypes
import os
import platform
import re
import shutil
import subprocess
from pathlib import Path

GPU_CLASS = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"


def _gpus() -> list[dict]:
    if os.name != "nt":
        return []
    import winreg
    out = []
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, GPU_CLASS) as root:
            for i in range(64):
                try:
                    sub = winreg.EnumKey(root, i)
                except OSError:
                    break
                if not re.fullmatch(r"\d{4}", sub):
                    continue
                try:
                    with winreg.OpenKey(root, sub) as k:
                        name = winreg.QueryValueEx(k, "DriverDesc")[0]
                        try:
                            vram = int(winreg.QueryValueEx(k, "HardwareInformation.qwMemorySize")[0])
                        except (OSError, TypeError, ValueError):
                            vram = 0
                except OSError:
                    continue
                low = name.lower()
                vendor = ("nvidia" if "nvidia" in low or "geforce" in low else "amd" if "amd" in low or "radeon" in low
                          else "intel" if "intel" in low else "other")
                if vendor != "other" and name not in [g["name"] for g in out]:
                    out.append({"name": name, "vendor": vendor, "vram_gb": round(vram / 2**30, 1)})
    except OSError:
        pass
    return sorted(out, key=lambda g: -g["vram_gb"])


def _ram_gb() -> float:
    if os.name != "nt":
        return round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30, 1)

    class Mem(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + \
                   [(n, ctypes.c_ulonglong) for n in ("total", "avail", "tp", "ap", "tv", "av", "ae")]
    m = Mem()
    m.length = ctypes.sizeof(Mem)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return round(m.total / 2**30, 1)


def _cpu() -> str:
    if os.name == "nt":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
                return winreg.QueryValueEx(k, "ProcessorNameString")[0].strip()
        except OSError:
            pass
    return platform.processor() or "unknown"


def image_backend(gpus: list[dict], ram: float) -> tuple[str, str]:
    """(ComfyUI variant, advice). Only decides which build to download; everything else runs on any PC."""
    for g in gpus:
        if g["vendor"] == "nvidia" and g["vram_gb"] >= 6:
            return "nvidia", "NVIDIA GPU with CUDA"
        if g["vendor"] == "amd" and g["vram_gb"] >= 8:
            return "amd", "AMD GPU with ROCm (recent Radeon cards only)"
        if g["vendor"] == "intel" and g["vram_gb"] >= 8:
            return "intel", "Intel Arc GPU (untested by this project)"
    return "cpu", "no suitable GPU: image generation would run on the CPU, which takes minutes per image" + \
        ("" if ram >= 24 else " and needs about 24 GB of RAM")


def detect(folder: Path) -> dict:
    folder = Path(folder)
    probe = folder
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    du = shutil.disk_usage(probe)
    gpus, ram = _gpus(), _ram_gb()
    variant, note = image_backend(gpus, ram)
    ver = platform.version()
    build = int(ver.split(".")[-1]) if ver.split(".")[-1].isdigit() else 0
    return {"os": f"{platform.system()} {'11' if build >= 22000 else platform.release()} (build {build})", "build": build,
            "arch": platform.machine(), "cpu": _cpu(), "threads": os.cpu_count() or 1, "ram_gb": ram, "gpus": gpus,
            "free_gb": round(du.free / 2**30, 1), "image_variant": variant, "image_note": note}


# ---------------------------------------------------------------- compatible software that is already installed
def _version(cmd: list[str], pattern: str) -> tuple:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=20, encoding="utf-8", errors="replace")
    except (OSError, subprocess.TimeoutExpired):
        return ()
    m = re.search(pattern, p.stdout + p.stderr)
    return tuple(int(x) for x in m.groups()) if m else ()


def reusable() -> dict:
    """Installed Node.js and FFmpeg that would work. Only used when the person asks with --reuse."""
    found = {}
    node = shutil.which("node.exe") or shutil.which("node")
    if node:
        v = _version([node, "--version"], r"v(\d+)\.(\d+)\.(\d+)")
        if v and (22, 19, 0) <= v < (25, 0, 0) and (Path(node).parent / "node_modules" / "npm" / "bin" / "npm-cli.js").exists():
            found["node"] = {"path": str(Path(node).resolve()), "version": ".".join(map(str, v))}
    ff = shutil.which("ffmpeg.exe") or shutil.which("ffmpeg")
    if ff and Path(ff).resolve().with_name("ffprobe.exe").exists():
        v = _version([ff, "-hide_banner", "-version"], r"ffmpeg version n?(\d+)\.(\d+)")
        enc = subprocess.run([ff, "-hide_banner", "-encoders"], capture_output=True, text=True, errors="replace").stdout
        if v and v >= (6, 1) and "libx264" in enc:
            found["ffmpeg"] = {"path": str(Path(ff).resolve()), "version": ".".join(map(str, v))}
    return found
