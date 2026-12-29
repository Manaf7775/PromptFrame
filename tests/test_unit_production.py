"""Storyboard fields, the sound plan, the identity of a specification, ways of arrows, counting sources, the job card and the look before a preview.

The subjects (a sluice, a letter box, a pulley, a bee) belong to no film of the studio. Every rule has a case that must pass and one that must not.
"""
import contextlib
import io
import json
import unittest
from unittest import mock

from core import creative, director, evidence, look, pipeline, quality, sound, specs
from core import manifest as mf
from core.tools import StudioError
from test_unit_director import Production as _Production
from test_unit_gates import HEAD, OPENED, Film, moving, still


# ---------------------------------------------------------------- storyboard
class Storyboard(Film):
    def plan(self, text):
        self.write("STORYBOARD.md", text)
        return creative.plan(self.proj)

    def test_a_field_in_a_scene_never_replaces_the_one_of_the_film(self):
        values = {"Sound": ("calm piano, effects none", "a click when the gate shuts"), "Light": ("one bright, two dark; morning", "dark, only the lamp"), "Camera": ("none, the table stays still", "slow push in on the gate"),
                  "Emotion": ("curious, then proud", "tense for a moment"), "Hierarchy": ("gate, water, title", "water first"), "Composition": ("wide, then close; sky is empty", "close on the gate"),
                  "Expressions": ("none, no characters", "the keeper frowns"), "Continuity": ("the same river runs left to right", "the river carries over")}
        for k, (film, scene) in values.items():
            for form in ("## Scene 2: two (4-8 s)\n- {k}: {v}\n", "### two\n**{k}:** {v}\n", "**Scene 2** 4-8 s\n{k}: {v}\n", "## Scenes\n| Scene | Time | {k} |\n| --- | --- | --- |\n| one | 0-4 | |\n| two | 4-8 | {v} |\n"):
                with self.subTest(k, form=form[:12]):
                    got, scenes = self.plan(f"{k}: {film}\n\n" + form.format(k=k, v=scene))
                    self.assertEqual(got[k], film)
                    self.assertEqual(scenes["two"][k], scene)
                    self.assertEqual((creative.of_scene(self.proj, "one", k), creative.of_scene(self.proj, "two", k)), (film, scene))

    def test_one_line_scenes_and_a_plan_below_them_still_work(self):
        film, _ = self.plan("Scene 1: the gate stands closed.\nScene 2: it opens.\nSound: calm piano, effects none\nCamera: none, still\n")
        self.assertEqual((film["Sound"], film["Camera"]), ("calm piano, effects none", "none, still"))

    def test_missing_disabled_and_decided_by_the_scenes(self):
        self.write("STORYBOARD.md", "Sound: none, a silent film\n## Scene 1: one\n- Camera: slow push in on the gate\n## Scene 2: two\n- Camera: a cut to the wide river\n")
        lack = " ".join(creative.missing(self.proj, False))
        self.assertNotIn("Sound", lack)   # switched off is a decision
        self.assertNotIn("Camera", lack)  # every scene decides it
        self.assertIn("Audience", lack)
        self.write("STORYBOARD.md", "## Scene 1: one\n- Camera: slow push in on the gate\n")
        self.assertIn("Camera", " ".join(creative.missing(self.proj, False)))  # one scene does not speak for the film

    def test_the_light_of_one_scene_differs(self):
        self.write("STORYBOARD.md", "Light: all scenes bright, a clear morning\n## Scene 2: two\n- Light: dark, only the lamp\n")
        self.assertEqual(creative.light(self.proj), {"one": "bright", "two": "dark"})


