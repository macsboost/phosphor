"""Run with python portable/test_offline.py after assembling Phosphor.html."""
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from zipfile import ZipFile
import contextlib
import io
import json
import runpy
import unittest

ROOT = Path(__file__).resolve().parents[1]
BUILD = runpy.run_path(str(ROOT / "tools/build-offline.py"))
SERVE = runpy.run_path(str(ROOT / "portable/serve.py"))


class OfflineTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name).resolve()
        self.archive = self.folder / "release.zip"
        build = BUILD["main"]
        with contextlib.redirect_stdout(io.StringIO()):
            build(self.archive)
        with ZipFile(self.archive) as z:
            self.assertIsNone(z.testzip())
            z.extractall(self.folder)

    def test_layout_and_launcher_permissions(self):
        with ZipFile(self.archive) as z:
            self.assertEqual(z.read("Phosphor.html"), (ROOT / "Phosphor.html").read_bytes())
            self.assertEqual(sum(name.endswith(".vfdpack") for name in z.namelist()), 7)
            self.assertNotIn(b"\n", z.read("Start-Windows.cmd").replace(b"\r\n", b""))
            for name in ["Start-Linux.sh", "Start-macOS.command"]:
                self.assertTrue(z.getinfo(name).external_attr >> 16 & 0o100)
                self.assertTrue(z.read(name).startswith(b"#!/bin/sh\n"))
            self.assertFalse(any(name.startswith(("firmware/", "tools/", "bridge/")) for name in z.namelist()))

    def test_server(self):
        with ThreadingHTTPServer(("127.0.0.1", 0), SERVE["Controller"]) as server:
            server.routes = SERVE["resources"](self.folder)
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                def check(path, status, method="GET", headers=None):
                    client = HTTPConnection(*server.server_address, timeout=3)
                    try:
                        client.request(method, path, headers=headers or {})
                        result = client.getresponse()
                        self.assertEqual(result.status, status, path)
                        return result.read()
                    finally:
                        client.close()

                index = check("/", 200)
                self.assertEqual(index, (self.folder / "Phosphor.html").read_bytes())
                self.assertEqual(check("/Phosphor.html?local", 200), index)
                self.assertEqual(check("/", 200, "HEAD"), b"")
                catalog = json.loads(check("/packs/catalog.json", 200))
                for entry in catalog["packs"]:
                    self.assertEqual(check("/packs/" + entry["file"], 200),
                                     (self.folder / "packs" / entry["file"]).read_bytes())
                for path in ["/serve.py", "/packs/", "/packs/../serve.py", "/%2e%2e/", "/release.zip"]:
                    check(path, 404)
                check("/", 403, headers={"Host": "example.com"})
                check("/", 501, method="POST")
            finally:
                server.shutdown()
                thread.join()

    def test_invalid_catalog_path(self):
        catalog = self.folder / "packs/catalog.json"
        catalog.write_text('{"packs":[{"file":"../serve.py"}]}', encoding="utf-8")
        with self.assertRaises(ValueError):
            SERVE["resources"](self.folder)


if __name__ == "__main__":
    unittest.main()
