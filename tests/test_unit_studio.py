"""Studio logic and repository content: manifest, scene fitting, templates, skills, privacy. No tools needed."""
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from core import manifest as mf
from core import pipeline, tools
from core.paths import EXAMPLES, PRESETS, ROOT, SFX, TEMPLATES
from core.tools import StudioError


def read(p):
    return Path(p).read_text(encoding="utf-8")


class Project(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = Path(self.tmp.name) / "p"
        (self.proj / "production").mkdir(parents=True)
        (self.proj / "index.html").write_text(read(TEMPLATES / "stickman" / "index.html"), encoding="utf-8")
        (self.proj / "meta.json").write_text(read(TEMPLATES / "stickman" / "meta.json"), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_scenes_follow_the_voice(self):
        segs = [{"id": i, "start": n * 5 + 0.3, "end": n * 5 + 4} for n, i in enumerate(("meet", "problem", "idea", "vote"))]
        (self.proj / "production" / "narration.timing.json").write_text(json.dumps({"duration": 19.5, "segments": segs}), encoding="utf-8")
        with mock.patch("builtins.print"):
            t = pipeline.fit_scenes(self.proj)
        self.assertEqual(t["meet"][0], 0)
        self.assertAlmostEqual(t["problem"][0], 5.05)
        for (_, end), (start, _) in zip(list(t.values()), list(t.values())[1:]):
            self.assertEqual(end, start)
        self.assertAlmostEqual(pipeline.root_duration(self.proj), 20.9)

    def test_interruption_is_noticed_and_cleared(self):
        m = mf.load(self.proj)
        m["running"] = {"step": "voice", "pid": 999_999_999}
        mf.save(self.proj, m)
        self.assertEqual(mf.interrupted(self.proj), "voice")
        with mf.Step(self.proj, "voice", "abc"):
            pass
        self.assertIsNone(mf.interrupted(self.proj))
        self.assertTrue(mf.fresh(self.proj, "voice", "abc"))
        self.assertFalse(mf.fresh(self.proj, "voice", "changed"))

    def test_failed_step_is_repeated(self):
        with self.assertRaises(ValueError), mf.Step(self.proj, "voice", "abc"):
            raise ValueError
        self.assertFalse(mf.fresh(self.proj, "voice", "abc"))

    def test_stages(self):
        mf.set_stage(self.proj, "brief", "done")
        self.assertEqual(mf.next_stage(mf.load(self.proj)), "concept")
        with self.assertRaises(StudioError):
            mf.set_stage(self.proj, "nonsense", "done")


class Safety(unittest.TestCase):
    def test_project_names_cannot_leave_the_workspace(self):
        for bad in ("../x", "a/b", "a\\b", "", "C:x", "..", "con"):
            with self.subTest(bad), self.assertRaises(StudioError):
                pipeline._slug(bad)

    def test_tools_get_no_keys_and_no_telemetry(self):
        with mock.patch.dict(os.environ, {"HEYGEN_API_KEY": "x", "SOME_TOKEN": "x", "HYPERFRAMES_FOO": "x", "NODE_OPTIONS": "x"}):
            e = tools.env()
        for k in ("HEYGEN_API_KEY", "SOME_TOKEN", "HYPERFRAMES_FOO", "NODE_OPTIONS"):
            self.assertNotIn(k, e)
        self.assertEqual(e["HYPERFRAMES_NO_TELEMETRY"], "1")

    def test_account_and_upload_commands_are_blocked(self):
        for c in ("cloud", "publish", "auth", "events", "feedback"):
            with self.assertRaises(StudioError):
                tools.hf([c])

    def test_missing_tool_says_how_to_install_it(self):
        with mock.patch.dict(tools.TABLE, {"blender": (Path("nowhere/blender.exe"), "blender")}), mock.patch("sys.stderr") as err:
            with self.assertRaises(StudioError):
                tools.need("blender")
            self.assertIn("studio setup --standard", "".join(c.args[0] for c in err.write.call_args_list))


@unittest.skipUnless(os.name == "nt", "Windows only: tests a Windows job object; other systems have none")
class Processes(unittest.TestCase):
    def test_children_end_with_a_killed_studio(self):
        code = ("import subprocess, sys, time; from core import tools; tools.tie_children(); "
                "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); print(p.pid, flush=True); time.sleep(60)")
        with subprocess.Popen([getattr(sys, "_base_executable", sys.executable), "-c", code], cwd=ROOT, stdout=subprocess.PIPE, text=True) as p:
            child = int(p.stdout.readline())
            self.assertTrue(mf._alive(child))
            p.kill()
            p.wait()
        for _ in range(50):
            if not mf._alive(child):
                return
            time.sleep(0.1)
        self.fail("the child process survived")

    def test_move_waits_for_a_file_in_use(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = Path(d) / "a", Path(d) / "b"
            a.write_text("x")
            f = open(a)
            threading.Timer(0.8, f.close).start()
            tools.move(a, b, patience=10)
            self.assertEqual(b.read_text(), "x")


class Content(unittest.TestCase):
    def test_templates_and_demos_are_complete(self):
        formats = {f.stem for f in PRESETS.glob("*.json")}
        dirs = [d for d in TEMPLATES.iterdir() if (d / "index.html").exists()]
        self.assertGreaterEqual(len(dirs), 5)
        for d in dirs:
            meta = json.loads(read(d / "meta.json"))
            self.assertLessEqual(set(meta["formats"]), formats)
            self.assertTrue((d / "TEMPLATE.md").exists(), d.name)
        for d in [*dirs, *(p.parent for p in EXAMPLES.glob("*/index.html"))]:
            base = TEMPLATES / json.loads(read(d / "example.json"))["template"] if (d / "example.json").exists() else d
            html = read(d / "index.html")
            for src in re.findall(r'data-composition-src="(compositions/[\w-]+\.html)"', html):
                self.assertTrue(src.endswith("captions.html") or (d / src).exists() or (base / src).exists(), f"{d.name}: {src}")
            segs = json.loads(read(d / "production" / "narration_script.json"))["segments"]
            self.assertEqual(len({s["id"] for s in segs}), len(segs))

    def test_named_sounds_exist_and_are_licensed(self):
        lic = read(SFX / "LICENSES.md")
        for f in SFX.glob("*.ogg"):
            self.assertIn(f.name, lic)
        for m in [*TEMPLATES.glob("*/meta.json"), *EXAMPLES.glob("*/meta.json")]:
            d = json.loads(read(m))
            for n in [*([d["sfx_on_cuts"]] if "sfx_on_cuts" in d else []), *(s["sound"] for s in d.get("sfx", []))]:
                pipeline.sfx_file(n)

    def test_skills_and_agents_load(self):
        names = set()
        for f in [*(ROOT / ".claude" / "skills").glob("*/SKILL.md"), *(ROOT / "packs").glob("*/*/SKILL.md"), *(ROOT / ".claude" / "agents").glob("*.md")]:
            m = re.match(r"---\nname: ([\w-]+)\ndescription: (.+?)\n", read(f))
            self.assertTrue(m, f"{f}: front matter")
            self.assertEqual(m.group(1), f.stem if f.parent.name == "agents" else f.parent.name)
            names.add(m.group(1))
        self.assertLessEqual({"video", "reel", "explainer", "commercial", "storyboard", "animate", "voiceover", "captions", "render", "review-video"}, names)

    def test_documented_commands_exist(self):
        from core.main import parser
        known = set(next(a for a in parser()._actions if a.dest == "cmd").choices) | {"help"}
        files = [*(ROOT / ".claude" / "skills").glob("*/SKILL.md"), *(ROOT / "docs").glob("*.md"), *TEMPLATES.glob("*/*.md"), ROOT / "README.md", ROOT / "CLAUDE.md"]
        for f in files:
            for c in re.findall(r"`(?:\./|\.\\)?studio(?:\.cmd)? ([a-z]+)", read(f)):
                self.assertIn(c, known, f"{f.relative_to(ROOT)}: studio {c}")

    def test_local_links_resolve(self):
        for f in [*ROOT.glob("*.md"), *(ROOT / "docs").glob("*.md")]:
            for link in re.findall(r"\]\((?!https?:|#|mailto:)([^)#]+)", read(f)):
                self.assertTrue((f.parent / link).exists(), f"{f.name}: {link}")


class Privacy(unittest.TestCase):
    """Nothing personal, no machine paths and no credentials in files that Git would publish."""
    PATTERNS = {
        "drive path": r"(?<![A-Za-z])[A-CE-Z]:[\\/]{1,2}(?!Windows|x/|x\\|s[+*])[A-Za-z]",  # D: is the example drive in the docs
        "home folder": r"(?i)[\\/](?:Users|home)[\\/](?!you\b|runner\b|<)[a-z][\w.-]+[\\/]",
        "e-mail": r"(?<![\w.])[\w.+-]+@(?!example\.|users\.noreply\.)[\w-]+\.(?:com|net|org|de|io)\b",
        "credential": r"(?:sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_\w{30,}|hf_[A-Za-z0-9]{30,}|AKIA[0-9A-Z]{16}|AIza[\w-]{35}|xox[bap]-[\w-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY)",
    }

    def test_no_private_data(self):
        try:
            out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
            files = [ROOT / n for n in out.decode().split("\0") if n]
        except (OSError, subprocess.CalledProcessError):
            self.skipTest("Git is not available")
        hits = []
        for f in files:
            raw = f.read_bytes() if f.is_file() else b""
            if b"\0" in raw[:4096] or f == Path(__file__).resolve() or f.name in ("uv.lock", "package-lock.json"):
                continue
            text = raw.decode("utf-8")  # also proves that every text file is UTF-8
            hits += [f"{f.relative_to(ROOT)}: {n}: {m.group(0)[:12]}" for n, p in self.PATTERNS.items() for m in re.finditer(p, text)]
        self.assertEqual(hits, [])