# ---------------------------------------------------------------- sound
class Sound(Film):
    TIMES = {"one": (0.0, 4.0), "two": (4.0, 4.0)}

    def cues(self, board="", template=None, commanded=(), **meta):
        self.write("STORYBOARD.md", board)
        self.meta(**meta)
        self.edit(template=template or "blank")
        self.p = sound.plan(self.proj, self.TIMES, commanded, 8.0)
        return [(q["sound"], q["at"], q["status"]) for q in self.p["cues"]]

    def compared(self, *mixed):
        """The findings when the mixer received these effects; without arguments: exactly the planned ones."""
        files = [f"{f}@{a}" for f, a in sound.arguments(self.p)] if not mixed else [m for m in mixed if m]
        return [(x["what"], x["level"]) for x in sound.compare({**self.p, "mixed": sound.mixed({"sfx": files})}, self.TIMES)]

    def test_four_kinds_of_wishes(self):
        for text, want in (("calm piano under the voice", "open"), ("Music: calm. Effects: none", "none"), ("no sound effects", "none"), ("music and voice only", "none"), ("keine Effekte", "none"), ("a whoosh on scene changes", "automatic"),
                           ("a click when the gate shuts", "explicit"), ("no effects except a splash at the end", "explicit"), ("whoosh on every cut, a splash when the gate opens", "explicit"), ("rising strings, no whoosh", "open")):
            with self.subTest(text):
                self.assertEqual(sound.wish(text), want)

    def test_every_wording_for_no_effects(self):
        usual = {"template": "explainer", "sfx_on_cuts": "whoosh"}
        for text in ("no effects", "music only", "no sound effects", "sound effects disabled", "disable all sound effects", "Music only, no sound effects.", "Disable all SFX.", "Sound effects are disabled.",
                     "Turn off all sound effects", "Switch the sound effects off", "effects are switched off", "Sound effects: off", "no sounds", "Soundeffekte aus"):
            with self.subTest(text):
                self.assertEqual(self.cues(f"Sound: {text}", **usual), [])
                self.assertEqual((self.p["policy"]["film"], self.p["policy"]["transitions"]), ("none", "off"))
        for text in ("Do not disable sound effects", "sound effects are not disabled", "calm piano"):  # these switch nothing off
            with self.subTest(text):
                self.assertEqual(self.cues(f"Sound: {text}", **usual), [("whoosh", 3.7, "planned")])
                self.assertEqual((self.p["policy"]["film"], self.p["policy"]["transitions"]), ("open", "open"))

    def test_no_sounds_on_scene_changes_leaves_the_other_effects(self):
        usual, bell = {"template": "explainer", "sfx_on_cuts": "whoosh"}, {"sound": "ding", "scene": "two", "at": 1.0, "event": "the door opens"}
        for text, film in (("no transition sounds", "open"), ("Use music without transition effects.", "open"), ("no whoosh on scene changes", "open"), ("Transitions: silent", "open"), ("Disable automatic effects", "open"), ("no sound effects on transitions", "open"),
                           ("Switch off transition sounds", "open"), ("No transition sounds, but play a bell when the door opens.", "explicit"), ("Effects: none on cuts, a bell at the end", "explicit")):
            with self.subTest(text):
                self.assertEqual(self.cues(f"Sound: {text}", sfx=[bell], **usual), [("ding", 5.0, "planned")])
                self.assertEqual((self.p["policy"]["film"], self.p["policy"]["transitions"], self.compared()), (film, "off", []))
        self.cues("Sound: No transition sounds, but play a bell when the door opens.", **usual)
        self.assertEqual(self.compared(), [("missing", "judge")])  # the bell was promised
        sneaky = {"sound": "pop", "scene": "two", "at": 0, "event": "scene change"}
        self.assertEqual(self.cues("Sound: no transition sounds", sfx=[sneaky]), [("pop", 4.0, "refused")])
        self.assertEqual(self.cues("Sound: effects none", sfx=[sneaky]), [("pop", 4.0, "refused")])  # the name of the event opens no way round
        self.assertEqual(self.cues("Sound: no transition sounds", sfx_on_cuts="pop"), [("pop", None, "refused")])  # a value that somebody chose is a contradiction, a template habit is not
        self.assertEqual(self.compared(""), [("contradiction", "stop")])

    def test_a_scene_decides_about_its_own_cut(self):
        usual = {"template": "explainer", "sfx_on_cuts": "whoosh"}
        self.assertEqual(self.cues("Sound: calm music\n## Scene 2: two\n- Sound: no transition sound\n", **usual), [])
        self.assertEqual(self.cues("Sound: no transition sounds\n## Scene 2: two\n- Sound: a whoosh on the scene change\n", **usual), [("whoosh", 3.7, "planned")])

    def test_a_sound_that_is_ruled_out_by_name(self):
        whoosh, steps = {"sound": "whoosh", "scene": "two", "at": 1.0}, {"sound": "tick", "scene": "two", "at": 2.0, "for": "footsteps"}
        self.assertEqual(self.cues("Sound: No whooshes, keep footsteps.", template="explainer", sfx_on_cuts="whoosh", sfx=[whoosh, steps]), [("whoosh", 5.0, "refused"), ("tick", 6.0, "planned")])
        self.assertEqual(self.p["policy"]["never"], ["whoosh"])
        self.assertEqual(self.cues("Sound: no whooshes\n## Scene 2: two\n- Sound: a whoosh when the kite dives\n", sfx=[whoosh]), [("whoosh", 5.0, "planned")])

    def test_mixed_wordings_and_words_that_only_look_like_it(self):
        for text, film, cuts, named in (("Use automatic sound effects.", "automatic", True, []), ("whoosh on cuts without music", "automatic", True, ["whoosh"]), ("no sound effects except a bell", "explicit", None, ["ding"]), ("no sound effects except transition whooshes", "explicit", True, ["whoosh"]),
                                        ("Effects: no whooshes, keep footsteps", "explicit", None, ["footstep"]), ("A click, no other effects", "explicit", None, ["click"]), ("she switches off the lamp with a click", "explicit", None, ["click"]), ("skip across the water with a splash", "explicit", None, ["splash"]),
                                        ("not only a bell but a click", "explicit", None, ["ding", "click"]), ("muted trumpet, a click", "explicit", None, ["click"]), ("No whoosh on scene changes, a whoosh when the rocket starts", "explicit", False, ["whoosh"])):
            with self.subTest(text):
                self.assertEqual((sound.wish(text), sound.on_cuts(text), sound.mentions(text)), (film, cuts, named))

    def test_one_of_two_sounds_is_enough(self):
        self.assertEqual(sound.choices("a thud/tick, then rain, no whoosh"), [["impact", "tick"], ["wind"]])
        self.cues("## Scene 2: two\n- Sound: a thud or a tick\n", sfx=[{"sound": "tick", "scene": "two", "at": 1}])
        self.assertEqual(self.compared(), [])

    def test_the_habit_of_the_template_yields_to_a_decision(self):
        usual = {"template": "explainer", "sfx_on_cuts": "whoosh"}
        self.assertEqual(self.cues("", **usual), [("whoosh", 3.7, "planned")])  # nothing is said: the template decides, and says so
        self.assertEqual(self.compared(), [("automatic", "note")])
        self.assertEqual(self.cues("Sound: calm music, effects none", **usual), [])
        self.assertEqual(self.compared(), [])
        self.assertEqual(self.cues("Sound: calm music, a click when the gate shuts", **usual), [])  # only what was asked for ...
        self.assertEqual(self.compared(), [("missing", "judge")])  # ... and the click that nobody made is reported
        self.assertEqual(self.cues("## Scene 1: one\n- Sound: a low hum\n## Scene 2: two\n- Sound: a splash or a drip\n", **usual), [])  # the scenes decide, the film line is silent
        self.assertEqual(self.compared(), [("missing", "judge")] * 2)
        self.assertEqual(self.cues("## Scene 2: two\n- Sound: soft whoosh in\n", **usual), [("whoosh", 3.7, "planned")])
        self.assertEqual(self.compared(), [])
        self.assertEqual(self.cues("Sound: a whoosh on scene changes", **usual), [("whoosh", 3.7, "planned")])
        self.assertEqual(self.compared(), [])

    def test_effects_that_are_switched_off_are_not_mixed_even_with_a_cue(self):
        cue = {"sound": "click", "scene": "two", "at": 1.0}
        self.assertEqual(self.cues("Sound: effects none", sfx=[cue]), [("click", 5.0, "refused")])
        self.assertEqual((sound.arguments(self.p), self.compared("")), ([], [("contradiction", "stop")]))
        self.assertEqual(self.cues("Sound: effects none\n## Scene 2: two\n- Sound: a click when the gate shuts\n", sfx=[cue]), [("click", 5.0, "planned")])  # the scene decides for itself
        self.assertEqual(self.cues("Sound: a click when the gate shuts\n## Scene 2: two\n- Sound: no effects here\n", sfx=[cue]), [("click", 5.0, "refused")])

    def test_time_level_and_event_of_a_cue(self):
        self.cues("Sound: a click when the gate shuts", sfx=[{"sound": "click", "scene": "two", "at": 1.25, "db": -9, "event": "the gate shuts"}])
        q = self.p["cues"][0]
        self.assertEqual((q["at"], q["in_scene"], q["db"], q["event"], q["needed"]), (5.25, 1.25, -9.0, "the gate shuts", True))
        self.assertEqual(self.compared(), [])
        self.assertEqual(self.compared("click@5.65:-9"), [("moved", "stop")])
        self.assertEqual(self.compared("click@5.25:-9", "click@5.3:-9"), [("unintended", "stop"), ("duplicated", "stop")])
        self.assertEqual(self.compared("click@5.25:-9", "pop@1:-6"), [("unintended", "stop")])
        self.assertIn(("missing", "stop"), self.compared(""))

    def test_a_missing_sound_is_reported_and_never_replaced_silently(self):
        cue = {"sound": "waterfall", "scene": "two", "at": 1.0}
        self.assertEqual(self.cues("", sfx=[cue]), [("waterfall", 5.0, "unavailable")])
        self.assertEqual((sound.arguments(self.p), self.compared("")), ([], [("missing", "stop")]))
        self.cues("", sfx=[{**cue, "optional": True}])
        self.assertEqual(self.compared(""), [("missing", "judge")])
        self.assertEqual(self.cues("", sfx=[{**cue, "fallback": "room-tone"}]), [("waterfall", 5.0, "substituted")])
        self.assertEqual(self.compared(), [("substituted", "judge")])
        self.assertEqual(self.cues("", sfx=[{"sound": "click", "scene": "nine", "at": 1}, {"sound": "click", "scene": "two", "at": 6}]), [("click", None, "dropped")] * 2)
        self.assertEqual(self.compared(""), [("missing", "stop")] * 2)

    def test_a_promise_in_words_needs_a_cue_or_a_reason(self):
        board = "Sound: calm music\n## Scene 2: two\n- Sound: a deep hum\n"
        self.cues(board)
        self.assertEqual(self.compared(""), [("missing", "judge")])
        self.cues(board, sfx=[{"sound": "room-tone", "scene": "two", "at": 0, "for": "hum"}])
        self.assertEqual(self.compared(), [])
        self.cues(board, sfx_left_out=[{"sound": "hum", "scene": "two", "why": "no licensed recording"}])
        self.assertEqual(self.compared(""), [])
        self.cues(board, sfx_left_out=[{"sound": "hum", "scene": "two"}])  # without a reason it stays open
        self.assertEqual(self.compared(""), [("missing", "judge")])


