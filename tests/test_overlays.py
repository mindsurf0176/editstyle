import unittest
from importlib.util import find_spec

from editstyle import overlays
from editstyle.profile import _validate_vlog


@unittest.skipUnless(find_spec("cv2"), "match extra")
class OverlayTests(unittest.TestCase):
    def test_strip_requires_both_sides_and_repeated_evidence(self):
        import numpy as np

        img = np.full((360, 640, 3), 180, np.uint8)
        img[290:320, 210:430] = 90
        bounds = (220, 295, 200, 20, 1)
        line = (1, "white", 0.85, 0.06, bounds)

        def scan():
            return overlays.observe([img] * 5, [0, 0.2, 0.4, 0.6, 0.8], [line] * 5)

        box = overlays.estimate([scan()], 5)["captionBox"]
        self.assertAlmostEqual(box["opacity"], 0.5)
        self.assertAlmostEqual(box["center"], 305 / 360, 3)
        self.assertFalse(overlays.estimate([{"bars": scan()["bars"][:1]}], 5))
        img[290:320, :] = 90
        self.assertFalse(overlays.estimate([scan()], 5))

    def test_light_needs_display_and_timer(self):
        import cv2 as cv
        import numpy as np

        img = np.zeros((360, 640, 3), np.uint8)
        cv.circle(img, (76, 65), 4, (0, 0, 255), -1)
        self.assertIsNone(overlays._camera(img))
        for word, pt in [
            ("PLAY", (25, 48)),
            ("REC", (25, 70)),
            ("SLP", (25, 333)),
            ("00:00:00", (466, 333)),
        ]:
            cv.putText(img, word, pt, cv.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        records = overlays.observe([img] * 4, [0, 0.25, 0.5, 0.75], [None] * 4)
        cam = overlays.estimate([records], 10)["camcorder"]
        self.assertEqual(cam["seconds"], 1.2)
        self.assertEqual(cam["fraction"], 0.12)
        vlog = dict(
            mood="diary", intervalSec=2, stickers=True, sfx=False, zoom=False, camcorder=cam
        )
        _validate_vlog(vlog)
        with self.assertRaises(ValueError):
            _validate_vlog(dict(vlog, camcorder=dict(cam, size="5vh")))
