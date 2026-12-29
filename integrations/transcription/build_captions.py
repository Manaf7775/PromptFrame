"""Generate a HyperFrames captions sub-composition from word timings (word_timings.py output).

Usage (normally through `studio voice`):
  studio py media integrations/transcription/build_captions.py --words production/words.json --out compositions/captions.html \
      --width 1080 --height 1920 [--top 1240] [--max-words 3] [--size 62] [--accent #2E8BFF]
      [--lang en|de|ar|…] [--style bold|pop|box|clean|ink|panel] [--font Inter] [--font-file path.ttf]

One group visible at a time, the spoken word highlighted, a hard kill at each group's end. Right-to-left languages
(ar, he, fa, ur) get `direction: rtl` and an Arabic-capable font (Noto Sans Arabic, OFL, embedded from
assets/fonts and copied into the project's assets/fonts so the render never depends on system fonts).

Styles (shared design library, see templates/_shared/DESIGN.md):
  bold  — heavy white type, accent colour on the spoken word (default)
  pop   — spoken word scales up 1.12 and takes the accent colour
  box   — spoken word sits on an accent-coloured pill
  clean — medium weight, no shadow, subtle accent (calm explainers)
"""
from __future__ import annotations

import argparse
import html
import json
import shutil
from pathlib import Path

from core.paths import FONTS

NOTO = FONTS / "noto-sans-arabic" / "NotoSansArabic-Variable.ttf"
RTL = {"ar", "he", "fa", "ur"}
FONT_FOR_LANG = {"ar": NOTO, "fa": NOTO, "ur": NOTO}
STYLES = {
    "bold": {"weight": 900, "shadow": "0 4px 18px rgba(0,0,0,0.85)", "scale": 1.0, "box": False},
    "pop": {"weight": 900, "shadow": "0 4px 18px rgba(0,0,0,0.85)", "scale": 1.12, "box": False},
    "box": {"weight": 800, "shadow": "0 3px 12px rgba(0,0,0,0.6)", "scale": 1.0, "box": True},
    "clean": {"weight": 600, "shadow": "none", "scale": 1.0, "box": False},
    "ink": {"weight": 800, "shadow": "none", "scale": 1.06, "box": False},
    "panel": {"weight": 800, "shadow": "none", "scale": 1.0, "box": False, "bg": "rgba(18,19,22,0.78)"},
}


