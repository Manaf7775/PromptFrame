"""The Production Director: routing, budgets, next jobs, event log. No tools needed; renders, sheets and hardware are stand-ins.

These tests show that the same request gives the right route and that limits hold. They do not show that Claude makes a good film from a prompt.
"""
import contextlib
import io
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from core import capabilities, director, evidence, events, media, pipeline, quality, review
from core import manifest as mf
from core.paths import ROOT
from core.tools import StudioError
from installer import catalog

GPU = [{"name": "Some Radeon", "vendor": "amd", "vram_gb": 16.0}]
INVENTORY = capabilities.inventory  # the real one; whole productions below run with a stand-in
FACTS = "Facts: yes\n| Segment | Claim | Source | Checked | What the source says |\n| --- | --- | --- | --- | --- |\n| s1 | The door opens | https://example.org/d | opened 2026-01-05 | The door opens when it is pushed |\n"
OPTIONAL = ("manim", "remotion")


def computer(*missing, gpu=True, lang="en", free=100.0):
    """An inventory without looking at this computer: everything of the profile Full except `missing`."""
    comps = {i: {"title": c["title"], "state": "available" if i in (*missing, *OPTIONAL) else "installed", "profile": c["profile"], "download_mb": 100, "installed_mb": 300, "licence": c["licence"], "model": False}
             for i, c in catalog.components().items()}
    hw = {"os": "Test", "cpu": "x", "ram_gb": 32.0, "gpus": GPU if gpu else [], "free_gb": free, "image_variant": "amd" if gpu else "cpu", "image_note": "" if gpu else "no suitable GPU"}
    with mock.patch.object(capabilities, "components", return_value=comps):
        inv = INVENTORY(lang, hw, comps)
    return inv, comps


def route(*missing, gpu=True, **request):
    inv, comps = computer(*missing, gpu=gpu, lang=request.get("lang", "en"))
    with mock.patch.object(capabilities, "components", return_value=comps):
        return director.resolve(request, inv)


