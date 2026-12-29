"""Films without narration, and wipes that stay with their cuts when somebody edits index.html."""
import json
import re
from unittest import mock

from core import director, look, pipeline, quality, sound, specs
from core import manifest as mf
from core.tools import StudioError
from test_unit_gates import Film

WIPES = '<div id="wipes" data-composition-id="wipes" data-composition-src="compositions/wipes.html" data-start="0" data-duration="8"></div>\n'
MIX = '<audio id="mix" src="assets/audio/mix.wav"></audio>\n'


class Silent(Film):
    def setUp(self):
        super().setUp()
        self.edit(preset={"width": 1080, "height": 1920, "fps": 30})
        self.html(f'<div data-composition-id="main" data-start="0" data-duration="8">{MIX}</div>\n')
        self.script(one="This is the sentence of the template.")
        self.calls = []
        for k in ("voice", "plate", "soundtrack"):
            p = mock.patch.object(pipeline, k, side_effect=lambda proj, force=False, k=k: self.calls.append(k))
            p.start()
            self.addCleanup(p.stop)

    def html(self, more):
        f = self.proj / "index.html"
        f.write_text(f.read_text(encoding="utf-8") + more, encoding="utf-8")

    def planned(self, *caps):
        self.write("plan.json", {"version": 1, "capabilities": ["video", *caps]})

    def test_the_plan_decides_whether_somebody_speaks(self):
        self.planned("narration", "music")
        pipeline.prepare(self.proj)
        self.assertEqual(self.calls, ["voice", "soundtrack"])
        self.calls.clear()
        self.planned("music", "sfx")
        pipeline.prepare(self.proj)
        self.assertEqual(self.calls, ["soundtrack"])

    def test_projects_without_a_plan_work_as_before(self):
        pipeline.prepare(self.proj)
        self.assertEqual(self.calls, ["voice", "soundtrack"])
        (self.proj / "production" / "narration_script.json").unlink()
        self.assertTrue(director.narrated(self.proj))  # captions without a script: the voice step says what is missing
        idx = self.proj / "index.html"
        idx.write_text(re.sub(r'<div data-composition-id="captions".*?</div>', "", idx.read_text(encoding="utf-8")), encoding="utf-8")
        self.assertFalse(director.narrated(self.proj))

    def test_a_silent_film_keeps_its_times_and_shows_no_captions(self):
        self.planned("music")
        before = (self.proj / "index.html").read_text(encoding="utf-8")
        pipeline.prepare(self.proj)
        self.assertEqual((self.proj / "index.html").read_text(encoding="utf-8"), before)
        self.assertNotIn("compositions/captions.html", quality.missing_files(self.proj))
        self.assertNotIn('class="cg"', (self.proj / "compositions" / "captions.html").read_text(encoding="utf-8"))
        times = json.loads((self.proj / "production" / "scene_times.json").read_text(encoding="utf-8"))
        self.assertEqual(times, {"total": 8.0, "scenes": {"one": [0.0, 4.0], "two": [4.0, 8.0]}})

    def test_the_sentence_of_the_template_is_not_the_narration_of_a_silent_film(self):
        self.assertEqual(len(quality.segments(self.proj)), 1)
        self.planned("music")
        self.assertEqual(quality.segments(self.proj), [])

    def test_an_earlier_voice_is_put_aside_and_never_deleted(self):
        self.planned("music")
        self.write("words.json", [])
        (self.proj / "compositions" / "captions.html").write_text("spoken words", encoding="utf-8")
        pipeline.prepare(self.proj)
        self.assertEqual((self.proj / "production" / "unused-voice" / "captions.html").read_text(encoding="utf-8"), "spoken words")
        self.assertFalse((self.proj / "production" / "words.json").exists())
        self.assertNotIn("spoken", (self.proj / "compositions" / "captions.html").read_text(encoding="utf-8"))

    def test_captions_that_somebody_drew_by_hand_stay(self):
        self.planned("music")
        cap = self.proj / "compositions" / "captions.html"
        cap.write_text("by hand", encoding="utf-8")
        pipeline.prepare(self.proj)
        self.assertEqual(cap.read_text(encoding="utf-8"), "by hand")

    def test_no_sound_at_all(self):
        self.planned()
        idx = self.proj / "index.html"
        idx.write_text(idx.read_text(encoding="utf-8").replace(MIX, ""), encoding="utf-8")
        pipeline.prepare(self.proj)
        self.assertEqual(self.calls, [])

    def test_a_silent_plate_needs_no_narration_times(self):
        self.planned("music")
        (self.proj / "blender").mkdir()
        (self.proj / "blender" / "plate.py").write_text("", encoding="utf-8")
        pipeline.prepare(self.proj)
        self.assertEqual(self.calls, ["plate", "soundtrack"])

    def test_the_voice_command_explains_itself(self):
        from core import main
        self.planned("music")
        with self.assertRaises(StudioError) as said:
            main.cmd_voice(mock.Mock(project=str(self.proj)), None)
        self.assertIn("no narration", said.exception.msg)


