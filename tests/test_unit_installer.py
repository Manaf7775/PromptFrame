"""Installer logic: catalogue, verified and resumable downloads, unpacking. No internet access needed."""
import contextlib
import hashlib
import http.server
import io
import json
import os
import re
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from core.tools import StudioError
from installer import catalog, download, setup

GB = 2**30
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
        # A computer without a suitable card, such as a GitHub runner, gets "cpu". The answer has to follow from the cards that were found.
        self.assertEqual((hw["image_variant"], hw["image_note"]), hardware.image_backend(hw["gpus"], hw["ram_gb"]))
        self.assertIn(hw["image_variant"], ("amd", "nvidia", "intel", "cpu"))
        for g in hw["gpus"]:
            self.assertIn(g["vendor"], ("amd", "nvidia", "intel"))

    def found(self, *cards):
        """_gpus() with a made-up registry. A card is (name, bytes of memory); None stands for a value that is missing."""
        from installer import hardware

        class Key:
            def __init__(self, card=None):
                self.card = card

            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

        def open_key(at, sub):
            if cards == (None,):
                raise FileNotFoundError("no such key")
            return Key(cards[int(sub)]) if isinstance(at, Key) else Key()

        def enum(_, i):
            if i >= len(cards):
                raise OSError("no more data")
            return f"{i:04d}"

        def value(k, name):
            v = k.card[0 if name == "DriverDesc" else 1]
            if v is None:
                raise FileNotFoundError(name)
            return v, 0
        fake = mock.Mock(HKEY_LOCAL_MACHINE=0, OpenKey=open_key, EnumKey=enum, QueryValueEx=value)
        with mock.patch.dict(sys.modules, {"winreg": fake}):
            return hardware._gpus()

    def test_the_maker_is_recognised_by_the_name(self):
        for name, vendor in (("AMD Radeon RX 9070 XT", "amd"), ("NVIDIA GeForce RTX 4070", "nvidia"), ("Intel(R) Arc(TM) A770 Graphics", "intel")):
            self.assertEqual(self.found((name, 16 * GB)), [{"name": name, "vendor": vendor, "vram_gb": 16.0}])

    def test_unsupported_cards_are_left_out(self):
        self.assertEqual(self.found(("Microsoft Hyper-V Video", 0), ("Microsoft Basic Display Adapter", 16 * GB)), [])

    def test_missing_information_is_no_error(self):
        self.assertEqual(self.found(None), [])  # the registry key does not exist
        self.assertEqual(self.found(), [])  # it is empty
        self.assertEqual(self.found((None, 8 * GB)), [])  # a card without a name
        self.assertEqual(self.found(("NVIDIA GeForce RTX 4070", None)), [{"name": "NVIDIA GeForce RTX 4070", "vendor": "nvidia", "vram_gb": 0.0}])
        self.assertEqual(self.found(("NVIDIA GeForce RTX 4070", b"?"))[0]["vram_gb"], 0.0)

    def test_the_card_with_the_most_memory_comes_first(self):
        names = [g["name"] for g in self.found(("Intel(R) UHD Graphics", GB), ("NVIDIA GeForce RTX 4070", 12 * GB), ("Intel(R) UHD Graphics", GB))]
        self.assertEqual(names, ["NVIDIA GeForce RTX 4070", "Intel(R) UHD Graphics"])


class ImageBackend(unittest.TestCase):
    """Which ComfyUI build a computer gets. Everything here is made up, so the result is the same on every computer."""

    def backend(self, *cards, ram=32):
        from installer import hardware
        return hardware.image_backend([{"name": v, "vendor": v, "vram_gb": gb} for v, gb in cards], ram)[0]

    def test_each_maker_gets_its_own_build(self):
        for vendor in ("amd", "nvidia", "intel"):
            self.assertEqual(self.backend((vendor, 16.0)), vendor)

    def test_too_little_graphics_memory_means_cpu(self):
        for vendor, least in (("nvidia", 6.0), ("amd", 8.0), ("intel", 8.0)):
            self.assertEqual(self.backend((vendor, least)), vendor)
            self.assertEqual(self.backend((vendor, least - 0.1)), "cpu")
            self.assertEqual(self.backend((vendor, 0.0)), "cpu")  # the size could not be read

    def test_no_card_or_an_unknown_one_means_cpu(self):
        self.assertEqual(self.backend(), "cpu")
        self.assertEqual(self.backend(("other", 24.0)), "cpu")

    def test_a_small_card_does_not_hide_a_suitable_one(self):
        self.assertEqual(self.backend(("amd", 2.0), ("nvidia", 12.0)), "nvidia")

    def test_the_cpu_advice_names_the_memory_only_when_it_is_short(self):
        from installer import hardware
        self.assertIn("24 GB of RAM", hardware.image_backend([], 16)[1])
        self.assertNotIn("24 GB of RAM", hardware.image_backend([], 32)[1])

    def test_every_answer_leads_to_a_real_download(self):
        for v in ("amd", "nvidia", "intel"):
            c = catalog.resolve("comfyui", v)
            self.assertEqual(c["variant"], v)
            self.assertIn(f"_{v}.", c["url"])
        self.assertTrue(catalog.resolve("comfyui", "cpu")["url"])  # there is no CPU build: a normal one runs with --cpu

    def test_without_a_suitable_card_pictures_are_not_planned(self):
        from core import capabilities
        from installer import hardware
        variant, note = hardware.image_backend([], 32)
        hw = {"gpus": [], "image_variant": variant, "image_note": note}
        comps = {i: {"state": "installed"} for i in catalog.components()}
        caps = capabilities.inventory("en", hw, comps)["capabilities"]
        self.assertEqual(caps["images"]["state"], "unavailable")
        self.assertIn("no suitable GPU", caps["images"]["note"])
        self.assertEqual(capabilities.inventory("en", {**hw, "gpus": [{}], "image_variant": "amd"}, comps)["capabilities"]["images"]["state"], "installed")

    def test_comfyui_starts_on_the_processor_without_a_suitable_card(self):
        import argparse
        from core import main
        for variant, by_hand, cpu in (("cpu", False, True), ("amd", False, False), ("amd", True, True)):
            with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()), \
                    mock.patch.multiple(main, need=lambda _: "python.exe", LOGS=Path(d), TEMP=Path(d), _port_open=mock.Mock(side_effect=[False, True])), \
                    mock.patch("installer.hardware.detect", return_value={"image_variant": variant}), mock.patch.object(main.subprocess, "Popen") as start:
                start.return_value.pid = 1
                main.cmd_comfy(argparse.Namespace(action="start", cpu=by_hand), [])
            self.assertEqual("--cpu" in start.call_args[0][0], cpu)
