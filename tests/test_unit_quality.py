"""The release gates: leftover template text, sources, and proof before a stage counts as done. No tools needed."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import manifest as mf
from core import quality, review
from core.paths import EXAMPLES, TEMPLATES
from core.tools import StudioError

TABLE = "| Segment | Claim | Source | Checked | What the source says |\n| --- | --- | --- | --- | --- |\n"


class Gate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = Path(self.tmp.name) / "film"
        (self.proj / "production").mkdir(parents=True)
        (self.proj / "index.html").write_text('<div data-composition-src="compositions/captions.html" data-start="0"></div>', encoding="utf-8")
        self.manifest(prompt="A vertical video that explains why cats land on their feet", template="motion-graphics")

    def tearDown(self):
        self.tmp.cleanup()

    def manifest(self, **kw):
        m = mf.load(self.proj)
        m.update(kw)
        mf.save(self.proj, m)

    def write(self, name, text):
        (self.proj / "production" / name).write_text(text, encoding="utf-8")

    def script(self, **segs):
        self.write("narration_script.json", json.dumps({"segments": [{"id": k, "text": v} for k, v in segs.items()]}))

    def found(self, text):
        self.write("SOURCES.md", text)
        return " / ".join(p["problem"] for p in quality.sources(self.proj))


class Sources(Gate):
    ROW = "| s1 | Cats usually land on their feet | https://example.org/cats | opened 2026-01-05 | Cats can usually turn in the air and land on their feet |\n"

    def test_undecided_is_refused(self):
        self.assertIn("Facts", self.found(quality.SOURCES_STUB))
        (self.proj / "production" / "SOURCES.md").unlink()
        self.assertTrue(quality.sources(self.proj))  # a missing file is created and stays undecided
        self.assertIn("Facts: undecided", (self.proj / "production" / "SOURCES.md").read_text(encoding="utf-8"))

    def test_an_explanation_cannot_claim_to_have_no_facts(self):
        self.script(s1="Cats land on their feet.")
        self.assertIn("explains", self.found("Facts: no\nReason: it is only a short film\n"))
        self.manifest(prompt="Tell a story about a cat")
        self.assertEqual(self.found("Facts: no\nReason: fictional story\n"), "")
        self.assertIn("Reason", self.found("Facts: no\n"))
        self.script(s1="It survives 90% of falls.")
        self.assertIn("figure", self.found("Facts: no\nReason: fictional story\n"))

    def test_every_segment_is_accounted_for(self):
        self.script(s1="Cats usually land on their feet.", s2="Follow for more.")
        self.assertIn("no source is listed", self.found("Facts: yes\n"))
        self.assertIn("not covered", self.found("Facts: yes\n" + TABLE + self.ROW))
        self.assertEqual(self.found("Facts: yes\n" + TABLE + self.ROW + "\nNo claim: s2\n"), "")
        self.assertIn("does not have", self.found("Facts: yes\n" + TABLE + self.ROW + self.ROW.replace("s1", "gone") + "\nNo claim: s2\n"))

    def test_always_needs_a_source_that_says_so(self):
        self.script(s1="Cats always land on their feet.")
        self.assertIn('"always"', self.found("Facts: yes\n" + TABLE + self.ROW))
        self.script(s1="Katzen landen immer auf den Füßen.")
        self.assertIn('"immer"', self.found("Facts: yes\n" + TABLE + self.ROW))

    def test_the_question_of_the_first_test_film_is_refused(self):
        """Regression: that film asked "Why do cats always land on their feet?" and nothing stopped it."""
        self.script(s1="Why do cats always land on their feet?")
        self.assertIn('"always"', self.found("Facts: yes\n" + TABLE + self.ROW))
        self.assertIn("for granted", self.found("Facts: yes\n" + TABLE + self.ROW.replace("s1", "s2") + "\nNo claim: s1\n"))
        self.script(s1="Why do cats usually land on their feet?")
        self.assertEqual(self.found("Facts: yes\n" + TABLE + self.ROW), "")

    def test_source_must_be_traceable(self):
        self.script(s1="Cats usually land on their feet.")
        self.assertIn("no usable source", self.found("Facts: yes\n" + TABLE + self.ROW.replace("https://example.org/cats", "common knowledge")))
        self.assertIn("no usable source", self.found("Facts: yes\n" + TABLE + self.ROW.replace("https://example.org/cats", "file: nowhere.md")))
        self.assertIn("does not record", self.found("Facts: yes\n" + TABLE + "| s1 | Cats | https://example.org/cats | opened 2026-01-05 | yes |\n"))

    def test_a_table_of_an_earlier_version_is_read_but_not_taken_as_checked(self):
        self.script(s1="Cats usually land on their feet.")
        old = "| Segment | Claim | Source | What the source says |\n| --- | --- | --- | --- |\n"
        text = self.found("Facts: yes\n" + old + self.ROW.replace(" opened 2026-01-05 |", ""))
        self.assertIn("does not say how it was checked", text)
        self.assertNotIn("no source is listed", text)

    def test_examples_have_complete_sources(self):
        for d in (p.parent for p in EXAMPLES.glob("*/example.json")):
            with self.subTest(d.name):
                ex = json.loads((d / "example.json").read_text(encoding="utf-8"))
                self.manifest(prompt=ex["prompt"], template=ex["template"])
                self.write("narration_script.json", (d / "production" / "narration_script.json").read_text(encoding="utf-8"))
                self.assertEqual(self.found((d / "production" / "SOURCES.md").read_text(encoding="utf-8")), "")


class TemplateText(Gate):
    def seen(self, text, scene="hook"):
        return [{"text": text, "scene": scene, "at": 0.1}]

    def test_text_of_the_template_is_found(self):
        self.manifest(template="blank")
        self.assertTrue(quality.template_text(self.proj, self.seen("YOUR FIRST SCENE", "s1")))
        self.assertTrue(quality.template_text(self.proj, self.seen("Lorem ipsum dolor")))
        self.assertFalse(quality.template_text(self.proj, self.seen("Why cats land on their feet", "s1")))

    def test_every_template_scene_is_recognised(self):
        for t in ("explainer", "motion-graphics", "stickman"):
            self.manifest(template=t)
            texts = {f.stem: quality.block_texts(f.read_text(encoding="utf-8")) for f in (TEMPLATES / t / "compositions").glob("*.html")}
            self.assertTrue(any(texts.values()), t)
            for scene, tx in texts.items():
                for x in tx:
                    self.assertTrue(quality.template_text(self.proj, self.seen(x, scene)), f"{t}/{scene}: {x}")

    def test_unchanged_narration_is_found_and_can_be_kept_on_purpose(self):
        self.manifest(template="blank")
        self.script(s1="This is your first scene. Replace this text with your own story.")
        self.assertTrue(quality.template_text(self.proj, []))
        (self.proj / "meta.json").write_text(json.dumps({"keep_text": [{"text": "This is your first scene. Replace this text with your own story.", "reason": "shown on purpose in a tutorial"}]}), encoding="utf-8")
        self.assertFalse(quality.template_text(self.proj, []))

    def test_a_silent_film_has_no_narration_to_check(self):
        self.script(s1="This is your first scene.")
        (self.proj / "index.html").write_text("<div></div>", encoding="utf-8")
        self.assertEqual(quality.segments(self.proj), [])


class Proof(Gate):
    def refused(self, stage, status="done", note=""):
        with self.assertRaises(StudioError) as e, mock.patch("sys.stderr") as err:
            quality.set_stage(self.proj, stage, status, note)
        self.assertEqual(mf.load(self.proj)["stages"][stage]["status"], "pending")
        return str(e.exception) + "".join(str(c.args[0]) for c in err.write.call_args_list if c.args)

    def test_a_stage_needs_its_file(self):
        for stage, name in quality.FILES.items():
            self.assertIn(name, self.refused(stage))
            self.write(name, "A real text that says more than a single word about this stage.")
            with mock.patch("builtins.print"):
                quality.set_stage(self.proj, stage, "done")

    def test_build_results_cannot_be_claimed(self):
        for stage in quality.BUILT:
            self.refused(stage)

    def test_skipping(self):
        self.refused("review", "skipped", "no time")
        self.refused("delivered", "skipped", "no time")
        self.refused("voice", "skipped")
        quality.set_stage(self.proj, "voice", "skipped", "silent film")

    def test_script_needs_sources(self):
        self.script(s1="Cats always land on their feet.")
        self.assertIn("Facts", self.refused("script"))

    def test_delivered_lists_what_is_missing(self):
        text = self.refused("delivered")
        for word in ("review is pending", "qa is pending", "licences is pending", "no final video"):
            self.assertIn(word, text)

    def test_review_belongs_to_one_video(self):
        video = self.proj / "film_preview.mp4"
        video.write_bytes(b"one")
        good = f"Video: {video.name}\nReviewer: creator\nSheets: 2 of 2\nOpen P0: 0\n"
        with mock.patch.object(review, "preview_file", return_value=video), mock.patch.object(quality, "findings", return_value=[]), mock.patch.object(review, "needs_independent", return_value=None):
            self.assertIn("studio review", self.refused("review"))
            self.write("review.json", json.dumps({"preview": {"video": video.name, "digest": mf.digest(video), "inputs": review.inputs(self.proj), "sheets": ["1", "2"],
                                                              "scenes": {}, "rest": "", "at": "2020-01-01T00:00:00"}}))
            self.assertIn("missing", self.refused("review"))
            self.write("REVIEW.md", "All fine.")
            self.assertIn("does not name", self.refused("review"))
            self.write("REVIEW.md", good.replace("Open P0: 0", "Open P0: 2"))
            self.assertIn("2 open P0", self.refused("review"))
            self.write("REVIEW.md", good.replace("2 of 2", "1 of 2"))
            self.assertIn("Sheets: 2 of 2", self.refused("review"))
            self.write("REVIEW.md", good.replace("Reviewer: creator\n", ""))
            self.assertIn("Reviewer", self.refused("review"))
            self.write("REVIEW.md", good)
            video.write_bytes(b"two")
            self.assertIn("changed after", self.refused("review"))
            video.write_bytes(b"one")
            with mock.patch("builtins.print"):
                quality.set_stage(self.proj, "review", "done")