# ---------------------------------------------------------------- identity of a specification
class Identity(Film):
    SPEC = {"id": "one", "purpose": "The gate holds the water", "meaning": "Closed, nothing flows", "claims": ["s1"], "objects": {"sluice gate": "#gate", "river": "#river"},
            "labels": [{"text": "sluice gate", "selector": "#t", "names": "sluice gate"}], "motion": [{"object": "sluice gate", "moves": "up", "by": 0.3}], "positions": [{"object": "sluice gate", "left_of": "river"}]}

    def kinds(self, change, gone=()):
        new = json.loads(json.dumps(self.SPEC))
        change(new)
        return sorted({d["kind"] for d in specs.differences(self.SPEC, new, lambda s: s in gone)[0]})

    def test_the_same_demand_in_other_words_or_under_another_name(self):
        def rename(new, name="gate", text=None):
            new["objects"] = {name: "#gate", "river": "#river"}
            new["labels"][0].update(names=name, **({"text": text} if text else {}))
            new["motion"][0]["object"] = new["positions"][0]["object"] = name
        self.assertEqual(self.kinds(lambda n: n["labels"][0].update(text="Sluice Gate")), ["reworded"])
        self.assertEqual(self.kinds(lambda n: n["labels"][0].update(text="gate")), ["shortened"])
        self.assertEqual(self.kinds(rename), ["shortened"])
        self.assertEqual(self.kinds(lambda n: rename(n, "water gate", "water gate")), ["unclear"])
        self.assertEqual(self.kinds(lambda n: n["objects"].update({"river": "#stream"}), gone=("#river",)), ["renamed"])
        self.assertEqual(self.kinds(lambda n: n["motion"][0].update(by=0.4)), [])  # stricter
        for change in (lambda n: n["labels"][0].update(text="gate"), rename, lambda n: n["motion"][0].update(by=0.4)):
            new = json.loads(json.dumps(self.SPEC))
            change(new)
            self.assertEqual(specs.weakened(self.SPEC, new), [])

    def test_the_same_name_never_hides_another_meaning(self):
        self.assertEqual(self.kinds(lambda n: n["objects"].update({"river": "#bank"})), ["changed"])  # #river is still drawn
        self.assertEqual(self.kinds(lambda n: n["labels"][0].update(names="river")), ["changed"])
        for a, b in (("almost full", "full"), ("not sealed", "sealed"), ("3 bar", "5 bar"), ("hotter side", "colder side")):
            self.assertEqual(specs.meaning(a, b), "changed", (a, b))
        self.assertEqual((specs.meaning("water level", "water"), specs.meaning("lever", "handle")), ("shortened", "unclear"))
        self.assertEqual(self.kinds(lambda n: n["motion"][0].update(moves="down")), ["changed"])

    def test_less_is_demanded(self):
        self.assertEqual(self.kinds(lambda n: n["motion"][0].update(by=0.1)), ["weaker"])
        for cut in (lambda n: n["labels"].clear(), lambda n: n["positions"].clear(), lambda n: n["claims"].clear()):
            self.assertEqual(self.kinds(cut), ["removed"])
        self.assertIn("removed", self.kinds(lambda n: [n.pop(k) for k in ("labels", "motion", "positions")] and n.update(no_checks="a title card only")))
        self.assertEqual([d["kind"] for d in specs.differences(self.SPEC, None)[0]], ["removed"])

    def test_small_steps_are_compared_with_the_first_version(self):
        a = json.loads(json.dumps(self.SPEC))
        a["motion"][0]["by"] = 0.35
        diffs, base = specs.differences(self.SPEC, a)
        self.assertEqual((diffs, base["motion"][0]["by"]), ([], 0.35))  # stricter becomes the new measure
        b = json.loads(json.dumps(self.SPEC))
        b["labels"][0]["text"] = "gate"
        _, base = specs.differences(self.SPEC, b)
        self.assertEqual(base["labels"][0]["text"], "sluice gate")  # the first wording stays the measure

    def follow(self, scenes, seen=None, sources=None, changes=(), rows=None):
        self.write("scene_specs.json", {"scenes": scenes, "changes": list(changes)})
        rows = [{"scene": s["id"], "what": "x", "ok": True, "measured": "", "expected": ""} for s in scenes] if rows is None else rows
        return specs.follow(self.proj, rows, True, {"s1", "example.org"}, [], seen, sources)

    def layered(self):
        """Two scenes, and a layer below both of them."""
        self.index("one", "two")
        f = self.proj / "index.html"
        f.write_text('<div data-composition-id="stage" data-composition-src="compositions/stage.html" data-start="0" data-duration="8"></div>\n' + f.read_text(encoding="utf-8"), encoding="utf-8")
        (self.proj / "compositions" / "stage.html").write_text('<template><i id="g-gate"></i><i id="g-river"></i></template>', encoding="utf-8")

    def test_a_check_that_moved_to_a_layer_is_measured_again_there(self):
        self.layered()
        one = {k: v for k, v in self.SPEC.items() if k not in ("labels", "motion")}
        self.follow([one])
        title = {"id": "one", "purpose": "A title only", "meaning": "The question", "claims": ["s1"], "no_checks": "a title card; the picture is in the layer"}
        stage = {"id": "stage", "purpose": "The river and the gate", "meaning": "The gate holds the water", "claims": ["s1"], "objects": {"sluice gate": "#g-gate", "river": "#g-river"}, "positions": [{"object": "sluice gate", "left_of": "river"}]}

        def track(x):
            return [{"t": t / 2, "x": x, "y": 0.5, "w": 0.1, "h": 0.1, "rot": 0, "a": 1.0, "text": "", "color": None} for t in range(16)]
        good = {"tracks": {"stage": {"#g-gate": track(0.2), "#g-river": track(0.7)}}, "paths": {}, "aspect": 0.5625}
        history = (self.proj / "production" / "spec_history.json").read_text(encoding="utf-8")
        self.assertEqual([p["level"] for p in self.follow([title, stage], good) if p["scene"] == "one"], ["note"])
        self.write("spec_history.json", history)
        bad = {**good, "tracks": {"stage": {"#g-gate": track(0.8), "#g-river": track(0.7)}}}
        self.assertEqual([p["level"] for p in self.follow([title, stage], bad) if p["scene"] == "one" and p["level"] != "note"], ["stop"])  # it is asked for there, but not true there
        self.write("spec_history.json", history)
        self.assertEqual([p["level"] for p in self.follow([title, {**stage, "positions": []}], good) if p["scene"] == "one" and p["level"] != "note"], ["stop"])  # nobody asks for it any more

    def test_a_source_has_to_speak_about_what_was_lowered(self):
        self.follow([self.SPEC])
        less = json.loads(json.dumps(self.SPEC))
        less["motion"][0]["by"] = 0.05
        row = {"ids": ["s1"], "claim": "", "source": "https://example.org/a", "state": "opened", "says": "The sluice gate is raised by a few centimetres only."}

        def level(why="the source gives only a small lift", source="s1", **kw):
            return [p["level"] for p in self.follow([less], sources=[{**row, **kw}], changes=[{"scene": "one", "why": why, "source": source}])]
        self.assertEqual(level(), ["judge"])  # somebody else still has to agree
        self.assertEqual(level(says="Ducks breed here in spring."), ["stop"])
        self.assertEqual(level(state="search only"), ["stop"])
        self.assertEqual(level(why="short"), ["stop"])
        self.assertEqual(level(source="https://other.example"), ["stop"])


