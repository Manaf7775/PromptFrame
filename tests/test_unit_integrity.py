"""Is a file still the file? Fingerprints of folders, and films that were exchanged, damaged or removed after the studio made them."""
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from core import main, media, pipeline, quality, review
from core import manifest as mf
from core.tools import StudioError
import test_unit_director as base


class Folders(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.top = Path(tmp.name)
        self.dir = self.top / "one" / "assets"
        self.put("a/test.png", b"picture")
        self.put("deep/er/still/x.txt", b"text")

    def put(self, rel, data):
        f = self.dir / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data)
        return f

    def changes(self, act):
        before = mf.digest(self.dir)
        act()
        self.assertNotEqual(before, mf.digest(self.dir))

    def test_a_move_a_new_name_and_a_new_content_count(self):
        (self.dir / "b").mkdir()
        self.changes(lambda: (self.dir / "a/test.png").rename(self.dir / "b/test.png"))
        self.changes(lambda: (self.dir / "b/test.png").rename(self.dir / "b/other.png"))
        self.changes(lambda: self.put("b/other.png", b"PICTURE"))
        self.changes(lambda: shutil.move(self.dir / "deep/er", self.dir / "er"))
        self.changes(lambda: (self.dir / "b/other.png").unlink())

    def test_equal_names_in_two_folders_are_two_files(self):
        self.put("b/test.png", b"second")
        first = mf.digest(self.dir)
        self.put("a/test.png", b"second")
        self.put("b/test.png", b"picture")  # the two changed places
        self.assertNotEqual(first, mf.digest(self.dir))

    def test_the_same_project_elsewhere_is_the_same(self):
        shutil.copytree(self.top / "one", self.top / "Ordner mit Größe" / "two")
        self.assertEqual(mf.digest(self.dir), mf.digest(self.top / "Ordner mit Größe" / "two" / "assets"))
        for f in self.dir.rglob("*"):
            os.utime(f, (1, 1))
        self.assertEqual(mf.digest(self.dir), mf.digest(self.top / "Ordner mit Größe" / "two" / "assets"))
        self.assertEqual([r[0] for r in mf.tree(self.dir)], ["a/test.png", "deep/er/still/x.txt"])

    def test_borders_between_names_and_contents_are_clear(self):
        def two(**files):
            d = self.top / f"d{len(list(self.top.iterdir()))}"
            d.mkdir()
            for k, v in files.items():
                (d / k).write_bytes(v)
            return mf.digest(d)
        self.assertEqual(len({two(a=b"bc"), two(ab=b"c"), two(a=b"", bc=b""), two(a=b"b", c=b""), two()}), 5)
        x, y = self.put("x", b"1"), self.put("y", b"2")
        self.assertNotEqual(mf.digest(x, y), mf.digest([str(x), str(y)]))
        self.assertNotEqual(mf.digest("a", "b"), mf.digest("ab"))

    def test_a_missing_file_is_not_an_empty_one(self):
        f = self.put("m", b"")
        empty = mf.digest(f)
        f.unlink()
        self.assertNotEqual(empty, mf.digest(f))

    def test_links_count_as_what_they_lead_to_and_never_hang(self):
        out = self.top / "outside"
        out.mkdir()
        (out / "v.txt").write_bytes(b"1")
        for name, target in (("in", out), ("round", self.dir)):
            if os.name == "nt":
                subprocess.run(["cmd", "/c", "mklink", "/J", str(self.dir / name), str(target)], capture_output=True, check=True)
            else:
                (self.dir / name).symlink_to(target, target_is_directory=True)
        rows = dict(mf.tree(self.dir))
        self.assertIn("in/v.txt", rows)
        self.assertEqual(rows["round"], "loop")
        self.changes(lambda: (out / "v.txt").write_bytes(b"2"))
        (out / "v.txt").unlink()
        out.rmdir()
        self.assertNotIn("in/v.txt", dict(mf.tree(self.dir)))
        for name in ("in", "round"):  # the links only, before the temporary folder is cleared
            (os.rmdir if os.name == "nt" else os.unlink)(self.dir / name)

    def test_a_review_notices_a_moved_picture(self):
        proj = self.top / "one"
        (proj / "compositions").mkdir()
        (proj / "index.html").write_text("<html></html>", encoding="utf-8")
        before = (pipeline._inputs(proj), review._parts(proj)[1])
        (self.dir / "b").mkdir()
        (self.dir / "a/test.png").rename(self.dir / "b/test.png")
        after = (pipeline._inputs(proj), review._parts(proj)[1])
        self.assertTrue(before[0] != after[0] and before[1] != after[1])