def groups(words, max_words):
    out, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        gap = words[i + 1]["start"] - w["end"] if i + 1 < len(words) else 9
        if len(cur) >= max_words or w["text"][-1:] in ".,!?;:،؛؟" or gap >= 0.15:
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    i = 1
    while i < len(out):  # a group that would flash for less than 0.3 s joins the one before it
        until = out[i + 1][0]["start"] if i + 1 < len(out) else 1e9
        if until - out[i][0]["start"] < 0.3 and out[i][0]["start"] - out[i - 1][-1]["end"] < 0.15 and out[i - 1][-1]["text"][-1:] not in ".!?؟":
            out[i - 1] += out.pop(i)
        else:
            i += 1
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--words", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--width", type=int, default=1080)
    ap.add_argument("--height", type=int, default=1920)
    ap.add_argument("--top", type=int, default=1240)
    ap.add_argument("--max-words", type=int, default=3)
    ap.add_argument("--size", type=int, default=62)
    ap.add_argument("--accent", default="#2E8BFF")
    ap.add_argument("--ink", default="#F2F5FF")
    ap.add_argument("--font", default="")
    ap.add_argument("--font-file", type=Path)
    ap.add_argument("--lang", default="en")
    ap.add_argument("--style", default="bold", choices=sorted(STYLES))
    ap.add_argument("--id", default="captions")
    a = ap.parse_args()

    lang = a.lang.lower().split("-")[0]
    rtl = lang in RTL
    st = STYLES[a.style]
    font_file = a.font_file or FONT_FOR_LANG.get(lang)
    font_face, family = "", a.font or "Inter"
    if font_file:
        proj = a.out.resolve().parent.parent
        dst = proj / "assets" / "fonts" / font_file.name
        dst.parent.mkdir(parents=True, exist_ok=True)
        if not dst.exists():
            shutil.copy2(font_file, dst)
        family = a.font or "StudioCaption"
        font_face = (f'    @font-face {{ font-family: "{family}"; src: url("assets/fonts/{font_file.name}"); '
                     f'font-weight: 100 900; font-display: block; }}\n')

    words = json.loads(a.words.read_text(encoding="utf-8-sig"))
    gs = groups(words, a.max_words)
    spans, js = [], []
    hi_on = f'color: "{a.accent}"' if not st["box"] else f'backgroundColor: "{a.accent}", color: "#0A0F1E"'
    hi_off = f'color: "{a.ink}"' if not st["box"] else f'backgroundColor: "rgba(0,0,0,0)", color: "{a.ink}"'
    if st["scale"] != 1.0:
        hi_on += f', scale: {st["scale"]}'
        hi_off += ", scale: 1"
    for gi, g in enumerate(gs):
        start = max(0.1, g[0]["start"] - 0.04)
        nxt = gs[gi + 1][0]["start"] - 0.04 if gi + 1 < len(gs) else g[-1]["end"] + 0.3
        end = min(nxt, max(start + 0.3, g[-1]["end"] + 0.6))  # never longer than the next group's start, or both show at once
        ws = "".join(f'<span id="cw{gi}_{wi}" class="cw">{html.escape(w["text"])}</span> ' for wi, w in enumerate(g))
        spans.append(f'    <div id="cg{gi}" class="cg"><span class="cb">{ws.strip()}</span></div>')
        js.append(f'    tl.fromTo("#cg{gi}", {{ opacity: 0, y: 14 }}, {{ opacity: 1, y: 0, duration: 0.1, ease: "power2.out" }}, {start:.3f});')
        for wi, w in enumerate(g):
            js.append(f'    tl.fromTo("#cw{gi}_{wi}", {{ {hi_off} }}, {{ {hi_on}, duration: 0.06 }}, {max(start, w["start"]):.3f});')
            if wi + 1 < len(g):
                on = max(start, w["start"])
                js.append(f'    tl.to("#cw{gi}_{wi}", {{ {hi_off}, duration: 0.06 }}, {max(g[wi + 1]["start"], on + 0.07):.3f});')
        js.append(f'    tl.to("#cg{gi}", {{ opacity: 0, duration: 0.08, ease: "power2.in" }}, {end - 0.08:.3f});')
        js.append(f'    tl.set("#cg{gi}", {{ opacity: 0, visibility: "hidden" }}, {end:.3f});')
    total = gs[-1][-1]["end"] + 1.0
    pad = "0.02em 0.18em" if st["box"] else "0 0.05em"
    doc = f"""<template>
  <style>
{font_face}    #root {{ position: absolute; inset: 0; pointer-events: none; }}
    .cg {{ position: absolute; left: 60px; top: {a.top}px; width: {a.width - 120}px; text-align: center; opacity: 0;
      font-family: "{family}", "Inter", sans-serif; font-weight: {st["weight"]}; font-size: {a.size}px; line-height: {1.62 if rtl else 1.18};
      letter-spacing: {"0" if rtl else "-0.01em"}; color: {a.ink}; text-shadow: {st["shadow"]}; overflow: visible;
      direction: {"rtl" if rtl else "ltr"}; unicode-bidi: plaintext; }}
    .cb {{ display: inline-block; {("background: " + st["bg"] + "; padding: 0.12em 0.42em 0.16em; border-radius: 0.32em;") if st.get("bg") else ""} }}
    .cw {{ display: inline-block; padding: {pad}; {"line-height: 1.62;" if rtl else ""} border-radius: 0.22em; transform-origin: 50% 70%; }}
  </style>
  <div id="root" data-composition-id="{a.id}" data-width="{a.width}" data-height="{a.height}" lang="{lang}">
{chr(10).join(spans)}
  </div>
  <script>
    const tl = gsap.timeline({{ paused: true }});
{chr(10).join(js)}
    tl.to({{}}, {{ duration: 0.01 }}, {total:.3f});
    window.__timelines["{a.id}"] = tl;
  </script>
</template>
"""
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(doc, encoding="utf-8")
    print(json.dumps({"groups": len(gs), "out": str(a.out), "lang": lang, "rtl": rtl, "style": a.style,
                      "font": family + (f" ({font_file.name})" if font_file else "")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