# ---------------------------------------------------------------- where an arrow goes
class Ways(Film):
    OBJ = {"lake": "#lake", "dam": "#dam", "mill": "#mill"}
    TR = {"#lake": still(0.1, 0.5), "#dam": still(0.5, 0.5, w=0.05, h=0.6), "#mill": still(0.9, 0.5), "#arrow": still(0.5, 0.5, w=0.6, h=0.02)}

    def wrong(self, flow, near=None, through=None, a=1.0, tracks=None):
        path = {"#arrow": {"sweep": 0, "center": None, "from": [0.2, 0.5], "to": [0.8, 0.5], "a": a, **({"near": near, "through": through, "length": 0.4} if near else {})}} if near is not None or a < 1 else {}
        rows = specs.compare({"id": "one", "objects": self.OBJ, "flows": [{"shown_by": "#arrow", **flow}]}, tracks or self.TR, path, 1.0)
        self.assertTrue(rows)
        return [r["expected"] for r in rows if not r["ok"]]

    def test_origin_destination_and_direction(self):
        there = {"#lake": [0.0, 0.7], "#dam": [0.3, 0.3], "#mill": [0.7, 0.01]}
        flow = {"from": "lake", "to": "mill", "through": ["dam"]}
        self.assertEqual(self.wrong(flow, there, {"#lake": [[0, .1]], "#dam": [[.45, .55]], "#mill": []}), [])
        self.assertEqual(self.wrong(flow, {k: v[::-1] for k, v in there.items()}, {"#lake": [], "#dam": [[.45, .55]], "#mill": []}), ["starts at lake", "ends at mill"])
        self.assertEqual(self.wrong(flow, there, {"#lake": [], "#dam": [], "#mill": []}), ["passes through dam"])

    def test_a_barrier_is_respected(self):
        flow = {"from": "lake", "stops_at": "dam"}
        self.assertEqual(self.wrong(flow, {"#lake": [0, .4], "#dam": [.4, 0.0]}, {"#lake": [], "#dam": [[.97, 1]]}), [])
        self.assertEqual(self.wrong(flow, {"#lake": [0, .7], "#dam": [.4, .3]}, {"#lake": [], "#dam": [[.4, .5]]}), ["stops at dam"])  # through and out again
        self.assertEqual(self.wrong(flow, {"#lake": [0, .1], "#dam": [.4, .2]}, {"#lake": [], "#dam": []}), ["stops at dam"])  # it never gets there
        self.assertEqual(self.wrong({"from": "lake", "not_through": ["dam"]}, {"#lake": [0, .7], "#dam": [.4, .3]}, {"#lake": [], "#dam": [[.4, .5]]}), ["does not touch dam"])

    def test_it_has_to_be_seen_and_to_exist(self):
        self.assertEqual(self.wrong({"from": "lake"}, a=0.0, tracks={**self.TR, "#arrow": still(.5, .5, a=0.0)}), ["is visible"])
        self.assertEqual(self.wrong({"from": "lake", "to": "sea"}, {"#lake": [0, 0]}, {"#lake": []}), ["its objects are in the scene"])
        self.assertEqual(self.wrong({"from": "lake"}, tracks=self.TR), ["goes from one place to another"])  # no line, and it does not move

    def test_a_thing_that_moves_goes_the_same_way(self):
        obj = {"letter": "#letter", "slot": "#slot", "box": "#box"}
        t = {"#letter": moving(dx=0.25), "#slot": still(0.55, 0.3, w=0.02), "#box": still(0.85, 0.3)}
        flow = {"shown_by": "letter", "to": "box", "through": ["slot"]}

        def bad(tracks, **more):
            return [r["expected"] for r in specs.compare({"id": "one", "objects": obj, "flows": [{**flow, **more}]}, tracks, {}, 1.0) if not r["ok"]]
        self.assertEqual(bad(t), [])
        self.assertEqual(bad({**t, "#letter": moving(dx=-0.1)}), ["ends at box", "passes through slot"])

    def test_the_mechanism_is_planned_and_what_cannot_be_measured_is_asked(self):
        spec = {"id": "one", "purpose": "Water turns the mill", "meaning": "Falling water pushes the wheel", "objects": self.OBJ, "flows": [{"shown_by": "#arrow", "from": "lake", "to": "mill"}],
                "mechanism": {"initiates": "lake", "affects": "mill", "before": "the wheel stands still", "after": "the wheel turns", "source": "s1"}}
        two = {"id": "two", "purpose": "The end card", "meaning": "What we learned", "no_checks": "words only in this one"}

        def found(**m):
            s = json.loads(json.dumps(spec))
            s["mechanism"].update(m)
            self.write("scene_specs.json", {"scenes": [s, two]})
            return [(p["kind"], p["level"]) for p in specs.check(self.proj, {}, True, ["s1"], drawn=False)[0] if "two" not in p["problem"]]
        self.assertEqual(found(), [])
        self.assertEqual(found(before=""), [("specification", "stop")])
        self.assertEqual(found(initiates="rain"), [("specification", "stop")])
        self.assertEqual(found(by_eye=["the paddles catch the water"]), [("mechanism", "judge")])
        self.assertEqual(found(uncertain="how much water is lost"), [("mechanism", "judge")])
        self.assertEqual(specs.unplanned_mechanism(self.proj), [])
        self.write("scene_specs.json", {"scenes": [two]})
        self.assertEqual(len(specs.unplanned_mechanism(self.proj)), 1)

    def test_a_thing_that_must_stay_and_vanishes(self):
        m = {"objects": self.OBJ, "mechanism": {"keep_visible": ["dam"]}}
        gone = [{**q, "t": q["t"] * 2, "a": 1.0 if i < 1 else 0.0} for i, q in enumerate(still(0.5, 0.5))]
        for track, ok in ((still(0.5, 0.5), True), (gone, False)):
            self.assertEqual([r["ok"] for r in specs.compare({"id": "one", **m}, {**self.TR, "#dam": track}, {}, 1.0)], [ok])


