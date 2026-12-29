"""Real pictures and real sound for the ways of arrows, the look before a preview and the sound plan. One small project, no video render."""
import json
import shutil
import unittest

from core import director, look, manifest as mf
from core import pipeline, quality, sound, specs
from core.paths import PROJECTS, STATE

NAME = "studio-selftest-ways"
ART = """<svg style="position:absolute;inset:0" viewBox="0 0 1080 1080"><defs><marker id="b-head" markerWidth="4" markerHeight="4" refX="2" refY="2" orient="auto"><path d="M0 0 L4 2 L0 4 z" fill="#fff"/></marker></defs>
<rect id="b-lake" x="100" y="500" width="160" height="200" fill="#3f8fe0"/><rect id="b-dam" x="520" y="380" width="40" height="400" fill="#c9b48a"/><circle id="b-mill" cx="900" cy="600" r="80" fill="#b5532a"/>
<g id="b-flow"><path d="{way}" {head}="url(#b-head)" stroke="#ffffff" stroke-width="12" fill="none"/></g><rect id="b-boat" x="110" y="680" width="60" height="30" fill="#ffd54a"/></svg>"""


@unittest.skipUnless(STATE.exists(), "nothing installed")
class Ways(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        shutil.rmtree(PROJECTS / NAME, ignore_errors=True)  # only this test's own project
        director.plan(NAME, {"kinds": ["general"], "format": "square"}, "self test")
        cls.proj = mf.project(NAME)
        (cls.proj / "production" / "narration_script.json").write_text(json.dumps({"segments": [{"id": "s1", "text": "The water leaves the lake and turns the mill."}]}), encoding="utf-8")
        cls.scene = cls.proj / "compositions" / "s1.html"
        cls.before = cls.scene.read_text(encoding="utf-8").replace("Your first <b>scene</b>", "The <b>mill</b>")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(PROJECTS / NAME, ignore_errors=True)

    def draw(self, way, head="marker-end", boat=0, flows=None):
        """Put the drawing into the scene and return what does not agree with the plan."""
        self.scene.write_text(self.before.replace('<div id="a-title">', ART.format(way=way, head=head) + '<div id="a-title">').replace(
            'window.__timelines["s1"] = tl;', f'tl.fromTo("#b-boat", {{ x: 0 }}, {{ x: {boat}, duration: 1.2, ease: "none" }}, 0.3); window.__timelines["s1"] = tl;'), encoding="utf-8")
        specs.file(self.proj).write_text(json.dumps({"scenes": [{"id": "s1", "purpose": "Water drives the mill", "meaning": "It flows over the dam", "objects": {"lake": "#b-lake", "dam": "#b-dam", "mill": "#b-mill", "boat": "#b-boat"},
                                                                  "flows": flows or [{"shown_by": "#b-flow", "from": "lake", "to": "mill", "not_through": ["dam"]}]}]}), encoding="utf-8")
        (self.proj / "production" / "spec_history.json").unlink(missing_ok=True)
        return [p["expected"] for p in quality.findings(self.proj) if p["kind"] == "specification" and p["level"] == "stop"]

    def test_1_arrows_are_followed_in_the_real_drawing(self):
        pipeline.prepare(self.proj)
        over, straight = "M 250 520 C 400 200, 700 200, 840 560", "M 255 600 L 825 600"
        self.assertEqual(self.draw(over), [])
        self.assertEqual(self.draw(straight), ["does not touch dam"])
        self.assertEqual(self.draw(over, head="marker-start"), ["starts at lake", "ends at mill"])  # the head is at the lake
        self.assertEqual(self.draw("M 420 520 L 440 200"), ["starts at lake", "ends at mill"])
        blocked = [{"shown_by": "#b-flow", "from": "lake", "stops_at": "dam"}]
        self.assertEqual(self.draw("M 255 600 L 515 600", flows=blocked), [])
        self.assertEqual(self.draw(straight, flows=blocked), ["stops at dam"])

    def test_2_a_thing_that_moves(self):
        boat = [{"shown_by": "boat", "from": "lake", "through": ["dam"], "to": "mill"}]
        line = "M 250 520 C 400 200, 700 200, 840 560"
        self.assertEqual(self.draw(line, boat=700, flows=boat), [])
        self.assertEqual(self.draw(line, boat=300, flows=boat), ["ends at mill", "passes through dam"])

    def test_3_a_look_costs_no_preview_and_is_not_repeated(self):
        self.draw("M 250 520 C 400 200, 700 200, 840 560")
        first = look.look(self.proj)
        sheets = [self.proj / "production" / "look" / s for s in first["sheets"]]
        self.assertTrue(sheets and all(s.stat().st_size > 5000 for s in sheets))
        self.assertEqual(first["photographed"], ["s1"])
        times = specs.scene_times(self.proj)["s1"]
        self.assertTrue(all(times[0] <= t < times[0] + times[1] for t in first["scenes"]["s1"]["at"]))
        again = look.look(self.proj)
        self.assertEqual((again["photographed"], again["unchanged"], again["sheets"]), ([], ["s1"], first["sheets"]))
        b = director.budget(self.proj)
        self.assertEqual((b["previews"]["used"], b["repair_rounds"]["used"], mf.load(self.proj)["budget"]["looks"]), (0, 0, 1))
        self.assertIsNone(mf.load(self.proj)["build"].get("preview"))
        self.assertNotIn(mf.load(self.proj)["stages"]["review"]["status"], ("done",))
        self.assertTrue(quality.measured(self.proj))  # the preview uses the same measurement

    def test_4_the_mixer_gets_what_the_storyboard_decides(self):
        board, meta = self.proj / "production" / "STORYBOARD.md", self.proj / "meta.json"
        cues = [{"sound": "click", "scene": "s1", "at": 0.5, "event": "the gate opens"}, {"sound": "waterfall", "scene": "s1", "at": 1.0}]
        meta.write_text(json.dumps({**json.loads(meta.read_text(encoding="utf-8")), "sfx": cues}), encoding="utf-8")
        board.write_text("Sound: calm music, a click when the gate opens\n", encoding="utf-8")
        pipeline.soundtrack(self.proj)
        d = sound.load(self.proj)
        self.assertEqual([(m["sound"], m["at"]) for m in d["mixed"]], [("click", 0.5)])
        self.assertEqual([(p["measured"], p["level"]) for p in sound.findings(self.proj)], [("missing", "stop")])  # there is no waterfall, and nothing else was put there
        usual = json.loads(meta.read_text(encoding="utf-8"))
        meta.write_text(json.dumps({**usual, "sfx": [cues[0], {"sound": "pop", "scene": "s1", "at": 2.0, "event": "scene change"}]}), encoding="utf-8")
        board.write_text("Sound: No transition sounds, but play a click when the gate opens.\n", encoding="utf-8")
        pipeline.soundtrack(self.proj)
        self.assertEqual([(m["sound"], m["at"]) for m in sound.load(self.proj)["mixed"]], [("click", 0.5)])
        board.write_text("Sound: Sound effects are disabled.\n", encoding="utf-8")
        pipeline.soundtrack(self.proj)
        self.assertEqual(sound.load(self.proj)["mixed"], [])
        meta.write_text(json.dumps(usual), encoding="utf-8")
        board.write_text("Sound: calm music, effects none\n", encoding="utf-8")
        pipeline.soundtrack(self.proj)
        self.assertEqual(sound.load(self.proj)["mixed"], [])
        self.assertNotIn(str(PROJECTS), sound.file(self.proj).read_text(encoding="utf-8"))  # no paths of this computer


if __name__ == "__main__":
    unittest.main()
