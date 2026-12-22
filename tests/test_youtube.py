import json
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from editstyle.youtube import run, video_id


class Youtube(unittest.TestCase):
    def test_url(self):
        key = "OA4HJCyNl0g"
        for prefix in (
            "https://youtu.be/",
            "https://www.youtube.com/watch?v=",
            "https://youtube.com/shorts/",
        ):
            self.assertEqual(video_id(prefix + key), key)
        for prefix in (
            "http://youtu.be/",
            "https://u@youtu.be/",
            "https://youtu.be.example/",
            "https://localhost/",
        ):
            with self.assertRaises(ValueError):
                video_id(prefix + key)

    @unittest.skipUnless(find_spec("cv2"), "match extra")
    def test_cleanup_and_fade(self):
        import cv2 as cv
        import numpy as np

        def collect(cmd, **kwargs):
            folder = Path(cmd[-1])
            levels = [255, 255, 160, 100, 65, 40, 20, 0, 0]
            for i, level in enumerate(levels):
                frame = np.full((90, 160, 3), level, np.uint8)
                if level:
                    frame[10:15, 29:131] = 255
                cv.imwrite(str(folder / f"0-{i}.jpg"), frame)
            (folder / "frames.json").write_text(
                json.dumps({"duration": 2, "timestamps": [[i / 12 for i in range(len(levels))]]})
            )

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "scripts").mkdir()
            (root / "scripts/editstyle-youtube.mjs").touch()
            args = SimpleNamespace(
                url="https://youtu.be/OA4HJCyNl0g",
                montic=root,
                output=root / "out" / "style.md",
                name="test",
            )
            with patch("editstyle.youtube.subprocess.run", side_effect=collect):
                self.assertEqual(run(args)["frames"], 9)
            self.assertEqual(list(args.output.parent.iterdir()), [args.output])
            self.assertIn('"window": true', args.output.read_text())
            self.assertIn('"endFade":', args.output.read_text())
            with self.assertRaises(ValueError):
                run(args)

    def test_representative_keeps_intro_reaction_and_ending(self):
        from editstyle.youtube import representative

        cues = [{"window": True}] + [{} for _ in range(147)] + [{"end": True}]
        cues[47] = {"screenText": "red", "textInk": "990011"}
        reduced = representative(cues, [{"stable": 0} for _ in cues])
        self.assertEqual(len(reduced), 40)
        self.assertEqual(reduced[0], cues[0])
        self.assertEqual(reduced[-1], cues[-1])
        self.assertIn(cues[47], reduced)

    @unittest.skipUnless(find_spec("cv2"), "match extra")
    def test_continuous_rejects_gaps(self):
        from editstyle.youtube import build

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for times in ([[0, 0.25], [4, 4.5]], [[0, 1], [0.9, 1.1]], [[0, 1, 2]]):
                (root / "frames.json").write_text(
                    json.dumps({"continuous": True, "duration": 5, "timestamps": times})
                )
                with self.assertRaisesRegex(ValueError, "Incomplete continuous"):
                    build(root, "OA4HJCyNl0g", "test")

    @unittest.skipUnless(find_spec("cv2"), "match extra")
    def test_continuous_command_and_reveal(self):
        import cv2 as cv
        import numpy as np

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "scripts").mkdir()
            (root / "scripts/editstyle-youtube.mjs").touch()
            args = SimpleNamespace(
                url="https://youtu.be/OA4HJCyNl0g",
                montic=root,
                output=root / "style.md",
                name="test",
                continuous=True,
            )

            def collect(cmd, **kwargs):
                self.assertEqual(cmd[-1], "--continuous")
                folder = Path(cmd[-2])
                for i in range(12):
                    f = np.full((90, 160, 3), 255 if i < 4 else 55, np.uint8)
                    f[10:15, 29:131] = 255
                    cv.imwrite(str(folder / f"0-{i}.jpg"), f)
                (folder / "frames.json").write_text(
                    json.dumps(
                        {
                            "duration": 3,
                            "continuous": True,
                            "timestamps": [[i / 4 for i in range(12)]],
                        }
                    )
                )

            with patch("editstyle.youtube.subprocess.run", side_effect=collect):
                self.assertEqual(run(args)["frames"], 12)
            self.assertIn('"reveal": 0.364', args.output.read_text())

    def test_line_detects_dark_caption_on_bright_background(self):
        import cv2 as cv
        import numpy as np

        from editstyle.youtube import line

        frame = np.full((180, 320, 3), 235, np.uint8)
        cv.putText(frame, "MINIMAL VLOG", (76, 152), cv.FONT_HERSHEY_SIMPLEX, 0.72, (25, 25, 28), 2)
        found = line(frame)
        self.assertIsNotNone(found)
        self.assertEqual(found[1], "dark")
