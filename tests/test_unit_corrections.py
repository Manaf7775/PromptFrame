"""Rules that came out of two real productions: what a program may refuse, what it only asks, and what nobody may settle alone.

The numbers under MEASURED were taken from those films; the pictures themselves are not needed.
"""
import json
import unittest
from unittest import mock

from core import appearance, creative, evidence, pipeline, quality, review, specs
from core import manifest as mf
from test_unit_gates import HEAD, OPENED, Film

URL = "https://example.org/flask"


def word(t, c, w="tap", scene="captions", element="#cg1", color="rgb(1, 1, 1)", text="Tap tap", size=66, a=1.0, cross=0.0, exempt=None, **kw):
    return {"t": t, "w": w, "text": text, "scene": scene, "element": element, "color": color, "a": a, "size": size, "c": c, "n": 400, "cross": cross, "exempt": exempt, **kw}


def thing(t, seen, shape=4000, sel="#ray", scene="one", listed=True, **kw):
    return {"scene": scene, "selector": sel, "listed": listed, "t": t, "shape": shape, "seen": seen, "contrast": 1.0, **kw}


# ---------------------------------------------------------------- facts
class Meaning(Film):
    def check(self, said, says, more="", checked=OPENED):
        segs = self.script(s1=said)
        self.write("SOURCES.md", HEAD + f"| s1 | {said} | {URL} | {checked} | {says} |\n" + more)
        return [p for p in evidence.check(self.proj, segs, keep_history=False) if p["level"] != "note"]

    def test_a_supported_paraphrase_is_no_contradiction(self):
        for said, says in (("The wall facing the gap is silvered, so radiated heat bounces back into the drink.", 'Radiation "may be minimized" by silvering the flask surfaces that face the gap; the lining reflects heat back in.'),
                           ("The drink stays hot for several hours.", '"A hot drink will stay hot for several hours." No number of hours is given.'),
                           ("Some heat still escapes, mostly at the neck, where there is no vacuum.", '"Some heat still escapes eventually, mostly through the neck."'),
                           ("The red team was beaten by the blue team.", "The blue team beat the red team.")):
            with self.subTest(said):
                found = self.check(said, says)
                self.assertNotIn("stop", [p["level"] for p in found])
                self.assertNotIn("contradiction", [p["basis"] for p in found])

    def test_a_real_error_is_still_refused(self):
        for said, says, level, basis in (
                ("The blue team defeated the red team.", "The red team defeated the blue team.", "judge", "contradiction"), ("Heat causes pressure.", "Pressure causes heat, as the tests show.", "judge", "contradiction"),
                ("The tunnel is 5 km long.", "The tunnel is 5 m long.", "stop", "unsupported"), ("The bridge carries 30 tonnes.", "The bridge carries heavy trucks.", "stop", "unsupported"),
                ("Copper conducts heat.", "Copper does not conduct heat.", "stop", "contradiction"), ("The lamp helps plants grow.", "There is no evidence that the lamp helps plants grow.", "stop", "contradiction"),
                ("Balloons always float.", "Balloons usually float.", "stop", "unsupported"), ("Balloons always float.", "Balloons do not always float.", "stop", "contradiction")):
            with self.subTest(said):
                found = self.check(said, says)
                self.assertIn((level, basis), [(p["level"], p["basis"]) for p in found])
                self.assertFalse(any(p.get("own") or p.get("labelled") for p in found if p["basis"] == "contradiction"))

    SAID, SAYS = "Silvered walls send radiated heat back.", "Heat that is radiated goes back because the walls are silvered."

    def test_an_ambiguous_hint_is_settled_only_with_source_quote_and_reason(self):
        open_ = self.check(self.SAID, self.SAYS)
        self.assertEqual([(p["level"], p["basis"], p.get("labelled")) for p in open_], [("judge", "ambiguous", True)])
        good = f'Read both: s1 - {URL} - "goes back because the walls are silvered" - both say that the silver returns the heat\n'
        self.assertEqual(self.check(self.SAID, self.SAYS, good), [])
        for bad in (good.replace(URL, "https://example.org/other"), good.replace("goes back because", "is reflected because"), good.replace("both say that the silver returns the heat", "fine")):
            self.assertEqual([p["basis"] for p in self.check(self.SAID, self.SAYS, bad)], ["ambiguous"], bad)
        self.assertIn("ambiguous", [p["basis"] for p in self.check(self.SAID, self.SAYS, good, checked="search only")])

    def test_a_reversal_cannot_be_settled_by_its_author(self):
        line = f'Read both: s1 - {URL} - "The red team defeated the blue team" - this means the same thing to me\n'
        self.assertEqual([(p["level"], p["basis"]) for p in self.check("The blue team defeated the red team.", "The red team defeated the blue team.", line)], [("judge", "contradiction")])


