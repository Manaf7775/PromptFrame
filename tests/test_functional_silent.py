"""Real pictures and sound: a film without narration from plan to video, with wipes that survive an edit of index.html."""
import contextlib
import io
import json
import re
import shutil
import unittest

from core import director, look, media, pipeline, quality
from core import manifest as mf
from core.paths import PREVIEWS, PROJECTS, STATE
from core.tools import need, run

NAME = "studio-selftest-silent"
COLOURS = ("#aa3333", "#33aa33", "#3333aa", "#aaaa33", "#33aaaa", "#aa33aa")
STEP = 1.5


@unittest.skipUnless(STATE.exists(), "nothing installed")
class SilentFilm(unittest.TestCase):
    @classmethod
    def clean(cls):
        shutil.rmtree(PROJECTS / NAME, ignore_errors=True)  # only this test's own project and files
        for f in PREVIEWS.glob(f"{NAME}*.mp4"):
            f.unlink()

    setUpClass = tearDownClass = clean

    def colour(self, video, t):
        """Average colour of the left and of the right half of the picture."""
        out = []
        for x in ("0", "iw/2"):
            f = PREVIEWS / f"{NAME}.rgb"
            run([need("ffmpeg"), "-y", "-loglevel", "error", "-ss", f"{t:.3f}", "-i", video, "-frames:v", "1", "-vf", f"crop=iw/2:ih:{x}:0,scale=1:1:flags=area,format=rgb24", "-f", "rawvideo", f])
            out.append(tuple(f.read_bytes()))
            f.unlink()
        return out

    def test_from_plan_to_video(self):
        p = director.plan(NAME, {"kinds": ["story"], "template": "explainer", "format": "vertical", "without": ["narration", "captions"]}, "a silent film about colours")
        self.assertEqual(p["status"], "ready", p)
        self.assertNotIn("narration", p["capabilities"])
        proj = mf.project(NAME)
        # somebody writes index.html anew: six scenes, the wipes are kept, the scene table is forgotten, and one cut is meant to be hard
        idx = proj / "index.html"
        html = re.sub(r"<script>window\.SCENES.*?</script>", "", idx.read_text(encoding="utf-8"), flags=re.S)
        html = re.sub(r'<div id="(?:intro|flow|layers|outro)".*?</div>', "", html, flags=re.S)
        total = STEP * len(COLOURS)
        html = re.sub(r'data-duration="18(?:\.0)?"', f'data-duration="{total:g}"', html)
        hosts = "".join(f'<div id="c{i}" data-composition-id="c{i}" data-composition-src="compositions/c{i}.html" {"data-cut=\"hard\"" if i == 2 else ""} data-start="{i * STEP:g}" data-duration="{STEP:g}" '
                        f'data-track-index="0" data-track-kind="graphics" data-width="1080" data-height="1920" style="z-index: {i + 1}"></div>\n' for i in range(len(COLOURS)))
        html = html.replace('<div id="wipes"', hosts + '<div id="wipes"', 1)
        idx.write_text(html, encoding="utf-8")
        for i, c in enumerate(COLOURS):
            (proj / "compositions" / f"c{i}.html").write_text(
                f'<template><style>#root {{ position: absolute; inset: 0; background: {c}; }} #d{i} {{ position: absolute; left: 340px; top: 800px; width: 400px; height: 400px; background: #ffffff; }}</style>'
                f'<div id="root" data-composition-id="c{i}" data-width="1080" data-height="1920"><div id="d{i}"></div></div>'
                f'<script>const tl = gsap.timeline({{ paused: true }}); tl.fromTo("#d{i}", {{ y: 60 }}, {{ y: 0, duration: 1.2, ease: "none" }}, 0); window.__timelines["c{i}"] = tl;</script></template>', encoding="utf-8")
        (proj / "production" / "STORYBOARD.md").write_text("Sound: calm music\n", encoding="utf-8")

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            look.look(proj)
            film = pipeline.produce(proj, purpose="test")
        said = out.getvalue()
        self.assertIn("the film has no narration", said)
        self.assertIn("scene table was missing", said)
        self.assertFalse((proj / "assets" / "audio" / "narration.wav").exists())
        self.assertFalse((proj / "production" / "words.json").exists())
        self.assertTrue((proj / "assets" / "audio" / "mix.wav").exists())
        self.assertEqual([p for p in quality.problems(proj) if p["kind"] in ("template text", "sound")], [])
        r = media.validate(film, 1080, 1920, 30, expected=total)
        self.assertTrue(r["pass"], r)

        # on the frame of a cut a panel covers the whole picture; at a hard cut the new scene is there at once
        def near(a, b):
            return all(abs(x - y) <= 40 for x, y in zip(a, b))
        for i in range(1, len(COLOURS)):
            at, later = self.colour(film, i * STEP), self.colour(film, i * STEP + 0.6)
            with self.subTest(cut=i, at=at, later=later):
                self.assertEqual(near(at[0], later[0]) and near(at[1], later[1]), i == 2)
        whooshes = [q["scene"] for q in json.loads((proj / "production" / "sound_plan.json").read_text(encoding="utf-8"))["cues"]]
        self.assertEqual(whooshes, ["c1", "c3", "c4", "c5"])
