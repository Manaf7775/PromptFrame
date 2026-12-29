"""Uninstall deletes only what it can prove to own. Every test works in its own temporary folder, never in the real workspace."""
import contextlib
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import locks, tools
from core.paths import ROOT
from core.tools import StudioError
from installer import catalog, ownership, setup

FOLDERS = ("logs", "downloads", "cache", "temp", "tools", "engines", "models", "config", "projects", "previews", "exports")


class Workspace(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="aistudio-test-")
        self.ws = Path(self.tmp.name).resolve() / "my media"
        self.ws.mkdir()
        names = {"WORKSPACE": self.ws, "LOGS": self.ws / "logs", "TOOLS": self.ws / "tools", "ENVS": self.ws / "envs",
                 "STATE": self.ws / "state.json", "LOCAL": self.ws / "local", "CACHE": self.ws / "cache", "DOWNLOADS": self.ws / "downloads"}
        self.patches = [mock.patch.multiple(setup, **names), mock.patch.object(tools, "STATE", self.ws / "state.json"),
                        mock.patch.object(tools, "WORKSPACE", self.ws)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def put(self, rel, text="x"):
        f = self.ws / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
        return f

    def install(self, cid, *files):
        """What an installation leaves behind: files, the ownership record and the entry in state.json."""
        for f in files:
            self.put(f, f"installed {f}")
        c = catalog.components()[cid]
        ownership.record(self.ws, cid, ownership.roots(self.ws, cid, c))
        setup._record(cid, c)

    def studio(self):
        ownership.claim(self.ws)
        self.install("node", "tools/node/node.exe", "tools/node/lib/a.js")
        self.install("blender", "tools/blender/blender.exe", "tools/blender/scripts/x.py")
        self.install("hyperframes", "engines/hyperframes/node_modules/hyperframes/bin/hyperframes.mjs")

    def uninstall(self, *ids, everything=False, **kw):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                setup.uninstall(list(ids), everything, kw.pop("yes", True), **kw)
            except StudioError:
                out.write("\n[refused]")
        return out.getvalue()

    def files(self):
        return {p.relative_to(self.ws).as_posix() for p in self.ws.rglob("*") if p.is_file()}


class UserFiles(Workspace):
    def test_files_the_user_added_to_any_folder_survive(self):
        self.studio()
        mine = [self.put(f"{d}/{n}", f"my {d}") for d in FOLDERS for n in ("mine.log", "mine.mp4", "deep/er/notes.txt")]
        mine += [self.put(f) for f in ("tools/node/my-script.js", "tools/blender/scripts/addons/mine/__init__.py", "engines/hyperframes/idea.txt",
                                       "logs/render_holiday_20260101_120000.log", "downloads/node-v24.22.3-win-x64.zip", "cache/npm/mine.txt",
                                       "cache/comfyui-output/portrait.png", "cache/hyperframes/history/film.json", "temp/hyperframes-mine.mp4",
                                       "temp/blender_notes/story.txt", "cache/home/" + "AppData/other/notes.txt", "temp/mine.partial.mp4", "temp/probe-mine.json",
                                       "cache/uv/wheels-v5/mine.txt", "cache/npm/_cacache/mine", "cache/studio/measured-mine.json", "temp/uv-mine.lock", "temp/comfyui.pid",
                                       "tools/node/lib/__pycache__/a.pyc", "tools/blender.unpacking/mine.txt", "downloads/node-v24.22.3-win-x64.zip.part",
                                       "models/image/checkpoints/own.safetensors", "notes.txt")]
        before = {f: f.read_bytes() for f in mine}
        out = self.uninstall(everything=True)
        self.assertEqual({f: f.read_bytes() for f in mine if f.exists()}, before)
        self.assertIn("logs/mine.log: no record that PromptFrame wrote it", out)
        for gone in ("tools/node/node.exe", "tools/blender/blender.exe", "engines/hyperframes/node_modules/hyperframes/bin/hyperframes.mjs", "state.json"):
            self.assertFalse((self.ws / gone).exists(), gone)

    def test_changed_files_stay_and_are_named(self):
        self.studio()
        self.put("tools/blender/scripts/x.py", "my own version")
        out = self.uninstall("blender")
        self.assertEqual((self.ws / "tools/blender/scripts/x.py").read_text(), "my own version")
        self.assertFalse((self.ws / "tools/blender/blender.exe").exists())
        self.assertIn("tools/blender/scripts/x.py: changed after the installation", out)

    def test_changed_content_with_the_old_size_and_time_stays(self):
        self.studio()
        f = self.ws / "tools/node/node.exe"
        st, old = f.stat(), f.read_bytes()
        f.write_bytes(old[::-1])
        os.utime(f, ns=(st.st_atime_ns, st.st_mtime_ns))
        self.assertEqual((f.stat().st_size, f.stat().st_mtime_ns), (st.st_size, st.st_mtime_ns))
        self.assertIn("tools/node/node.exe: changed after the installation", self.uninstall("node"))
        self.assertEqual(f.read_bytes(), old[::-1])

    def test_a_file_exchanged_after_the_plan_stays(self):
        self.studio()
        f, c = self.ws / "tools/node/node.exe", catalog.components()["node"]
        plan = ownership.Plan(self.ws)
        ownership.plan_component(plan, "node", c)
        plan.settle()
        self.assertIn(f, plan.remove)
        f.write_text("my file, saved while the question was on screen")
        failed = ownership.execute(plan)
        self.assertEqual(list(failed), [f])
        self.assertIn("my file", f.read_text())
        self.assertEqual([p.name for p in f.parent.iterdir()], ["node.exe"])  # no leftovers of the check

    def test_caches_of_an_installation_go_and_later_files_stay(self):
        ownership.claim(self.ws)
        early = self.put("cache/uv/wheels-v5/before.whl")
        with ownership.caching(self.ws):
            ours = [self.put("cache/uv/wheels-v5/numpy.whl"), self.put("cache/npm/_cacache/content/aa")]
        late, changed = self.put("cache/uv/wheels-v5/after.whl"), ours[1]
        changed.write_text("y")
        self.uninstall(everything=True)
        self.assertEqual([f.exists() for f in (early, ours[0], changed, late)], [True, False, True, True])

    def test_a_log_that_the_user_edited_stays(self):
        self.studio()
        log = self.ws / "logs" / "check.log"
        log.parent.mkdir()
        for note in ("", "my remark"):
            tools.run([sys.executable, "-c", "print(1)"], log=log)
            if note:
                log.write_text(log.read_text() + note)
        tools.run([sys.executable, "-c", "print(2)"], log=log)
        self.uninstall(everything=True)
        self.assertIn("my remark", log.read_text())

    def test_touched_but_identical_files_are_still_ours(self):
        self.studio()
        os.utime(self.ws / "tools/node/node.exe", (1, 1))
        self.uninstall("node")
        self.assertFalse((self.ws / "tools/node").exists())

    def test_models_and_downloads_are_proven_by_their_checksum(self):
        ownership.claim(self.ws)
        good = "the published model"
        c = {**catalog.components()["kokoro-model"], "sha256": hashlib.sha256(good.encode()).hexdigest(), "size": len(good)}
        f = self.put(c["dest"], good)
        name = c["url"].rsplit("/", 1)[-1]
        archive, part = self.put(f"downloads/{name}", good), self.put(f"downloads/{name}.part", "the")
        with mock.patch.object(catalog, "components", return_value={"kokoro-model": c}):
            self.uninstall(everything=True)
            self.assertFalse(f.exists() or archive.exists())
            self.assertTrue(part.exists())  # half a file has no checksum to compare with
            f = self.put(c["dest"], "a model of my own")
            self.uninstall(everything=True)
            self.assertTrue(f.exists())

    def test_only_recorded_logs_go(self):
        self.studio()
        with mock.patch.object(tools, "LOGS", self.ws / "logs"):
            log = tools.log_file("check_film")
            tools.run([sys.executable, "-c", "print(1)"], log=log)
        mine = self.put("logs/check_other_20260101_120000.log")
        self.assertTrue(log.exists())
        self.uninstall(everything=True)
        self.assertEqual((log.exists(), mine.exists()), (False, True))

    def test_replacing_a_component_moves_the_users_files_to_kept(self):
        self.studio()
        self.put("tools/blender/addons/mine.py", "mine")
        self.put("tools/blender/scripts/x.py", "changed")
        dest = ownership.set_aside(self.ws, "blender", catalog.components()["blender"])
        self.assertFalse((self.ws / "tools/blender").exists())
        self.assertEqual((dest / "tools/blender/addons/mine.py").read_text(), "mine")
        self.assertEqual((dest / "tools/blender/scripts/x.py").read_text(), "changed")


class Refusals(Workspace):
    def test_a_foreign_state_json_proves_nothing(self):
        for text in ("{}", '{"components": {}, "reuse": {}}', '{"components": {"node": {"version": "1", "at": "2026-01-01T00:00:00"}}}', '{"components": [1]}', "no json"):
            self.put("state.json", text)
            self.put("tools/x.txt")
            before = self.files()
            self.assertIn("not recognised", self.uninstall(everything=True))
            self.assertEqual(self.files(), before)

    def test_a_foreign_marker_proves_nothing(self):
        for text in ("", "hello", '{"kind": "something"}', '{"kind": "ai-studio-workspace"}'):
            self.put(ownership.MARKER, text)
            self.assertIn("not recognised", self.uninstall(everything=True))

    def test_dangerous_places_are_refused(self):
        for p in (Path(self.ws.anchor), Path.home(), Path.home().parent, Path.home() / "Documents", ROOT, ROOT.parent,
                  *([Path(os.environ["SystemRoot"]), Path(os.environ["SystemRoot"]) / "Temp" / "x"] if os.name == "nt" else [])):
            self.assertTrue(ownership.unsafe_location(p), p)
        self.assertIsNone(ownership.unsafe_location(self.ws))
        self.assertIsNone(ownership.unsafe_location(ROOT / "workspace"))

    def test_setup_does_not_claim_a_folder_with_other_files(self):
        self.put("holiday.jpg")
        with self.assertRaises(StudioError), contextlib.redirect_stderr(io.StringIO()):
            ownership.claim(self.ws)
        self.assertFalse((self.ws / ownership.MARKER).exists())

    @unittest.skipUnless(os.name == "nt", "Windows only")
    def test_the_first_run_does_not_claim_a_folder_with_other_files(self):
        f = self.put("holiday/2024/beach.jpg")  # also when it lies deeper
        r = subprocess.run([str(Path(ownership.__file__).with_name("bootstrap.cmd")), str(self.ws)], capture_output=True, text=True, timeout=60)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("already contains other files", r.stdout + r.stderr)
        self.assertEqual([p for p in self.ws.rglob("*") if p.is_file()], [f])

    def test_a_manipulated_record_cannot_reach_other_folders(self):
        self.studio()
        film, outside = self.put("projects/film/index.html"), self.ws.parent / "outside.txt"
        outside.write_text("x")
        rec = self.ws / locks.RECORDS / "owned" / "node.json"
        d = json.loads(rec.read_text())
        d["files"].update({"projects/film/index.html": ownership._entry(film), "../outside.txt": ownership._entry(outside)})
        rec.write_text(json.dumps(d))
        self.uninstall(everything=True)
        self.assertTrue(film.exists() and outside.exists())
        plan = ownership.Plan(self.ws)
        plan.remove = {f: (1, ownership.sha256(f)) for f in (film, self.ws / ".." / "outside.txt", outside)}
        self.assertEqual(len(ownership.execute(plan)), 3)
        self.assertTrue(film.exists() and outside.exists())

    def link(self, at: Path, to: Path):
        if os.name == "nt":  # junctions need no administrator rights
            subprocess.run(["cmd", "/d", "/c", "mklink", "/J", str(at), str(to)], check=True, capture_output=True)
        else:
            at.symlink_to(to, target_is_directory=True)

    def test_links_are_never_followed(self):
        self.studio()
        other = self.ws.parent / "other disk"
        (other / "blender").mkdir(parents=True)
        for n in ("photo.jpg", "blender/blender.exe"):
            (other / n).write_text("installed tools/blender/blender.exe")
        self.link(self.ws / "tools" / "node" / "linked", other)
        self.link(self.ws / "cache", other)
        out = self.uninstall(everything=True)
        self.assertEqual(sorted(p.name for p in other.rglob("*") if p.is_file()), ["blender.exe", "photo.jpg"])
        self.assertIn("does not follow", out)
        self.assertTrue((self.ws / "tools/node/linked").exists())

    def test_a_whole_tools_folder_behind_a_link_stays(self):
        self.studio()
        other = self.ws.parent / "real tools"
        os.replace(self.ws / "tools", other)
        self.link(self.ws / "tools", other)
        self.uninstall(everything=True)
        self.assertTrue((other / "node" / "node.exe").exists())

    def test_nothing_goes_without_a_yes(self):
        self.studio()
        before = self.files()
        with mock.patch("sys.stdin") as i:
            i.isatty.return_value = False
            self.assertIn("[refused]", self.uninstall(everything=True, yes=False))
        out = self.uninstall(everything=True, dry_run=True)
        self.assertIn("tools/node", out)
        self.assertIn("Dry run", out)
        self.assertEqual({f for f in before if not (self.ws / f).exists()}, set())


class Busy(Workspace):
    def child(self, code):
        p = subprocess.Popen([sys.executable, "-c", code], cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.assertEqual(p.stdout.readline().strip(), "ready")
        return p

    def end(self, p):
        p.communicate("\n", timeout=20)

    def refused_while(self, code, word):
        self.studio()
        p = self.child(code)
        try:
            out = self.uninstall(everything=True)
            self.assertIn(word, out)
            self.assertIn("[refused]", out)
            self.assertTrue((self.ws / "tools/node/node.exe").exists())
        finally:
            self.end(p)
        self.uninstall(everything=True)
        self.assertFalse((self.ws / "tools/node/node.exe").exists())

    def test_running_studio_command(self):
        self.refused_while(f"from core import locks; from pathlib import Path; locks.working(Path({str(self.ws)!r}), 'render'); print('ready', flush=True); input()",
                           "studio render")

    def test_running_setup(self):
        self.refused_while(f"from core import locks; from pathlib import Path; f = locks.try_lock(Path({str(self.ws / '.setup.lock')!r})); print('ready', flush=True); input()",
                           "another studio setup")

    def test_running_production_step(self):
        self.studio()
        p = self.child("print('ready', flush=True); input()")
        try:
            self.put("projects/film/production/manifest.json", json.dumps({"running": {"step": "final", "pid": p.pid}}))
            self.assertIn("the step final of the project film", self.uninstall("node"))
            self.assertTrue((self.ws / "tools/node/node.exe").exists())
        finally:
            self.end(p)

    def test_no_work_starts_during_an_uninstall(self):
        ownership.claim(self.ws)
        gate = locks.try_lock(self.ws / locks.RECORDS / "uninstall.lock")
        p = subprocess.run([sys.executable, str(ROOT / "core" / "main.py"), "hf", "--version"], capture_output=True, text=True,
                           env={**os.environ, "AI_STUDIO_WORKSPACE": str(self.ws)})
        gate.close()
        self.assertIn("uninstall is running", p.stderr)


class OldInstallations(Workspace):
    def old(self):
        """A workspace from before the marker and the records."""
        for f in ("tools/node/node.exe", "envs/base/pyvenv.cfg"):
            self.put(f)
        setup._record("node", catalog.components()["node"])

    def test_nothing_unproven_is_deleted_by_default(self):
        self.old()
        out = self.uninstall(everything=True)
        self.assertTrue((self.ws / "tools/node/node.exe").exists())
        self.assertIn("--legacy", out)
        self.assertIn("node", tools.load_state()["components"])

    def test_legacy_moves_and_never_deletes(self):
        self.old()
        self.put("tools/node/mine.js", "mine")
        before = self.uninstall("node", legacy=True, dry_run=True)
        self.assertIn("deletes nothing", before)
        self.assertTrue((self.ws / "tools/node/mine.js").exists())
        self.uninstall("node", legacy=True)
        self.assertFalse((self.ws / "tools/node").exists())
        self.assertEqual({p.name for p in (self.ws / "kept").rglob("*") if p.is_file()}, {"node.exe", "mine.js"})
        self.assertNotIn("node", tools.load_state()["components"])


class Dependents(Workspace):
    def test_warns_about_components_that_stop_working(self):
        self.studio()
        self.assertIn("hyperframes will stop working without node", self.uninstall("node", dry_run=True))
        self.assertNotIn("will stop working", self.uninstall("node", "hyperframes", dry_run=True))


if __name__ == "__main__":
    unittest.main()