# ---------------------------------------------------------------- sources
class Sources(Film):
    def test_one_document_is_counted_once(self):
        same = ["https://www.example.org/mills/?utm_source=x#wheel", "http://example.org/mills", "https://example.org/mills/index.html"]
        self.assertEqual(len({k for s in same for k in evidence.documents(s)}), 1)
        self.assertEqual({k for s in ("https://doi.org/10.1234/ABC.5", "doi 10.1234/abc.5", "https://pub.example/doi/full/10.1234/abc.5") for k in evidence.documents(s)}, {"doi:10.1234/abc.5"})
        self.assertEqual(len({k for s in ("https://example.org/mills?page=1", "https://example.org/mills?page=2", "ISBN 978-3-16-148410-0", "calculation: 2 * 3") for k in evidence.documents(s)}), 4)
        self.assertEqual(len(evidence.documents("https://a.example/x and https://b.example/y")), 2)

    def test_claims_documents_and_how_each_was_checked(self):
        segs = self.script(s1="Water turns the wheel.", s2="The wheel turns the stone.", s3="The stone grinds the grain.", s4="Bread smells good.", s5="Mills stood by rivers.")
        rows = [("s1", "Water turns the wheel.", "https://example.org/mills", OPENED), ("s2", "The wheel turns the stone.", "https://www.example.org/mills#stone", OPENED), ("s3", "The stone grinds the grain.", "https://doi.org/10.1234/x", f"{OPENED}, abstract only"),
                ("s5", "Mills stood by rivers.", "https://other.example/rivers", "search only")]
        self.write("SOURCES.md", HEAD + "".join(f"| {i} | {c} | {s} | {k} | {c} |\n" for i, c, s, k in rows))
        c = evidence.coverage(self.proj, segs)
        self.assertEqual((c["claims"], c["documents"], c["addresses"]), (4, 3, 4))
        self.assertEqual(c["documents_by_check"], {"opened": 1, "summary only": 1, "search only": 1})
        self.assertEqual(c["unsupported"], ["s4"])
        self.assertEqual([x["segments"] for x in c["list"][0]["claims"]], [["s1"], ["s2"]])  # where each claim comes from is not lost
        self.assertIn("own note", evidence.in_words(c))
        levels = {p["scene"]: p["level"] for p in evidence.check(self.proj, segs, keep_history=False)}
        self.assertEqual((levels["s3"], levels["s5"], levels["s4"]), ("judge", "stop", "stop"))

    def test_a_row_alone_is_no_inspection(self):
        for note, state in (("", "not recorded"), ("yes", "not recorded"), ("opened", "not recorded"), (OPENED, "opened"), ("only the abstract", "summary only"), ("summary", "summary only"), ("not opened", "search only")):
            with self.subTest(note):
                self.assertEqual(evidence._state("https://example.org/a", note), state)


