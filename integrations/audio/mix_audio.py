"""Mix and master a production soundtrack with FFmpeg: narration + music bed (auto-ducked under the voice) + placed SFX,
fades, and two-pass loudness normalisation. Output: 48 kHz stereo WAV ready for HyperFrames (<audio>) or `studio mux`.

  studio mix --out mix.wav --duration 30 [--voice narration.wav] [--music bed.wav --music-db -10]
      [--sfx whoosh.mp3@2.40 --sfx impact.mp3@12.0:-3 ...] [--target -14] [--tp -1.5] [--fade-in 0.3] [--fade-out 1.2] [--no-duck]

--sfx FILE@SECONDS[:GAIN_DB] places one effect at a film time. Ducking: the music drops ~8–10 dB while the voice
speaks (sidechain compressor, 15 ms attack, 350 ms release). Writes <out>.json with measured loudness.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
from pathlib import Path

FF = shutil.which("ffmpeg") or "ffmpeg"


def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode:
        raise SystemExit(p.stderr[-3000:])
    return p.stderr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--duration", type=float, required=True)
    ap.add_argument("--voice", type=Path)
    ap.add_argument("--voice-db", type=float, default=0.0)
    ap.add_argument("--music", type=Path)
    ap.add_argument("--music-db", type=float, default=-10.0)
    ap.add_argument("--sfx", action="append", default=[])
    ap.add_argument("--no-duck", action="store_true")
    ap.add_argument("--target", type=float, default=-14.0)
    ap.add_argument("--tp", type=float, default=-1.5)
    ap.add_argument("--fade-in", type=float, default=0.2)
    ap.add_argument("--fade-out", type=float, default=1.0)
    a = ap.parse_args()

    ins, chains, labels = [], [], []
    fmt = "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"
    d = a.duration
    idx = 0
    vlabel = None
    if a.voice:
        ins += ["-i", str(a.voice)]
        if a.music and not a.no_duck:
            chains.append(f"[{idx}:a]{fmt},volume={a.voice_db}dB,apad=whole_dur={d},asplit=2[vo][vsc]")
            vlabel = "vsc"
        else:
            chains.append(f"[{idx}:a]{fmt},volume={a.voice_db}dB,apad=whole_dur={d}[vo]")
        labels.append("[vo]")
        idx += 1
    if a.music:
        ins += ["-i", str(a.music)]
        m = f"[{idx}:a]{fmt},volume={a.music_db}dB,apad=whole_dur={d},atrim=0:{d}"
        if vlabel:
            chains.append(m + "[mb]")
            chains.append("[mb][vsc]sidechaincompress=threshold=0.015:ratio=7:attack=15:release=350:makeup=1[mu]")
        else:
            chains.append(m + "[mu]")
        labels.append("[mu]")
        idx += 1
    for k, spec in enumerate(a.sfx):
        mt = re.match(r"^(.*)@([\d.]+)(?::(-?[\d.]+))?$", spec)
        if not mt:
            raise SystemExit(f"bad --sfx {spec!r}; use FILE@SECONDS[:GAIN_DB]")
        f, t, g = mt.group(1), float(mt.group(2)), float(mt.group(3) or 0)
        ins += ["-i", f]
        ms = int(round(t * 1000))
        chains.append(f"[{idx}:a]{fmt},volume={g}dB,adelay={ms}|{ms}[s{k}]")
        labels.append(f"[s{k}]")
        idx += 1
    if not labels:
        raise SystemExit("nothing to mix")
    post = f"atrim=0:{d},afade=t=in:d={a.fade_in},afade=t=out:st={max(0, d - a.fade_out)}:d={a.fade_out}"
    chains.append(f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0:dropout_transition=0,{post}[pre]")
    graph = ";".join(chains)
    tmp = a.out.with_suffix(".premaster.wav")
    a.out.parent.mkdir(parents=True, exist_ok=True)
    run([FF, "-y", "-hide_banner", *ins, "-filter_complex", graph, "-map", "[pre]", "-c:a", "pcm_f32le", str(tmp)])
    # two-pass loudnorm
    lra = 11
    meas = run([FF, "-hide_banner", "-i", str(tmp), "-af", f"loudnorm=I={a.target}:TP={a.tp}:LRA={lra}:print_format=json", "-f", "null", "-"])
    j = json.loads(meas[meas.rfind("{"):meas.rfind("}") + 1])
    ln = (f"loudnorm=I={a.target}:TP={a.tp}:LRA={lra}:measured_I={j['input_i']}:measured_TP={j['input_tp']}:"
          f"measured_LRA={j['input_lra']}:measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true")
    run([FF, "-y", "-hide_banner", "-i", str(tmp), "-af", f"{ln},aresample=48000,alimiter=limit={10 ** (a.tp / 20):.4f}:level=disabled",
         "-ar", "48000", "-c:a", "pcm_s16le", str(a.out)])
    tmp.unlink(missing_ok=True)
    chk = run([FF, "-hide_banner", "-nostats", "-i", str(a.out), "-af", "ebur128=peak=true", "-f", "null", "-"])
    lufs = re.findall(r"^\s+I:\s+(-?[\d.]+) LUFS", chk, re.M)
    peak = re.findall(r"^\s+Peak:\s+(-?[\d.]+|-inf) dBFS", chk, re.M)
    res = {"out": str(a.out), "duration": d, "lufs_integrated": float(lufs[-1]) if lufs else None,
           "true_peak_dbtp": peak[-1] if peak else None, "inputs": len(labels), "ducked": bool(vlabel), "sfx": a.sfx}
    Path(str(a.out) + ".json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(json.dumps(res))


if __name__ == "__main__":
    main()
