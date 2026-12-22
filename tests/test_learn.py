import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from editstyle import learn


class LearnTests(unittest.TestCase):
    def test_player_order_and_cleanup(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "scripts").mkdir()
            (root / "scripts/editstyle-youtube.mjs").touch()
            times = list(range(44))
            (root / "frames.json").write_text(json.dumps(dict(duration=44, timestamps=[times])))
            for t in times:
                (root / f"0-{t}.jpg").write_bytes(bytes([t]))
            with patch("subprocess.run") as runner:
                chunks = learn._player("123456789ab", root, root)
                first = next(chunks)
                second = next(chunks)
                self.assertFalse(first[0].exists())
                self.assertEqual((second[0] / "0.jpg").read_bytes(), bytes([40]))
                chunks.close()
                self.assertFalse(second[0].exists())
                self.assertIn("--continuous", runner.call_args.args[0])

    def test_rejected_links_and_incomplete_player_scan(self):
        for url in ["https://example.com/a", "https://youtu.be/abc"]:
            with self.assertRaises(ValueError):
                learn.youtube.video_id(url)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "scripts").mkdir()
            (root / "scripts/editstyle-youtube.mjs").touch()
            (root / "frames.json").write_text(
                json.dumps(dict(duration=44, timestamps=[[0, 1, 42, 43]]))
            )
            with patch("subprocess.run"), self.assertRaises(ValueError):
                list(learn._player("123456789ab", root, root))

    def test_repeated_saves_and_portability(self):
        cam = [(0, 0.05, 0.07, 0.05), (0.5, 0.05, 0.07, 0.05), (1, 0.05, 0.07, 0.05)]
        record = dict(
            interval=[0, 10],
            tail=[],
            frames=100,
            dropped=0,
            shots=[{}],
            overlays=[dict(lights=cam)],
        )
        md, _ = learn.longform.compile_style([record], None, "Tape", 96, portable=True)
        self.assertNotIn("youtu.be", md)
        args = SimpleNamespace(source="video", name="Tape", montic=Path.cwd(), stdout=False)
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.dict("os.environ", EDITSTYLE_HOME=directory),
            patch.object(learn, "extract", return_value=md),
        ):
            ids = [learn.run(args)["id"] for _ in range(2)]
            self.assertNotEqual(*ids)
            self.assertEqual(len(learn.StyleLibrary().list()), 2)
            self.assertIn("camcorder", learn.StyleLibrary().get(ids[0])["markdown"])

    def test_ignore_scene_fragments_but_keep_flat_ink(self):
        palette = "ff0000" + "ff7700" + "000000" * 13
        self.assertFalse(
            learn.longform.flat_graphic(dict(palette=palette, pixels="00" * 1024 + "12" * 2048))
        )
        self.assertTrue(
            learn.longform.flat_graphic(dict(palette=palette, pixels="00" * 1024 + "1" * 4096))
        )

    def test_empty_input_refuses_to_publish(self):
        record = dict(interval=[0, 10], tail=[], frames=100, dropped=0, shots=[{}])
        with self.assertRaisesRegex(ValueError, "No supported"):
            learn.longform.compile_style([record], None, "Empty", 96, portable=True)
