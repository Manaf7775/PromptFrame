"""Evidence, scene specifications, reviews, waivers, media rules and the network rule. No tools needed.

The topics here are deliberately unrelated to any film of the studio, and every rule has a case that must pass and one that must not.
"""
import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import evidence, media, pipeline, quality, review, specs, tools
from core import manifest as mf
from core.tools import StudioError

HEAD = "Facts: yes\n| Segment | Claim | Source | Checked | What the source says |\n| --- | --- | --- | --- | --- |\n"
OPENED = "opened 2026-01-05"


class Film(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = Path(self.tmp.name) / "film"
        (self.proj / "production").mkdir(parents=True)
        (self.proj / "compositions").mkdir()
        self.index("one", "two")
        self.edit(prompt="A film", template="blank")
        out = contextlib.redirect_stdout(io.StringIO())
        out.__enter__()
        self.addCleanup(out.__exit__, None, None, None)
        self.addCleanup(self.tmp.cleanup)

    def index(self, *scenes):
        rows = "".join(f'<div data-composition-id="{s}" data-composition-src="compositions/{s}.html" data-start="{i * 4}" data-duration="4"></div>\n' for i, s in enumerate(scenes))
        (self.proj / "index.html").write_text(rows + '<div data-composition-id="captions" data-composition-src="compositions/captions.html" data-start="0" data-duration="8"></div>', encoding="utf-8")
        for s in scenes:
            (self.proj / "compositions" / f"{s}.html").write_text(f"<template>{s}</template>", encoding="utf-8")

    def edit(self, **kw):
        m = mf.load(self.proj)
        m.update(kw)
        mf.save(self.proj, m)

    def write(self, name, data):
        (self.proj / "production" / name).write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")

    def meta(self, **kw):
        (self.proj / "meta.json").write_text(json.dumps(kw), encoding="utf-8")

    def script(self, **segs):
        self.write("narration_script.json", {"segments": [{"id": k, "text": v} for k, v in segs.items()]})
        return [{"id": k, "text": v} for k, v in segs.items()]


# ---------------------------------------------------------------- evidence
class Evidence(Film):
    def check(self, said, says, claim=None, source="https://example.org/a", checked=OPENED, more="", **kw):
        segs = self.script(s1=said)
        self.write("SOURCES.md", HEAD + f"| s1 | {claim or said} | {source} | {checked} | {says} |\n" + more)
        return evidence.check(self.proj, segs, **kw)

    def stops(self, *a, **kw):
        return [p["problem"] for p in self.check(*a, keep_history=False, **kw) if p["level"] == "stop"]

    def test_evidence_that_says_the_opposite_is_refused(self):
        for said, says in (("Balloons always float.", "Balloons do not always float."),
                           ("Balloons always float.", "Not all balloons float."),
                           ("Glass is a liquid.", "Glass is not a liquid at room temperature."),
                           ("Hot water freezes faster than cold water.", "Hot water freezes slower than cold water in most experiments."),
                           ("The bolt turns clockwise when it loosens.", "The bolt turns counterclockwise when it loosens."),
                           ("Honey never spoils.", "Honey can spoil when it absorbs water."),
                           ("Every metal is magnetic.", "Some metals are magnetic, for example iron.")):
            with self.subTest(said + " / " + says):
                self.assertTrue(self.stops(said, says))

    def test_evidence_that_supports_the_sentence_passes(self):
        for said, says in (("Balloons filled with helium usually float.", "Balloons filled with helium usually float, because helium is lighter than air."),
                           ("Glass is not a liquid.", "Glass is an amorphous solid; it is not a liquid."),
                           ("The Moon turns once per orbit.", "The Moon turns once on its axis during each orbit of the Earth."),
                           ("Not all balloons float.", "Balloons filled with ordinary air do not float."),
                           ("Water always boils at the same temperature at the same pressure.", "At a given pressure, water always boils at the same temperature.")):
            with self.subTest(said):
                self.assertEqual(self.stops(said, says), [])

    def test_numbers_need_the_same_number(self):
        self.assertTrue(self.stops("A kettle uses 5000 watts.", "Most kettles use about 3000 watts."))
        self.assertEqual(self.stops("A kettle uses about 3000 watts.", "Most kettles use about 3000 watts."), [])
        self.assertEqual(self.stops("A kettle uses three thousand watts.", "A typical kettle uses 3,000 watts."), [])

    def test_figures_are_compared_with_their_units(self):
        for said, says, level in (("The track is 12 km long.", "The track is 12 meters long.", "stop"), ("The track is 12 km long.", "The track is 12,000 metres long.", None),
                                  ("The track is 12 km long.", "The track is about 7.5 miles long.", None), ("The track is 12 km long.", "The track is 12 long.", "judge"),
                                  ("The oven reaches 100 degrees Celsius.", "The oven reaches 212 °F.", None), ("The oven reaches 212 degrees Celsius.", "The oven reaches 212 °F.", "stop"),
                                  ("The oven reaches 100 degrees.", "The oven reaches 100 °C.", "judge"), ("The oven reaches 100 degrees.", "The oven reaches 100 degrees.", None),
                                  ("The train runs at 100 km/h.", "The train runs at 62 mph.", None), ("The train runs at 100 km/h.", "The train runs 100 km.", "stop"),
                                  ("The hall covers 5 square metres.", "The hall covers 5 m.", "stop"), ("The bell weighs 5 tons.", "The bell weighs 5000 kg.", "judge"),
                                  ("The bell weighs 5 kg.", "The bell weighs 5 g.", "stop"), ("The bridge opened in 1932.", "The bridge opened in 1937.", "stop"),
                                  ("The film runs for 2 hours.", "The film runs for 120 minutes.", None), ("The pump moves 12 to 15 litres.", "The pump moves 12 to 15 litres.", None),
                                  ("The tunnel is 12 km long.", "The road is 12 km long. The tunnel is 5 km long.", "judge"),
                                  ("The big wheel is almost six times heavier.", "The big wheel is heavier: 5.86.", None), ("The big wheel is six times heavier.", "The big wheel is heavier than 6 bolts.", "judge")):
            with self.subTest(f"{said} / {says}"):
                self.assertEqual([p["level"] for p in self.check(said, says, keep_history=False)][:1], [level] if level else [])

    def test_digits_in_an_address_are_no_evidence(self):
        self.assertTrue(self.stops("The bridge opened in 1932.", "The bridge opened long ago.", source="https://example.org/1932/bridge"))

    def test_the_same_words_the_other_way_round_go_to_a_reviewer(self):
        for said, says in (("The blue team defeated the red team.", "The red team defeated the blue team."), ("The Moon pulls the Earth.", "The Earth pulls the Moon."),
                           ("Heat causes pressure.", "Pressure causes heat, as the tests show."), ("The cat was chased by the dog.", "The dog chased the cat.")):
            with self.subTest(said):
                found = self.check(said, says, keep_history=False)
                self.assertEqual([p["level"] for p in found], ["judge"])
                self.assertNotIn("own", found[0])  # the creator cannot settle it alone
        for said, says in (("The blue team defeated the red team.", "On Sunday the blue team clearly defeated the red team."), ("Light needs eight minutes from the Sun to the Earth.", "Light reaches the Earth from the Sun in about 8 minutes.")):
            self.assertEqual(self.check(said, says, keep_history=False), [], said)

    def test_notes_without_a_common_word_are_not_called_supported(self):
        found = self.check("The pump fills the tank.", "Cats are small mammals.", keep_history=False)
        self.assertEqual([(p["level"], p.get("own")) for p in found], [("judge", True)])

    def test_order_words_are_not_superlatives(self):
        for s in ("First, do this.", "First of all, open the lid.", "The first step is simple.", "At last, close the lid.", "Do this first, then that."):
            self.assertEqual(evidence.absolute(s), [], s)
        for s in ("It was the first bridge in the world.", "It is the largest bridge.", "It never breaks.", "Every bridge breaks."):
            self.assertTrue(evidence.absolute(s), s)

    def test_a_source_that_nobody_opened_is_not_verified(self):
        said, says = "Bridges expand in summer.", "Bridges expand in summer because warm steel is longer."
        self.assertIn("only seen in search results", self.stops(said, says, checked="search only")[0])
        self.assertIn("does not say how it was checked", self.stops(said, says, checked="")[0])
        self.assertEqual(self.stops(said, says), [])
        supplied = self.check(said, says, source="supplied by the user", checked="supplied", keep_history=False)
        self.assertEqual([p["level"] for p in supplied], ["note"])  # allowed, and reported as not looked up

    def test_uncertainty_stays_visible_until_somebody_judges_it(self):
        found = self.check("Bridges expand in summer.", "Bridges expand in summer.", checked="search only", more="\nUncertain: s1 - the page could not be opened\n", keep_history=False)
        self.assertEqual({p["level"] for p in found}, {"judge"})
        self.assertTrue(any("could not be opened" in p["problem"] for p in found))

    def test_evidence_rewritten_for_the_checker_is_noticed(self):
        said = "Balloons always float."
        self.assertTrue(self.check(said, "Balloons do not always float."))
        again = self.check(said, "Balloons always float.")
        self.assertTrue([p for p in again if p["level"] == "stop" and "changed after" in p["problem"]])
        told = self.check(said, "Balloons always float.", more="\nEvidence changed: s1 - the first note quoted another paragraph\n")
        self.assertEqual([p["level"] for p in told if "changed after" in p["problem"]], ["judge"])
        self.assertEqual([p for p in self.check("Balloons filled with helium float.", "Balloons filled with helium float.") if "changed after" in p["problem"]], [])  # the script was corrected

    def test_a_declaration_without_facts_is_tested(self):
        def no_facts(text, reason="a short film"):
            self.write("SOURCES.md", f"Facts: no\nReason: {reason}\n")
            return [p["problem"] for p in evidence.check(self.proj, self.script(s1=text), keep_history=False)]
        for s in ("Balloons always float.", "The bridge is 300 metres long.", "Studies show that tea helps.", "Spiders have eight legs."):
            self.assertTrue(no_facts(s), s)
        self.assertEqual(no_facts("The dragon never sleeps. It has 40 teeth.", "fictional story"), [])
        self.assertEqual(no_facts("I love this song. Follow me for more."), [])

    def test_a_question_can_carry_a_false_premise(self):
        self.script(s1="Why do balloons always float?")
        self.write("SOURCES.md", HEAD + "| s2 | x | https://example.org | " + OPENED + " | Helium is lighter than air |\n\nNo claim: s1\n")
        text = " ".join(p["problem"] for p in evidence.check(self.proj, [{"id": "s1", "text": "Why do balloons always float?"}, {"id": "s2", "text": "Helium is lighter than air."}], keep_history=False))
        self.assertIn("takes something absolute for granted", text)

    def test_statements_on_screen_need_evidence_too(self):
        segs = self.script(s1="A kettle uses a lot of power.")
        shown = [{"scene": "one", "text": "5000 watts", "at": 1.0}, {"scene": "captions", "text": "A kettle uses 9999 watts", "at": 1.0}]
        row = f"| s1 | A kettle uses a lot of power | https://example.org/k | {OPENED} | A kettle uses a lot of power, about 3000 watts |\n"
        self.write("SOURCES.md", HEAD + row)
        found = evidence.screen(self.proj, shown, segs)
        self.assertEqual([p["scene"] for p in found if p["level"] == "stop"], ["one"])
        shown[0]["text"] = "3000 watts"
        self.assertEqual(evidence.screen(self.proj, shown, segs), [])
        shown[0]["text"] = "Copper pipes carry steam upstairs"
        self.assertEqual([p["level"] for p in evidence.screen(self.proj, shown, segs)], ["judge"])
        self.write("SOURCES.md", HEAD + row + "\nScreen, no claim: Copper pipes carry steam upstairs\n")
        self.assertEqual(evidence.screen(self.proj, shown, segs), [])


# ---------------------------------------------------------------- specifications
def still(x, y, w=0.1, h=0.1, rot=0.0, a=1.0, text="", color=None):
    return [{"t": t, "x": x, "y": y, "w": w, "h": h, "rot": rot, "a": a, "text": text, "color": color} for t in (0.0, 1.0, 2.0)]


def moving(dx=0.0, dy=0.0, rot=0.0):
    return [{**p, "x": p["x"] + dx * i, "y": p["y"] + dy * i, "rot": rot * i} for i, p in enumerate(still(0.3, 0.3))]


class Specification(Film):
    def wrong(self, spec, tracks, paths=None):
        rows = specs.compare({"id": "one", **spec}, tracks, paths or {}, 1.0)
        self.assertTrue(rows)
        return [r["what"] for r in rows if not r["ok"]]

    def test_a_label_belongs_to_the_object_next_to_it(self):
        spec = {"objects": {"valve": "#v", "pump": "#p"}, "labels": [{"text": "Valve", "selector": "#l", "names": "valve"}]}
        tracks = {"#v": still(0.2, 0.5), "#p": still(0.8, 0.5), "#l": still(0.2, 0.62, text="Valve")}
        self.assertEqual(self.wrong(spec, tracks), [])
        self.assertTrue(self.wrong(spec, {**tracks, "#l": still(0.8, 0.62, text="Valve")}))
        self.assertTrue(self.wrong(spec, {**tracks, "#l": still(0.2, 0.62, text="Pump")}))
        self.assertTrue(self.wrong(spec, {**tracks, "#l": still(0.2, 0.62, a=0.0, text="Valve")}))

    def test_direction_and_angle_of_a_turn(self):
        spec = {"objects": {"gear": "#g"}, "motion": [{"object": "gear", "rotates": "clockwise", "by": 90}]}
        self.assertEqual(self.wrong(spec, {"#g": moving(rot=45)}), [])
        self.assertTrue(self.wrong(spec, {"#g": moving(rot=-45)}))
        self.assertTrue(self.wrong(spec, {"#g": moving(rot=80)}))
        self.assertTrue(self.wrong(spec, {}))
        pair = {"objects": {"a": "#a", "b": "#b"}, "motion": [{"opposite": ["a", "b"]}]}
        self.assertEqual(self.wrong(pair, {"#a": moving(rot=30), "#b": moving(rot=-30)}), [])
        self.assertTrue(self.wrong(pair, {"#a": moving(rot=30), "#b": moving(rot=30)}))

    def test_movement_position_and_final_state(self):
        up = {"objects": {"lift": "#l"}, "motion": [{"object": "lift", "moves": "up"}]}
        self.assertEqual(self.wrong(up, {"#l": moving(dy=-0.1)}), [])
        self.assertTrue(self.wrong(up, {"#l": moving(dy=0.1)}))
        self.assertTrue(self.wrong(up, {"#l": moving()}))
        pos = {"objects": {"sun": "#s", "sea": "#w"}, "positions": [{"object": "sun", "above": "sea", "visible": True}]}
        self.assertEqual(self.wrong(pos, {"#s": still(0.5, 0.2), "#w": still(0.5, 0.9)}), [])
        self.assertTrue(self.wrong(pos, {"#s": still(0.5, 0.95), "#w": still(0.5, 0.9)}))
        self.assertTrue(self.wrong(pos, {"#s": still(0.5, 0.2, a=0.0), "#w": still(0.5, 0.9)}))

    def test_bars_agree_with_the_numbers(self):
        spec = {"objects": {"new": "#n", "old": "#o"}, "values": [{"ratio": ["new", "old"], "is": 3}]}
        self.assertEqual(self.wrong(spec, {"#n": still(0.5, 0.2, w=0.6), "#o": still(0.5, 0.4, w=0.2)}), [])
        self.assertTrue(self.wrong(spec, {"#n": still(0.5, 0.2, w=0.6), "#o": still(0.5, 0.4, w=0.4)}))

    def test_an_arrow_shows_the_motion_of_its_object(self):
        spec = {"objects": {"gear": "#g"}, "arrows": [{"selector": "#a", "follows": "gear"}]}
        arc = {"#a": {"sweep": 90.0, "from": [0, 0], "to": [1, 1], "center": [0.3, 0.3]}}
        self.assertEqual(self.wrong(spec, {"#g": moving(rot=45)}, arc), [])
        self.assertTrue(self.wrong(spec, {"#g": moving(rot=-45)}, arc))
        self.assertTrue(self.wrong(spec, {"#g": moving(rot=100)}, arc))

    def test_factual_films_need_a_specification_and_stories_do_not(self):
        found = [p["problem"] for p in specs.check(self.proj, {}, True, ["s1"])[0]]
        self.assertEqual(len([x for x in found if "no specification" in x]), 2)
        self.assertEqual(specs.check(self.proj, {}, False, ["s1"])[0], [])

    def test_the_documented_example_is_valid(self):
        text = (Path(__file__).resolve().parents[1] / "docs" / "QUALITY.md").read_text(encoding="utf-8")
        self.write("scene_specs.json", text.split("```json")[1].split("```")[0])
        self.assertEqual(set(specs.load(self.proj)[0]) - {"id", "purpose", "meaning", "claims", "objects", "mechanism"}, set(specs.CHECKS))

    def test_an_empty_specification_is_refused_and_an_explained_one_is_passed_on(self):
        base = {"id": "one", "purpose": "Show the pump", "meaning": "A pump moves water"}
        self.write("scene_specs.json", {"scenes": [base]})
        self.assertIn("stop", [p["level"] for p in specs.check(self.proj, {}, False, [])[0]])
        self.write("scene_specs.json", {"scenes": [{**base, "no_checks": "a photo; nothing moves"}]})
        self.assertEqual([p["level"] for p in specs.check(self.proj, {}, False, [])[0]], ["judge"])
        self.write("scene_specs.json", {"scenes": [{**base, "claims": ["gone"], "no_checks": "a photo; nothing moves"}]})
        self.assertTrue(any("do not exist" in p["problem"] for p in specs.check(self.proj, {}, False, ["s1"])[0]))
        self.write("scene_specs.json", "{broken")
        with self.assertRaises(StudioError):
            specs.load(self.proj)


# ---------------------------------------------------------------- reviews
class Review(Film):
    def setUp(self):
        super().setUp()
        self.script(s1="Hello.")
        self.write("SOURCES.md", "Facts: no\nReason: a greeting without a claim\n")
        self.video = Path(self.tmp.name) / "film_preview.mp4"
        self.video.write_bytes(b"preview")
        self.found = []
        for p in (mock.patch.object(review, "preview_file", side_effect=lambda *a: self.video), mock.patch.object(quality, "findings", side_effect=lambda *a: self.found)):
            p.start()
            self.addCleanup(p.stop)

    def sheets(self, judge=0):
        scenes, rest = review._parts(self.proj)
        log = review._log(self.proj)
        log["preview"] = {"video": self.video.name, "digest": mf.digest(self.video), "inputs": review.inputs(self.proj), "scenes": scenes, "rest": rest, "sheets": ["a"], "judge": judge, "at": "2020-01-01T00:00:00"}
        self.write("review.json", log)

    def answer(self, *more):
        self.write("REVIEW.md", "\n".join([f"Video: {self.video.name}", "Reviewer: creator", "Sheets: 1 of 1", "Open P0: 0", *more]))

    def accept(self):
        self.sheets()
        self.answer()
        quality.set_stage(self.proj, "review", "done")

    def test_the_final_waits_for_an_accepted_preview(self):
        self.assertIn("studio review", review.preview_accepted(self.proj)[0])
        self.sheets()
        self.answer()
        self.assertIn("not accepted yet", review.preview_accepted(self.proj)[0])
        quality.set_stage(self.proj, "review", "done")
        self.assertEqual(review.preview_accepted(self.proj), [])

    def test_every_input_makes_the_approval_stale(self):
        def scene():
            (self.proj / "compositions" / "two.html").write_text("<template>new</template>", encoding="utf-8")
        for name, change in (("scene", scene), ("script", lambda: self.script(s1="Goodbye.")),
                             ("sources", lambda: self.write("SOURCES.md", "Facts: no\nReason: another reason for the same film\n")),
                             ("specification", lambda: self.write("scene_specs.json", {"scenes": []})), ("waiver", lambda: self.meta(keep_text=["x"])),
                             ("video", lambda: self.video.write_bytes(b"other"))):
            with self.subTest(name):
                self.accept()
                self.assertEqual(review.preview_accepted(self.proj), [])
                change()
                self.assertTrue(review.preview_accepted(self.proj))
                if name != "video":
                    self.assertIn("review", quality.refresh(self.proj))
                    self.assertEqual(mf.load(self.proj)["stages"]["review"]["status"], "pending")

    def test_the_approval_holds_the_written_decision(self):
        md = self.proj / "production" / "REVIEW.md"
        for name, change in (("verdict", lambda t: t.replace("Open P0: 0", "Open P0: 1")), ("critical note", lambda t: t + "\nP0: the headline is wrong"),
                             ("reviewer", lambda t: t.replace("Reviewer: creator", "")), ("removed", lambda t: "")):
            with self.subTest(name):
                self.accept()
                self.assertEqual(review.preview_accepted(self.proj), [])
                md.write_text(change(md.read_text(encoding="utf-8")), encoding="utf-8")
                self.assertTrue(review.preview_accepted(self.proj))
                self.assertEqual(review.state(self.proj)["creator_preview"], "outdated")
                self.assertIn("review", quality.refresh(self.proj))
        self.accept()
        md.unlink()
        self.assertTrue(review.preview_accepted(self.proj))

    def test_a_record_about_the_final_leaves_the_preview_alone(self):
        self.accept()
        md = self.proj / "production" / "REVIEW.md"
        md.write_text(md.read_text(encoding="utf-8") + "\n\n# Final\n\nVideo: film.mp4\nReviewer: creator\nSheets: 2 of 2\nOpen P0: 3\n", encoding="utf-8")
        self.assertEqual(review.preview_accepted(self.proj), [])
        self.assertEqual(quality.refresh(self.proj), [])

    def test_the_approval_holds_the_independent_review(self):
        self.edit(prompt="Explain how a lock works")
        f = self.proj / "production" / "INDEPENDENT_REVIEW.md"
        for name, change in (("verdict", lambda t: t.replace("accepted", "rejected")), ("finding", lambda t: t + "\nThe second scene is misleading."), ("sources", lambda t: t.replace("2 of 2", "0 of 2"))):
            with self.subTest(name):
                self.sheets()
                self.packet()
                self.answer()
                quality.set_stage(self.proj, "review", "done")
                self.assertEqual(review.preview_accepted(self.proj), [])
                f.write_text(change(f.read_text(encoding="utf-8")), encoding="utf-8")
                self.assertTrue(review.preview_accepted(self.proj))
        self.packet()
        quality.set_stage(self.proj, "review", "done")
        f.write_text(f.read_text(encoding="utf-8") + "\n\n# Another film state\nPacket: older\nVerdict: rejected\n", encoding="utf-8")
        self.assertEqual(review.preview_accepted(self.proj), [])  # a record about something else
        f.unlink()
        self.assertTrue(review.preview_accepted(self.proj))

    def test_a_rejection_counts_also_when_no_independent_review_was_needed(self):
        self.accept()
        self.packet(Verdict="rejected")
        self.assertTrue(review.preview_accepted(self.proj))
        self.assertEqual(review.delivery(self.proj)["label"], "Blocked")

    def test_what_a_film_may_be_called(self):
        def label():
            return review.delivery(self.proj)["label"]
        self.assertEqual(label(), "Draft")
        final = Path(self.tmp.name) / "film.mp4"
        final.write_bytes(b"final")
        with mock.patch.object(review, "final_file", return_value=final), mock.patch.object(media, "validate", return_value={"pass": True}) as valid:
            self.assertEqual(label(), "Technically validated")
            log = review._log(self.proj)
            scenes, rest = review._parts(self.proj)
            log["final"] = {"video": "film.mp4", "digest": mf.digest(final), "inputs": review.inputs(self.proj), "scenes": scenes, "rest": rest, "sheets": ["a"], "judge": 0, "at": "2020-01-01T00:00:00"}
            self.write("review.json", log)
            self.write("REVIEW.md", "Video: film.mp4\nReviewer: creator\nSheets: 1 of 1\nOpen P0: 0\nNo independent review: nobody was available today\n")
            review.accept(self.proj, "final")
            self.assertEqual(label(), "Creator reviewed")
            self.edit(prompt="Explain how a lock works")
            self.assertEqual(label(), "Review required")  # the excuse makes it usable, not verified
            self.packet()
            self.assertEqual(label(), "Independently reviewed")
            valid.return_value = {"pass": False}
            self.assertEqual(label(), "Blocked")
            valid.return_value = {"pass": True}
            self.found = [quality._problem("cut off", "a", "b")]
            self.assertEqual(label(), "Blocked")

    def test_points_for_the_reviewer_must_be_answered(self):
        self.found = [quality._problem("safe area", "a", "b", level="judge")] * 3
        self.sheets(3)
        self.answer()
        self.assertIn("Judged: 3 of 3", " ".join(review.problems(self.proj, "preview")))
        self.answer("Judged: 3 of 3")
        self.assertEqual(review.problems(self.proj, "preview"), [])

    def test_only_changed_scenes_are_looked_at_again(self):
        self.accept()
        old = review._log(self.proj)["preview"]["accepted"]
        self.assertEqual(review._changed_since(self.proj, old), [])
        (self.proj / "compositions" / "two.html").write_text("<template>new</template>", encoding="utf-8")
        self.assertEqual(review._changed_since(self.proj, old), ["two"])
        (self.proj / "compositions" / "captions.html").write_text("<template>captions</template>", encoding="utf-8")
        self.assertIsNone(review._changed_since(self.proj, old))  # something that every scene shares: look at everything
        near = review.moments(self.proj, 8.0, [(3.4, 8.6)])
        self.assertTrue(near and min(near) >= 3.4 and len(near) < len(review.moments(self.proj, 8.0)))

    def packet(self, **kw):
        log = review._log(self.proj)
        log["packets"] = {"abc123": {"inputs": review.inputs(self.proj)}}
        self.write("review.json", log)
        d = {"Packet": "abc123", "Reviewer": "separate agent session", "Kind": "independent agent", "Sources opened": "2 of 2", "Verdict": "accepted", "Open P0": "0", **kw}
        self.write("INDEPENDENT_REVIEW.md", "\n".join(f"{k}: {v}" for k, v in d.items()))
        return review.independent(self.proj, "preview")

    def test_an_explanation_needs_an_independent_review_or_the_plain_statement_that_there_was_none(self):
        self.edit(prompt="Explain how a lock works")
        self.sheets()
        self.answer()
        self.assertIn("no independent review exists", " ".join(review.problems(self.proj, "preview")))
        self.answer("No independent review: nobody else was available today")
        self.assertEqual(review.problems(self.proj, "preview"), [])
        self.assertIn("not done; reason given: nobody else", review.state(self.proj)["independent"])
        self.assertTrue(self.packet()["ok"])
        self.assertEqual(review.state(self.proj)["human"], "not recorded")

    def test_an_independent_review_cannot_be_pretended(self):
        for change, state in (({"Packet": "made-up"}, "unknown"), ({"Reviewer": "creator"}, "invalid"), ({"Kind": "creator"}, "invalid"), ({"Reviewer": "<who you are>"}, "invalid"),
                              ({"Verdict": "rejected"}, "rejected"), ({"Open P0": "1"}, "rejected")):
            with self.subTest(change):
                self.assertEqual(self.packet(**change)["state"], state)
        self.assertTrue(self.packet()["ok"])
        self.script(s1="Changed.")
        self.assertEqual(review.independent(self.proj, "preview")["state"], "outdated")

    def test_a_rejection_or_a_critical_point_cannot_be_excused(self):
        self.edit(prompt="Explain how a lock works")
        self.sheets()
        self.answer("No independent review: nobody else was available today")
        self.packet(Verdict="rejected")
        self.assertTrue(review.problems(self.proj, "preview"))
        (self.proj / "production" / "INDEPENDENT_REVIEW.md").unlink()
        self.found = [quality._problem("waiver", "hidden text", "x", level="judge", critical=True)]
        self.answer("No independent review: nobody else was available today", "Judged: 1 of 1")
        self.assertIn("cannot be decided by the creator alone", " ".join(review.problems(self.proj, "preview")))


# ---------------------------------------------------------------- waivers
class Waivers(Film):
    def seen(self, reason, worst=0.0, element="#leaf"):
        hit = [{"by": element, "scene": "one", "text": "Hello", "worst": worst, "start": 1.0, "end": 2.0}] if worst else []
        return {"marks": {"data-layout-allow-occlusion": [{"element": element, "scene": "one", "reason": reason}]}, "waived": hit}

    def test_each_waiver_needs_a_reason_and_is_listed(self):
        ws, found = quality.waivers(self.proj, self.seen(""))
        self.assertEqual((len(ws), [p["level"] for p in found]), (1, ["stop"]))
        ws, found = quality.waivers(self.proj, self.seen("the leaf passes in front on purpose"))
        self.assertEqual((ws[0]["scope"], ws[0]["scene"], found), ("#leaf", "one", []))
        self.meta(keep_text=["Your call"])
        self.assertTrue(quality.waivers(self.proj, {"marks": {}, "waived": []})[1])
        self.meta(keep_text=[{"text": "Your call", "reason": "closing question of the format"}])
        self.assertEqual(quality.waivers(self.proj, {"marks": {}, "waived": []})[1], [])

    def test_hiding_text_for_long_is_critical_and_a_whole_scene_cannot_be_waived(self):
        found = quality.waivers(self.proj, self.seen("the leaf passes in front on purpose", worst=0.9))[1]
        self.assertEqual([(p["level"], p.get("critical")) for p in found], [("judge", True)])
        self.assertIn("stop", [p["level"] for p in quality.waivers(self.proj, self.seen("everything here is fine", element="#root"))[1]])


# ---------------------------------------------------------------- media
class Media(Film):
    GOOD = {"duration": 10.0, "width": 1080, "height": 1920, "fps": 30.0, "video_codec": "h264", "pix_fmt": "yuv420p", "audio_codec": "aac", "frames": 300, "damage": [], "lufs": -14.0,
            "peak": "-1.5", "black": [], "silence": []}

    def validate(self, rules=None, calls=None, **kw):
        f = Path(self.tmp.name) / "film.mp4"
        f.write_bytes(os.urandom(12000))
        with mock.patch.object(media, "_measure", return_value={**self.GOOD, **kw}) as m, mock.patch.object(media, "CACHE", Path(self.tmp.name) / "cache"):
            args = {"width": 1080, "height": 1920, "fps": 30, "expected": 10.0, "rules": rules}
            r = media.validate(f, **args)
            if calls is not None:
                media.validate(f, **args)
                calls.append(m.call_count)
        return r

    def test_a_good_file_passes_and_is_measured_once(self):
        calls = []
        self.assertTrue(self.validate(calls=calls)["pass"])
        self.assertEqual(calls, [1])

    def test_the_cache_belongs_to_the_content(self):
        a, b, folder = Path(self.tmp.name) / "a.mp4", Path(self.tmp.name) / "b.mp4", Path(self.tmp.name) / "cache"

        def measure(p):
            return {**self.GOOD, "damage": [] if p.read_bytes().strip(b"\0") else ["no picture"]}
        a.write_bytes(os.urandom(12000))
        with mock.patch.object(media, "_measure", side_effect=measure) as m, mock.patch.object(media, "CACHE", folder), mock.patch.object(media, "WORKSPACE", Path(self.tmp.name)):
            self.assertTrue(media.validate(a)["pass"])
            b.write_bytes(a.read_bytes())
            self.assertTrue(media.validate(b)["pass"])
            self.assertEqual(m.call_count, 1)  # the same content under another name
            st = a.stat()
            for data, good in ((b"\0" * 12000, False), (os.urandom(12000), True)):  # damaged, replaced; size and time as before
                a.write_bytes(data)
                os.utime(a, ns=(st.st_atime_ns, st.st_mtime_ns))
                self.assertEqual((a.stat().st_size, a.stat().st_mtime_ns), (st.st_size, st.st_mtime_ns))
                self.assertEqual(media.validate(a)["pass"], good)
            self.assertEqual(m.call_count, 3)
            media.validate(b)
            self.assertEqual(m.call_count, 3)
            other = Path(self.tmp.name) / "media.py"
            other.write_text("another way of measuring", encoding="utf-8")
            with mock.patch.object(media, "MEASURES", other):
                media.validate(b)
            self.assertEqual(m.call_count, 4)
            for f in folder.rglob("*.json"):
                f.write_text("{}")  # a cache file that somebody damaged
            media.validate(b)
            self.assertEqual(m.call_count, 5)

    def test_a_file_that_changes_while_it_is_measured_is_not_remembered(self):
        a = Path(self.tmp.name) / "a.mp4"
        a.write_bytes(os.urandom(12000))

        def measure(p):
            p.write_bytes(os.urandom(12000))
            return self.GOOD
        with mock.patch.object(media, "_measure", side_effect=measure), mock.patch.object(media, "CACHE", Path(self.tmp.name) / "cache"):
            media.validate(a)
        self.assertEqual(list((Path(self.tmp.name) / "cache").rglob("*.json")), [])

    def test_each_defect_fails(self):
        for name, kw in (("decodes_fully", {"damage": ["error while decoding MB"]}), ("audio_aac", {"audio_codec": None}), ("loudness_ok", {"lufs": None}), ("black_ok", {"black": [[2.0, 4.0]]}),
                         ("silence_ok", {"silence": [[2.0, 8.0]]}), ("duration_expected", {"duration": 7.0}), ("size_ok", {"width": 720}), ("fps_ok", {"fps": 25.0}), ("no_clipping", {"peak": "0.4"})):
            with self.subTest(name):
                r = self.validate(**kw)
                self.assertFalse(r["checks"][name])
                self.assertFalse(r["pass"])

    def test_intention_is_respected_when_it_is_written_down(self):
        rules = {"allow_silence": [{"from": 2, "to": 8, "reason": "pause before the answer"}], "allow_black": [{"from": 2, "to": 4, "reason": "fade between the acts"}]}
        r = self.validate(rules, silence=[[2.0, 8.0]], black=[[2.0, 4.0]])
        self.assertTrue(r["pass"])
        self.assertEqual(len(r["allowed"]), 2)
        self.assertFalse(self.validate(rules, silence=[[2.0, 9.0]])["pass"])
        self.assertTrue(self.validate(black=[[0.0, 0.4]])["pass"])  # a short black transition needs no permission
        r = self.validate({"black": "warn"}, black=[[2.0, 4.0]])
        self.assertTrue(r["pass"] and r["warnings"])

    def test_damage_cannot_be_waived(self):
        for rules in ({"decodes_fully": "off"}, {"black": "maybe"}, {"allow_black": [{"from": 0, "to": 9}]}):
            with self.assertRaises(StudioError):
                self.validate(rules)
        off = {k: "off" for k in media.SEVERITY}
        self.assertFalse(self.validate(off, damage=["corrupt frame"])["pass"])

    def test_captions_follow_the_voice(self):
        self.write("narration.timing.json", {"segments": [{"id": "s1", "start": 1.0, "end": 3.0}]})
        self.write("words.json", [{"text": "Hello", "start": 1.1, "end": 1.6, "seg": "s1"}])
        self.assertLess(media.caption_drift(self.proj, 10)[0], 0.1)
        self.write("words.json", [{"text": "Hello", "start": 5.0, "end": 5.5, "seg": "s1"}])
        self.assertGreater(media.caption_drift(self.proj, 10)[0], 2)


# ---------------------------------------------------------------- network
class Offline(Film):
    def test_commands_that_go_online_need_permission(self):
        with mock.patch.object(tools, "run") as run, mock.patch.object(tools, "need", return_value="x"), mock.patch.object(tools, "node_env", return_value={}):
            for cmd in tools.HF_ONLINE:
                with self.assertRaises(StudioError, msg=cmd):
                    tools.hf([cmd])
            with self.assertRaises(StudioError):
                tools.hf(["a-command-of-the-future"])
            for cmd in tools.HF_BLOCKED:
                with self.assertRaises(StudioError, msg=cmd):
                    tools.hf([cmd, "--allow-online"])
            run.assert_not_called()
            tools.hf(["check"])
            tools.hf([next(iter(tools.HF_ONLINE)), "--allow-online"])
            self.assertEqual(run.call_count, 2)
            self.assertNotIn("--allow-online", run.call_args[0][0])

    def test_scenes_do_not_load_from_a_server(self):
        self.assertEqual(tools.external_links(self.proj), [])
        f = self.proj / "compositions" / "one.html"
        for bad in ('<img src="https://cdn.example.org/a.png">', '<style>a{background:url(//cdn.example.org/a.png)}</style>', '<script src="https://cdn.example.org/x.js"></script>', "<script>fetch('https://api.example.org')</script>"):
            f.write_text(bad, encoding="utf-8")
            self.assertTrue(tools.external_links(self.proj), bad)
        f.write_text('<svg xmlns="http://www.w3.org/2000/svg"></svg><!-- https://example.org --><a href="https://example.org">x</a>', encoding="utf-8")
        self.assertEqual(tools.external_links(self.proj), [])

    def test_keys_never_reach_the_tools(self):
        with mock.patch.dict(os.environ, {"SOME_API_KEY": "x", "OTHER_TOKEN": "y"}):
            self.assertFalse({"SOME_API_KEY", "OTHER_TOKEN"} & tools.env().keys())


# ---------------------------------------------------------------- which renders count
class Purpose(Film):
    def test_without_an_accepted_review_only_a_draft_is_rendered(self):
        def draw(proj, quality, dest, *a, **kw):
            drawn.append(quality)
            dest.write_bytes(b"draft")
            return {}
        drawn, folder = [], Path(self.tmp.name)
        with mock.patch.object(pipeline, "check"), mock.patch.object(pipeline, "_render_to", side_effect=draw), mock.patch.object(pipeline, "PREVIEWS", folder), \
             mock.patch.object(review, "PREVIEWS", folder), mock.patch.object(quality, "report", return_value=[]), mock.patch.object(quality, "findings", return_value=[]):
            with self.assertRaises(StudioError) as e:
                pipeline.render(self.proj)
        self.assertEqual((e.exception.code, drawn), (4, ["draft"]))
