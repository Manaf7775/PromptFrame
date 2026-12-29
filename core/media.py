"""Video checks and small FFmpeg jobs: validate, encode, concat, mux."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from core.paths import CACHE, WORKSPACE, show
from core.tools import StudioError, need, run, write_json


# What a measurement means: fail stops the delivery, warn is shown, off is ignored. meta.json may change the ones below, for example
#   "validation": {"black": "off", "allow_silence": [{"from": 12, "to": 16, "reason": "pause before the answer"}]}
SEVERITY = {"black": "fail", "silence": "fail", "duration": "fail", "captions": "warn", "clipping": "fail", "loudness": "fail"}
LIMITS = {"black_seconds": 1.0, "silence_seconds": 4.0, "duration_seconds": 0.35, "caption_seconds": 0.6}
# A file that does not decode, has the wrong size or frame rate, or lacks its sound is never valid, whatever meta.json says.
DAMAGE = re.compile(r"error while decoding|corrupt|concealing|invalid (?:data found|nal|bitstream)|error submitting|decode_slice|non-existing|missing picture|bytestream -|"
                    r"error splitting|moov atom|truncat|channel element|reserved bit|number of bands|Error at MB", re.I)


MEASURES = Path(__file__)  # the code that measures
GOT = {"duration", "width", "height", "fps", "video_codec", "pix_fmt", "audio_codec", "frames", "damage", "lufs", "peak", "black", "silence"}


def _rules(given: dict | None) -> tuple[dict, dict, list]:
    given = given or {}
    known = {*SEVERITY, *LIMITS, "allow_black", "allow_silence"}
    if bad := [k for k in given if k not in known]:
        raise StudioError(f'"validation" in meta.json has unknown entries: {", ".join(bad)}. Known: {", ".join(sorted(known))}. Damaged files, size and frame rate cannot be waived.')
    sev = {**SEVERITY, **{k: v for k, v in given.items() if k in SEVERITY}}
    if any(v not in ("fail", "warn", "off") for v in sev.values()):
        raise StudioError('"validation" in meta.json: use "fail", "warn" or "off"')
    allow = [(k[6:], float(x["from"]), float(x["to"]), str(x.get("reason", ""))) for k in ("allow_black", "allow_silence") for x in given.get(k, [])]
    if any(len(r.split()) < 2 for *_, r in allow):
        raise StudioError('"allow_black" and "allow_silence" in meta.json need a "reason"')
    return sev, {**LIMITS, **{k: float(v) for k, v in given.items() if k in LIMITS}}, allow


def _unexpected(spans, kind, allow) -> list[tuple[float, float]]:
    return [(a, b) for a, b in spans if not any(k == kind and f - 0.1 <= a and b <= t + 0.1 for k, f, t, _ in allow)]


def caption_drift(proj: Path, duration: float) -> tuple[float, str]:
    """The largest distance between the words of the captions and the narration segment they belong to, in seconds."""
    w, t = proj / "production" / "words.json", proj / "production" / "narration.timing.json"
    if not (w.exists() and t.exists()) or "compositions/captions.html" not in (proj / "index.html").read_text(encoding="utf-8"):
        return 0.0, ""
    words = json.loads(w.read_text(encoding="utf-8"))
    segs = {s["id"]: s for s in json.loads(t.read_text(encoding="utf-8"))["segments"]}
    worst, what = 0.0, ""
    for x in words["words"] if isinstance(words, dict) else words:
        s = segs.get(x.get("seg"))
        off = max(s["start"] - x["start"], x["end"] - s["end"], x["end"] - duration, 0.0) if s else 99.0
        if off > worst:
            worst, what = off, f'"{x["text"]}" at {x["start"]:g} s' + ("" if s else ", which belongs to no segment")
    if missing := [i for i in segs if not any(x.get("seg") == i for x in (words["words"] if isinstance(words, dict) else words))]:
        return 99.0, f"no captions for {', '.join(missing)}"
    return worst, what


def fingerprint(path: Path) -> str:
    """SHA-256 of the whole content, read in pieces. Name, size and time say nothing about whether a file is still the same."""
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _store(content: str) -> Path:
    """Where the measurements of this content are kept. Another way of measuring, or another FFmpeg, has another place."""
    from core.tools import tool
    ff = tool("ffmpeg")
    how = f"{MEASURES.read_text(encoding='utf-8')}{ff}{Path(ff).stat().st_size if ff and Path(ff).exists() else ''}"
    return CACHE / "studio" / f"measured-{hashlib.sha256(f'{content}{how}'.encode()).hexdigest()[:32]}.json"


def validate(path: Path, width=0, height=0, fps=0.0, min_duration=0.5, json_out: Path | None = None, no_audio=False, expected=0.0, captions: Path | None = None,
             rules: dict | None = None) -> dict:
    """Measure a finished video and compare it with the delivery rules. Never changes the file. The same content is measured only once."""
    path = Path(path)
    if not path.exists():
        raise StudioError(f"file not found: {path}")
    sev, limit, allow = _rules(rules)
    st, content = path.stat(), fingerprint(path)
    store = _store(content)
    try:
        got = json.loads(store.read_text(encoding="utf-8"))
        if not GOT <= got.keys():
            raise ValueError("incomplete")
    except (OSError, ValueError, AttributeError):  # JSONDecodeError is a ValueError
        got = _measure(path)
        if fingerprint(path) == content:  # nobody changed the file meanwhile
            from installer.ownership import writing
            try:
                store.parent.mkdir(parents=True, exist_ok=True)
                with writing(store, WORKSPACE):
                    write_json(store, got)
            except OSError:
                pass  # the cache is only a convenience
    dur, lufs, tp = got["duration"], got["lufs"], got["peak"]
    checks = {
        "exists_nonempty": st.st_size > 10000,
        "decodes_fully": not got["damage"],
        "video_h264": got["video_codec"] == "h264",
        "audio_aac": no_audio or got["audio_codec"] == "aac",
        "yuv420p": got["pix_fmt"] == "yuv420p",
        "duration_ok": dur >= min_duration,
        "size_ok": bool(got["width"]) and (not width or got["width"] == width) and (not height or got["height"] == height),
        "fps_ok": not fps or abs(got["fps"] - fps) < 0.01,
    }
    warnings, notes = [], []

    def rule(name, kind, ok, text):
        if ok or sev[kind] == "off":
            checks[name] = True
        else:
            checks[name] = sev[kind] != "fail"
            warnings.append(text)
    if not checks["decodes_fully"]:
        warnings.append(f"the file is damaged: {got['damage'][0]}")
    sound = got["audio_codec"] is not None
    rule("duration_expected", "duration", not expected or abs(dur - expected) <= limit["duration_seconds"], f"the film is {dur:.2f} s long, but the scenes are {expected:.2f} s")
    rule("loudness_ok", "loudness", not sound or (lufs is not None and -20 < lufs < -10), "the loudness could not be measured" if sound and lufs is None else f"loudness {lufs} LUFS is outside -20 to -10")
    rule("no_clipping", "clipping", tp is None or tp == "-inf" or float(tp) <= -0.5, f"the sound peaks at {tp} dBTP and may distort")
    for kind, name, spans in (("black", "black_ok", got["black"]), ("silence", "silence_ok", got["silence"] if sound and not no_audio else [])):
        long = [(a, b) for a, b in _unexpected(spans, kind, allow) if b - a >= limit[f"{kind}_seconds"]]
        rule(name, kind, not long, f"unexpected {kind}: " + ", ".join(f"{a:.1f}-{b:.1f} s" for a, b in long) + f'; if it is meant, add it to "allow_{kind}" in meta.json with a reason')
        notes += [f"{k} {f:g}-{t:g} s allowed: {r}" for k, f, t, r in allow if k == kind]
    if captions:
        off, what = caption_drift(Path(captions), dur)
        rule("captions_ok", "captions", off <= limit["caption_seconds"], f"captions do not fit the voice: {what} is off by {off:.1f} s" if off < 99 else f"captions do not fit the voice: {what}")
    res = {"file": show(path), "duration": round(dur, 3), "width": got["width"], "height": got["height"], "fps": round(got["fps"], 3),
           "video_codec": got["video_codec"], "audio_codec": got["audio_codec"], "size_mb": round(st.st_size / 2**20, 2),
           "lufs_integrated": lufs, "true_peak_dbtp": tp, "frames": got["frames"], "black_segments": [f"{a}-{b}" for a, b in got["black"]],
           "silence_starts": [str(a) for a, _ in got["silence"]], "warnings": warnings, "allowed": notes, "checks": checks, "pass": all(checks.values())}
    if json_out:
        write_json(Path(json_out), res)
    return res


def _measure(path: Path) -> dict:
    p = run([need("ffprobe"), "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path], capture=True, check=False)
    try:
        probe = json.loads(p.stdout[p.stdout.index("{"):])
        streams, dur = probe["streams"], float(probe["format"]["duration"])
    except (json.JSONDecodeError, KeyError, ValueError):
        raise StudioError(f"{path.name} is not a readable video (it may be damaged or incomplete)")
    v = next((s for s in streams if s["codec_type"] == "video"), None)
    au = next((s for s in streams if s["codec_type"] == "audio"), None)
    num, den = v["r_frame_rate"].split("/") if v else ("0", "1")
    det = run([need("ffmpeg"), "-hide_banner", "-nostats", "-progress", "-", "-i", path, *(["-vf", "blackdetect=d=0.25:pix_th=0.05"] if v else []),
               *(["-af", "silencedetect=noise=-50dB:d=1.0,ebur128=peak=true"] if au else []), "-f", "null", "-"], capture=True, check=False)
    lufs, peak = re.findall(r"^\s+I:\s+(-?[\d.]+) LUFS", det.stdout, re.M), re.findall(r"^\s+Peak:\s+(-?[\d.]+|-inf) dBFS", det.stdout, re.M)
    frames = [int(n) for n in re.findall(r"^frame=\s*(\d+)", det.stdout, re.M)]
    want = int(v["nb_frames"]) if v and str(v.get("nb_frames", "")).isdigit() else None
    damage = [ln.strip()[:160] for ln in det.stdout.splitlines() if DAMAGE.search(ln) and not re.match(r"\s*(?:title|comment|encoder)\s*:", ln)][:5]
    if det.returncode:
        damage.append(f"FFmpeg stopped with exit code {det.returncode}")
    if v and want and (not frames or frames[-1] < want):
        damage.append(f"only {frames[-1] if frames else 0} of {want} frames can be decoded")
    ends = re.findall(r"silence_start: (-?[\d.]+)(?:(?!silence_start).)*?(?:silence_end: ([\d.]+)|\Z)", det.stdout, re.S)
    f = float(num) / float(den) if v and float(den) else 0.0
    return {"duration": dur, "width": v and v["width"], "height": v and v["height"], "fps": f, "video_codec": v and v["codec_name"], "pix_fmt": v and v.get("pix_fmt"),
            "audio_codec": au and au["codec_name"], "frames": frames[-1] if frames else 0, "damage": damage, "lufs": float(lufs[-1]) if lufs else None, "peak": peak[-1] if peak else None,
            "black": [[float(a), float(b)] for a, b in re.findall(r"black_start:(\S+) black_end:(\S+)", det.stdout)],
            "silence": [[max(0.0, float(a)), float(b) if b else dur] for a, b in ends]}


def summary(r: dict) -> str:
    bad = [k for k, ok in r["checks"].items() if not ok]
    return (f"{r['duration']:.2f} s, {r['width']}x{r['height']} @ {r['fps']:g} fps, {r['size_mb']} MB, "
            f"{r['lufs_integrated']} LUFS, peak {r['true_peak_dbtp']} dBTP: " + ("PASS" if r["pass"] else f"FAIL ({', '.join(bad)})"))


def encode(pattern, out: Path, fps="30", crf="16", start="1", alpha="") -> None:
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    base = [need("ffmpeg"), "-y", "-hide_banner", "-loglevel", "error", "-framerate", fps, "-start_number", start, "-i", pattern]
    codec = {"webm": ["-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "24", "-auto-alt-ref", "0"],
             "prores": ["-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le"]}.get(
        alpha, ["-c:v", "libx264", "-preset", "slow", "-crf", crf, "-pix_fmt", "yuv420p", "-movflags", "+faststart"])
    run([*base, *codec, out])


def concat(out, inputs, w, h, fps) -> None:
    cmd, parts, maps = [need("ffmpeg"), "-y", "-hide_banner", "-loglevel", "error"], [], ""
    for i, f in enumerate(inputs):
        cmd += ["-i", f]
        parts.append(f"[{i}:v]scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,"
                     f"fps={fps},format=yuv420p[v{i}]")
        maps += f"[v{i}]"
    graph = ";".join(parts) + f";{maps}concat=n={len(inputs)}:v=1:a=0[v]"
    run([*cmd, "-filter_complex", graph, "-map", "[v]", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", "-an", out])


def mux(video, audio, out) -> None:
    run([need("ffmpeg"), "-y", "-hide_banner", "-loglevel", "error", "-i", video, "-i", audio, "-map", "0:v:0", "-map", "1:a:0",
         "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest", out])


def contact_sheet(video: Path, out: Path, every: float = 1.0, cols: int = 6, height: int = 480) -> None:
    """Frames taken from the real MP4, tiled into one PNG for a visual check."""
    dur = validate(video)["duration"]
    n = max(1, int(dur / every))
    rows = -(-n // cols)
    out.parent.mkdir(parents=True, exist_ok=True)
    run([need("ffmpeg"), "-y", "-hide_banner", "-loglevel", "error", "-i", video,
         "-vf", f"fps=1/{every},scale=-2:{height},tile={cols}x{rows}:padding=6", "-frames:v", "1", out])
