"""Local narration and dialogue on the CPU: Kokoro ONNX (English, Spanish, French, Hindi, Italian, Japanese, Portuguese,
Chinese) or Piper (German, or a Piper voice of your own). Nothing is sent anywhere.

Normally run through `studio voice <project>`. On its own:
  studio py media integrations/audio/narrate.py --script narration_script.json --out narration.wav
      [--engine auto|kokoro|piper] [--lang en|de|es|fr|hi|it|ja|pt|zh|ar] [--voice am_michael] [--speed 1.05] [--stems]
  studio py media integrations/audio/narrate.py --list-voices

Script JSON:
  {"lang": "en",
   "speakers": {"host":  {"voice": "am_michael", "speed": 1.0}, "robot": {"voice": "bm_george", "speed": 1.08}},   (optional)
   "segments": [{"id": "s1", "speaker": "host", "text": "...", "pause_after": 0.35}, ...]}
  A plain .txt works too (one segment per non-empty line).

Writes <out> (24 kHz mono WAV, peak -1 dBFS), <out>.timing.json (start and end of every segment) and with --stems one WAV
per speaker (<out stem>.<speaker>.wav, other speakers silent) for lip sync.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

from core.paths import ENVS, MODELS, TEMP

KOKORO_MODEL = MODELS / "kokoro" / "kokoro-v1.0.onnx"
KOKORO_VOICES = MODELS / "kokoro" / "voices-v1.0.bin"
PIPER = ENVS / "piper" / "Scripts" / "piper.exe"
PIPER_DIR = MODELS / "piper"
SR = 24000

KOKORO_LANG = {"en": "en-us", "en-us": "en-us", "en-gb": "en-gb", "es": "es", "fr": "fr-fr", "hi": "hi", "it": "it",
               "ja": "ja", "pt": "pt-br", "zh": "cmn"}
KOKORO_DEFAULT_VOICE = {"en": "am_michael", "en-us": "am_michael", "en-gb": "bm_george", "es": "em_alex", "fr": "ff_siwis",
                        "hi": "hm_omega", "it": "im_nicola", "ja": "jm_kumo", "pt": "pm_alex", "zh": "zm_yunxi"}
PIPER_DEFAULT_VOICE = {"de": "de_DE-thorsten-medium"}


def base_lang(lang: str) -> str:
    return lang.lower().split("-")[0] if lang.lower() not in ("en-gb",) else "en-gb"


class Voices:
    def __init__(self):
        self._kokoro = None
        self.last = {}  # engine used for the last segment

    @property
    def kokoro(self):
        if self._kokoro is None:
            from kokoro_onnx import Kokoro
            self._kokoro = Kokoro(str(KOKORO_MODEL), str(KOKORO_VOICES))
        return self._kokoro

    def engine_for(self, engine: str, lang: str) -> str:
        if engine != "auto":
            return engine
        return "kokoro" if base_lang(lang) in KOKORO_LANG or lang in KOKORO_LANG else "piper"

    def speak(self, text: str, engine: str, voice: str | None, lang: str, speed: float) -> np.ndarray:
        eng = self.engine_for(engine, lang)
        bl = base_lang(lang)
        self.last = {"engine": eng}
        if eng == "kokoro":
            v = voice or KOKORO_DEFAULT_VOICE.get(lang, KOKORO_DEFAULT_VOICE.get(bl, "am_michael"))
            if v not in self.kokoro.get_voices():
                raise SystemExit(f"ERROR: unknown Kokoro voice {v!r}. Available: {' '.join(sorted(self.kokoro.get_voices()))}")
            audio, sr = self.kokoro.create(text, voice=v, speed=speed, lang=KOKORO_LANG.get(lang, KOKORO_LANG.get(bl, "en-us")))
            audio = np.asarray(audio, dtype=np.float32)
        else:
            v = voice or PIPER_DEFAULT_VOICE.get(bl) or next((p.stem for p in sorted(PIPER_DIR.glob(f"{bl}_*.onnx"))), None)  # a voice that the user put there
            if not v:
                raise SystemExit(f"ERROR: no voice for language {lang!r}. Kokoro speaks {', '.join(sorted(KOKORO_LANG))}; Piper speaks de, and any language for which you put a Piper voice into {PIPER_DIR}.")
            model = Path(v) if Path(v).suffix == ".onnx" else PIPER_DIR / f"{v}.onnx"
            if not model.exists():
                raise SystemExit(f"ERROR: the voice {model.stem} is not installed. German: studio setup --standard")
            with tempfile.TemporaryDirectory(dir=TEMP) as td:
                txt, wav = Path(td) / "in.txt", Path(td) / "out.wav"
                txt.write_text(text, encoding="utf-8")
                subprocess.run([str(PIPER), "-m", str(model), "-i", str(txt), "-f", str(wav), "--length-scale", f"{1.0 / speed:.3f}"],
                               check=True, capture_output=True)
                audio, sr = sf.read(wav, dtype="float32")
            if audio.ndim > 1:
                audio = audio.mean(axis=1)
        return self._to_sr(audio, sr)

    @staticmethod
    def _to_sr(audio: np.ndarray, sr: int) -> np.ndarray:
        if sr != SR:
            from math import gcd
            g = gcd(int(sr), SR)
            audio = resample_poly(audio, SR // g, int(sr) // g).astype(np.float32)
        return audio


def load_script(path: Path) -> dict:
    if path.suffix.lower() == ".json":
        return json.loads(path.read_text(encoding="utf-8-sig"))
    lines = [l.strip() for l in path.read_text(encoding="utf-8-sig").splitlines() if l.strip()]
    return {"segments": [{"id": f"s{i + 1}", "text": t, "pause_after": 0.35} for i, t in enumerate(lines)]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--script", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--engine", default="auto", choices=["auto", "kokoro", "piper"])
    ap.add_argument("--voice")
    ap.add_argument("--speed", type=float, default=1.0)
    ap.add_argument("--lang", default="en")
    ap.add_argument("--lead-in", type=float, default=0.0, help="silence before first segment (s)")
    ap.add_argument("--stems", action="store_true", help="also write one WAV per speaker")
    ap.add_argument("--list-voices", action="store_true")
    args = ap.parse_args()

    voices = Voices()
    if args.list_voices:
        print("kokoro:", " ".join(sorted(voices.kokoro.get_voices())))
        print("piper:", " ".join(sorted(p.stem for p in PIPER_DIR.glob("*.onnx"))))
        return
    if not args.script or not args.out:
        ap.error("--script and --out are required")

    data = load_script(args.script)
    lang = data.get("lang", args.lang)
    speakers = data.get("speakers", {})
    segs = data["segments"]
    t = args.lead_in
    pieces = []  # (start_sample, audio, speaker)
    timing = []
    for seg in segs:
        sp = seg.get("speaker", "narrator")
        cfg = {**speakers.get(sp, {}), **{k: seg[k] for k in ("engine", "voice", "speed", "lang") if k in seg}}
        engine = cfg.get("engine", args.engine)
        voice = cfg.get("voice", args.voice if sp == "narrator" or not speakers else None)
        seg_lang = cfg.get("lang", lang)
        audio = voices.speak(seg["text"], engine, voice, seg_lang, float(cfg.get("speed", args.speed)))
        dur = len(audio) / SR
        pieces.append((int(round(t * SR)), audio, sp))
        timing.append({"id": seg["id"], "speaker": sp, "text": seg["text"], "start": round(t, 3), "end": round(t + dur, 3),
                       "lang": seg_lang, **voices.last, **({"card": seg["card"]} if "card" in seg else {})})
        t += dur + float(seg.get("pause_after", 0.3))
    total = int(round(t * SR))
    full = np.zeros(total, dtype=np.float32)
    for start, audio, _ in pieces:
        full[start:start + len(audio)] += audio
    gain = 10 ** (-1 / 20) / (float(np.max(np.abs(full))) or 1.0)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    sf.write(args.out, full * gain, SR, subtype="PCM_16")
    stems = {}
    if args.stems:
        for sp in sorted({p[2] for p in pieces}):
            st = np.zeros(total, dtype=np.float32)
            for start, audio, s in pieces:
                if s == sp:
                    st[start:start + len(audio)] += audio
            path = args.out.with_name(f"{args.out.stem}.{sp}.wav")
            sf.write(path, st * gain, SR, subtype="PCM_16")
            stems[sp] = path.name
    meta = {"lang": lang, "speakers": speakers, "sample_rate": SR, "duration": round(total / SR, 3), "segments": timing,
            "voice": args.voice, "speed": args.speed, "stems": stems}
    Path(str(args.out) + ".timing.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"out": str(args.out), "duration": meta["duration"], "segments": len(timing),
                      "engines": sorted({x["engine"] for x in timing}), "stems": list(stems)}))


if __name__ == "__main__":
    main()