class Look(Film):
    def test_the_scenes_are_photographed_at_the_times_that_the_voice_gave_them(self):
        idx = self.proj / "index.html"

        def fitted(proj):
            idx.write_text(idx.read_text(encoding="utf-8").replace('data-start="4"', 'data-start="9"'), encoding="utf-8")
        shots = []

        def hf(args, **kw):
            shots.extend(float(t) for t in args[args.index("--at") + 1].split(","))
            raise StudioError("far enough")
        with mock.patch.object(pipeline, "prepare", side_effect=fitted), mock.patch.object(look, "hf", side_effect=hf), mock.patch.object(quality, "missing_files", return_value=[]), \
                mock.patch.object(director, "count_look"), self.assertRaises(StudioError):
            look.look(self.proj)
        self.assertFalse([t for t in shots if 4 <= t < 9])
        self.assertTrue([t for t in shots if t >= 9])


class Transitions(Film):
    def setUp(self):
        super().setUp()
        self.idx = self.proj / "index.html"
        (self.proj / "compositions" / "wipes.html").write_text("<template></template>", encoding="utf-8")

    def film(self, table, hosts=WIPES, scenes=("one", "two")):
        self.index(*scenes)
        self.idx.write_text(f"<head>{table}</head>\n" + self.idx.read_text(encoding="utf-8") + hosts, encoding="utf-8")

    def table(self):
        return json.loads(re.search(r"window\.SCENES = (\{.*?\});", self.idx.read_text(encoding="utf-8")).group(1))

    def test_a_lost_table_comes_back(self):
        self.film("")
        self.assertTrue(pipeline.sync_scenes(self.proj))
        self.assertEqual(self.table(), {"one": [0.0, 4.0], "two": [4.0, 8.0]})
        self.assertFalse(pipeline.sync_scenes(self.proj))  # once is enough

    def test_a_table_with_old_scenes_or_times_is_made_again(self):
        for old in ('{"one": [0, 4]}', '{"one": [0, 3], "two": [3, 8]}', '{"meet": [0, 4], "problem": [4, 8]}', "{one: [0, 4]}", '{"one": 0, "two": 4}'):
            with self.subTest(old):
                self.film(f"<script>window.SCENES = {old};</script>")
                self.assertTrue(pipeline.sync_scenes(self.proj))
                self.assertEqual(self.table(), {"one": [0.0, 4.0], "two": [4.0, 8.0]})
                self.assertEqual(self.idx.read_text(encoding="utf-8").count("window.SCENES"), 1)

    def test_a_right_table_is_not_touched(self):
        self.film('<script>window.SCENES = {"one": [0, 4], "two": [4.0, 8]};</script>')
        before = self.idx.read_bytes()
        self.assertFalse(pipeline.sync_scenes(self.proj))
        self.assertEqual(self.idx.read_bytes(), before)

    def test_films_without_wipes_are_left_alone(self):
        (self.proj / "compositions" / "wipes.html").unlink()
        self.film('<script>window.SCENES = {"old": [0, 1]};</script>', hosts="")
        before = self.idx.read_bytes()
        self.assertFalse(pipeline.sync_scenes(self.proj))
        self.assertEqual(self.idx.read_bytes(), before)

    def test_layers_and_overlays_are_no_scene_changes(self):
        self.film("", hosts=WIPES + '<div data-composition-id="sky" data-composition-src="compositions/sky.html" data-start="0" data-duration="8"></div>'
                                    '<div data-composition-id="badge" data-composition-src="compositions/badge.html" data-start="5" data-duration="2"></div>')
        self.assertEqual(list(specs.scene_table(self.proj)), ["one", "two"])

    def sounds(self, board=""):
        self.meta(sfx_on_cuts="whoosh")
        self.edit(template="explainer")
        self.write("STORYBOARD.md", board)
        return [q["scene"] for q in sound.plan(self.proj, specs.scene_times(self.proj), (), 12.0)["cues"]]

    def test_an_intended_hard_cut_has_neither_wipe_nor_automatic_sound(self):
        self.film("", scenes=("one", "two", "three"))
        self.assertEqual(self.sounds(), ["two", "three"])
        self.idx.write_text(self.idx.read_text(encoding="utf-8").replace('data-composition-id="two"', 'data-cut="hard" data-composition-id="two"'), encoding="utf-8")
        pipeline.sync_scenes(self.proj)
        self.assertEqual(self.table()["two"], [4.0, 8.0, "hard"])
        self.assertEqual(self.sounds(), ["three"])
        self.assertEqual(self.sounds("Sound: a whoosh on scene changes\n"), ["two", "three"])  # somebody asked for it

    def test_wipes_that_are_not_shown_leave_no_sounds_behind(self):
        self.film('<script>window.SCENES = {"one": [0, 4], "two": [4, 8]};</script>', hosts="")
        self.assertEqual(specs.wipes(self.proj), "lost")
        self.assertEqual(self.sounds(), [])
        self.assertEqual(self.sounds("Sound: a whoosh on scene changes\n"), ["two"])

    def test_every_template_draws_as_many_wipes_as_there_are_cuts(self):
        for t in ("explainer", "motion-graphics", "stickman"):
            s = (pipeline.TEMPLATES / t / "compositions" / "wipes.html").read_text(encoding="utf-8")
            self.assertNotIn("slice(", s, t)
            self.assertEqual(int(re.search(r"i % (\d)", s).group(1)), s.count('class="w-panel"'), t)
