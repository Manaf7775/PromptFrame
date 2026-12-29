"""Resumable, verified downloads. Uses the curl.exe that ships with Windows (its certificate store, proxies, resume)."""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from core.tools import move


class DownloadError(Exception):
    pass


def curl() -> str:
    sysroot = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "curl.exe"
    return str(sysroot) if sysroot.exists() else (shutil.which("curl") or "curl")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(4 << 20):
            h.update(chunk)
    return h.hexdigest()


def human(n: float) -> str:
    return f"{n / 1e9:.2f} GB" if n >= 1e9 else f"{n / 1e6:.0f} MB" if n >= 1e6 else f"{n / 1e3:.0f} KB"


def fetch(url: str, dest: Path, digest: str, size: int, attempts: int = 3) -> Path:
    """Download to <dest>.part (continuing an earlier part), verify SHA-256, then rename. Safe to interrupt at any time."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    if dest.exists():
        if dest.stat().st_size == size and sha256(dest) == digest:
            return dest
        dest.replace(part) if dest.stat().st_size < size else dest.unlink()
    problem = ""
    for n in range(attempts):
        if part.exists() and part.stat().st_size > size:
            part.unlink()
        if not part.exists() or part.stat().st_size < size:
            p = subprocess.run([curl(), "--fail", "--location", "--silent", "--show-error", "--retry", "8", "--retry-all-errors",
                                "--retry-max-time", "900", "--connect-timeout", "30", "--speed-limit", "1000", "--speed-time", "60",
                                "-C", "-", "-o", str(part), url], capture_output=True, text=True, errors="replace")
            if p.returncode:
                problem = (p.stderr.strip().splitlines() or [f"curl exit code {p.returncode}"])[-1]
                time.sleep(2 * (n + 1))
                continue
        got = sha256(part)
        if got == digest:
            move(part, dest)
            return dest
        part.unlink()  # damaged or replaced upstream: never use it, start clean once more
        problem = f"SHA-256 mismatch (expected {digest[:12]}…, got {got[:12]}…); the damaged file was removed"
    raise DownloadError(f"{url}\n       {problem}")


def fetch_all(jobs: list[tuple[str, dict, Path]], workers: int = 4) -> None:
    """jobs = [(label, {url, sha256, size}, destination)]. Runs a few at once and prints one progress line."""
    todo = [j for j in jobs if j[1]["size"]]
    total = sum(j[1]["size"] for j in todo)
    if not todo:
        return
    done, errors, stop = set(), [], threading.Event()

    def have() -> int:
        n = 0
        for _, f, dest in todo:
            for p in (dest, dest.with_name(dest.name + ".part")):
                try:
                    n += min(p.stat().st_size, f["size"])
                    break
                except OSError:
                    continue
        return n

    start_bytes, t0, tty = have(), time.time(), sys.stdout.isatty()

    def progress():
        while not stop.wait(1 if tty else 15):
            b = have()
            rate = max(1.0, (b - start_bytes) / max(0.1, time.time() - t0))
            left = (total - b) / rate
            line = f"  downloaded {human(b)} of {human(total)} · {human(rate)}/s · about {max(1, round(left / 60))} min left"
            print(("\r" + line.ljust(90)) if tty else line, end="" if tty else "\n", flush=True)

    def one(job):
        label, f, dest = job
        try:
            fetch(f["url"], dest, f["sha256"], f["size"])
            done.add(label)
            print(("\r" if tty else "") + f"  verified    {label}".ljust(90), flush=True)
        except (DownloadError, OSError) as ex:
            errors.append(f"{label}: {ex}")

    th = threading.Thread(target=progress, daemon=True)
    th.start()
    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(one, todo))
    stop.set()
    th.join()
    if errors:
        raise DownloadError("\n       ".join(errors))
