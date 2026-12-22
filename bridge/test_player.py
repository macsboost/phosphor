"""PFP1 storage and power-up behavior using temporary files and a fake UART."""
import asyncio
import binascii
import json
import os
import struct
import tempfile
import unittest
from unittest.mock import patch

import player


def packet(delay=10, data=b"HELLO"):
    return struct.pack("<HH", delay, len(data)) + data


def scene(scene_id):
    return struct.pack("<HHB", 0, player.MARK, scene_id)


def clock(scene_id, duration):
    return struct.pack("<HHB", duration, player.CLOCK, scene_id)


def playlist(data=None, **updates):
    config = dict(v=1, baud=19200, format="8N1", timezone=-300, queue=[24],
                  output=dict(family="iee", profile="A", geometry="20x2", rowOrder="normal"),
                  prefs=dict(dim=True, light=8, night=2, rate=30), settings={"24": {"limit": 6}})
    config.update(updates)
    header = json.dumps(config).encode()
    return b"PFP1" + struct.pack("<I", len(header)) + header + (
        data if data is not None else scene(24) + packet())


def upload(engine, raw, stride=512):
    engine.begin(len(raw), binascii.crc32(raw))
    for i in range(0, len(raw), stride):
        assert engine.append(raw[i:i + stride]) == min(i + stride, len(raw))
    return engine.finish()


class FakeBoard:
    def __init__(self):
        self.writes = []
        self.ready = asyncio.Event()
        self.uart = None

    def open_uart(self, baud, fmt):
        assert self.uart is None
        self.uart = (baud, fmt)

    async def write(self, data):
        assert self.uart is not None
        self.writes.append(bytes(data))
        self.ready.set()

    def close_uart(self):
        self.uart = None


