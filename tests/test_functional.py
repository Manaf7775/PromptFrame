"""Real media with the installed Minimal profile: a short narrated video, recovery after interruptions, exports kept."""
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
import unittest

from core import creative, director, events, manifest as mf
from core import media, pipeline, quality, review, specs
from core.paths import EXPORTS, PREVIEWS, PROJECTS, ROOT, STATE
from core.tools import StudioError, need, run

NAME = "studio-selftest"


@unittest.skipUnless(STATE.exists(), "nothing installed")
class MakeAVideo(unittest.TestCase):
    @classmethod
    def clean(cls):
        shutil.rmtree(PROJECTS / NAME, ignore_errors=True)  # only this test's own project and files
        for d in (EXPORTS, PREVIEWS):
            for f in d.glob(f"{NAME}*.mp4"):
                f.unlink()

    setUpClass = tearDownClass = clean

    def white(self, video):
        out = PREVIEWS / f"{NAME}_white.mp4"
        run([need("ffmpeg"), "-y", "-loglevel", "error", "-i", video, "-vf", "drawbox=enable='between(n,20,21)':color=white:t=fill", "-c:a", "copy", out])
        return out

    def look(self, preview, more=""):
        """What a reviewer does, with the answers of an automated test. Says so in the file."""
        proj = mf.project(NAME)
        rec = review.review(proj, preview)
        with self.assertRaises(StudioError):  # frames alone are not a review
            quality.set_stage(proj, "review" if preview else "qa", "done")
        n, j = len(rec["sheets"]), rec["judge"]
        md = proj / "production" / "REVIEW.md"  # one record for the preview, one for the final
        md.write_text((md.read_text(encoding="utf-8") + "\n" if md.exists() else "") + f"Video: {rec['video']}\nReviewer: automated test, nobody looked\nSheets: {n} of {n}\nJudged: {j} of {j}\nOpen P0: 0\n"
                      + "".join(f"{k}: an automated test cannot judge this\n" for k in review.asked(proj)) + more, encoding="utf-8")
        quality.set_stage(proj, "review" if preview else "qa", "done")
        return rec

    def test_1_from_script_to_preview(self):
        p = director.plan(NAME, {"kinds": ["general"], "format": "square"}, "self test")  # the real tools and hardware of this computer
        self.assertEqual((p["status"], p["template"]), ("ready", "blank"), p)
        proj = mf.project(NAME)
        self.assertEqual(director.next_job(proj)["stage"], "brief")
        script = proj / "production" / "narration_script.json"
        script.write_text(json.dumps({"segments": [{"id": "s1", "text": "This is a short test of the studio."}]}), encoding="utf-8")
        with self.assertRaises(StudioError):  # the problems below are measured first, and nothing is drawn for them
            pipeline.produce(proj, preview_only=True)
        self.assertFalse((PREVIEWS / f"{NAME}_preview.mp4").exists())
        out = pipeline.produce(proj, preview_only=True, anyway=True)
        r = media.validate(out, 1080, 1080, 30)
        self.assertTrue(r["pass"], r)
        self.assertEqual({p["kind"] for p in quality.problems(proj)}, {"template text", "sources"})
        with self.assertRaises(StudioError):  # "Your first scene" is still on screen and nobody decided about sources
            pipeline.produce(proj)
        self.assertEqual(list(EXPORTS.glob(f"{NAME}*.mp4")), [])
        words = json.loads((proj / "production" / "words.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(words["words"] if isinstance(words, dict) else words), 7)

    def test_2_unchanged_steps_are_skipped(self):
        proj = mf.project(NAME)
        s1 = proj / "compositions" / "s1.html"
        s1.write_text(s1.read_text(encoding="utf-8").replace("Your first <b>scene</b>", "Studio <b>self-test</b>"), encoding="utf-8")
        (proj / "production" / "SOURCES.md").write_text("Facts: no\nReason: a test sentence without a claim\n", encoding="utf-8")
        pipeline.produce(proj, preview_only=True)
        self.assertEqual(quality.problems(proj), [])
        t = time.time()
        pipeline.produce(mf.project(NAME), preview_only=True)
        self.assertLess(time.time() - t, 5)

    def test_3_the_final_waits_for_the_review_of_the_preview(self):
        proj = mf.project(NAME)
        with self.assertRaises(StudioError) as e:
            pipeline.produce(proj)
        self.assertEqual(e.exception.code, 4)
        self.assertEqual(list(EXPORTS.glob(f"{NAME}*.mp4")), [])
        out = pipeline.produce(proj, purpose="test", quality="draft")  # allowed without a review, but never a delivery
        self.assertEqual((out.parent, out.name), (PREVIEWS, f"{NAME}_test.mp4"))
        self.assertIsNone(review.final_file(proj))
        self.assertGreater(self.look(preview=True)["frames"], 5)
        self.assertEqual(review.preview_accepted(proj), [])

    def test_4_killed_render_continues(self):
        proj = mf.project(NAME)
        cmd = [sys.executable, "-X", "utf8", "-s", ROOT / "core" / "main.py", "produce", NAME]
        p = subprocess.Popen([str(c) for c in cmd], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(600):
            if mf.load(proj).get("running", {}).get("step") == "final":
                break
            time.sleep(0.05)
        time.sleep(1)
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
        p.wait()
        self.assertEqual(mf.interrupted(proj), "final")
        self.assertEqual(list(EXPORTS.glob(f"{NAME}*.mp4")), [])
        out = pipeline.produce(proj)  # the accepted review survives the interruption
        self.assertTrue(media.validate(out, 1080, 1080, 30)["pass"])

    def test_5_delivered_needs_a_review_of_the_final(self):
        proj, prod = mf.project(NAME), mf.project(NAME) / "production"
        with self.assertRaises(StudioError):
            quality.set_stage(proj, "delivered", "done")
        for f in ("BRIEF.md", "CONCEPT.md", "STORYBOARD.md", "ASSETS.md"):
            (prod / f).write_text("Self-test of the studio, written by the automated test.", encoding="utf-8")
        with self.assertRaises(StudioError):  # a planned film needs its creative plan
            quality.set_stage(proj, "storyboard", "done")
        (prod / "STORYBOARD.md").write_text("\n".join(f"{k}: decided by the self test" for k in creative.fields(False)) + "\nLight: s1 dark, as the template is\n", encoding="utf-8")
        for s in ("brief", "concept", "script", "storyboard", "licences"):
            quality.set_stage(proj, s, "done")
        self.assertIn("accepted preview", self.look(preview=False)["reused"]["why"])  # the same picture: fewer frames, but it is looked at
        self.assertGreater(review.same_picture(review.final_file(proj), review.preview_file(proj)), 0.9)
        self.assertLess(review.same_picture(review.final_file(proj), self.white(review.final_file(proj))), 0.9)  # another picture is noticed
        quality.set_stage(proj, "delivered", "done")
        self.assertIsNone(mf.next_stage(mf.load(proj)))
        self.assertEqual({k: director.next_job(proj)[k] for k in ("stage", "state")}, {"stage": "finished", "state": "Creator reviewed"})
        rec, film = json.loads((prod / "delivery.json").read_text(encoding="utf-8")), review.final_file(proj)
        self.assertEqual((rec["label"], rec["delivered"], rec["export"]["file"]), ("Creator reviewed", True, film.name))
        self.assertEqual(rec["export"]["sha256"], hashlib.sha256(film.read_bytes()).hexdigest())
        self.assertIn("LUFS", rec["audio"]["measured"])
        self.assertIn("nobody", rec["audio"]["listened"])
        self.assertIn("**Creator reviewed**", (prod / "QA.md").read_text(encoding="utf-8"))
        b = director.budget(proj)
        self.assertEqual((b["previews"]["used"], b["repair_rounds"]["used"]), (2, 1))  # the first preview still showed the text of the template
        ran = events.summary(proj)
        self.assertEqual((ran["ran"]["preview"]["times"], ran["recoveries"] >= 1), (2, True))

    def test_6_moving_shape_over_text_stops_the_final(self):
        proj = mf.project(NAME)
        s1 = proj / "compositions" / "s1.html"
        before = s1.read_text(encoding="utf-8")

        def kinds():
            return {p["kind"] for p in quality.problems(proj)}
        try:
            s1.write_text(before.replace('<div id="a-title">', '<svg id="a-blob" style="position:absolute;left:0;top:0;width:100%;height:60%;z-index:3" viewBox="0 0 100 60">'
                                         '<circle cx="35" cy="32" r="12" fill="#123"/></svg><div id="a-title">')
                          .replace('window.__timelines["s1"] = tl;', 'tl.fromTo("#a-blob", { x: -1200 }, { x: 1200, duration: 1.2, ease: "none" }, 1); window.__timelines["s1"] = tl;'),
                          encoding="utf-8")
            hit = [p for p in quality.problems(proj) if p["kind"] == "covered text"]
            self.assertTrue(hit and "#a-blob" in hit[0]["problem"], hit)
            self.assertTrue(review.preview_accepted(proj))  # the approval was for the scene without the shape
            blob = s1.read_text(encoding="utf-8")
            s1.write_text(blob.replace('id="a-blob"', 'id="a-blob" data-layout-allow-occlusion'), encoding="utf-8")
            self.assertEqual(kinds(), {"waiver"})  # a waiver without a reason does not count
            s1.write_text(blob.replace('id="a-blob"', 'id="a-blob" data-layout-allow-occlusion="the ball crosses the title on purpose"'), encoding="utf-8")
            self.assertEqual(kinds(), set())
            quality.report(proj, quiet=True)
            self.assertIn("the ball crosses the title on purpose", (proj / "production" / "QA.md").read_text(encoding="utf-8"))
        finally:
            s1.write_text(before, encoding="utf-8")

    def test_6_what_a_viewer_cannot_see_stops_the_final(self):
        """One picture with known mistakes, and the same picture without them."""
        proj = mf.project(NAME)
        s1, spec, board = proj / "compositions" / "s1.html", specs.file(proj), proj / "production" / "STORYBOARD.md"
        before, old, was = s1.read_text(encoding="utf-8"), spec.read_text(encoding="utf-8"), board.read_text(encoding="utf-8")

        def draw(ray, wall, note, lid, line, plan):
            shapes = (f'<div id="a-wall" style="position:absolute;left:0;top:60%;width:100%;height:40%;background:{wall}"></div>'
                      '<svg id="a-art" style="position:absolute;inset:0" viewBox="0 0 1080 1080">'
                      '<circle id="a-ball" cx="300" cy="560" r="60" fill="#e8622c"/>'
                      f'<g id="a-ray"><path d="M 600 560 L 800 560" stroke="{ray}" stroke-width="14"/></g>'
                      f'<g id="a-lid"><rect x="860" y="520" width="80" height="40" fill="#4bb3fd"/></g><path id="a-lead" d="{line}" stroke="#e8622c" stroke-width="4" fill="none"/></svg>'
                      f'<div id="a-label" style="position:absolute;left:400px;top:460px;font:700 40px sans-serif;color:{note}">orange ball</div>')
            s1.write_text(before.replace('<div id="a-title">', shapes + '<div id="a-title">').replace(
                'window.__timelines["s1"] = tl;', f'tl.fromTo("#a-lid", {{ scale: 0.3, svgOrigin: "{lid}" }}, {{ scale: 1, duration: 1 }}, 0.2); window.__timelines["s1"] = tl;'), encoding="utf-8")
            board.write_text(f"Light: s1 {plan}, one lamp\n", encoding="utf-8")
            return {(p["kind"], p["element"]): p for p in quality.findings(proj) if p["kind"] in ("invisible object", "unreadable text", "object leaves its place", "light", "line through text", "specification")}
        try:
            spec.write_text(json.dumps({"scenes": [{"id": "s1", "purpose": "Show a ball and a ray", "meaning": "The ray leaves the ball", "objects": {"ball": "#a-ball", "ray": "#a-ray"},
                                                    "labels": [{"text": "orange ball", "selector": "#a-label", "names": "ball", "leader": "#a-lead"}]}]}), encoding="utf-8")
            css = (proj / "compositions" / "captions.html").read_text(encoding="utf-8")
            word = re.search(r"--ink:\s*(#\w+)|color:\s*(#\w+)", css)
            bad = draw("#17191e", next(g for g in word.groups() if g) if word else "#ffffff", "#2a2d34", "0 0", "M 600 700 L 700 700", "dark")  # the bright wall covers 40 % of it
            self.assertIn(("invisible object", "#a-ray"), bad)
            self.assertEqual(bad[("invisible object", "#a-ray")]["level"], "stop")
            self.assertNotIn(("invisible object", "#a-ball"), bad)
            self.assertIn(("unreadable text", "#a-label"), bad)
            self.assertIn(("unreadable text", "captions"), bad)
            self.assertIn(("object leaves its place", "#a-lid"), bad)
            self.assertIn(("light", "s1"), bad)
            self.assertIn(("specification", "#a-lead"), bad)
            for p in bad.values():
                self.assertTrue(all(p.get(k) for k in ("id", "scene", "expected", "measured", "tolerance", "fix", "rerender")) and p["at"] is not None, p)
            self.assertEqual(review.delivery(proj)["label"], "Blocked")
            good = draw("#ffffff", "#17191e", "#ffffff", "900 540", "M 400 500 L 345 535", "dark")
            self.assertEqual(good, {})
        finally:
            s1.write_text(before, encoding="utf-8")
            spec.write_text(old, encoding="utf-8")
            board.write_text(was, encoding="utf-8")
            (proj / "production" / "spec_history.json").unlink(missing_ok=True)

    def test_6_words_that_vanish_for_a_while_stop_the_final(self):
        """A coloured area passes behind the captions for one second. Before and after it, they are easy to read."""
        proj = mf.project(NAME)
        s1 = proj / "compositions" / "s1.html"
        before, css = s1.read_text(encoding="utf-8"), (proj / "compositions" / "captions.html").read_text(encoding="utf-8")
        ink = next(g for g in re.search(r"--ink:\s*(#\w+)|color:\s*(#\w+)", css).groups() if g)

        def draw(color, start, end):
            s1.write_text(before.replace('<div id="a-title">', f'<div id="a-pass" style="position:absolute;inset:0;opacity:0;background:{color}"></div><div id="a-title">').replace(
                'window.__timelines["s1"] = tl;', f'tl.set("#a-pass", {{ opacity: 1 }}, {start}); tl.set("#a-pass", {{ opacity: 0 }}, {end}); window.__timelines["s1"] = tl;'), encoding="utf-8")
            return [p for p in quality.findings(proj) if p.get("element") == "captions"]
        try:
            bad = draw(ink, 0.9, 1.9)
            self.assertEqual([(p["kind"], p["level"]) for p in bad], [("unreadable text", "stop")])
            self.assertTrue(0.8 <= bad[0]["at"] <= 1.3, bad)
            self.assertEqual(draw("#101216", 0.9, 1.9), [])
            self.assertNotIn("stop", [p["level"] for p in draw(ink, 1.2, 1.3)])  # one flash of a tenth of a second
        finally:
            s1.write_text(before, encoding="utf-8")

    def test_7_exports_are_never_replaced(self):
        first = EXPORTS / f"{NAME}.mp4"
        before = first.stat().st_mtime_ns
        out = pipeline.render(mf.project(NAME), force=True)
        self.assertEqual(out.name, f"{NAME}_v2.mp4")
        self.assertEqual(first.stat().st_mtime_ns, before)

    def test_8_a_damaged_file_never_passes(self):
        good = (EXPORTS / f"{NAME}.mp4").read_bytes()
        bad = PREVIEWS / f"{NAME}_damaged.mp4"
        mid = len(good) // 2
        bad.write_bytes(good[:mid] + bytes(6000) + good[mid + 6000:])
        self.assertFalse(media.validate(bad)["pass"])
        bad.write_bytes(good[:mid])
        try:
            self.assertFalse(media.validate(bad)["pass"])
        except StudioError:
            pass  # not readable at all is refused as well

    def test_9_an_open_critical_point_marks_the_export(self):
        proj, prod = mf.project(NAME), mf.project(NAME) / "production"
        head = "Facts: yes\n| Segment | Claim | Source | Checked | What the source says |\n| --- | --- | --- | --- | --- |\n"
        row = "| s1 | This is a short test of the studio. | https://example.org/t | opened 2026-01-05 | The studio runs a test that is short. |\n"
        (prod / "SOURCES.md").write_text(head + row, encoding="utf-8")
        specs.file(proj).write_text(json.dumps({"scenes": [{"id": "s1", "purpose": "Show the title", "meaning": "This is only a test", "no_checks": "one title that only fades in"}]}), encoding="utf-8")
        self.assertTrue(any("open:" in r for r in review.requirements(proj)))
        self.look(preview=True, more="No independent review: an automated test has nobody to ask\n")
        out = pipeline.produce(proj)
        self.assertEqual(out.name, f"{NAME}_REVIEW-REQUIRED.mp4")
        self.assertEqual(review.delivery(proj)["label"], "Review required")
        (prod / "SOURCES.md").write_text(head + row + 'Read both: s1 - https://example.org/t - "a test that is short" - both say that the test is short\n', encoding="utf-8")
        self.look(preview=True, more="No independent review: an automated test has nobody to ask\n")
        t = time.time()
        after = pipeline.produce(proj)  # the same picture under its normal name: copied, not drawn again
        self.assertLess(time.time() - t, 12)
        self.assertNotIn("REVIEW-REQUIRED", after.name)
        self.assertEqual(after.read_bytes(), out.read_bytes())
        self.assertEqual(review.delivery(proj)["label"], "Review required")  # settled by the creator is not independently reviewed

    def studio(self, *args):
        p = subprocess.run([sys.executable, "-X", "utf8", "-s", str(ROOT / "core" / "main.py"), *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
        return p.returncode, p.stdout + p.stderr

    def test_9_z_an_exchanged_film_is_noticed_by_every_command(self):
        """Two sound but different films, and the commands a user types."""
        proj = mf.project(NAME)
        final, preview = review.final_file(proj), review.preview_file(proj)
        for st in director.ORDER[:5]:  # what comes before the scenes is settled here, so that only the films matter
            mf.set_stage(proj, st, "done", "", quality.stage_inputs(proj, st))
        other = self.white(final)
        self.assertTrue(media.validate(other)["pass"])
        shutil.copyfile(other, final)
        self.assertIn("State: Blocked", self.studio("status", NAME)[1])
        code, out = self.studio("next", NAME)
        job = json.loads(out[out.index("{"):])
        self.assertEqual((code, job["stage"]), (0, "final"))
        self.assertIn("changed or replaced", " ".join(job["problems"]))
        self.assertIn("Blocked", self.studio("qa", NAME)[1] + (proj / "production" / "QA.md").read_text(encoding="utf-8"))
        self.assertNotEqual(self.studio("stage", NAME, "delivered", "done")[0], 0)
        code, out = self.studio("produce", NAME)
        self.assertEqual(code, 0, out)
        new = review.final_file(proj)
        self.assertNotEqual(new, final)
        self.assertEqual(final.read_bytes(), other.read_bytes())  # what somebody put there is still there
        self.assertTrue(media.validate(new)["pass"])
        n = new.stat().st_mtime_ns
        self.assertIn("final: up to date", self.studio("produce", NAME)[1])
        self.assertEqual(new.stat().st_mtime_ns, n)
        shutil.copyfile(final, preview)  # now the preview
        self.assertNotEqual(self.studio("produce", NAME)[0], 0)  # drawn again, and nobody has looked at it yet
        self.assertEqual((PREVIEWS / f"{NAME}_preview_kept.mp4").read_bytes(), other.read_bytes())
        self.assertEqual(json.loads((o := self.studio("next", NAME)[1])[o.index("{"):])["stage"], "review")
