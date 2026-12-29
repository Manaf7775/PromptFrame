"""Installer logic: catalogue, verified and resumable downloads, unpacking. No internet access needed."""
import hashlib
import http.server
import json
import os
import re
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from core.tools import StudioError
from installer import catalog, download, setup

DATA = bytes(range(256)) * 4096  # 1 MiB


class Handler(http.server.BaseHTTPRequestHandler):
    ranges: list = []
    body = DATA

    def do_GET(self):  # noqa: N802
        start = 0
        m = re.match(r"bytes=(\d+)-", self.headers.get("Range", ""))
        if m:
            start = int(m.group(1))
            Handler.ranges.append(start)
        self.send_response(206 if m else 200)
        self.send_header("Content-Length", str(len(self.body) - start))
        if m:
            self.send_header("Content-Range", f"bytes {start}-{len(self.body) - 1}/{len(self.body)}")
        self.end_headers()
        self.wfile.write(self.body[start:])

    def log_message(self, *_):
        pass


class Downloads(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.srv.server_port}/file.bin"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dest = Path(self.tmp.name) / "a folder with spaces" / "file.bin"
        self.good = hashlib.sha256(DATA).hexdigest()
        Handler.ranges.clear()

    def tearDown(self):
        self.tmp.cleanup()

    def test_download_is_verified(self):
        download.fetch(self.url, self.dest, self.good, len(DATA))
        self.assertEqual(self.dest.read_bytes(), DATA)

    def test_interrupted_download_continues(self):
        self.dest.parent.mkdir(parents=True)
        self.dest.with_name("file.bin.part").write_bytes(DATA[:300_000])
        download.fetch(self.url, self.dest, self.good, len(DATA))
        self.assertEqual(Handler.ranges, [300_000])
        self.assertEqual(self.dest.read_bytes(), DATA)

    def test_damaged_part_is_replaced(self):
        self.dest.parent.mkdir(parents=True)
        self.dest.with_name("file.bin.part").write_bytes(b"x" * 300_000)
        with mock.patch("time.sleep"):
            download.fetch(self.url, self.dest, self.good, len(DATA))
        self.assertEqual(self.dest.read_bytes(), DATA)

    def test_wrong_checksum_is_refused(self):
        with mock.patch("time.sleep"), self.assertRaises(download.DownloadError) as e:
            download.fetch(self.url, self.dest, "0" * 64, len(DATA), attempts=1)
        self.assertIn("SHA-256 mismatch", str(e.exception))
        self.assertFalse(self.dest.exists())


class Catalogue(unittest.TestCase):
    def test_every_component_is_pinned_and_licensed(self):
        for i, c in catalog.components().items():
            for key in ("title", "version", "licence", "licence_url"):
                self.assertTrue(c.get(key), f"{i}: {key}")
            for v in c.get("variants", {"": ""}):
                r = catalog.resolve(i, v)
                self.assertGreater(r["installed_mb"], 0, f"{i} {v}: size on disk")
                for f in catalog.files_of(r):
                    self.assertTrue(f["url"].startswith("https://"), i)
                    self.assertRegex(f["sha256"], r"^[0-9a-f]{64}$", i)
                    self.assertGreater(f["size"], 0, i)
            self.assertNotIn("latest", json.dumps(c).lower().replace("latest_note", ""), f"{i}: unpinned")

    def test_profiles_include_each_other_and_requirements(self):
        m, s, f = (set(catalog.in_profile(p)) for p in catalog.PROFILES)
        self.assertTrue(m < s < f)
        for p in (m, s, f):
            self.assertEqual(p, set(catalog.with_requirements(p)))

    def test_minimal_is_small_and_needs_no_large_download(self):
        cs = [catalog.components()[i] for i in catalog.in_profile("minimal")]
        self.assertLess(sum(c["size"] for c in cs), 1.5e9)
        self.assertTrue(all(c["size"] < catalog.LARGE for c in cs))

    def test_licence_restricted_extension_is_optional(self):
        self.assertIsNone(catalog.components()["remotion"]["profile"])

    def test_every_download_names_a_licence(self):
        for i, c in catalog.components().items():
            self.assertTrue(c["licence"].strip() and c["licence_url"].startswith("https://"), i)
            self.assertNotRegex(c["licence"].lower(), "not clear|unknown|unclear|check before", i)


class Unpack(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ws = Path(self.tmp.name).resolve()
        self.patch = mock.patch.object(setup, "WORKSPACE", self.ws)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def zip(self, names):
        z = self.ws / "a.zip"
        with zipfile.ZipFile(z, "w") as f:
            for n in names:
                f.writestr(n, "x")
        return z

    def test_strips_the_top_folder(self):
        setup._unpack("t", {"dest": "tools/t", "check": "bin/t.exe", "strip": 1}, self.zip(["t-1.0/bin/t.exe"]))
        self.assertTrue((self.ws / "tools/t/bin/t.exe").exists())
        self.assertFalse((self.ws / "tools/t.unpacking").exists())

    def test_refuses_paths_outside_the_target(self):
        with self.assertRaises(StudioError):
            setup._unpack("t", {"dest": "tools/t", "check": "t.exe"}, self.zip(["../../evil.exe", "t.exe"]))
        self.assertFalse((self.ws / "evil.exe").exists())

    def test_incomplete_archive_is_not_installed(self):
        with self.assertRaises(StudioError):
            setup._unpack("t", {"dest": "tools/t", "check": "t.exe"}, self.zip(["other.txt"]))
        self.assertFalse((self.ws / "tools/t").exists())

    def test_never_deletes_outside_the_workspace(self):
        with self.assertRaises(StudioError):
            setup._rmtree(self.ws.parent)


class Consent(unittest.TestCase):
    def test_no_download_without_yes(self):
        with mock.patch("sys.stdin") as i:
            i.isatty.return_value = False
            with self.assertRaises(StudioError) as e:
                setup._confirm(["node"], "nvidia", False, False)
            self.assertEqual(e.exception.code, 2)

    def test_large_downloads_need_their_own_yes(self):
        with mock.patch("sys.stdin") as i:
            i.isatty.return_value = False
            with self.assertRaises(StudioError):
                setup._confirm(["sdxl"], "nvidia", True, False)
            setup._confirm(["sdxl"], "nvidia", True, True)


@unittest.skipUnless(os.name == "nt", "Windows only: reads the hardware through Windows interfaces (PowerShell, registry)")
class Hardware(unittest.TestCase):
    def test_detection_returns_sane_values(self):
        from installer import hardware
        hw = hardware.detect(Path.cwd())
        self.assertGreater(hw["ram_gb"], 1)
        self.assertGreater(hw["threads"], 0)
        self.assertIn(hw["image_variant"], ("amd", "nvidia", "intel"))
