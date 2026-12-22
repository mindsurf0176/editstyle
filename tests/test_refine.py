"""Checks for optional matched-source refinement."""

import importlib.util
import tempfile
import unittest
from pathlib import Path

installed = all(
    importlib.util.find_spec(k) for k in ("cv2", "resvg_py", "fontTools", "numpy", "PIL")
)


@unittest.skipUnless(installed, "Install editstyle[match]")
class RefineTests(unittest.TestCase):
    def test_relative_zoom_ignores_shared_pan_and_rejects_other_footage(self):
        import cv2 as cv
        import numpy as np

        from editstyle.refine import measure

        rng = np.random.default_rng(49)
        source = rng.integers(0, 256, (360, 640, 3), np.uint8)
        clean = np.roll(source, 38, axis=1)
        final = cv.warpAffine(clean, cv.getRotationMatrix2D((320, 180), 0, 1.05), (640, 360))
        cv.rectangle(final, (210, 220), (430, 265), (255, 255, 255), -1)
        self.assertAlmostEqual(measure(clean, final), 1.05, delta=0.002)
        self.assertAlmostEqual(measure(clean, clean), 1, delta=0.002)
        self.assertIsNone(measure(clean, source))

    def test_source_boundary(self):
        from editstyle.refine import local

        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp).resolve()
            root = base / "clean"
            root.mkdir()
            (base / "outside.mp4").touch()
            (root / "link.mp4").symlink_to(base / "outside.mp4")
            for name in ("../outside.mp4", "link.mp4", "absent.mp4"):
                with self.assertRaises(ValueError):
                    local(root, name)
