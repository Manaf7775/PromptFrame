"""Thumbnail or cover from a video frame (or an image) and a bold headline.

  studio thumbnail --video final.mp4 --at 1.0 --title "ONE PROMPT ONE VIDEO" --out thumb.jpg
      [--size 1280x720] [--accent "#2E8BFF"] [--font path.ttf] [--dim 0.4]

Takes the sharpest frame within one second of --at, crops it to the target size, darkens the text side and sets the headline
with the last word in the accent colour. Default font: Inter Black (SIL Open Font License), bundled with the templates.
"""
from __future__ import annotations

import argparse
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from core.paths import SHARED, TEMP

FONT = SHARED / "fonts" / "Inter-Variable.ttf"


def load_font(path, size):
    f = ImageFont.truetype(str(path), size)
    if Path(path) == FONT:
        f.set_variation_by_axes([min(32, max(14, size)), 900])  # optical size, weight
    return f


def best_frame(video, at):
    best, best_s = None, -1.0
    with tempfile.TemporaryDirectory(dir=TEMP) as td:
        for k, t in enumerate(np.linspace(max(0, at - 1), at + 1, 9)):
            p = Path(td) / f"f{k}.png"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1", str(p)], check=False)
            if not p.exists():
                continue
            img = Image.open(p).convert("RGB")
            g = np.asarray(img.convert("L"), np.float32)
            lap = 4 * g[1:-1, 1:-1] - g[:-2, 1:-1] - g[2:, 1:-1] - g[1:-1, :-2] - g[1:-1, 2:]
            if lap.var() > best_s:
                best, best_s = img.copy(), float(lap.var())
    return best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", type=Path)
    ap.add_argument("--image", type=Path)
    ap.add_argument("--at", type=float, default=1.0)
    ap.add_argument("--title", required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--size", default="1280x720")
    ap.add_argument("--accent", default="#2E8BFF")
    ap.add_argument("--font")
    ap.add_argument("--dim", type=float, default=0.0, help="extra global darkening 0-0.8 when the frame is busy")
    a = ap.parse_args()
    W, H = (int(x) for x in a.size.lower().split("x"))
    img = Image.open(a.image).convert("RGB") if a.image else best_frame(a.video, a.at)
    if img is None:
        raise SystemExit("could not read a frame")
    s = max(W / img.width, H / img.height)
    img = img.resize((int(img.width * s + 0.5), int(img.height * s + 0.5)), Image.LANCZOS)
    l, t = (img.width - W) // 2, (img.height - H) // 2
    img = img.crop((l, t, l + W, t + H))
    # Darken the left/top 60% for text legibility.
    grad = np.zeros((H, W), np.float32)
    if H > W:  # portrait: darken the top half, where the headline goes
        grad[:] = np.clip(1 - np.linspace(0, 1, H) / 0.6, 0, 1)[:, None] * 0.85
    else:
        grad[:] = np.clip(1 - np.linspace(0, 1, W) / 0.75, 0, 1)[None, :] * 0.7
    arr = np.asarray(img).astype(np.float32) * (1 - grad[..., None]) * (1 - a.dim)
    img = Image.fromarray(arr.clip(0, 255).astype(np.uint8))
    d = ImageDraw.Draw(img)
    words = a.title.upper().split()
    font_path = a.font or FONT
    margin = int(W * 0.08)
    max_w = W - 2 * margin
    size = int(H * 0.16) if H <= W else int(W * 0.15)

    def layout(sz):
        f = load_font(font_path, sz)
        out, cur = [], []
        for w in words:
            trial = cur + [w]
            if cur and d.textlength(" ".join(trial), font=f) > max_w:
                out.append(cur)
                cur = [w]
            else:
                cur = trial
        if cur:
            out.append(cur)
        widest = max(d.textlength(" ".join(l), font=f) for l in out)
        return f, out, widest

    font, lines, widest = layout(size)
    while (widest > max_w or len(lines) * size * 1.02 > H * 0.5) and size > 24:
        size -= 4
        font, lines, widest = layout(size)
    y = int(H * 0.12)
    for li, line in enumerate(lines):
        x = margin
        for wi, w in enumerate(line):
            accent = li == len(lines) - 1 and wi == len(line) - 1
            d.text((x, y), w, font=font, fill=a.accent if accent else "#F2F5FF", stroke_width=max(2, size // 30), stroke_fill="#05060B")
            x += d.textlength(w + " ", font=font)
        y += int(size * 1.02)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    img.save(a.out, quality=92)
    print(f"thumbnail {W}x{H} -> {a.out} ")


if __name__ == "__main__":
    main()
