"""Automatic footage-to-reel editor (local, FFmpeg + PySceneDetect). Runs in the vision environment (Standard profile):
  studio py vision integrations/vision/edit_footage.py <clip1> [clip2 ...] --out exports/REEL.mp4
      [--duration 20] [--format vertical|youtube|square] [--music track.mp3] [--keep-audio] [--min-shot 0.8] [--max-shot 2.5]

What it does: detects shots in every input, scores each shot by motion energy and sharpness, keeps the best
shots (in source order) until the target duration, trims each to [min,max] seconds, reframes to the preset
(centre crop + scale, no stretching), concatenates with hard cuts, and mixes either the source audio or a music bed
(loudness-normalised to -14 LUFS, faded out). Writes <out> and <out>.edl.json (the cut list) so the edit can be
rebuilt in HyperFrames/Remotion by hand.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np
from scenedetect import ContentDetector, detect

PRESETS = {"vertical": (1080, 1920), "youtube": (1920, 1080), "square": (1080, 1080)}


def score_shot(path, start, end):
    cap = cv2.VideoCapture(str(path))
    vals, sharp, prev = [], [], None
    for t in np.linspace(start, end, num=6, endpoint=False):
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, f = cap.read()
        if not ok:
            continue
        g = cv2.cvtColor(cv2.resize(f, (192, 108)), cv2.COLOR_BGR2GRAY)
        sharp.append(cv2.Laplacian(g, cv2.CV_64F).var())
        if prev is not None:
            vals.append(np.abs(g.astype(int) - prev.astype(int)).mean())
        prev = g
    cap.release()
    if not sharp:
        return 0.0
    bright = prev.mean() if prev is not None else 0
    penalty = 0.2 if bright < 20 else 1.0  # near-black shots rarely help a reel
    return float((np.mean(vals) if vals else 0) * 0.6 + np.log1p(np.mean(sharp)) * 0.4) * penalty


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("inputs", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--duration", type=float, default=20)
    ap.add_argument("--format", default="vertical", choices=PRESETS)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--music", type=Path)
    ap.add_argument("--keep-audio", action="store_true")
    ap.add_argument("--min-shot", type=float, default=0.8)
    ap.add_argument("--max-shot", type=float, default=2.5)
    a = ap.parse_args()
    W, H = PRESETS[a.format]

    shots = []
    for src in a.inputs:
        scenes = detect(str(src), ContentDetector(threshold=27))
        if not scenes:
            dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(src)],
                                       capture_output=True, text=True).stdout.strip() or 0)
            scenes_s = [(0.0, dur)]
        else:
            scenes_s = [(s[0].seconds, s[1].seconds) for s in scenes]
        for s, e in scenes_s:
            if e - s < a.min_shot:
                continue
            mid = (s + e) / 2
            half = min(a.max_shot, e - s) / 2
            st, en = mid - half, mid + half
            shots.append({"src": str(src), "start": round(st, 3), "end": round(en, 3), "score": score_shot(src, st, en)})

    ranked = sorted(shots, key=lambda x: -x["score"])
    chosen, total = [], 0.0
    for sh in ranked:
        if total >= a.duration:
            break
        chosen.append(sh)
        total += sh["end"] - sh["start"]
    order = {str(p): i for i, p in enumerate(a.inputs)}
    chosen.sort(key=lambda x: (order[x["src"]], x["start"]))
    if not chosen:
        raise SystemExit("No usable shots found")

    vf = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={a.fps},format=yuv420p,setsar=1"
    with tempfile.TemporaryDirectory() as td:
        parts = []
        for i, sh in enumerate(chosen):
            p = Path(td) / f"p{i:03d}.mp4"
            cmd = ["ffmpeg", "-v", "error", "-y", "-ss", str(sh["start"]), "-to", str(sh["end"]), "-i", sh["src"], "-vf", vf,
                   "-c:v", "libx264", "-preset", "medium", "-crf", "18"]
            cmd += (["-c:a", "aac", "-ar", "48000", "-ac", "2"] if a.keep_audio else ["-an"])
            subprocess.run(cmd + [str(p)], check=True)
            parts.append(p)
        lst = Path(td) / "list.txt"
        lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
        joined = Path(td) / "joined.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(joined)], check=True)
        a.out.parent.mkdir(parents=True, exist_ok=True)
        if a.music:
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(joined), "-i", str(a.music), "-filter_complex",
                            f"[1:a]atrim=0:{total},loudnorm=I=-14:TP=-1.5,afade=t=out:st={max(0, total - 1.5)}:d=1.5[m]",
                            "-map", "0:v", "-map", "[m]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", str(a.out)], check=True)
        elif a.keep_audio:
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(joined), "-af", "loudnorm=I=-14:TP=-1.5", "-c:v", "copy",
                            "-c:a", "aac", "-b:a", "192k", str(a.out)], check=True)
        else:
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(joined), "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                            "-c:v", "copy", "-c:a", "aac", "-shortest", str(a.out)], check=True)
    Path(str(a.out) + ".edl.json").write_text(json.dumps({"format": a.format, "shots": chosen}, indent=1), encoding="utf-8")
    print(json.dumps({"out": str(a.out), "shots": len(chosen), "duration": round(total, 2)}))


if __name__ == "__main__":
    main()
