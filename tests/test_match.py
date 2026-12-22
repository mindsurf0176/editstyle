"""Synthetic checks for optional local video matching."""

import importlib.util
import unittest

installed = all(
    importlib.util.find_spec(k) for k in ("cv2", "resvg_py", "fontTools", "numpy", "PIL")
)


@unittest.skipUnless(installed, "Install editstyle[match]")
class MatchTests(unittest.TestCase):
    def test_known_pop_and_silence(self):
        import numpy as np

        from editstyle.match import detect_pop

        audio = np.zeros(44100, dtype=np.float32)
        self.assertFalse(detect_pop(audio, 0))
        t = np.arange(7938) / 44100
        audio[:7938] = (
            np.minimum(1, t * 300) * np.exp(-42 * t) * np.sin(2 * np.pi * (790 * t - 1600 * t * t))
        )
        self.assertTrue(detect_pop(audio, 0))
        self.assertFalse(detect_pop(audio, 0.75))

    def test_uniform_frame_is_not_a_caption(self):
        import numpy as np

        from editstyle.match import typography

        blank = np.full((360, 640, 3), 255, dtype=np.uint8)
        self.assertEqual(typography(blank, {}), {})

    def test_screen_graphic_and_title_trace(self):
        import cv2 as cv
        import numpy as np

        from editstyle.inspection import graphic, track_title

        rng = np.random.default_rng(42)
        frames = [rng.integers(0, 110, (180, 320, 3), dtype=np.uint8) for _ in range(12)]
        for f in frames:
            cv.circle(f, (272, 44), 22, (245, 30, 175), -1)
            cv.putText(f, "TEXT", (120, 126), cv.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
        bounds = (0.36, 0.56, 0.26, 0.17)
        pixels, cue = graphic(frames, bounds)
        self.assertEqual(pixels.shape[2], 4)
        self.assertEqual(len(cue["mask"]), 256)
        self.assertAlmostEqual(cue["mx"], 0.85, places=2)
        trace, motion = track_title(frames, [i / 12 for i in range(12)], bounds)
        self.assertEqual(len(trace), 12)
        self.assertEqual(motion["in"], "none")

    def test_zoom_motion_and_fade_measurements(self):
        import cv2 as cv
        import numpy as np

        from editstyle.inspection import camera, color_and_fades

        img = np.random.default_rng(123).integers(0, 255, (180, 320, 3), dtype=np.uint8)
        scales = np.interp(np.arange(16), [0, 4, 13], [1, 1.06, 1])
        zoom = [
            cv.warpAffine(img, cv.getRotationMatrix2D((160, 90), 0, k), (320, 180)) for k in scales
        ]
        self.assertEqual(camera(zoom)["kind"], "zoom-candidate")
        pan = [np.roll(img, i * 4, axis=1) for i in range(16)]
        self.assertEqual(camera(pan)["kind"], "camera-or-mixed")
        fade = [(img * k).astype("uint8") for k in np.linspace(0, 1, 8)]
        self.assertIn("fadeInSec", color_and_fades(fade))