# ---------------------------------------------------------------- what can be seen
class Sight(unittest.TestCase):
    TIMES = {"one": (0.0, 5.0), "two": (5.0, 5.0)}

    def look(self, words=(), objects=(), planned=None, light=0.5, apart=()):
        seen = {"size": [1080, 1920], "words": list(words), "objects": list(objects), "apart": list(apart), "frames": [{"t": t / 2 + 0.25, "light": light, "empty": [0, 0]} for t in range(20)]}
        return appearance.findings(seen, self.TIMES, {("one", "#ray"): "outgoing ray"}, planned or {}, quality._problem)

    def kinds(self, **kw):
        return [(p["kind"], p["level"]) for p in self.look(**kw)]

    def test_captions_without_contrast_stop_the_film(self):  # MEASURED: the highlighted word of a dark scene, and the other words
        self.assertEqual(self.kinds(words=[word(t, 1.0, color="rgb(220, 68, 16)") for t in (1.25, 1.75)] + [word(t, 4.21) for t in (1.25, 1.75)]), [("unreadable text", "stop")])
        self.assertEqual(self.kinds(words=[word(t, 3.23) for t in (1.25, 1.75)]), [])  # MEASURED: the lowest value of the control films

    def test_a_word_that_is_still_fading_in_is_not_judged(self):
        self.assertEqual(self.kinds(words=[word(t, 1.2, a=0.5) for t in (1.25, 1.75)]), [])

    def captions(self, contrasts, start=1.25, step=0.5, **kw):
        return [word(start + i * step, c, **kw) for i, c in enumerate(contrasts)]

    def test_a_stretch_without_contrast_is_not_hidden_by_good_moments(self):
        for cs, want in (([1, 1], "stop"), ([6, 6, 1, 1, 6, 6], "stop"), ([6] * 5 + [2.9, 2.9], "stop"), ([6, 6, 1, 6, 6], "judge"), ([6, 6, 3.1, 3.1, 6, 6], None), ([6] * 6, None)):
            with self.subTest(cs):
                self.assertEqual([p["level"] for p in self.look(words=self.captions(cs))], [want] if want else [])
        p = self.look(words=self.captions([6, 6, 1, 1.4, 6, 6], w="lost"))[0]
        self.assertEqual((p["at"], p["measured"], p["element"]), (2.25, "1:1", "captions"))
        for x in ('"lost"', "1:1 to 1.4:1", "2.25-2.75 s"):
            self.assertIn(x, p["problem"])
        self.assertIn("panel", p["fix"])

    def test_every_highlighted_word_counts_for_itself(self):
        accent = "rgb(255, 122, 26)"
        good = [word(t / 4, 7.0, w=f"w{t}", i=t, color=accent) for t in range(1, 16)]
        gone = [word(4.0 + d, 1.0, w="gone", i=20, color=accent, more=d > 0) for d in (0.0, 0.125, 0.25)]  # it is never readable while it is there
        found = self.look(words=good + gone)
        self.assertEqual([p["level"] for p in found], ["stop"])
        self.assertIn('"gone"', found[0]["problem"])
        self.assertNotIn("w3", found[0]["problem"])
        turns = [word(1.25 + k / 2, 1.0, w=w, i=k, color=accent) for k, w in enumerate(("each", "word", "once"))]  # another word each time, nobody can follow
        found = self.look(words=turns + [word(1.25 + k / 2, 9.0, w="other", i=9) for k in range(3)])
        self.assertEqual([p["level"] for p in found], ["stop"])
        self.assertIn('"each", "word", "once"', found[0]["problem"])

    def test_a_short_dip_in_a_scene_change_is_a_question_and_no_stop(self):
        dip = self.captions([8, 8]) + [word(1.875, 8, more=True), word(2.125, 8, more=True), word(2.25, 1.3), word(2.375, 1.4, more=True), word(2.5, 8, more=True), word(2.75, 8)]
        self.assertEqual(self.kinds(words=dip), [("weak text", "note")])  # MEASURED: 0.1 s at a cut of a control film
        self.assertEqual(self.kinds(words=[w for w in dip if not w.get("more")]), [("weak text", "judge")])  # without the closer looks nobody knows how long it lasts
        fade = [word(2.0 + k / 8, c, a=a) for k, (c, a) in enumerate(((1.1, 0.2), (1.8, 0.6), (3.9, 0.95), (8, 1)))]
        self.assertEqual(self.kinds(words=fade), [])
        self.assertEqual(self.kinds(words=[word(1.0, 1.0), word(4.5, 1.0, w="far")]), [("unreadable text", "stop")])  # two words of one colour, both unreadable: as before

    def test_one_unreadable_word_in_a_line_of_the_picture(self):
        line = [word(t, 9, w=w, i=i, scene="one", element="#t", text="hot tea stays hot") for t in (1.25, 1.75, 2.25) for i, w in enumerate(("hot", "tea", "stays"))]
        bad = [word(t, 1.2, w="hot", i=3, scene="one", element="#t", text="hot tea stays hot") for t in (1.25, 1.75, 2.25)]
        found = self.look(words=line + bad)
        self.assertEqual([p["level"] for p in found], ["stop"])
        self.assertIn('"hot" in', found[0]["problem"])
        later = [word(t, 9, w="hot", i=3, scene="one", element="#t", text="hot tea stays hot") for t in (2.75, 3.25)]
        self.assertEqual(self.kinds(words=line + bad + later), [("weak text", "judge")])  # for example a word that lights up when it is its turn
        self.assertEqual(self.kinds(words=line + bad[:2] + [word(2.25, 9, w="hot", i=3, scene="one", element="#t", text="hot tea stays hot")] + later), [])

    def test_text_in_the_picture_stops_only_when_nobody_can_read_it(self):
        def text(c, size=70):
            return [word(t, c, scene="one", element="#t", size=size) for t in (1.25, 1.75)]
        self.assertEqual(self.kinds(words=text(1.5)), [("unreadable text", "stop")])
        self.assertEqual(self.kinds(words=text(2.4)), [("weak text", "judge")])  # MEASURED: a pale word in a control film
        self.assertEqual(self.kinds(words=text(3.4)), [])
        self.assertEqual(self.kinds(words=text(3.4, size=28)), [("weak text", "judge")])

    def test_an_invisible_element_stops_the_film_and_a_visible_one_does_not(self):
        ts = (1.0, 1.5, 2.0, 2.5, 3.0, 3.5)
        gone, partly, clean = [0] * 6, [0, 0, 320, 1920, 2280, 2120], [3700] * 6  # MEASURED: two rays and a control
        for seen, want in ((gone, [("invisible object", "stop")]), (partly, [("invisible object", "stop")]), (clean, [])):
            self.assertEqual(self.kinds(objects=[thing(t, n) for t, n in zip(ts, seen)]), want)
        self.assertEqual(self.kinds(objects=[thing(t, 4300, shape=48000) for t in ts]), [])  # MEASURED: a large group of which a small, clear part is drawn
        self.assertEqual(self.kinds(objects=[thing(t, 0, listed=False, sel="[data-ap='0']", name="#arrow") for t in ts]), [("invisible object", "judge")])

    def test_an_exception_needs_its_place_and_is_never_silent(self):
        ws = [word(t, 1.1, exempt="the word appears out of the fog") for t in (1.25, 1.75)]
        self.assertEqual(self.kinds(words=ws), [])
        got = appearance.exempt({"words": ws, "objects": []})
        self.assertEqual([(e["reason"], e["critical"]) for e in got], [("the word appears out of the fog", True)])

    def test_planned_light_is_compared_with_the_picture(self):
        self.assertEqual(self.kinds(planned={"one": "dark"}, light=0.75), [("light", "judge")])  # MEASURED: a "midnight" on light paper
        self.assertEqual(self.kinds(planned={"one": "dark"}, light=0.05), [])

    def test_every_finding_tells_what_a_repair_needs(self):
        for p in map(quality._finish, self.look(objects=[thing(t, 0) for t in (1, 2, 3)], words=[word(t, 1.0) for t in (1.25, 1.75)])):
            for k in ("id", "scene", "element", "expected", "measured", "tolerance", "at", "fix", "rerender"):
                self.assertIn(k, p)
        a, b = (quality._finish(quality._problem("cut off", f"it is {n}% outside", "x", "one", element="#a")) for n in (10, 20))
        self.assertEqual(a["id"], b["id"])  # the same problem keeps its name