class Routing(unittest.TestCase):
    def expect(self, p, **want):
        for k, v in want.items():
            self.assertEqual(p["risk"]["class"] if k == "risk" else p[k], v, k)

    def test_vertical_educational_reel(self):
        p = route(intent="Create a 30-second vertical educational reel explaining how solar panels work", kinds=["educational"], platform="reels", seconds=30, needs=["diagrams", "sfx"], risk="technical")
        self.expect(p, status="ready", format="vertical", aspect_ratio="9:16", duration=30, words=78, template="explainer", engines=["hyperframes"], risk="technical", fallbacks=[], conflicts=[])
        self.assertLessEqual({"video", "explainer", "reel", "hyperframes", "review-video"}, set(p["skills"]))
        self.assertTrue(p["review"]["early"])
        self.assertEqual(p["review"]["independent"], "recommended")

    def test_fictional_stickman_story(self):
        p = route(intent="A stickman finds a door in the desert", kinds=["story"])
        self.expect(p, status="ready", template="stickman", risk="creative", engines=["hyperframes"])
        self.assertEqual(p["review"]["independent"], "not needed")
        self.assertIn("concept", p["leave_out"])  # no unnecessary work for a simple story
        self.assertNotIn("explainer", p["skills"])

    def test_interactive_voting_story(self):
        p = route(intent="Left door or right door?", kinds=["interactive", "story"], platform="tiktok")
        self.expect(p, category=["story", "interactive"], template="stickman", format="vertical")
        self.assertTrue(any("options" in r for r in p["rules"]))

    def test_two_host_podcast(self):
        p = route(intent="Two hosts chat about sleep", kinds=["podcast"])
        self.expect(p, status="ready", template="podcast", engines=["hyperframes", "blender"])
        self.assertLessEqual({"podcast", "blender-scene"}, set(p["skills"]))
        self.assertIn("rhubarb", p["dependencies"])

    def test_kinds_combine(self):
        p = route(intent="An episode about vaccines", kinds=["educational", "podcast"], platform="shorts")
        self.expect(p, template="podcast", format="vertical", risk="factual")  # one shape, the duties of both
        self.assertLessEqual({"podcast", "explainer", "reel"}, set(p["skills"]))
        self.assertLessEqual({"diagrams", "characters-3d", "lip-sync"}, set(p["capabilities"]))
        self.assertEqual(p, route(intent="An episode about vaccines", kinds=["podcast", "educational"], platform="shorts") | {"request": p["request"]})

    def test_product_advertisement(self):
        p = route(intent="An ad for my bakery", kinds=["product"], seconds=20)
        self.expect(p, template="motion-graphics", risk="creative")
        self.assertIn("commercial", p["skills"])
        self.assertTrue(any("supplied" in r for r in p["rules"]))

    def test_motion_graphics_without_a_voice(self):
        p = route(intent="Animate our slogan", kinds=["motion-graphics"], without=["narration"], platform="feed")
        self.expect(p, format="square", template="blank", words=0)
        self.assertFalse({"narration", "captions"} & set(p["capabilities"]))
        self.assertLessEqual({"script", "voice"}, set(p["leave_out"]))

    def test_landscape_educational_video(self):
        p = route(intent="Why the sea is salty", kinds=["educational"], platform="youtube", seconds=90)
        self.expect(p, format="youtube", aspect_ratio="16:9", template="blank")  # the explainer template is vertical only
        self.assertIn("explainer", p["skills"])  # its rules still apply
        self.assertNotIn("reel", p["skills"])

    def test_the_explainer_template_never_comes_without_its_rules(self):
        p = route(intent="Our week", kinds=["general"], template="explainer", risk="creative")
        self.assertIn("explainer", p["skills"])
        self.expect(p, risk="factual")
        self.assertTrue(any("the risk is factual, not creative" in w for w in p["warnings"]))

    def test_german_narration(self):
        p = route(intent="Ein Werbefilm", kinds=["product"], lang="de")
        self.expect(p, status="ready", language="de")
        self.assertLessEqual({"piper-env", "piper-de", "whisper-model-multi"}, set(p["dependencies"]))
        p = route("piper-env", "piper-de", intent="Ein Werbefilm", kinds=["product"], lang="de")
        self.expect(p, status="ask")
        q = p["questions"][0]
        self.assertIn("200 MB download", q["question"])
        self.assertEqual(q["install"], "studio engines install piper-env piper-de")
        self.expect(route("piper-env", "piper-de", intent="x", kinds=["product"], lang="de", accept_fallback=["narration"]), status="ready", words=0)

    def test_a_language_without_a_voice(self):
        p = route(intent="x", kinds=["product"], lang="fi")
        self.expect(p, status="ask")
        self.assertIsNone(p["questions"][0]["install"])  # nothing to install, only text and music
        self.assertIn("no local voice", p["questions"][0]["question"])

    def test_missing_blender(self):
        p = route("blender", intent="Two hosts chat", kinds=["podcast"])
        self.expect(p, status="ask")
        self.assertIn("mouths do not follow", p["questions"][0]["question"])
        p = route("blender", intent="Two hosts chat", kinds=["podcast"], accept_fallback=["characters-3d"])
        self.expect(p, status="ready", template="blank", engines=["hyperframes"])
        self.assertIn("characters-2d", p["capabilities"])
        self.assertNotIn("lip-sync", p["capabilities"])
        self.assertNotIn("blender-scene", p["skills"])
        self.expect(route("blender", intent="Two hosts chat", kinds=["podcast"], template="podcast", accept_fallback=["characters-3d"]), status="impossible")

    def test_missing_graphics_card(self):
        p = route(gpu=False, intent="Two hosts chat", kinds=["podcast"])
        self.expect(p, status="ready", template="podcast")  # possible, only slow, and it says so
        self.assertTrue(any("processor" in w for w in p["warnings"]))
        p = route(gpu=False, intent="A poem", kinds=["general"], needs=["images"])
        self.expect(p, status="ready", engines=["hyperframes"])
        self.assertEqual([(f["missing"], f["install"]) for f in p["fallbacks"]], [("images", None)])  # installing would not help
        self.assertNotIn("images", p["capabilities"])

    def test_missing_optional_models(self):
        p = route("sdxl", intent="A poem", kinds=["general"], needs=["images"])
        self.expect(p, status="ready")
        self.assertEqual(p["fallbacks"][0]["install"]["command"], "studio engines install sdxl")
        p = route("rhubarb", intent="A poem", kinds=["general"], optional=["cutouts", "maths"])
        self.assertEqual([f["used"] for f in p["fallbacks"]], ["left out"])
        self.expect(route(intent="Pythagoras", kinds=["educational"], needs=["maths"]), engines=["hyperframes"], status="ready")

    def test_nothing_installed(self):
        p = route(*catalog.components(), intent="A poem", kinds=["general"])
        self.expect(p, status="ask")
        self.assertIsNone(p["questions"][0]["accept"])  # there is no way around these

    def test_contradictions_are_named(self):
        for why, kw in (("tiktok needs the format vertical", {"platform": "tiktok", "format": "youtube"}), ("both wanted and excluded", {"needs": ["music"], "without": ["music"]}),
                        ("captions needs narration", {"needs": ["captions"], "without": ["narration"]}), ("exists only as vertical", {"template": "stickman", "format": "square"}),
                        ("outside 5 to 600 s", {"seconds": 5000}), ("takes at most 180 s", {"platform": "reels", "seconds": 400}), ("needs characters-3d", {"template": "podcast"})):
            with self.subTest(why):
                p = route(intent="x", kinds=["general"], **kw)
                self.expect(p, status="impossible")
                self.assertIn(why, " ".join(p["conflicts"]))

    def test_a_podcast_without_voices_is_a_contradiction(self):
        p = route(intent="Two hosts", kinds=["podcast"], without=["narration"])
        self.expect(p, status="impossible")
        self.assertIn("podcast needs narration", p["conflicts"][0])

    def test_an_unclassified_factual_film_is_pointed_out(self):
        said = lambda **kw: " ".join(route(intent="Explain how bread rises", kinds=["educational"], **kw)["warnings"])
        self.assertIn("--risk technical", said())
        self.assertNotIn("--risk technical", said(risk="factual"))

    def test_unknown_words_are_refused(self):
        for kw in ({"kinds": ["epic"]}, {"kinds": []}, {"kinds": ["story"], "needs": ["magic"]}, {"kinds": ["story"], "platform": "myspace"}, {"kinds": ["story"], "risk": "none"}):
            with self.assertRaises(StudioError), contextlib.redirect_stderr(io.StringIO()):
                route(intent="x", **kw)

    def test_the_words_of_the_request_can_only_raise_the_risk(self):
        self.expect(route(intent="Explain how a lock works", kinds=["motion-graphics"], risk="creative"), risk="factual")
        self.expect(route(intent="A dance", kinds=["motion-graphics"], risk="technical"), risk="technical")

    def test_the_rules_fit_together(self):
        r = capabilities.rules()
        skills, comps = {f.parent.name for f in (ROOT / ".claude" / "skills").glob("*/SKILL.md")}, set(catalog.components())
        used = {s for k in r["kinds"].values() for s in k["skills"]} | {c["skill"] for c in r["capabilities"].values() if "skill" in c} | {t["skill"] for t in r["templates"].values() if "skill" in t} | set(r["skill_stages"])
        self.assertLessEqual(used, skills)
        self.assertLessEqual({i for c in r["capabilities"].values() for i in c.get("components", [])} | {i for v in r["languages"].values() for i in v}, comps)
        self.assertLessEqual({n for k in r["kinds"].values() for n in k["needs"]} | {n for c in r["capabilities"].values() for n in [*c.get("fallback", {}).get("use", []), *c.get("fallback", {}).get("drop", [])]}, set(r["capabilities"]))
        self.assertEqual({t for k in r["kinds"].values() for t in k["templates"]} | set(r["templates"]), set(pipeline.templates()))
        for stage, note in r["job_notes"].items():
            self.assertTrue((ROOT / ".claude" / "skills" / "video" / "stages" / f"{note}.md").exists(), stage)
        self.assertLessEqual(set(director.ORDER), set(r["jobs"]))
        text = (ROOT / ".claude" / "skills" / "video" / "SKILL.md").read_text(encoding="utf-8")
        for k in r["kinds"]:
            self.assertIn(f"`{k}`", text)


