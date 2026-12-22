import json
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch


@unittest.skipUnless(
    all(find_spec(x) for x in ("cv2", "resvg_py", "PIL", "fontTools")), "match extra"
)
class PrecisionTests(unittest.TestCase):
    def test_unavailable_ocr_keeps_other_measurements(self):
        import subprocess

        import numpy as np

        from editstyle import precision

        mask = np.full((16, 60), 255, dtype=np.uint8)
        failure = subprocess.TimeoutExpired("ocr", 12)
        with patch.object(precision, "_ocr_unavailable", False), patch.object(
            precision.subprocess, "run", side_effect=failure
        ) as runner:
            self.assertEqual(precision.identify(mask, {}), [])
            self.assertEqual(precision.identify(mask, {}), [])
            runner.assert_called_once()

    def test_detect_font_without_exporting_words(self):
        import numpy as np
        from PIL import Image, ImageDraw

        from editstyle.precision import identify, load_assets

        library = Path(__file__).resolve().parents[2] / "video-genex/packages/openfilm/library"
        if not library.exists():
            self.skipTest("needs Montic font fixtures")
        fonts, _ = load_assets(library)
        layer = Image.new("L", (520, 140))
        ImageDraw.Draw(layer).text((12, 4), "하루의 끝에서", font=fonts["pencil"], fill=255)
        with patch("editstyle.precision.subprocess.run") as ocr:
            ocr.return_value.stdout = "하루의 끝에서".encode()
            ranked = identify(np.array(layer), fonts)
        self.assertEqual(ranked[0][0], "pencil")
        self.assertGreater(ranked[0][1], 0.95)
        self.assertNotIn("하루", str(ranked))

    def test_track_and_encode(self):
        import cv2 as cv
        import numpy as np

        from editstyle.precision import decal, inspection, trajectory

        frames = []
        for i in range(9):
            f = np.zeros((140, 260, 3), np.uint8)
            cv.rectangle(f, (60 + i, 50), (99 + i, 69), (0, 0, 255), -1)
            cv.circle(f, (83 + i, 61), 7, (0, 255, 0), -1)
            frames.append(f)
        ts = [i / 24 for i in range(9)]
        box = [59 / 260, 45 / 140, 50 / 260, 30 / 140]
        matches, _ = inspection.track_title(frames, ts, box, reference=4)
        trace = trajectory(matches, ts)
        self.assertEqual(len(trace), 9)
        self.assertAlmostEqual(trace[-1][1] - trace[0][1], 8 / 260, places=3)

        # Single-frame outlier spike is removed by 3-point median smoothing
        spiked = [
            [0.0, 0.95, 0.50, 0.50, 1.0],
            [0.1, 0.95, 0.51, 0.50, 1.0],
            [0.2, 0.95, 0.62, 0.50, 1.0],
            [0.3, 0.95, 0.53, 0.50, 1.0],
            [0.4, 0.95, 0.54, 0.50, 1.0],
        ]
        smooth = trajectory(spiked, [0.0, 0.1, 0.2, 0.3, 0.4])
        self.assertEqual(len(smooth), 5)
        self.assertLess(abs(smooth[2][1] - smooth[3][1]), 0.02)

        # Absolute timestamps later in the video must not falsely trigger enter="wipe"
        static = [frames[4].copy() for _ in range(8)]
        abs_ts = [40.0 + i / 24 for i in range(8)]
        _, motion = inspection.track_title(static, abs_ts, box, reference=4)
        self.assertEqual(motion["in"], "none")
        self.assertEqual(motion["loop"], "none")
        self.assertEqual(motion["out"], "none")
        with tempfile.TemporaryDirectory() as temp:
            rgba = cv.cvtColor(frames[4][45:75, 59:109], cv.COLOR_BGR2BGRA)
            rgba[rgba[:, :, :3].max(axis=2) == 0] = 0
            result = decal(rgba, 59, 45, frames[4], Path(temp), "sample")
            self.assertEqual(len(result["pixels"]), 6144)
            self.assertGreaterEqual(len(set(result["pixels"])), 3)
            self.assertTrue((Path(temp) / "sample.png").is_file())
            self.assertNotIn(temp, json.dumps(result))

    def test_camera_detects_punch_in_zoom_and_steady_push_in(self):
        import cv2 as cv
        import numpy as np

        from editstyle.inspection import camera

        rng = np.random.default_rng(11)
        base = np.zeros((240, 320, 3), np.uint8)
        for _ in range(90):
            cx, cy = int(rng.integers(20, 300)), int(rng.integers(20, 220))
            rad = int(rng.integers(4, 14))
            color = tuple(int(c) for c in rng.integers(80, 250, 3))
            cv.circle(base, (cx, cy), rad, color, -1)

        def zoomed(scale):
            M = cv.getRotationMatrix2D((160.0, 120.0), 0.0, scale)
            return cv.warpAffine(base, M, (320, 240))

        # Step punch-in zoom: 1.0 -> 1.12 at frame 5, holds through end
        punch = [zoomed(1.0 if i < 5 else 1.12) for i in range(15)]
        res_punch = camera(punch)
        self.assertEqual(res_punch["kind"], "zoom-candidate")
        self.assertEqual(res_punch.get("style"), "punch-in")
        self.assertGreater(res_punch["scale"], 1.08)

        # Steady push-in: 1.0 -> 1.07 smoothly across 15 frames
        push = [zoomed(1.0 + 0.005 * i) for i in range(15)]
        res_push = camera(push)
        self.assertEqual(res_push.get("motionKind"), "zoom-in")
        self.assertGreater(res_push["motionScale"][1], 1.04)

    def test_bad_trace(self):
        from editstyle.profile import _validate_vlog

        cue = {"art": "postcard", "height": 0.1, "center": 0.8}
        profile = {
            "mood": "diary",
            "intervalSec": 2,
            "sfx": False,
            "stickers": True,
            "zoom": False,
            "shots": [cue],
        }
        for trace in (
            [[0, 0, 0, 1], [0, 0, 0, 1]],
            [[0, 0, 0, 1], [1, 0, 0, 12]],
            [[0, 0, 0, 1], [1, 0, "x", 1]],
        ):
            cue["trace"] = trace
            with self.assertRaises(ValueError):
                _validate_vlog(profile)


@unittest.skipUnless(find_spec("cv2") and find_spec("PIL"), "match extra")
class OpeningPortraits(unittest.TestCase):
    def test_paired_photos_become_positions_only(self):
        from editstyle.precision import opening_portraits
        from editstyle.profile import _validate_vlog

        decals = [
            dict(box=[x, 0.65, 0.24, 0.3], palette="efdbdd" * 15, pixels="12345678" * 768)
            for x in (0.03, 0.72)
        ]
        cue = dict(art="postcard", center=0.7, height=0.15, decals=decals)
        opening_portraits(cue)
        self.assertIn("pixels", decals[0])
        cue["window"] = True
        opening_portraits(cue)
        self.assertEqual([set(d) for d in decals], [{"box", "portrait"}] * 2)
        vlog = dict(mood="diary", intervalSec=2, stickers=True, zoom=False, sfx=False, shots=[cue])
        _validate_vlog(vlog)
        decals[0]["palette"] = "fffaaa" * 15
        with self.assertRaises(ValueError):
            _validate_vlog(vlog)