# ---------------------------------------------------------------- specifications
class History(Film):
    ROWS_BAD = [{"scene": "one", "what": "ray", "expected": "moves left by at least 5.6%", "measured": "moves left by 3.0%", "ok": False}]
    ROWS_OK = [{**ROWS_BAD[0], "ok": True}]

    def spec(self, by=0.08, why=None, source="s1", **kw):
        s = {"id": "one", "purpose": "Show the ray", "meaning": "The ray leaves the wall", "claims": ["s1"], "objects": {"ray": "#r"}, "motion": [{"object": "ray", "moves": "left", "by": by}], **kw}
        self.write("scene_specs.json", {"scenes": [s], **({"changes": [{"scene": "one", "why": why, "source": source}]} if why else {})})

    def follow(self, rows, needed=True):
        return [(p["level"], bool(p.get("critical"))) for p in specs.follow(self.proj, rows, needed, {"s1", URL}, ["preview accepted 2026-01-01"])]

    def test_a_failed_measurement_is_not_repaired_by_asking_for_less(self):
        self.spec()
        self.assertEqual(self.follow(self.ROWS_BAD), [])
        self.spec(by=0.03)
        self.assertEqual(self.follow(self.ROWS_OK), [("stop", False)])
        self.assertEqual(self.follow(self.ROWS_OK), [("stop", False)])  # it stays, also when nothing else changes
        self.spec(by=0.03, why="the first number was a guess, the source names none", source="")
        self.assertEqual(self.follow(self.ROWS_OK), [("stop", False)])  # a fact needs its source
        self.spec(by=0.03, why="the first number was a guess, the source names none")
        self.assertEqual(self.follow(self.ROWS_OK), [("judge", True)])  # and somebody else's agreement
        c = specs.changes(self.proj)[-1]
        self.assertEqual((c["before"]["motion"][0]["by"], c["after"]["motion"][0]["by"], c["evidence"]), (0.08, 0.03, "s1"))
        self.assertTrue(c["failed_before"] and c["reason"] and c["reviews_that_no_longer_count"])
        specs.agree(self.proj)
        self.assertEqual(self.follow(self.ROWS_OK), [])
        self.spec(by=0.02)
        self.assertEqual(self.follow(self.ROWS_OK), [("stop", False)])

    def test_the_old_demand_restored_clears_the_finding(self):
        self.spec()
        self.follow(self.ROWS_BAD)
        self.spec(by=0.03)
        self.follow(self.ROWS_OK)
        self.spec()
        self.assertEqual(self.follow(self.ROWS_OK), [])

    def test_a_legitimate_change_is_only_recorded(self):
        self.spec()
        self.follow(self.ROWS_OK)
        self.spec(by=0.1, purpose="Show the ray clearly")
        self.assertEqual((self.follow(self.ROWS_OK), len(specs.changes(self.proj))), ([], 1))
        with self.subTest("before anything was measured"):
            (self.proj / "production" / "spec_history.json").unlink()
            self.spec()
            self.follow(None)
            self.spec(by=0.02)
            self.assertEqual((self.follow(None), self.follow(self.ROWS_OK)), ([], []))
        with self.subTest("creative film"):
            self.spec(by=0.01, why="a shorter way looks calmer here", source="")
            self.assertEqual(self.follow(self.ROWS_OK, needed=False), [("note", False)])

    def test_what_counts_as_asking_for_less(self):
        old = {"id": "a", "claims": ["s1"], "objects": {"x": "#x", "y": "#y"}, "labels": [{"text": "X", "selector": "#l", "names": "x"}], "motion": [{"object": "x", "rotates": "clockwise", "by": 90, "tolerance": 5}],
               "positions": [{"object": "x", "x": [0.4, 0.5]}], "values": [{"ratio": ["x", "y"], "is": 3}]}

        def less(**kw):
            return bool(specs.weakened(old, {**old, **kw}))
        self.assertFalse(less(purpose="other words", labels=[*old["labels"], {"text": "Y", "selector": "#m", "names": "y"}]))
        self.assertFalse(less(motion=[{**old["motion"][0], "tolerance": 3}], positions=[{"object": "x", "x": [0.42, 0.48]}]))
        for kw in ({"motion": []}, {"motion": [{**old["motion"][0], "tolerance": 40}]}, {"motion": [{**old["motion"][0], "rotates": "counterclockwise"}]}, {"objects": {"x": "#other", "y": "#y"}}, {"labels": []}, {"claims": []},
                   {"positions": [{"object": "x", "x": [0.1, 0.9]}]}, {"values": [{"ratio": ["x", "y"], "is": 2}]}):
            self.assertTrue(less(**kw), kw)
        self.assertTrue(specs.weakened(old, None))

    def test_a_failure_names_distance_and_demand(self):
        track = [{"t": t, "x": 0.5 - 0.02 * t, "y": 0.5, "w": 0.1, "h": 0.1, "rot": 0, "a": 1, "text": "", "color": None} for t in (0.0, 1.0)]
        r = specs.compare({"id": "one", "objects": {"ray": "#r"}, "motion": [{"object": "ray", "moves": "left", "by": 0.08}]}, {"#r": track}, {}, 1.0)[0]
        self.assertFalse(r["ok"])
        self.assertNotEqual(r["expected"], r["measured"])
        self.assertIn("5.6%", r["expected"])
        self.assertIn("2.0%", r["measured"])

    def test_a_leader_line_has_to_reach_its_object(self):
        def box(x, y):
            return [{"t": 0.0, "x": x, "y": y, "w": 0.1, "h": 0.1, "rot": 0, "a": 1, "text": "Lid", "color": None}]
        spec = {"id": "one", "objects": {"lid": "#o"}, "labels": [{"text": "Lid", "selector": "#l", "names": "lid", "leader": "#p"}]}
        for end, ok in (([0.26, 0.5], True), ([0.45, 0.5], False)):
            rows = specs.compare(spec, {"#o": box(0.2, 0.5), "#l": box(0.8, 0.5)}, {"#p": {"from": [0.74, 0.5], "to": end}}, 1.0)
            self.assertEqual(next(r for r in rows if r["element"] == "#p")["ok"], ok)


