"""Run the firmware's actual handlers with loopback sockets and a fake UART."""
import asyncio
import json
import unittest
from unittest.mock import AsyncMock, patch

import phosphor


class FakeBoard:
    token = "abcd" * 8

    def __init__(self):
        self.uart = None
        self.writes = []
        self.drained = asyncio.Event()

    def ip(self):
        return "127.0.0.1"

    def open_uart(self, baud, fmt):
        self.uart = (baud, fmt)

    def close_uart(self):
        self.uart = None

    async def write(self, message):
        self.writes.append(message)
        await self.drained.wait()


def masked(op, data):
    header = bytes((128 | op, 128 | min(126, len(data))))
    if len(data) >= 126:
        header += len(data).to_bytes(2, "big")
    mask = b"test"
    return header + mask + bytes(c ^ mask[i % 4] for i, c in enumerate(data))


async def packet(reader):
    kind, size = await asyncio.wait_for(reader.readexactly(2), 2)
    if size == 126:
        size = int.from_bytes(await reader.readexactly(2), "big")
    return kind & 15, await reader.readexactly(size)


class Tests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.board = FakeBoard()
        self.bridge = phosphor.Bridge(self.board)
        self.server = await asyncio.start_server(self.bridge.serve, "127.0.0.1", 0)
        self.addCleanup(self.server.close)

    async def connect(self, origin="http://127.0.0.1"):
        reader, writer = await asyncio.open_connection("127.0.0.1", self.server.sockets[0].getsockname()[1])
        self.addCleanup(writer.close)
        req = ("GET / HTTP/1.1\r\nHost: 127.0.0.1:81\r\n"
               "Upgrade: websocket\r\nConnection: keep-alive, Upgrade\r\n"
               "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\nSec-WebSocket-Version: 13\r\n")
        if origin:
            req += "Origin: " + origin + "\r\n"
        writer.write((req + "\r\n").encode())
        status = await reader.readuntil(b"\r\n\r\n")
        if origin == "https://unrelated.invalid":
            self.assertIn(b"403 Forbidden", status)
            return
        self.assertIn(b"101 Switching Protocols", status)
        self.assertIn(b"s3pPLMBiTxaQ9kYGzzhZRbK+xOo=", status)
        return reader, writer

    def hello(self, **fields):
        data = dict(v=1, token=self.board.token, baud=19200, format="8N1")
        data.update(fields)
        return masked(1, json.dumps(data).encode())

    async def test_delivery(self):
        r, w = await self.connect()
        w.write(self.hello())
        self.assertTrue(json.loads((await packet(r))[1])["ok"])
        self.assertEqual((19200, "8N1"), self.board.uart)
        other, busy = await self.connect(None)
        busy.write(self.hello())
        self.assertIn(b"busy", (await packet(other))[1])
        w.write(masked(9, b"hello"))
        self.assertEqual((10, b"hello"), await packet(r))
        payload = bytes(range(256)) * 2
        w.write(masked(2, payload))
        await asyncio.sleep(.05)
        self.assertEqual(self.board.writes, [payload])
        self.assertFalse(r._buffer, "acknowledged before UART drain")
        self.board.drained.set()
        self.assertEqual({"ack": 512}, json.loads((await packet(r))[1]))
        w.write(masked(8, b""))
        self.assertEqual(8, (await packet(r))[0])
        await r.read()
        self.assertIsNone(self.board.uart)
        self.assertIsNone(self.bridge.owner)

    async def test_playlist(self):
        import binascii
        import os
        import tempfile
        import player
        from test_player import playlist, packet as frame

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)
        self.bridge.player = player.Player(self.board)
        raw = playlist(frame(34, bytes(range(256)) * 2), settings={"24": {"word": "DAVES GARAGE"}})
        begin = dict(cmd="begin", size=len(raw), crc32=binascii.crc32(raw))

        async def login(size):
            r, w = await self.connect()
            w.write(self.hello(mode="playlist"))
            info = json.loads((await packet(r))[1])
            self.assertEqual(info["mode"], "playlist")
            self.assertEqual(info["size"], size)
            self.assertGreater(info["free"], len(raw))
            return r, w

        async def command(data):
            w.write(masked(2, data) if isinstance(data, bytes) else masked(1, json.dumps(data).encode()))
            return json.loads((await packet(r))[1])

        r, w = await login(0)
        self.assertTrue((await command(begin))["ready"])
        self.assertEqual(await command(raw[:512]), {"received": 512})
        self.assertEqual(await command(raw[512:]), {"received": len(raw)})
        self.assertEqual(await command(dict(cmd="finish")), {"saved": len(raw)})
        self.assertFalse(self.bridge.player.paused)
        w.write(masked(1, b'{"cmd":"load"}'))
        self.assertEqual(await packet(r), (2, raw[8:8 + int.from_bytes(raw[4:8], "little")]))
        self.assertFalse(self.board.writes)

        # Drop a session during a replacement. The next login must find the
        # original data and no abandoned staging file.
        await command(begin)
        await command(raw[:7])
        self.assertTrue(self.bridge.player.paused)
        w.write(masked(8, b""))
        await r.read()
        self.assertFalse(os.path.exists(player.PART))
        self.assertFalse(self.bridge.player.paused)
        r, w = await login(len(raw))
        self.assertEqual(self.bridge.player.config()["settings"]["24"]["word"], "DAVES GARAGE")
        self.assertEqual(await command(dict(cmd="clear")), {"cleared": True})
        self.assertEqual(self.bridge.player.size(), 0)
        w.write(masked(8, b""))
        await r.read()

    async def test_firmware_pairing_check_and_apply(self):
        import os
        from pathlib import Path
        import tempfile
        from unittest.mock import Mock
        import ota
        import player
        import slots
        from test_ota import MANIFEST, PAYLOAD

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)
        slot = patch.object(slots, "running", "a")
        slot.start()
        self.addCleanup(slot.stop)
        Path("a").mkdir()
        Path("a/version").write_text("1.2.99")
        self.board.chip = "ESP32-C3"
        self.board.restart = Mock()
        self.bridge.player = player.Player(self.board)

        async def fetch(host, path, consume):
            consume(json.dumps(MANIFEST).encode() if path.endswith("json") else PAYLOAD)

        self.bridge.firmware = ota.Update(self.board, fetch)
        version = MANIFEST["version"]

        async def pair():
            r, w = await self.connect()
            w.write(self.hello(mode="firmware"))
            hello = json.loads((await packet(r))[1])
            self.assertEqual(hello["current"], "1.2.99")
            self.assertFalse(hello["trial"])
            return r, w

        r, w = await self.connect()
        w.write(self.hello(mode="firmware", token="bad"))
        self.assertIn(b"pairing failed", (await packet(r))[1])
        await r.read()
        r, w = await pair()
        w.write(masked(1, b'{"cmd":"check"}'))
        self.assertTrue(json.loads((await packet(r))[1])["available"])
        await r.read()
        for apply in (False, True):
            r, w = await pair()
            w.write(masked(1, json.dumps(dict(cmd="install", version=version)).encode()))
            while True:
                status = json.loads((await packet(r))[1])
                if status.get("event") != "download":
                    break
            self.assertEqual(status, {"staged": version})
            self.assertFalse(Path("pending").exists())
            if apply:
                w.write(masked(1, json.dumps(dict(cmd="apply", version=version)).encode()))
                self.assertTrue(json.loads((await packet(r))[1])["rebooting"])
                await r.read()
                self.board.restart.assert_called_once()
                self.assertEqual(Path("pending").read_text(), "b")
            else:
                w.write(masked(8, b""))
                await r.read()
                self.board.restart.assert_not_called()
                self.assertFalse(Path("pending").exists())
                self.assertFalse(Path("b").exists())
            self.assertFalse(self.bridge.player.paused)

    async def test_negotiated_wifi_screen(self):
        from types import SimpleNamespace
        from status import Status

        self.board.drained.set()
        button = Status(self.board)
        button.show = AsyncMock()
        self.bridge.player = SimpleNamespace(status=button, pause=AsyncMock(), resume=lambda: None)
        r, w = await self.connect()
        wifi = dict(output=dict(family="iee", geometry="20x2"), prefs=dict(wifiButton=True))
        w.write(self.hello(wifi=wifi))
        self.assertTrue(json.loads((await packet(r))[1])["ok"])
        self.assertTrue(button.enabled)
        button.trigger()
        self.assertEqual(json.loads((await packet(r))[1]), {"event": "wifi"})
        w.write(masked(1, b'{"cmd":"wifi"}'))
        self.assertEqual(json.loads((await packet(r))[1]), {"event": "resume"})
        button.show.assert_awaited_once()
        w.write(masked(2, b"HELLO"))
        self.assertEqual(json.loads((await packet(r))[1]), {"ack": 5})
        self.assertEqual(self.board.writes, [b"HELLO"])
        w.write(masked(8, b""))
        await r.read()
        self.assertFalse(button.enabled)

    async def test_rejections(self):
        await self.connect("https://unrelated.invalid")
        for bad in (self.hello(token="wrong"), self.hello(baud=0), self.hello(format="9N1"),
                    masked(2, b"no login"), masked(1, b"x" * 513), b"\x81\x05hello"):
            r, w = await self.connect()
            w.write(bad)
            self.assertIn("error", json.loads((await packet(r))[1]))
            self.assertEqual(8, (await packet(r))[0])
        self.assertFalse(self.board.writes)

    async def test_provisioning(self):
        req = {"ssid": "Home", "password": "test-only"}
        self.assertEqual(("Home", "test-only", 4), phosphor.setup_values(req, "ESP32-C3"))
        self.assertEqual(("Home", "test-only", 47), phosphor.setup_values(dict(req, tx=47), "ESP32-S3"))
        for bad in (dict(req, tx=2), dict(req, tx=21), dict(req, password=""), dict(req, ssid="é"*17)):
            with self.assertRaises(ValueError):
                phosphor.setup_values(bad, "ESP32-C3")

    async def test_server_ping(self):
        fake = AsyncMock(side_effect=[None, asyncio.CancelledError])
        with patch.object(phosphor.asyncio, "sleep", fake), patch.object(phosphor, "reply", AsyncMock()) as reply:
            with self.assertRaises(asyncio.CancelledError):
                await phosphor.ping("client")
            fake.assert_called_with(30)
            reply.assert_awaited_once_with("client", b"", 9)


if __name__ == "__main__":
    unittest.main()