class Tests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)
        self.board = FakeBoard()
        self.engine = player.Player(self.board)
        await self.engine.pause()
        self.original = playlist()
        self.assertEqual(upload(self.engine, self.original, 1), len(self.original))

    async def start(self):
        self.engine = player.Player(self.board)
        with patch.object(player, "STARTUP_MS", 1):
            self.runner = asyncio.create_task(self.engine.run())
            await asyncio.sleep(0)
        self.addAsyncCleanup(self.stop)

    async def stop(self):
        self.runner.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await self.runner

    async def test_replace_and_clear(self):
        for stride in (1, 2, 3, 4, 5, 197, 512):
            raw = playlist(scene(2) + packet(65535, bytes(range(256)) * 2) + packet(1, b"") + clock(56, 50))
            upload(self.engine, raw, stride)
            self.assertEqual(self.engine.size(), len(raw))
            self.assertEqual(self.engine.header(), raw[8:8 + struct.unpack_from("<I", raw, 4)[0]])
            self.assertEqual(self.engine.config()["settings"]["24"]["limit"], 6)
        self.engine.clear()
        self.assertEqual(self.engine.size(), 0)
        self.assertIsNone(self.engine.header())

    async def test_bad_upload_keeps_old_show(self):
        for bad in (self.original[:-1], b"X" + self.original[1:], playlist(packet(0)),
                    playlist(scene(99)), playlist(clock(42, 1)), playlist(packet(10, b"x" * 513)),
                    playlist(baud=1), playlist(queue=[]), playlist(format="8N9"), playlist(data=b""),
                    playlist(extra="x" * 32768)):
            with self.assertRaises(ValueError):
                upload(self.engine, bad)
        self.engine.begin(len(self.original), 0)
        self.engine.append(self.original)
        with self.assertRaisesRegex(ValueError, "CRC"):
            self.engine.finish()
        with patch.object(os, "rename", side_effect=OSError("power loss")):
            with self.assertRaises(OSError):
                upload(self.engine, playlist(baud=9600))
        self.assertEqual(self.engine.config()["baud"], 19200)
        self.assertFalse(os.path.exists(player.PART))

    async def test_shark_and_goldfish_playlist(self):
        frames = scene(61) + packet(5, b"SHARK") + scene(62) + packet(60000, b"GOLDFISH")
        settings = {"61": {"depth": 90, "limit": 3}, "62": {"depth": 125, "limit": 7}}
        show = playlist(frames, queue=[61, 62], settings=settings, prefs={"light": 8})
        upload(self.engine, show, stride=1)
        for invalid in (57, 72):
            with self.assertRaisesRegex(ValueError, "scene list"):
                upload(self.engine, playlist(frames, queue=[61, invalid]))
            with self.assertRaisesRegex(ValueError, "scene marker"):
                upload(self.engine, playlist(scene(invalid) + packet(), queue=[62]))
        await self.start()
        for _ in range(100):
            if b"GOLDFISH" in self.board.writes:
                break
            await asyncio.sleep(0.01)
        self.assertEqual(self.engine.config()["queue"], [61, 62])
        self.assertEqual(self.engine.config()["settings"], settings)
        self.assertEqual(self.board.writes, [bytes([25, 48, 255, 5]), b"SHARK",
                                             bytes([25, 48, 255, 1]), b"GOLDFISH"])

    async def test_two_row_scenes_on_cold_boot(self):
        ids = list(range(63, 72))
        settings = {str(i): dict(depth=(i - 63) * 20, tempo=i + 25, length=5, limit=i % 8 + 1)
                    for i in ids}
        frames = b"".join(scene(i) + packet(60000 if i == 71 else 5, bytes([i])) for i in ids)
        upload(self.engine, playlist(frames, queue=ids, settings=settings, prefs={"light": 8}), stride=1)
        await self.start()
        for _ in range(100):
            if bytes([71]) in self.board.writes:
                break
            await asyncio.sleep(0.01)
        self.assertEqual(self.engine.error, "")
        self.assertEqual(self.engine.config()["queue"], ids)
        self.assertEqual(self.engine.config()["settings"], settings)
        self.assertEqual(self.board.writes[1::2], [bytes([i]) for i in ids])
        self.assertEqual(self.board.writes[::2], [bytes([25, 48, 255, 7 - i % 8]) for i in ids])

    async def test_show_local_pack_markers(self):
        ids = [128, 71, 129, 130, 131, 132, 133, 255]
        frames = b"".join(scene(i) + packet(60000 if i == 255 else 3, bytes([i])) for i in ids)
        packs = {str(i): dict(id="macsboost.demo-" + str(i), version="1.0.0", digest="ab" * 32)
                 for i in ids if i >= 128}
        settings = {str(i): dict(depth=n, limit=n + 1) for n, i in enumerate(ids)}
        raw = playlist(frames, queue=ids, packs=packs, settings=settings, prefs={"light": 8},
                       independentClips=True)
        for stride in (512, 17, 1):
            upload(self.engine, raw, stride)
        await self.start()
        for _ in range(100):
            if bytes([255]) in self.board.writes:
                break
            await asyncio.sleep(0.01)
        self.assertEqual(self.engine.error, "")
        self.assertEqual(self.engine.config()["packs"], packs)
        self.assertEqual(self.engine.config()["settings"], settings)
        self.assertEqual(self.board.writes[1::2], [bytes([i]) for i in ids])
        self.assertEqual(self.board.writes[::2], [bytes([25, 48, 255, 7 - i]) for i in range(8)])

    async def test_pack_declaration_errors_preserve_active_show(self):
        pack = dict(id="macsboost.demo", version="1.0.0", digest="ab" * 32)
        table = {"128": pack}
        for key, bad in (("128", None), ("0128", pack), ("127", pack), ("256", pack),
                         ("128", dict(pack, id="")), ("128", dict(pack, version=1)),
                         ("128", dict(pack, digest="zz" * 32)), ("128", dict(pack, digest=None))):
            with self.assertRaisesRegex(ValueError, "pack"):
                upload(self.engine, playlist(packs={key: bad}), 1)
        for bad in (playlist(scene(128) + packet(), queue=[128]),
                    playlist(scene(128) + packet(), queue=[24], packs=table),
                    playlist(scene(129) + packet(), queue=[128], packs=table),
                    playlist(scene(128) + packet(), queue=[128, 255], packs=table),
                    playlist(clock(128, 300) + packet(), queue=[128], packs=table),
                    playlist(scene(127) + packet(), queue=[128], packs=table)):
            with self.assertRaises(ValueError):
                upload(self.engine, bad, stride=1)
            self.assertFalse(os.path.exists(player.PART))
            with open(player.FILE, "rb") as f:
                self.assertEqual(f.read()[:-4], self.original)

    async def test_interrupted_and_capacity(self):
        self.engine.begin(600, 0)
        self.engine.append(self.original)
        self.engine.upload.close()  # simulate reset midway through the transfer
        engine = player.Player(self.board)
        self.assertFalse(os.path.exists(player.PART))
        self.assertEqual(engine.size(), len(self.original))
        with patch.object(os, "statvfs", return_value=(4096, 4096, 512, 20, 20)):
            await engine.pause()
            self.assertEqual(engine.capacity(), 4 * 4096 - 4)
            with self.assertRaises(ValueError):
                engine.begin(4 * 4096, 0)
        with self.assertRaisesRegex(ValueError, "pause"):
            player.Player(self.board).begin(600, 0)

    async def test_boot_and_live_handoff(self):
        upload(self.engine, playlist(scene(24) + packet(60000)))
        with patch.object(player.clockface, "local_time", return_value=(12, 5, 0, 0)):
            await self.start()
            await asyncio.wait_for(self.board.ready.wait(), 1)
            self.assertEqual(self.board.uart, (19200, "8N1"))
            await asyncio.wait_for(self.engine.pause(), 0.5)
            self.assertIsNone(self.board.uart)
            self.assertEqual(self.board.writes, [bytes([25, 48, 255, 2]), b"HELLO"])
            self.board.ready.clear()
            self.engine.resume()
            await asyncio.wait_for(self.board.ready.wait(), 1)
            self.assertEqual(self.board.writes[-1], b"HELLO")
            self.assertEqual(self.engine.error, "")

    async def test_native_feeds_and_wifi_restore(self):
        import status
        import feeds
        from test_feeds import config, WX, RSS

        async def fetch(host, path, consume):
            consume(WX if host == "api.open-meteo.com" else RSS)

        board = self.board
        board.ip = lambda: "192.168.1.42"
        board.ssid = "DeskWiFi"
        wifi = status.Status(board)
        net = feeds.Feeds(board, fetch)
        prefs = config(wifiBoot=True, wifiButton=True)["prefs"]

        def feed(i):
            return struct.pack("<HHB", 1, player.FEED, i)

        with self.assertRaises(ValueError):
            upload(self.engine, playlist(feed(24)))
        show = playlist(scene(9) + feed(9) + scene(10) + feed(10) +
                        scene(24) + packet(10, b"FRAME") + packet(10, b"DELTA"),
                        prefs=prefs, queue=[9, 10, 24], independentClips=True, deviceFeeds=True)
        upload(self.engine, show, 3)
        cold = player.Player(board, net, wifi)
        net.configure(cold.config())
        await net._poll()
        now = 0

        async def advance(ms):
            nonlocal now
            now += ms

        async def write(data):
            board.writes.append(bytes(data))
            if data == b"FRAME" and board.writes.count(b"FRAME") == 1:
                for t in range(200):
                    wifi._button(50 <= t < 145, t)
                self.assertTrue(wifi.pending)
            if data == b"DELTA":
                cold.paused = True

        with patch.object(status, "ticks_ms", lambda: now), patch.object(player, "ticks_ms", lambda: now), \
             patch.object(player, "sleep_ms", advance), patch.object(status, "sleep_ms", advance), \
             patch.object(board, "write", write):
            await cold._play(cold.size())
        stream = b"".join(board.writes)
        self.assertEqual(stream.count(b"WIFI CONNECTED"), 2)
        self.assertIn(b"DeskWiFi", stream)
        self.assertIn(b"ROCK HILL SC -2F", stream)
        self.assertIn(b"BBC US", stream)
        self.assertEqual(board.writes.count(b"FRAME"), 2)
        self.assertEqual(board.writes.count(b"DELTA"), 1)
        self.assertEqual(cold.item, {9: 1, 10: 1})
        cold.clear()
        self.assertFalse(net.targets)
        self.assertFalse(wifi.enabled)

    async def test_night_and_clock(self):
        upload(self.engine, playlist(scene(5) + clock(5, 60) + scene(56) + clock(56, 60) + packet(200)))
        with patch.object(player.clockface, "local_time", return_value=(22, 0, 0, 0)):
            await self.start()
            for _ in range(100):
                if b"HELLO" in self.board.writes:
                    break
                await asyncio.sleep(0.01)
            self.assertEqual(self.engine.error, "")
            self.assertEqual(self.board.writes[0], bytes([25, 48, 255, 6]))
            self.assertIn(b"HELLO", self.board.writes)
            self.assertGreaterEqual(len(self.board.writes), 4)

    async def test_corruption_never_reaches_uart(self):
        with open(player.FILE, "r+b") as f:
            f.seek(17)
            f.write(b"XX")
        await self.start()
        await asyncio.sleep(0.06)
        self.assertIn("CRC", self.engine.error)
        self.assertFalse(self.board.writes)
        self.assertIsNone(self.board.uart)


if __name__ == "__main__":
    unittest.main()