class Discovery(unittest.TestCase):
    def test_a_folder_alone_is_not_a_capability(self):
        with tempfile.TemporaryDirectory() as t:
            ws = Path(t)
            (ws / "engines" / "some-cloned-engine").mkdir(parents=True)
            (ws / "engines" / "comfyui").mkdir()
            from installer import setup
            with mock.patch.object(setup, "WORKSPACE", ws), mock.patch.object(capabilities, "WORKSPACE", ws), mock.patch.object(capabilities, "ENGINES", ws / "engines"), \
                 mock.patch.object(capabilities.tools, "load_state", return_value={"components": {}, "reuse": {}}):
                r = capabilities.report()
        self.assertEqual(r["found_but_not_installed_by_the_studio"], ["comfyui", "some-cloned-engine"])
        self.assertNotIn(r["engines"]["comfyui"], capabilities.READY)
        self.assertFalse(any(w["ready"] for w in r["workflows"].values()))

    def test_installed_tested_and_broken_are_different(self):
        with tempfile.TemporaryDirectory() as t:
            ws, v = Path(t), {i: c["version"] for i, c in catalog.components().items()}
            state = {"components": {i: {"version": v[i]} for i in ("node", "ffmpeg", "chrome", "blender")} | {"rhubarb": {"version": "0"}}, "reuse": {}}
            from installer import setup
            with mock.patch.object(capabilities, "WORKSPACE", ws), mock.patch.object(setup, "installed", side_effect=lambda i, s: i != "rhubarb" and i in s["components"]), mock.patch.object(capabilities.tools, "load_state", return_value=state):
                capabilities.remember({"node": True, "blender": False})
                old = capabilities.tested()
                old["ffmpeg"] = {"version": "older", "ok": True}
                (ws / capabilities.TESTED).write_text(json.dumps(old))
                c = capabilities.components()
        self.assertEqual([c[i]["state"] for i in ("node", "ffmpeg", "blender", "rhubarb")], ["tested", "installed", "broken", "outdated"])
        self.assertNotIn(c["comfyui"]["state"], capabilities.READY)

    def test_stored_packs_are_not_active(self):
        s = capabilities.skills()
        self.assertEqual(s["video"]["state"], "active")
        self.assertTrue(any(v["state"].startswith("stored") for v in s.values()))


