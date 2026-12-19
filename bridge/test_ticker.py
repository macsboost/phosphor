"""Decode real ticker UART packets and verify the pixel stream and slot lifetime."""
import unittest

if __package__:
    from . import ticker
else:
    import ticker


class VFD:
    def __init__(self, panel):
        self.p = panel
        self.codes = [panel.base]*(panel.cols*panel.rows)
        self.ram = {}
        self.active = True
        self.pos = 0

    def define(self, code, cols):
        assert self.p.base <= code < self.p.base+self.p.capacity
        assert code not in self.codes, "rewrote a displayed glyph"
        self.ram[code] = bytes(cols)

    def write(self, packet):
        f = self.p.family
        raw = bytes(packet)
        i = 0
        while i < len(raw):
            c = raw[i]
            i += 1
            if f == "iee":
                if c in (14, 15):
                    continue
                if c == 22:
                    self.pos = 0
                    continue
                if c == 27:
                    self.pos = raw[i]
                    i += 1
                    continue
                if c == 24:
                    cols = [0]*5
                    for k, n in enumerate(self.p.mapping):
                        if n and (raw[i+1+k//8] & (128 >> (k%8))):
                            cols[(n-1)%5] |= 1 << ((n-1)//5)
                    self.define(raw[i], cols)
                    i += 6
                    continue
            elif f == "matrix" and c == 254:
                cmd = raw[i]
                i += 1
                if cmd == 71:
                    self.pos = raw[i]-1 + self.p.cols*(raw[i+1]-1)
                    i += 2
                elif cmd == 147:
                    assert raw[i] == 0
                    i += 1
                elif cmd == 78:
                    assert raw[i+8] == 0
                    cols = [sum(((raw[i+1+y] >> (4-x)) & 1) << y for y in range(7))
                            for x in range(5)]
                    self.define(raw[i], cols)
                    i += 9
                else:
                    assert cmd in (82, 75, 84)
                continue
            elif f == "noritake":
                if c in (17, 22, 24):
                    continue
                if c == 27:
                    if raw[i] == 72:
                        self.pos = raw[i+1]
                        i += 2
                    else:
                        assert raw[i] == 67
                        bits = int.from_bytes(raw[i+2:i+7], 'little')
                        assert bits < (1 << 35)
                        self.define(raw[i+1], [sum(((bits >> (x+5*y)) & 1) << y
                                                  for y in range(7)) for x in range(5)])
                        i += 7
                    continue
            elif f.startswith("epson"):
                if c == 31:
                    if raw[i] == 36:
                        self.pos = raw[i+1]-1+self.p.cols*(raw[i+2]-1)
                        i += 3
                    elif raw[i] == 67:
                        i += 2
                    else:
                        assert raw[i] == 1
                        i += 1
                    continue
                if c == 27:
                    if raw[i] == 37:
                        self.active = bool(raw[i+1])
                        i += 2
                    else:
                        assert raw[i:i+2] == bytes((38, 1))
                        codes = range(raw[i+2], raw[i+3]+1)
                        i += 4
                        for code in codes:
                            assert raw[i] == 5
                            self.define(code, [int(f'{v:07b}'[::-1], 2)
                                               for v in raw[i+1:i+6]])
                            i += 6
                    continue
            self.codes[self.pos] = c
            self.pos += 1

    def pixels(self):
        start = 0 if self.p.reverse else len(self.codes)-self.p.cols
        buf = bytearray()
        for c in self.codes[start:start+self.p.cols]:
            if c == 32:
                buf.extend(bytes(5))
            elif self.active and c in self.ram:
                buf.extend(self.ram[c])
            else:
                assert self.p.family == "iee", c
                buf.extend(next(v for v, code in ticker._ROM.items() if code == c))
        return buf


class TestTicker(unittest.TestCase):
    def test_bank_safety_and_motion(self):
        for f, geometry in (("iee", "20x2"), ("matrix", "16x2"), ("matrix", "20x4"),
                            ("epson110", "20x2"), ("epson210", "20x2"), ("noritake", "40x2")):
            for reverse in (True, False):
                out = dict(family=f, geometry=geometry, profile="B" if reverse else "A",
                           rowOrder="reverse" if reverse else "normal")
                crawl = ticker.Ticker({"output": out}, 9, "NEW YORK 40F",
                                      "COLD, HIGH 45 LOW 22. A LONGUNBROKENITEM-0123456789!")
                display = VFD(crawl.panel)
                prev = None
                steps = 0
                while True:
                    step = crawl.frame()
                    if step is None:
                        break
                    packet, delay = step
                    self.assertLessEqual(len(packet), 512)
                    self.assertIn(delay, (62, 63))
                    display.write(packet)
                    pixels = display.pixels()
                    self.assertEqual(display.codes, list(crawl.panel.current))
                    if prev is None:
                        self.assertFalse(any(pixels[:-1]))
                        self.assertTrue(pixels[-1])
                    else:
                        self.assertEqual(prev[1:], pixels[:-1], (f, reverse, steps))
                    prev = pixels
                    steps += 1
                self.assertFalse(any(prev))
                self.assertGreater(steps, 200)
                self.assertTrue(display.ram)
                self.assertTrue(crawl.frame() is None)

    def test_overrides_and_ascii(self):
        config = dict(output=dict(family="epson110"), prefs=dict(customGlyphs=False, speed="8"),
                      settings={"10": {"tempo": 200}})
        show = ticker.Ticker(config, 10, "BBC\x1b", "abcdef\x1b")
        raw, delay = show.frame()
        self.assertEqual(delay, 312)
        self.assertTrue(raw.startswith(b'\x1b%\x00'))
        self.assertIn(b'BBC?', raw)
        self.assertTrue(raw.endswith(b'A'))
        self.assertFalse(show.panel.capacity)
        mono = ticker.Ticker({"output": {"family": "ansi", "geometry": "16x1"}}, 9, "ignore", "a")
        raw, _ = mono.frame()
        self.assertTrue(raw.endswith(b' '*15+b'A'))
        self.assertNotIn(b'IGNORE', raw)
        for _ in range(16):
            self.assertTrue(mono.frame())
        self.assertIsNone(mono.frame())

    def test_animated_and_plain_text(self):
        panel = ticker.Panel({"output": {"family": "epson210"}})
        raw = panel.paint([b"\x01\x02\x04\x08\x10"] + [32]*39)
        self.assertIn(bytes((27, 38, 1, 97, 97, 5, 64, 32, 16, 8, 4)), raw)
        raw = panel.paint(list(b'Mixed Case'.ljust(40)))
        self.assertTrue(raw.startswith(b'\x1b%\0'))
        self.assertIn(b'Mixed Case', raw)
        self.assertFalse(panel.paint(list(b'Mixed Case'.ljust(40))))


if __name__ == '__main__':
    unittest.main()
