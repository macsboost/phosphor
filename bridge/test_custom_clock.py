"""Decode cold start, steady operation and animated clock turns on each panel."""
import unittest
from unittest.mock import patch

if __package__:
    from . import clockface
    from .test_ticker import VFD
else:
    import clockface
    from test_ticker import VFD


class CustomClock(unittest.TestCase):
    def test_glyph_lifetime(self):
        for family, geometry in (("matrix", "16x2"), ("matrix", "20x2"), ("matrix", "20x4"),
                                 ("epson110", "20x2"), ("epson210", "20x2"), ("noritake", "40x2")):
            for scene in (5, 56):
                for cascade in (True, False):
                    config = dict(output=dict(family=family, geometry=geometry,
                                              rowOrder="reverse" if cascade else "normal"),
                                  settings={str(scene): dict(cascade=cascade)},
                                  prefs=dict(customGlyphs=True))
                    face = clockface.Clock(scene, config)
                    display = VFD(face.panel)
                    with patch.object(clockface, "local_time", return_value=None) as stamp:
                        cold = face.frame()
                        self.assertIn(b"TIME SYNC NEEDED", cold)
                        display.write(cold)
                        self.assertFalse(face.frame())
                        for hour, minute, second in ((23, 59, 59), (0, 0, 0), (9, 59, 59),
                                                     (10, 0, 0), (12, 34, 56), (12, 35, 0)):
                            changes = 0
                            for ms in range(0, 1000, 23):
                                stamp.return_value = (hour, minute, second, ms)
                                raw = face.frame()
                                if raw:
                                    changes += 1
                                    self.assertLessEqual(len(raw), 512)
                                    display.write(raw)
                                    self.assertEqual(display.codes, list(face.panel.current))
                            if not second:
                                self.assertGreater(changes, 2)
                            self.assertTrue(display.ram)
                            self.assertLessEqual(len(display.ram), face.panel.capacity)
                            self.assertFalse(face.frame())
                            if geometry == "16x2":
                                code = bytes(display.codes)
                                self.assertIn(("%02d" % (hour if scene == 56 else second)).encode(),
                                              code)

    def test_fallback_and_opt_in(self):
        with patch.object(clockface, "local_time", return_value=(13, 42, 56, 900)):
            for family, prefs in (("matrix", {}), ("epson210", {"customGlyphs": False}),
                                  ("ansi", {"customGlyphs": True})):
                face = clockface.Clock(56, dict(output=dict(family=family), prefs=prefs))
                self.assertIn(b"13:42:56", face.frame())


if __name__ == '__main__':
    unittest.main()