# ---------------------------------------------------------------- the Director
class Card(_Production):
    """The class is imported for its film; its own tests run in their own module."""

    def test_whom_the_production_waits_for(self):
        self.story()
        self.assertEqual(self.next()["waits_for"], "work")
        self.prepare()
        self.done("brief", "script")
        j = self.next()
        self.assertEqual((j["stage"], j["waits_for"], j["already_done"]), ("voice", "command", {"by_you": ["brief", "script"]}))
        self.done("storyboard")
        mf.set_stage(self.proj, "voice", "done")
        self.assertEqual(self.next()["waits_for"], "work")
        self.preview()
        j = self.next()
        self.assertEqual((j["stage"], j["waits_for"]), ("review", "review"))
        self.assertIn("voice", j["already_done"]["by_command"])

    def test_done_twice_is_no_mistake(self):
        self.story()
        self.prepare()
        self.done("brief")
        self.assertIn("already", quality.record_done(self.proj, "brief"))
        with self.assertRaises(StudioError) as e:
            quality.record_done(self.proj, "voice")
        self.assertIn("studio voice film", e.exception.msg)  # what to run, not only what is wrong
        mf.set_stage(self.proj, "voice", "done")
        before = mf.load(self.proj)["stages"]
        self.assertIn("never needs --done", quality.record_done(self.proj, "voice"))
        self.assertEqual(mf.load(self.proj)["stages"], before)
        with self.assertRaises(StudioError):  # the plain command still refuses what a program has to record
            quality.set_stage(self.proj, "voice", "done")

    def test_a_measured_problem_costs_a_try_but_no_preview(self):
        self.story(budget="fast")  # one repair round
        self.prepare()
        self.done("brief", "script", "storyboard")
        mf.set_stage(self.proj, "voice", "done")
        self.stops = ["the title is hidden"]
        with self.assertRaises(StudioError) as e:
            self.preview()
        self.assertIn("no preview was drawn", e.exception.msg)
        b = director.budget(self.proj)
        self.assertEqual((self.renders, b["previews"]["used"], b["repair_rounds"]["used"]), ([], 0, 0))
        with mock.patch.object(quality, "measured", return_value=True):
            j = self.next()
        self.assertEqual((j["stage"], j["waits_for"], "hidden" in j["problems"][0]), ("repair", "work", True))
        with self.assertRaises(StudioError):  # the same scenes again: nothing new is counted
            self.preview()
        self.assertEqual(director.budget(self.proj)["repair_rounds"]["used"], 0)
        self.edit("a")
        with self.assertRaises(StudioError):
            self.preview()
        self.assertEqual(director.budget(self.proj)["repair_rounds"]["used"], 1)
        self.edit("b")
        self.stops = []
        with self.assertRaises(StudioError) as e:  # measuring first gives nobody more rounds
            self.preview()
        self.assertEqual((e.exception.code, self.renders), (5, []))
        with mock.patch.object(quality, "measured", return_value=False):
            self.assertNotEqual(self.next()["stage"], "review")

    def test_draw_anyway_counts_in_the_budget(self):
        self.story()
        self.prepare()
        self.done("brief", "script", "storyboard")
        mf.set_stage(self.proj, "voice", "done")
        self.stops = ["the title is hidden"]
        self.preview(anyway=True)
        self.assertEqual((len(self.renders), director.budget(self.proj)["previews"]["used"]), (1, 1))
        self.assertEqual(self.next()["stage"], "repair")
        with self.assertRaises(StudioError):  # and nothing about it is approved
            self.done("review")

    def test_looks_have_their_own_limit(self):
        self.story(budget="fast")
        director.count_look(self.proj, "a")
        director.count_look(self.proj, "a")
        director.count_look(self.proj, "b")
        with self.assertRaises(StudioError) as e:
            director.count_look(self.proj, "c")
        self.assertEqual(e.exception.code, 5)
        b = director.budget(self.proj)
        self.assertEqual((b["previews"]["used"], b["repair_rounds"]["used"]), (0, 0))

    def test_a_look_is_no_review(self):
        self.story()
        self.prepare()
        self.done("brief", "script", "storyboard")
        mf.set_stage(self.proj, "voice", "done")
        d = self.proj / "production" / "look"
        d.mkdir()
        (d / "look.json").write_text("{}", encoding="utf-8")
        self.preview()
        self.assertEqual(self.next()["stage"], "review")
        with self.assertRaises(StudioError):
            self.done("review")

    def test_a_repair_names_what_was_expected_and_measured(self):
        t = director._short(quality._problem("sound", "a click is late", "move it", "two", 5.0, expected="5.00 s", measured="5.60 s"))
        for part in ("5 s two", "Expected: 5.00 s", "Measured: 5.60 s", "Fix: move it"):
            self.assertIn(part, t)

    def test_unchanged_points_are_counted_and_not_repeated(self):
        self.story()
        say = [quality._finish(quality._problem("space", f"point {k}", "look", k, level="judge")) for k in "ab"]
        out = []
        for _ in range(2):
            with mock.patch.object(quality, "findings", return_value=say), contextlib.redirect_stdout(io.StringIO()) as o:
                quality.report(self.proj)
            out.append(o.getvalue())
        self.assertIn("point a", out[0])
        self.assertNotIn("point a", out[1])
        self.assertIn("2 of them are unchanged", out[1])