# ---------------------------------------------------------------- records
class Records(Film):
    def setUp(self):
        super().setUp()
        self.script(s1="Hello.")
        self.write("SOURCES.md", "Facts: no\nReason: a greeting without a claim\n")
        self.found = []
        p = mock.patch.object(quality, "findings", side_effect=lambda *a: self.found)
        p.start()
        self.addCleanup(p.stop)

    def test_open_critical_points_mark_the_file_and_contradictions_have_no_export(self):
        text = "Open P0: 0\nNo independent review: nobody was available today\n"
        def refused(*found):
            self.found = [quality._finish(p) for p in found]
            with mock.patch.object(review, "decision", return_value=text), mock.patch.object(review, "_line", side_effect=review._line):
                return bool([p for p in self.found if p.get("critical") or p["kind"] == "sources"] and [p for p in review.critical(self.proj) if not p.get("labelled")])
        hint = evidence._p("maybe", "read", "one", level="judge", basis="ambiguous", labelled=True)
        turned = evidence._p("reversed", "correct", "one", level="judge", basis="contradiction")
        self.assertFalse(refused(hint))
        self.assertEqual(len(review.unsettled(self.proj)), 1)  # the export will be called REVIEW-REQUIRED
        self.assertTrue(refused(turned))
        self.assertTrue(refused(hint, turned))

    def test_an_old_report_says_that_it_is_old(self):
        self.write("QA.md", "# Quality report\n**Creator reviewed**")
        self.write("delivery.json", {"label": "Creator reviewed", "delivered": True})
        self.edit(stages={**mf.load(self.proj)["stages"], "brief": {"status": "done", "at": "x", "inputs": "old"}})
        self.assertIn("brief", quality.refresh(self.proj))
        self.assertTrue((self.proj / "production" / "QA.md").read_text(encoding="utf-8").startswith("> OUTDATED"))
        d = json.loads((self.proj / "production" / "delivery.json").read_text(encoding="utf-8"))
        self.assertEqual((d["label"], d["delivered"], d["before"]), ("Outdated", False, "Creator reviewed"))


class Plan(Film):
    def test_the_creative_plan_names_every_decision(self):
        self.assertEqual(len(creative.missing(self.proj, True)), len(creative.fields(True)))
        plan = {k: "a decision in words" for k in creative.fields(True)} | {"Light": "one dark, two bright; fear, then relief", "Camera": "none, the picture is a stage"}
        self.write("STORYBOARD.md", "\n".join(f"- **{k}:** {v}" for k, v in plan.items()))
        self.assertEqual(creative.missing(self.proj, True), [])
        self.assertEqual(creative.light(self.proj), {"one": "dark", "two": "bright"})
        self.write("STORYBOARD.md", "\n".join(f"{k}: {v}" for k, v in (plan | {"Light": "one dark, by moonlight", "Ending": "none"}).items()))
        self.assertEqual([m.split(":")[0] for m in creative.missing(self.proj, True)], ["Ending", "Light"])

    def test_the_check_waits_for_its_files(self):
        (self.proj / "index.html").write_text('<audio src="assets/audio/mix.wav"></audio>', encoding="utf-8")
        self.assertEqual(quality.missing_files(self.proj), ["assets/audio/mix.wav"])
        self.assertTrue(hasattr(pipeline, "check"))


if __name__ == "__main__":
    unittest.main()
