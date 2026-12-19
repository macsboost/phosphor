"""Exercise the actual wireless package, boot markers and Wi-Fi storage guard."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

import ota
import phosphor
import player
import slots
from test_player import playlist, upload, scene, packet

FIRMWARE = Path(__file__).resolve().parents[1] / "firmware"
MANIFEST = json.loads((FIRMWARE / "update.json").read_bytes())
PAYLOAD = (FIRMWARE / "phosphor.pfw").read_bytes()


class Tests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(directory.name)
        paths = patch.object(sys, "path", sys.path.copy())
        paths.start()
        self.addCleanup(paths.stop)
        slot = patch.object(slots, "running", "a")
        slot.start()
        self.addCleanup(slot.stop)
        trial = patch.object(slots, "trial", False)
        trial.start()
        self.addCleanup(trial.stop)
        Path("a").mkdir()
        Path("a/version").write_text("1.2.99")
        self.board = SimpleNamespace(chip="ESP32-S3", ip=lambda: "192.168.1.10", restart=Mock())
        self.player = player.Player(self.board)
        await self.player.pause()
        upload(self.player, playlist(scene(58) + packet() + scene(60) + packet(), queue=[58, 60],
                                    settings={"58": {"depth": 88}, "24": {"word": "HOUSE", "second": "BOAT"}}))
        self.saved = Path(player.FILE).read_bytes()
        self.player.resume()
        self.meta = dict(MANIFEST)
        self.body = PAYLOAD
        self.target = self.meta["version"]
        self.updater = ota.Update(self.board, self.fetch)

    async def asyncTearDown(self):
        self.assertEqual(Path(player.FILE).read_bytes(), self.saved)

    async def fetch(self, host, path, consume):
        self.assertEqual(host, "macsboost.github.io")
        if path == "/phosphor/firmware/update.json":
            data = json.dumps(self.meta).encode()
        else:
            self.assertEqual(path, "/phosphor/firmware/phosphor.pfw?v=" + self.target)
            data = self.body
        for i in range(min(22, len(data))):
            consume(data[i:i+1])
        for i in range(22, len(data), 509):
            consume(data[i:i+509])

    async def stage(self):
        self.assertTrue((await self.updater.check())["available"])
        return await self.updater.stage(self.target)

    async def test_release_and_rollback(self):
        for chip in ("ESP32-C3", "ESP32-S3"):
            self.assertEqual(ota.validate(MANIFEST, chip)["bytes"], len(PAYLOAD))
        self.assertEqual(await self.stage(), "b")
        self.assertEqual(set(os.listdir("b")), set(ota.FILES))
        self.assertEqual(slots.version(), "1.2.99")
        slots.select()  # A complete download alone cannot select the candidate.
        self.assertEqual(slots.running, "a")
        slots.arm("b")
        slots.select()
        self.assertTrue(slots.trial)
        self.assertEqual(slots.version(), self.target)
        with self.assertRaises(ValueError):
            ota.discard()
        slots.select()  # Simulate a power loss before the Wi-Fi check.
        self.assertEqual(slots.running, "a")
        self.assertFalse(slots.trial)
        slots.arm(await self.stage())
        slots.select()
        self.player.active = self.player.checked = True
        with patch.object(phosphor.asyncio, "sleep", AsyncMock()):
            await phosphor.startup(self.board, self.player)
        self.board.restart.assert_not_called()
        slots.select()
        self.assertEqual(slots.running, "b")
        self.assertFalse(slots.trial)
        self.assertFalse(Path("a").exists())
        self.assertFalse((await self.updater.check())["available"])
        self.assertEqual(self.player.config()["settings"]["24"]["second"], "BOAT")
        self.assertEqual(ota._inactive(), "a")

    async def test_no_network_or_unhealthy_player(self):
        for disconnected in (True, False):
            slots.arm(await self.stage())
            slots.select()
            self.board.ip = lambda: "" if disconnected else "192.168.1.10"
            self.player.error = "" if disconnected else "bad CRC"
            with patch.object(phosphor.asyncio, "sleep", AsyncMock()):
                await phosphor.startup(self.board, self.player)
            self.board.restart.assert_called_once()
            self.board.restart.reset_mock()
            slots.select()
            self.assertEqual(slots.running, "a")

    async def test_bad_manifest_and_unrequested_versions(self):
        for entry in (dict(chips=["ESP32-C3"]), dict(product="other"), dict(playlist="PFP2"),
                      dict(bytes=ota.LIMIT+1), dict(version="1.2.x"), dict(version="01.2.3"),
                      dict(sha256="xyz"), dict(notes="." * 1024)):
            self.meta = dict(MANIFEST, **entry)
            with self.assertRaises(ValueError):
                await self.updater.check()
        self.meta = dict(MANIFEST, version="1.2.9")
        self.assertFalse((await self.updater.check())["available"])
        self.meta = MANIFEST
        await self.updater.check()
        with self.assertRaises(ValueError):
            await self.updater.stage("1.2.9")
        self.assertFalse(Path("b").exists())

    async def test_incomplete_or_corrupt_download(self):
        for data in (PAYLOAD[:32001], b"oops" + PAYLOAD[4:], PAYLOAD+b"!", PAYLOAD[:-2]+b"xx"):
            self.body = data
            with self.assertRaises(ValueError):
                await self.stage()
            self.assertFalse(Path("pending").exists())
            self.assertFalse(Path("b").exists())
            self.assertEqual(slots.version(), "1.2.99")

    async def test_disk_corruption_and_version_mismatch(self):
        rx = ota.Receiver(MANIFEST)
        rx.start()
        rx.feed(PAYLOAD)
        Path("b/ca1.bin").write_bytes(b"edited")
        with self.assertRaisesRegex(ValueError, "readback"):
            await rx.verify()
        self.target = "99.9.9"
        self.meta["version"] = self.target
        with self.assertRaisesRegex(ValueError, "version mismatch"):
            await self.stage()
        self.assertEqual(hashlib.sha256(self.body).hexdigest(), MANIFEST["sha256"])

    async def test_space_guard_and_unexpected_files(self):
        with patch.object(ota.os, "statvfs", return_value=(4096, 4096, 0, 0, 23)):
            with self.assertRaisesRegex(ValueError, "insufficient flash"):
                await self.stage()
        Path("b").mkdir()
        Path("b/custom").write_text("preserve")
        with self.assertRaisesRegex(ValueError, "unexpected files"):
            await self.stage()
        self.assertEqual(Path("b/custom").read_text(), "preserve")

    async def test_show_health_strict(self):
        with patch.object(player.os, "stat", side_effect=OSError(5)):
            with self.assertRaises(OSError):
                self.player.size(strict=True)
        with patch.object(player.os, "stat", return_value=(0,)*7):
            with self.assertRaises(ValueError):
                self.player.size(strict=True)

    async def test_nvs_initialization_only_on_first_boot(self):
        nvs = Mock()
        modules = dict(esp32=SimpleNamespace(NVS=lambda key: nvs), network=Mock())
        with patch.dict(sys.modules, modules), patch.object(os, "uname", return_value=SimpleNamespace(machine="ESP32C3")):
            nvs.get_blob.side_effect = OSError(5)
            with self.assertRaises(OSError):
                phosphor.Board()
            nvs.get_blob.side_effect = None
            nvs.get_blob.return_value = 2
            with self.assertRaises(ValueError):
                phosphor.Board()
            slots.trial = True
            nvs.get_blob.side_effect = OSError(-0x1102)
            with self.assertRaises(OSError):
                phosphor.Board()
            nvs.set_blob.assert_not_called()
            slots.trial = False
            self.assertEqual(len(phosphor.Board().token), 32)
            nvs.commit.assert_called_once()
