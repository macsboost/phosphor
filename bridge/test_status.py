"""Wi-Fi button, paging and live state changes, without GPIO or real delays."""
import asyncio
import sys
import types
import unittest
from unittest.mock import patch

if __package__:
    from . import status
else:
    import status


class Board:
    chip, tx = "ESP32-C3", 4
    ssid, token, password = "DeskWifi", "secret token", "secret key"
    host, rssi, channel = "192.168.101.202", -64, 11

    def __init__(self):
        self.wlan = self
        self.sent = []

    def ip(self):
        return self.host

    def status(self, key=None):
        return self.rssi if key == "rssi" else 1

    def config(self, key):
        assert key == "channel"
        return self.channel

    async def write(self, data):
        self.sent.append(bytes(data))


class FakePanel:
    """Collect logical cells before cursor addressing and delta compression."""
    def __init__(self, config):
        self.cols, self.rows = map(int, config["output"]["geometry"].split("x"))
        self.capacity = 10 if config.get("prefs", {}).get("customGlyphs", True) else 0

    def paint(self, cells):
        assert len(cells) == self.cols * self.rows
        assert all(32 <= c <= 126 if isinstance(c, int) else len(c) == 5 for c in cells)
        return bytes(c if isinstance(c, int) else 255 for c in cells)


class Tests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.board = Board()
        self.status = status.Status(self.board)
        self.now = 0

    def test_button(self):
        self.assertEqual(status._BOOT, {"ESP32-C3": 9, "ESP32-S3": 0})
        for ms, expected in ((10, False), (44, False), (50, True), (300, True),
                             (1000, True), (1001, False), (2000, False)):
            button = status.Status(self.board)
            # Button is already down on activation, then released.
            for t in range(150):
                button._button(t < 70, t)
            self.assertFalse(button.pending)
            for t in range(180, 220 + ms):
                button._button(t < 180 + ms, t)
            self.assertEqual(button.pending, expected, ms)

    async def test_monitor(self):
        for model, gpio in status._BOOT.items():
            seen = []
            self.now = 0
            self.board.chip = model
            s = status.Status(self.board)

            async def step(ms):
                self.now += ms
                if self.now >= 150:
                    s.enabled = True
                if self.now > 500:
                    raise asyncio.CancelledError()

            pin = types.SimpleNamespace(value=lambda: int(not 250 <= self.now <= 365))

            def make_pin(n, mode, pull):
                seen.append((n, mode, pull))
                return pin

            make_pin.IN = 1
            make_pin.PULL_UP = 2
            with patch.dict(sys.modules, {"machine": types.SimpleNamespace(Pin=make_pin)}), \
                 patch.object(status, "sleep_ms", step), patch.object(status, "ticks_ms", lambda: self.now):
                with self.assertRaises(asyncio.CancelledError):
                    await s.monitor()
            self.assertEqual(seen, [(gpio, 1, 2)])
            self.assertTrue(s.pending)

    async def cycle(self, geometry="20x2", family="iee", stop=None, join=None):
        self.board.sent.clear()
        self.now = 0
        self.status.trigger()

        async def step(ms):
            self.now += ms
            if join and self.now >= join:
                self.board.host = "192.168.101.202"

        config = {"output": {"geometry": geometry, "family": family}}
        ticker = types.SimpleNamespace(Panel=FakePanel)
        network = types.SimpleNamespace(STAT_CONNECTING=1, STAT_NO_AP_FOUND=2, STAT_WRONG_PASSWORD=3)
        with patch.dict(sys.modules, {"ticker": ticker, "bridge.ticker": ticker}), \
             patch.object(status, "network", network), patch.object(status, "sleep_ms", step), \
             patch.object(status, "ticks_ms", lambda: self.now):
            await self.status.show(config, stop)
        self.assertFalse(self.status.pending or self.status.showing)
        data = b"\n".join(self.board.sent)
        self.assertNotIn(self.board.token.encode(), data)
        self.assertNotIn(self.board.password.encode(), data)
        return data

    async def test_profiles(self):
        for layout in ("20x2", "16x2", "20x4", "16x1", "40x2"):
            data = await self.cycle(layout)
            self.assertIn(b"WIFI CONNECTED", data)
            self.assertIn(self.board.ssid.encode(), data)
            self.assertIn(b"-64 dBm", data)
            self.assertIn(b"\xff\xff", data)
            self.assertIn(self.board.host.encode(), data)
            self.assertEqual(self.now, 8000)
        self.assertEqual(status._signal(-64, False), b"[###-] -64 dBm")

    async def test_wire(self):
        async def step(ms):
            self.now += ms

        for family, geometry, command in (
            ("iee", "20x2", b"\x18\xf6"),
            ("matrix", "20x4", b"\xfeN\x00"),
            ("noritake", "40x2", b"\x1bC\xb0"),
            ("epson110", "20x2", b"\x1b&\x01"),
            ("epson210", "20x2", b"\x1b&\x01"),
            ("ansi", "16x1", b"[###-]"),
        ):
            self.board.sent.clear()
            config = {"output": {"geometry": geometry, "family": family}}
            with patch.object(status, "sleep_ms", step), patch.object(status, "ticks_ms", lambda: self.now):
                await self.status.show(config)
            wire = b"".join(self.board.sent)
            self.assertIn(command, wire, family)
            self.assertIn(b"DeskWifi", wire, family)
            self.assertTrue(all(1 <= len(p) <= 512 for p in self.board.sent))

    async def test_ssid_and_no_signal(self):
        self.board.ssid = "0123456789abcdef\x1b\x0cDEFGHIJKLMNOPQ"
        self.board.rssi = None
        data = await self.cycle("16x1")
        self.assertIn(b"0123456789abcdef", data)
        self.assertIn(b"??DEFGHIJKLMNOPQ", data)
        self.assertIn(b"RSSI UNAVAILABLE", data)
        self.assertNotIn(b"\x1b", data)

    async def test_connection_changes(self):
        self.board.host = ""
        data = await self.cycle(join=7450)
        self.assertIn(b"WIFI CONNECTING", data)
        self.assertIn(b"192.168.101.202", data)
        self.assertTrue(9000 <= self.now <= 9500)
        self.board.ssid = self.board.host = ""
        self.assertIn(b"USE USB SETUP", await self.cycle())

    async def test_interruption(self):
        await self.cycle(stop=lambda: self.now >= 300)
        self.assertEqual(self.now, 300)
        self.assertFalse(self.status.showing)


if __name__ == "__main__":
    unittest.main()