class Production(unittest.TestCase):
    """A whole production with stand-ins for renderer, voice and sheets, in a temporary folder."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ws, self.stops, self.renders = Path(tmp.name), [], []
        nm = self.ws / "engines" / "hyperframes" / "node_modules"
        for f in ("gsap/dist/gsap.min.js", "three/build/three.module.js", "three/build/three.core.js"):
            (nm / f).parent.mkdir(parents=True, exist_ok=True)
            (nm / f).write_text("x")
        inv, comps = computer()
        seen = {"problems": [], "texts": [], "marks": {}, "waived": [], "tracks": {}, "paths": {}}

        def draw(args, **kw):
            self.renders.append(args[2])
            Path(args[args.index("-o") + 1]).write_bytes(f"film {len(self.renders)}".encode())
        good = {"pass": True, "checks": {}, "warnings": [], "duration": 20.0, "width": 1080, "height": 1920, "fps": 30.0, "size_mb": 1, "lufs_integrated": -14, "true_peak_dbtp": -1, "frames": 600}

        def sheet(video, r, at, folder, name):
            folder.mkdir(parents=True, exist_ok=True)
            (folder / f"{name}_01.png").write_bytes(b"x")
            return [folder / f"{name}_01.png"]

        def step(name):
            def f(proj, **kw):
                mf.set_stage(proj, name, "done")
                if name == "assets" and not (proj / "assets" / "audio" / "mix.wav").exists():
                    (proj / "assets" / "audio" / "mix.wav").write_bytes(b"sound")
            return f
        swaps = [(m, k, self.ws / d) for m, k, d in ((pipeline, "PROJECTS", "projects"), (director, "PROJECTS", "projects"), (mf, "PROJECTS", "projects"), (pipeline, "ENGINES", "engines"), (pipeline, "PREVIEWS", "previews"),
                 (review, "PREVIEWS", "previews"), (pipeline, "EXPORTS", "exports"), (review, "EXPORTS", "exports"), (pipeline, "TEMP", "temp"))]
        for m, k, v in swaps:
            v.mkdir(exist_ok=True)
            self.swap(mock.patch.object(m, k, v))
        for p in (mock.patch.object(capabilities, "inventory", return_value=inv), mock.patch.object(capabilities, "components", return_value=comps), mock.patch.object(pipeline, "hf", side_effect=draw), mock.patch.object(pipeline, "need"),
                  mock.patch.object(pipeline, "check", side_effect=lambda proj: mf.set_stage(proj, "check", "done")), mock.patch.object(media, "validate", side_effect=lambda *a, **k: dict(good)), mock.patch.object(quality, "scan", return_value=seen),
                  mock.patch.object(review, "_sheet", side_effect=sheet), mock.patch.object(review, "same_picture", return_value=None), mock.patch.object(pipeline, "voice", side_effect=step("voice")),
                  mock.patch.object(pipeline, "soundtrack", side_effect=step("assets"))):
            self.swap(p)
        # problems in the picture are set by the test; everything else is judged by the real rules
        real = quality.findings
        self.swap(mock.patch.object(quality, "findings", side_effect=lambda proj: [quality._problem("covered text", s, "move it") for s in self.stops] + [p for p in real(proj) if p["kind"] != "template text"]))
        for c in (contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO())):
            c.__enter__()
            self.addCleanup(c.__exit__, None, None, None)

    def swap(self, p):
        p.start()
        self.addCleanup(p.stop)

    def plan(self, name="film", **kw):
        extra = {k: kw.pop(k) for k in ("prompt", "dry_run", "revise", "lower_risk", "early_review") if k in kw}
        return director.plan(name, kw, **extra)

    def story(self, **kw):
        p = self.plan(kinds=["story"], prompt="A stickman finds a door", **kw)
        self.assertEqual(p["status"], "ready")
        self.proj = mf.project(str(self.ws / "projects" / "film"))
        return self.proj

    def test_the_newest_wish_wins_over_an_older_one(self):
        self.story(without=["narration", "captions"])
        self.assertFalse(director.narrated(self.proj))
        p = self.plan(needs=["narration"], revise="add a voice")
        self.assertEqual(p["status"], "ready", p.get("conflicts"))
        self.assertTrue(director.narrated(self.proj))
        self.assertNotIn("captions", p["capabilities"])  # only what was named changes
        self.assertFalse("narration" in self.plan(without=["narration"], revise="no voice after all")["capabilities"])

    def next(self):
        return director.next_job(self.proj)

    def write(self, name, text):
        (self.proj / "production" / name).write_text(text if isinstance(text, str) else json.dumps(text), encoding="utf-8")

    def done(self, *stages):
        for s in stages:
            quality.set_stage(self.proj, s, "done")

    def prepare(self):
        """Everything up to the scenes, as Claude would write it."""
        self.write("BRIEF.md", "A short story about a stickman and a door in the desert.")
        self.write("SOURCES.md", "Facts: no\nReason: fictional story\n")
        self.write("narration_script.json", {"segments": [{"id": "s1", "text": "The door opens."}]})
        from core import creative
        scenes = quality.specs.scene_times(self.proj)
        plan = {k: "a decision of three words" for k in creative.fields(True)} | {"Light": ", ".join(f"{i} bright" for i in scenes) + ", hot noon"}
        self.write("STORYBOARD.md", "Scene 1: a door stands in the desert, the figure walks to it.\n" + "\n".join(f"{k}: {v}" for k, v in plan.items()))
        self.write("ASSETS.md", "Every asset of this film comes from the repository itself.")

    def edit(self, text):
        f = next((self.proj / "compositions").glob("*.html"))
        f.write_text(f.read_text(encoding="utf-8") + f"<!-- {text} -->", encoding="utf-8")

    def look(self, preview, p0=0):
        r = review.review(self.proj, preview)
        md = self.proj / "production" / "REVIEW.md"
        md.write_text((md.read_text(encoding="utf-8") if md.exists() else "") + f"\nVideo: {r['video']}\nReviewer: automated test\nSheets: {len(r['sheets'])} of {len(r['sheets'])}\nJudged: {r['judge']} of {r['judge']}\nOpen P0: {p0}\n" + "".join(f"{k}: yes, as the plan says\n" for k in review.asked(self.proj)), encoding="utf-8")

    def preview(self, **kw):
        return pipeline.produce(self.proj, preview_only=True, **kw)

    def to_preview(self, **kw):
        self.story(**kw)
        self.prepare()
        self.done("brief", "script", "storyboard")
        mf.set_stage(self.proj, "voice", "done")
        self.preview()

    def test_a_story_from_plan_to_finished(self):
        self.story()
        seen = []

        def at(stage):
            j = self.next()
            seen.append(j["stage"])
            self.assertEqual(j["stage"], stage, j)
            self.assertLess(len(json.dumps(j)), 3500)  # a card, not a manual
            for f in j.get("follow", []):
                self.assertTrue((ROOT / f).exists(), f)
            return j
        at("brief")
        self.prepare()
        self.done("brief")
        j = at("script")  # the concept is part of the brief in a simple story
        self.assertIn(".claude/skills/stickman/SKILL.md", j["follow"])
        self.assertNotIn(".claude/skills/hyperframes/SKILL.md", j["follow"])
        self.done("script")
        at("voice")
        pipeline.voice(self.proj)
        at("storyboard")
        self.done("storyboard")
        self.assertIn(".claude/skills/hyperframes/SKILL.md", at("scenes")["follow"])
        self.preview()
        at("review")
        self.look(preview=True)
        self.done("review")
        at("final")
        pipeline.produce(self.proj)
        at("qa")
        self.look(preview=False)
        self.done("qa")
        at("licences")
        self.done("licences")
        at("delivered")
        self.done("delivered")
        self.assertEqual(at("finished")["state"], "Creator reviewed")
        self.assertEqual(self.next()["budget"] if "budget" in self.next() else director.budget(self.proj)["previews"]["used"], 1)

    def test_the_budget_stops_the_repairs_and_approves_nothing(self):
        self.to_preview(budget="fast")
        self.stops = ["the title is hidden"]
        self.edit("a")
        self.preview(anyway=True)  # a changed film, but the first preview had no open problem: no repair round
        self.assertEqual(director.budget(self.proj)["repair_rounds"]["used"], 0)
        j = self.next()
        self.assertEqual(j["stage"], "repair")
        self.assertIn("used up", j["blocking"][0])
        self.assertIn("--extend", j["command"])
        self.edit("b")
        drawn = len(self.renders)
        with self.assertRaises(StudioError) as e:
            self.preview()
        self.assertEqual((e.exception.code, len(self.renders)), (5, drawn))
        for tries in (lambda: self.done("review"), lambda: pipeline.produce(self.proj), lambda: pipeline.produce(self.proj, purpose="development")):  # no way around it
            with self.assertRaises(StudioError):
                tries()
        self.assertEqual(len(self.renders), drawn)
        self.assertEqual(review.delivery(self.proj)["label"], "Blocked")
        with self.assertRaises(StudioError):
            director.extend(self.proj, "")
        director.extend(self.proj, "one more try please")
        self.preview(anyway=True)
        b = director.budget(self.proj)
        self.assertEqual((b["previews"], b["repair_rounds"]["used"], b["extended"]), ({"used": 3, "of": 3}, 1, 1))
        self.assertIn("one more try please", (self.proj / "production" / "QA.md").read_text(encoding="utf-8"))

    def test_repair_rounds_are_counted_only_after_a_problem(self):
        self.to_preview()
        self.look(preview=True, p0=1)
        self.assertEqual(self.next()["stage"], "repair")
        self.edit("fix")
        self.assertEqual(self.next()["stage"], "preview")
        self.preview()
        self.assertEqual(director.budget(self.proj)["repair_rounds"]["used"], 1)
        self.edit("a wish")
        self.preview()  # the last preview was fine
        self.assertEqual(director.budget(self.proj)["repair_rounds"]["used"], 1)
        self.preview()  # nothing changed: nothing is drawn or counted
        self.assertEqual(director.budget(self.proj)["previews"]["used"], 3)

    def test_a_problem_found_later_takes_the_delivery_back(self):
        self.to_preview()
        self.look(preview=True)
        self.done("review")
        pipeline.produce(self.proj)
        self.look(preview=False)
        self.done("qa", "licences", "delivered")
        self.stops = ["the title is hidden"]
        review.write_report(self.proj, quality.findings(self.proj))
        self.assertEqual(mf.load(self.proj)["stages"]["delivered"]["status"], "pending")
        rec = json.loads((self.proj / "production" / "delivery.json").read_text(encoding="utf-8"))
        self.assertEqual((rec["label"], rec["delivered"]), ("Blocked", False))

    def test_an_old_record_does_not_approve_a_changed_film(self):
        self.to_preview()
        self.look(preview=True)
        self.done("review")
        self.write("SOURCES.md", "Facts: no\nReason: another reason than before\n")
        review.review(self.proj, True)
        md = self.proj / "production" / "REVIEW.md"
        later = time.time() + 60
        os.utime(md, (later, later))  # a new date on the old text is not a new look
        with self.assertRaises(StudioError):
            self.done("review")
        self.assertIn("was accepted before", review.problems(self.proj, "preview")[0])
        self.look(preview=True)
        self.done("review")

    def test_an_interrupted_production_goes_on(self):
        self.to_preview()
        m = mf.load(self.proj)
        m["running"] = {"step": "preview", "pid": 999999999, "at": mf.now()}
        mf.save(self.proj, m)
        j = self.next()
        self.assertEqual((j["stage"], j["command"]), ("preview", "studio produce film --preview-only"))
        pipeline.produce(self.proj, preview_only=True)
        self.assertIn("recovery", [e["event"] for e in events.read(self.proj)])

    def test_a_revision_starts_a_new_round_with_its_own_budget(self):
        self.to_preview()
        self.look(preview=True)
        self.done("review")
        p = self.plan(revise="make the ending funnier", seconds=25)
        self.assertEqual((p["duration"], p["template"], p["category"]), (25, "stickman", ["story"]))
        self.assertEqual(director.budget(self.proj)["previews"]["used"], 0)
        self.assertEqual(mf.load(self.proj)["budget"]["before"][0]["then"], "make the ending funnier")
        self.assertEqual(self.next()["stage"], "brief")
        with self.assertRaises(StudioError):
            self.plan(format="square", revise="square please")
        with self.assertRaises(StudioError):
            self.plan(platform="youtube", revise="for a big screen")

    def test_the_risk_does_not_drop_silently(self):
        self.story(risk="technical")
        self.assertEqual(quality.risk(self.proj)[0], "higher")
        with self.assertRaises(StudioError):
            self.plan(risk="creative")
        p = self.plan(risk="creative", lower_risk="the user wants a pure fantasy story")
        self.assertEqual(p["risk"]["class"], "creative")
        self.assertIn("technical -> creative: the user", p["history"][-1]["risk"])

    def test_a_technical_film_settles_its_claims_before_the_animation(self):
        self.story(risk="technical")
        self.prepare()
        self.write("SOURCES.md", evidence.SOURCES_STUB.replace("Facts: undecided", "Facts: yes") + "\n")
        self.write("CONCEPT.md", "A door that shows how a hinge carries weight, in two scenes.")
        self.done("brief", "concept")
        self.assertTrue(self.next()["problems"])  # the script has no evidence yet
        self.write("SOURCES.md", FACTS)
        self.done("script")
        mf.set_stage(self.proj, "voice", "done")
        self.done("storyboard")
        j = self.next()
        self.assertEqual(j["stage"], "claims")  # before the first preview, not after it
        self.assertIn("scene_specs.json", j["problems"][0])
        self.write("scene_specs.json", {"scenes": [{"id": "s1", "purpose": "Show the door", "meaning": "A pushed door opens", "no_checks": "one drawing that only fades in"}]})
        self.assertIn("Ask the user", self.next()["blocking"][0])
        with self.assertRaises(StudioError):
            self.plan(early_review="no")
        self.plan(early_review="yes")
        self.assertIn("--claims", self.next()["command"])
        review.claims_packet(self.proj)
        pid = next(iter(review._log(self.proj)["packets"]))
        answer = f"Packet: {pid}\nReviewer: another person\nKind: human\nSources opened: 1 of 1\nVerdict: accepted\nOpen P0: 0\n"
        self.write("INDEPENDENT_REVIEW.md", answer.replace("accepted", "rejected"))
        self.assertEqual(self.next()["stage"], "early-review")
        self.write("INDEPENDENT_REVIEW.md", answer)
        self.assertEqual(self.next()["stage"], "scenes")
        self.assertFalse(review.independent(self.proj, "preview")["ok"])  # a look at the claims is not a look at the film
        self.write("scene_specs.json", {"scenes": []})
        self.assertEqual(self.next()["stage"], "claims")
        self.plan(early_review="no the user does not want it")
        self.write("scene_specs.json", {"scenes": [{"id": "s1", "purpose": "Show the door", "meaning": "A pushed door opens", "no_checks": "one drawing that only fades in"}]})
        self.assertEqual(self.next()["stage"], "scenes")

    def test_a_factual_film_never_starts_a_reviewer_by_itself(self):
        self.story(risk="factual")
        self.prepare()
        self.write("CONCEPT.md", "A door in the desert, in two scenes, drawn with few lines.")
        self.done("brief", "concept")
        self.assertIn("the plan calls the film factual", " ".join(self.next()["problems"]))  # "Facts: no" is no way to lower the risk
        self.write("SOURCES.md", FACTS)
        self.write("scene_specs.json", {"scenes": [{"id": s, "purpose": "Show the door", "meaning": "What the door does", "no_checks": "a still drawing without motion"} for s in quality.specs.scene_times(self.proj)]})
        self.done("script", "storyboard")
        mf.set_stage(self.proj, "voice", "done")
        self.preview()
        j = self.next()
        self.assertEqual(j["stage"], "review", j)
        self.assertIn("Ask the user", j["blocking"][0])
        with (self.proj / "index.html").open("a", encoding="utf-8") as f:
            f.write("<!-- changed -->")
        self.assertEqual(self.next()["stage"], "preview")
        self.write("scene_specs.json", {"scenes": []})
        j = self.next()  # a gap in the files is named before a preview is spent on it
        self.assertEqual(j["stage"], "repair", j)
        self.assertIn("specification", j["problems"][0])

    def test_projects_without_a_plan_work_as_before(self):
        self.proj = pipeline.new("old", None, "stickman", "A stickman finds a door")
        self.assertFalse(director.file(self.proj).exists())
        self.assertIsNone(director.budget(self.proj))
        before = (self.proj / "production" / "manifest.json").read_bytes()
        self.assertEqual(self.next()["stage"], "brief")
        self.assertEqual((self.proj / "production" / "manifest.json").read_bytes(), before)  # looking changes nothing
        self.prepare()
        self.write("CONCEPT.md", "A door in the desert, drawn with very few lines, in two scenes.")
        self.done("brief", "concept", "script", "storyboard")
        mf.set_stage(self.proj, "voice", "done")
        for i in range(6):  # no plan, no limit
            self.edit(str(i))
            self.preview()
        self.assertEqual(len(self.renders), 6)
        p = self.plan("old", kinds=["story", "interactive"])
        self.assertEqual((p["template"], p["format"], p["category"]), ("stickman", "vertical", ["story", "interactive"]))
        self.assertEqual(mf.load(self.proj)["stages"]["script"]["status"], "done")

    def test_a_plan_that_needs_an_answer_creates_nothing(self):
        inv, comps = computer("blender")
        with mock.patch.object(capabilities, "inventory", return_value=inv), mock.patch.object(capabilities, "components", return_value=comps):
            self.assertEqual(self.plan(kinds=["podcast"], prompt="Two hosts")["status"], "ask")
            self.assertEqual(self.plan(kinds=["general"], platform="tiktok", format="youtube")["status"], "impossible")
        self.plan(kinds=["story"], dry_run=True)
        self.assertEqual(list((self.ws / "projects").iterdir()), [])

    def test_the_state_survives_and_the_same_plan_comes_back(self):
        a = self.story() and director.load(self.proj)
        self.assertEqual(self.plan(), a)
        director.file(self.proj).write_text("{broken")
        with self.assertRaises(StudioError):
            self.next()

    def test_the_event_log_holds_no_content(self):
        self.to_preview()
        self.preview()
        ev = events.read(self.proj)
        self.assertLessEqual({"plan", "step", "findings"}, {e["event"] for e in ev})
        text = (self.proj / "production" / "events.jsonl").read_text(encoding="utf-8")
        for private in ("stickman finds", "desert", str(self.ws), "The door"):
            self.assertNotIn(private, text)
        with self.assertRaises(ValueError):
            events.log(self.proj, "step", prompt="secret")
        with open(self.proj / "production" / "events.jsonl", "a") as f:
            f.write('{"cut')
        s = events.summary(self.proj)
        self.assertEqual((s["ran"]["preview"]["times"], s["reused"]["preview"]), (1, 1))


if __name__ == "__main__":
    unittest.main()
