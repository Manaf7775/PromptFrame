"""Reference / QA video analysis (local, CPU). Runs in the vision environment (Standard profile):
  studio py vision integrations/vision/analyze_video.py <video> --out <dir> [--compare ref.png --at 3.2]

Writes <out>/report.json and <out>/contact_sheet.jpg (+ per-scene keyframes). Reports:
metadata, aspect ratio, scene cuts and durations (editing rhythm), cuts per minute, representative frames,
dominant colour palette per scene, mean brightness / black frames, static or duplicated frames, motion energy,
audio presence / silence / clipping (via ffmpeg), and optional SSIM against a reference frame.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
from pathlib import Path

import cv2
import numpy as np
from scenedetect import ContentDetector, detect
from skimage.metrics import structural_similarity as ssim


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def audio_stats(path):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af",
                        "silencedetect=noise=-50dB:d=0.8,ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True)
    err = r.stderr
    lufs = re.findall(r"^\s+I:\s+(-?[\d.]+) LUFS", err, re.M)
    peak = re.findall(r"^\s+Peak:\s+(-?[\d.]+|-inf) dBFS", err, re.M)
    sil = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", err)]
    return {"lufs_integrated": float(lufs[-1]) if lufs else None, "true_peak_dbtp": peak[-1] if peak else None,
            "silence_starts": sil, "clipping_risk": bool(peak and peak[-1] != "-inf" and float(peak[-1]) > -0.5)}


def palette(img, k=5):
    small = cv2.resize(img, (96, 96)).reshape(-1, 3).astype(np.float32)
    _, labels, centers = cv2.kmeans(small, k, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 1.0), 3,
                                    cv2.KMEANS_PP_CENTERS)
    counts = np.bincount(labels.flatten(), minlength=k)
    order = np.argsort(-counts)
    return [{"hex": "#%02X%02X%02X" % tuple(int(c) for c in centers[i][::-1]), "share": round(float(counts[i] / counts.sum()), 3)}
            for i in order]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--threshold", type=float, default=27.0)
    ap.add_argument("--compare", type=Path, help="reference frame image to compare against")
    ap.add_argument("--at", type=float, default=0.0, help="time (s) of the frame to compare")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)

    meta = probe(a.video)
    v = next(s for s in meta["streams"] if s["codec_type"] == "video")
    has_audio = any(s["codec_type"] == "audio" for s in meta["streams"])
    num, den = (int(x) for x in v["r_frame_rate"].split("/"))
    fps = num / den if den else 0
    dur = float(meta["format"]["duration"])
    w, h = int(v["width"]), int(v["height"])
    g = math.gcd(w, h)

    scenes = detect(str(a.video), ContentDetector(threshold=a.threshold))
    cuts = [(s[0].seconds, s[1].seconds) for s in scenes] or [(0.0, dur)]

    cap = cv2.VideoCapture(str(a.video))
    step = max(1, int(round(fps / 5)))  # sample 5 fps
    prev, motion, black, static_run, statics, idx = None, [], [], 0, [], 0
    while True:
        ok = cap.grab()
        if not ok:
            break
        if idx % step == 0:
            _, frame = cap.retrieve()
            gray = cv2.cvtColor(cv2.resize(frame, (160, int(160 * h / w))), cv2.COLOR_BGR2GRAY)
            t = idx / fps
            if gray.mean() < 8:
                black.append(round(t, 2))
            if prev is not None:
                diff = float(np.abs(gray.astype(np.int16) - prev.astype(np.int16)).mean())
                motion.append(diff)
                static_run = static_run + 1 if diff < 0.4 else 0
                if static_run == 10:  # ~2 s unchanged
                    statics.append(round(t - 2, 2))
            prev = gray
        idx += 1

    scene_reports, thumbs = [], []
    for i, (s, e) in enumerate(cuts):
        mid = (s + e) / 2
        cap.set(cv2.CAP_PROP_POS_MSEC, mid * 1000)
        ok, frame = cap.read()
        if not ok:
            continue
        p = a.out / f"scene_{i:02d}.jpg"
        cv2.imwrite(str(p), frame)
        thumbs.append(cv2.resize(frame, (240, int(240 * h / w))))
        scene_reports.append({"index": i, "start": round(s, 3), "end": round(e, 3), "duration": round(e - s, 3),
                              "keyframe": p.name, "brightness": round(float(frame.mean()), 1), "palette": palette(frame)})

    compare = None
    if a.compare:
        cap.set(cv2.CAP_PROP_POS_MSEC, a.at * 1000)
        ok, frame = cap.read()
        ref = cv2.imread(str(a.compare))
        if ok and ref is not None:
            ref = cv2.resize(ref, (frame.shape[1], frame.shape[0]))
            compare = {"at": a.at, "ssim": round(float(ssim(cv2.cvtColor(ref, cv2.COLOR_BGR2GRAY), cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY))), 4)}
    cap.release()

    if thumbs:
        cols = min(6, len(thumbs))
        rows = math.ceil(len(thumbs) / cols)
        th, tw = thumbs[0].shape[:2]
        sheet = np.zeros((rows * th, cols * tw, 3), np.uint8)
        for i, t in enumerate(thumbs):
            r, c = divmod(i, cols)
            sheet[r * th:r * th + t.shape[0], c * tw:c * tw + t.shape[1]] = t[:th, :tw]
        cv2.imwrite(str(a.out / "contact_sheet.jpg"), sheet)

    durs = [c[1] - c[0] for c in cuts]
    report = {
        "file": str(a.video), "duration": dur, "width": w, "height": h, "aspect": f"{w // g}:{h // g}", "fps": round(fps, 3),
        "video_codec": v.get("codec_name"), "has_audio": has_audio,
        "editing": {"scene_count": len(cuts), "cuts_per_minute": round(60 * max(0, len(cuts) - 1) / dur, 1) if dur else 0,
                    "mean_shot": round(float(np.mean(durs)), 2), "shortest_shot": round(min(durs), 2), "longest_shot": round(max(durs), 2)},
        "motion": {"mean": round(float(np.mean(motion)), 2) if motion else 0, "max": round(float(np.max(motion)), 2) if motion else 0},
        "black_frames_at": black[:50], "static_stretches_at": statics,
        "audio": audio_stats(a.video) if has_audio else None,
        "scenes": scene_reports, "compare": compare,
    }
    (a.out / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("duration", "aspect", "fps", "editing", "motion", "audio")}, indent=1))


if __name__ == "__main__":
    main()