class Films(base.Production):
    """The whole way of a story, then somebody touches its files. The stand-in films are small, the rules are the real ones."""
    for _n in [n for n in dir(base.Production) if n.startswith("test_")]:
        locals()[_n] = None  # only the fixture is borrowed
    del _n

    def setUp(self):
        super().setUp()
        self.to_preview()
        self.look(preview=True)
        self.done("review")
        self.final = pipeline.produce(self.proj)
        self.look(preview=False)
        self.done("qa", "licences", "delivered")
        self.draft = self.ws / "previews" / "film_preview.mp4"
        self.assertEqual(self.next()["stage"], "finished")

    def stage(self, s):
        return mf.load(self.proj)["stages"][s]["status"]

    def test_an_exchanged_export_is_never_called_finished(self):
        good = self.final.read_bytes()
        for name, act in (("another film", lambda: self.final.write_bytes(b"another film")), ("cut short", lambda: self.final.write_bytes(good[:-2])), ("one byte", lambda: self.final.write_bytes(good[:-1] + b"X")), ("gone", self.final.unlink)):
            with self.subTest(name):
                act()
                self.assertIsNone(review.final_file(self.proj))
                self.assertIn(review.delivery(self.proj)["label"], ("Blocked", "Draft"))
                j = self.next()
                self.assertEqual(j["stage"], "final")
                self.assertIn(self.final.name, " ".join(j["problems"]))
                self.assertEqual({self.stage(s) for s in ("final", "validate", "qa", "delivered")}, {"pending"})
                self.assertEqual(self.stage("review"), "done")  # the preview was not touched
                self.assertTrue(review.problems(self.proj, "final"))
                with self.assertRaises(StudioError):
                    self.done("delivered")
                review.write_report(self.proj, quality.findings(self.proj))
                rec = json.loads((self.proj / "production" / "delivery.json").read_text(encoding="utf-8"))
                self.assertEqual((rec["delivered"], rec["export"]), (False, None))
                self.final.write_bytes(good)  # the recorded file is back: nothing is drawn, but the decisions are made again
                n = len(self.renders)
                self.assertEqual(pipeline.produce(self.proj), self.final)
                self.assertEqual(len(self.renders), n)
                self.assertEqual(self.next()["stage"], "qa")
                self.done("qa", "delivered")

    def test_a_changed_export_stays_and_the_new_one_gets_its_own_name(self):
        self.final.write_bytes(b"the user cut this film")
        new = pipeline.produce(self.proj)
        self.assertEqual((new.name, self.final.read_bytes()), ("film_v2.mp4", b"the user cut this film"))
        self.assertEqual(review.final_file(self.proj), new)
        self.assertEqual(self.next()["stage"], "qa")
        self.look(preview=False)
        self.done("qa", "delivered")
        self.assertEqual(self.next()["film"], str(new))
        new.write_bytes(b"cut again")
        pipeline.render(self.proj, overwrite=True)  # asked for, and still nothing is lost
        self.assertEqual({f.read_bytes() for f in (self.ws / "exports").glob("*")} & {b"cut again", b"the user cut this film"}, {b"cut again", b"the user cut this film"})

    def test_another_name_copies_only_the_recorded_film(self):
        n = len(self.renders)
        copy = pipeline.render(self.proj, "for-friends")
        self.assertEqual((len(self.renders), copy.read_bytes()), (n, self.final.read_bytes()))
        copy.write_bytes(b"something else")
        third = pipeline.render(self.proj, "for-work")
        self.assertEqual(len(self.renders), n + 1)
        self.assertNotEqual(third.read_bytes(), b"something else")

    def test_an_exchanged_preview_loses_its_approval_and_is_kept(self):
        good = self.draft.read_bytes()
        self.draft.write_bytes(b"x")
        self.assertEqual((self.next()["stage"], self.stage("preview")), ("preview", "pending"))
        self.draft.write_bytes(good)
        self.preview()
        self.assertEqual((self.next()["stage"], self.stage("preview"), self.draft.read_bytes()), ("review", "done", good))
        self.done("review")
        self.draft.write_bytes(self.final.read_bytes())
        j = self.next()
        self.assertEqual((j["stage"], self.stage("review"), self.stage("delivered")), ("preview", "pending", "pending"))
        self.assertIn("film_preview.mp4", j["problems"][0])
        self.assertTrue(review.preview_accepted(self.proj))
        self.preview()
        self.assertEqual((self.ws / "previews" / "film_preview_kept.mp4").read_bytes(), self.final.read_bytes())
        self.assertEqual(self.next()["stage"], "review")

    def test_a_project_without_checksums_is_checked_again_and_loses_nothing(self):
        m = mf.load(self.proj)
        m.pop("fingerprints")
        for b in m["build"].values():
            b.pop("sha256", None)
        mf.save(self.proj, m)
        kept = {f: f.read_bytes() for f in (self.final, self.draft)}
        out = io.StringIO()
        with redirect_stdout(out):
            j = self.next()
        self.assertIn("earlier version", out.getvalue())
        self.assertEqual(j["stage"], "preview")
        self.assertIn("no checksum", j["problems"][0])
        self.preview()
        self.assertEqual(self.final.read_bytes(), kept[self.final])
        self.assertEqual((self.ws / "previews" / "film_preview_kept.mp4").read_bytes(), kept[self.draft])
        out = io.StringIO()
        with redirect_stdout(out):
            self.next()
        self.assertNotIn("earlier version", out.getvalue())  # said once

    def test_status_says_it(self):
        def status(name):
            out = io.StringIO()
            with redirect_stdout(out), base.mock.patch.object(main, "PROJECTS", self.ws / "projects"):
                main.cmd_status(type("A", (), {"project": name})(), None)
            return out.getvalue()
        self.assertIn("next: delivered", status(None))
        self.assertIn("State: Creator reviewed", status("film"))
        self.final.write_bytes(b"another film")
        self.assertIn("not finished any more", status(None))
        text = status("film")
        self.assertIn("State: Blocked", text)
        self.assertRegex(text, r"delivered +pending")

    def test_nothing_is_measured_or_drawn_again_when_nothing_changed(self):
        n = len(self.renders)
        with base.mock.patch.object(media, "fingerprint", side_effect=media.fingerprint) as f:
            pipeline.produce(self.proj)
        self.assertEqual(len(self.renders), n)
        self.assertLess(f.call_count, 60)