for _n in [n for n in dir(_Production) if n.startswith("test_") and n not in Card.__dict__]:
    setattr(Card, _n, None)  # not twice
del _Production


# ---------------------------------------------------------------- poses
class Poses(Film):
    def test_named_moments_are_among_the_poses(self):
        self.write("scene_specs.json", {"scenes": [{"id": "one", "flows": [{"shown_by": "#a", "from": "x", "since": 1.7, "until": 3.1}]}]})
        got = look.poses(self.proj)
        at = [t for t, _ in got["one"]]
        self.assertEqual((at[0], got["one"][0][1]), (0, "first frame"))
        self.assertTrue({1.7, 3.1} <= set(at))
        self.assertEqual(list(got), ["one", "two"])
        self.assertTrue(all(len(v) <= look.MOST and all(4 * i <= t < 4 * i + 4 for t, _ in v) for i, v in enumerate(got.values())))

    def test_empty_space_is_a_remark(self):
        frames = [{"t": t / 2, "light": 0.5, "empty": [0.62, 1.0] if t < 8 else [0.0, 0.1]} for t in range(16)]
        got = look.space(self.proj, {"seen": {"frames": frames}})
        self.assertEqual(len(got), 1)
        self.assertIn("one", got[0])

    def test_only_a_changed_scene_gets_new_pictures(self):
        want = look.poses(self.proj)
        with mock.patch.object(look.review, "_parts", return_value=({"one": "a", "two": "b"}, "rest")):
            old = look._keys(self.proj, want)
        with mock.patch.object(look.review, "_parts", return_value=({"one": "a", "two": "c"}, "rest")):
            new = look._keys(self.proj, want)
        self.assertEqual((old["one"] == new["one"], old["two"] == new["two"]), (True, False))


# ---------------------------------------------------------------- the check of the scenes
class Checked(Film):
    def test_the_layout_check_runs_once_per_state(self):
        ran = []
        with mock.patch.object(pipeline, "check", side_effect=lambda p: (ran.append(1), mf.set_stage(p, "check", "done"))):
            for state in ("a", "a", "b"):
                pipeline.checked(self.proj, state)
            self.assertEqual(len(ran), 2)
            pipeline.checked(self.proj, "b", force=True)
        self.assertEqual(len(ran), 3)


if __name__ == "__main__":
    unittest.main()
