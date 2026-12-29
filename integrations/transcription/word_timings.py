"""Word-level timestamps for a narration WAV using local whisper.cpp, aligned to the known script.

Usage:
  studio py media integrations/transcription/word_timings.py --wav narration.wav --script narration_script.json --out words.json [--srt out.srt --vtt out.vtt]

The script's words are the source of truth for spelling; whisper only supplies timing.
Words are matched by position after normalising (lowercase, letters/digits only). If whisper merges or
splits a word, timings are interpolated across the unmatched run so every script word gets a time.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import tempfile
from pathlib import Path

import unicodedata

from core.paths import MODELS, TEMP, TOOLS

WHISPER = TOOLS / "whisper" / "whisper-cli.exe"
MODEL_EN = MODELS / "whisper" / "ggml-base.en.bin"
MODEL_MULTI = MODELS / "whisper" / "ggml-base.bin"
_AR_FOLD = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه", "ؤ": "و", "ئ": "ي", "ـ": None})
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def norm(w: str) -> str:
    """Unicode-aware match key: NFKC, casefold (ß -> ss), Arabic letter variants folded, diacritics/tatweel removed,
    Arabic-Indic digits -> ASCII, punctuation dropped. Works for English, German, Arabic and other scripts."""
    w = unicodedata.normalize("NFKC", w).casefold().translate(_AR_FOLD).translate(_DIGITS)
    w = "".join(c for c in unicodedata.normalize("NFD", w) if unicodedata.category(c) != "Mn")
    return "".join(c for c in w if c.isalnum())


def pick_model(lang: str, model: str | None) -> tuple[Path, str]:
    if model:
        return Path(model), lang
    return (MODEL_EN, "en") if lang.lower().startswith("en") else (MODEL_MULTI, lang.lower().split("-")[0])


def script_words(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    out = []
    for seg in data["segments"]:
        for w in seg["text"].split():
            out.append({"text": w, "seg": seg["id"]})
    return out


def whisper_words(wav: Path, model: Path = MODEL_EN, lang: str = "en") -> list[dict]:
    TEMP.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=TEMP) as td:
        base = Path(td) / "w"
        cmd = [str(WHISPER), "-m", str(model), "-f", str(wav), "-ml", "1", "-sow", "-oj", "-of", str(base), "-np"]
        if model != MODEL_EN:
            cmd += ["-l", lang]
        subprocess.run(cmd, check=True, capture_output=True)
        data = json.loads((base.with_suffix(".json")).read_text(encoding="utf-8", errors="replace"))
    words = []
    for s in data["transcription"]:
        t = s["text"].strip()
        if not norm(t):
            continue
        words.append({"text": t, "start": s["offsets"]["from"] / 1000, "end": s["offsets"]["to"] / 1000})
    return words


def align(sw: list[dict], ww: list[dict]) -> list[dict]:
    # Greedy sequential alignment on normalised text with small lookahead.
    res = [None] * len(sw)
    j = 0
    for i, w in enumerate(sw):
        target = norm(w["text"])
        for k in range(j, min(j + 4, len(ww))):
            if norm(ww[k]["text"]) == target:
                res[i] = (ww[k]["start"], ww[k]["end"])
                j = k + 1
                break
    # Same word count (typical for Arabic/German where spelling differs): trust whisper's position for unmatched
    # words as long as it stays monotonic with its neighbours.
    if len(ww) == len(sw):
        for i in range(len(res)):
            if res[i] is None:
                lo = res[i - 1][1] if i > 0 and res[i - 1] else 0.0
                nxt = next((r for r in res[i + 1:] if r), None)
                cand = (ww[i]["start"], ww[i]["end"])
                if cand[0] >= lo - 0.05 and (nxt is None or cand[1] <= nxt[0] + 0.05):
                    res[i] = cand
    # Interpolate gaps.
    i = 0
    while i < len(res):
        if res[i] is None:
            a = i
            while i < len(res) and res[i] is None:
                i += 1
            t0 = res[a - 1][1] if a > 0 else 0.0
            t1 = res[i][0] if i < len(res) else (ww[-1]["end"] if ww else t0 + 0.4 * (i - a))
            step = max(t1 - t0, 0.01) / (i - a)
            for n in range(a, i):
                res[n] = (t0 + step * (n - a), t0 + step * (n - a + 1))
        else:
            i += 1
    return [{"id": f"w{n}", "text": w["text"], "seg": w["seg"], "start": round(r[0], 3), "end": round(r[1], 3)}
            for n, (w, r) in enumerate(zip(sw, res))]


def ts(t: float, sep: str) -> str:
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h):02d}:{int(m):02d}:{int(s):02d}{sep}{int(round((s % 1) * 1000)):03d}"


def groups(words: list[dict], max_words: int = 3) -> list[list[dict]]:
    out, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= max_words or w["text"][-1:] in ".,!?;:،؛؟":
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--wav", required=True, type=Path)
    ap.add_argument("--script", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--srt", type=Path)
    ap.add_argument("--vtt", type=Path)
    ap.add_argument("--lang", default="en", help="en uses ggml-base.en; any other code uses the multilingual ggml-base")
    ap.add_argument("--model", help="explicit ggml model path")
    a = ap.parse_args()
    model, lang = pick_model(a.lang, a.model)
    sw, ww = script_words(a.script), whisper_words(a.wav, model, lang)
    words = align(sw, ww)
    matched = sum(1 for w in sw if any(norm(x["text"]) == norm(w["text"]) for x in ww))
    a.out.write_text(json.dumps(words, indent=1, ensure_ascii=False), encoding="utf-8")
    gs = groups(words)
    if a.srt:
        a.srt.write_text("\n".join(f"{n+1}\n{ts(g[0]['start'], ',')} --> {ts(g[-1]['end'], ',')}\n{' '.join(x['text'] for x in g)}\n"
                                   for n, g in enumerate(gs)), encoding="utf-8")
    if a.vtt:
        a.vtt.write_text("WEBVTT\n\n" + "\n".join(f"{ts(g[0]['start'], '.')} --> {ts(g[-1]['end'], '.')}\n{' '.join(x['text'] for x in g)}\n"
                                                  for g in gs), encoding="utf-8")
    print(json.dumps({"words": len(words), "whisper_words": len(ww), "matched_text": matched, "lang": lang, "model": model.name}))


if __name__ == "__main__":
    main()
