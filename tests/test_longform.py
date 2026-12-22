import argparse
import json
import tempfile
import unittest
import wave
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

from editstyle import longform, youtube


class LongForm(unittest.TestCase):
    @unittest.skipUnless(find_spec("cv2"), "match extra")
    def test_cli_defaults_to_full_duration_and_accepts_long_ranges(self):
        parser = argparse.ArgumentParser()
        youtube.options(parser.add_subparsers())
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "scripts").mkdir()
            (root / "scripts/editstyle-youtube.mjs").touch()
            base = [
                "youtube",
                "https://youtu.be/OA4HJCyNl0g",
                "--montic",
                tmp,
                "--precision-dir",
                str(root / "tracks"),
                "-o",
                str(root / "out.md"),
            ]
            with (
                patch("shutil.which", return_value="tesseract"),
                patch.object(longform, "run", return_value={}) as run,
            ):
                for flags, expected in [([], None), (["--seconds", "120"], 120)]:
                    args = parser.parse_args(base + flags)
                    youtube.run(args)
                    self.assertEqual(run.call_args.args[0].seconds, expected)
                self.assertEqual(run.call_count, 2)
                with self.assertRaises(ValueError):
                    youtube.run(parser.parse_args(base + ["--target-shots", "129"]))

    def test_full_duration_and_short_tail(self):
        for a, b, n in [(0, 886.441, 23), (20, 100.1, 2), (0, 61, 2), (0, 1, 1)]:
            sections = list(longform.intervals(a, b))
            self.assertEqual(len(sections), n)
            for lo, hi in sections:
                self.assertEqual(a, lo)
                self.assertTrue(1 <= hi - lo <= 41)
                a = hi
            self.assertEqual(a, b)
        for b in [0, 0.4, float("nan"), float("inf")]:
            with self.assertRaises(ValueError):
                list(longform.intervals(0, b))

    def test_resume_only_missing_sections(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sections = root / "sections"
            part = sections / "part-00000"
            part.mkdir(parents=True)
            (part / "measurements.json").write_text("{}")
            with (
                patch.object(longform, "duration", return_value=88),
                patch.object(longform, "grab", side_effect=lambda *args: args[-1][0]),
            ):
                self.assertEqual(
                    list(longform.collect("node", "a", root / "raw", sections=sections)),
                    [None, 1, 2],
                )
                with self.assertRaises(ValueError):
                    list(longform.collect("node", "b", root / "raw", sections=sections))

    @unittest.skipUnless(find_spec("numpy"), "match extra")
    def test_full_style_and_audio_alignment(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bounds = [(0, 40), (40, 80), (80, 81.251)]
            cue = dict(art="postcard", center=0.8, height=0.12, screenText="white")
            for i, (lo, hi) in enumerate(bounds):
                path = root / "sections" / f"part-{i:05d}"
                path.mkdir(parents=True)
                r = dict(
                    interval=[lo, hi],
                    first=lo,
                    last=hi - 0.04,
                    frames=30,
                    dropped=0,
                    maximumGapSeconds=0.033,
                    tail=[],
                    shots=[cue] * 20,
                    overlays=[dict(
                        white=2,
                        bars=[[.91, .05, .5, .2, .55]] * 2,
                        lights=[[t, .05, .08, .05] for t in (0, .5, 1)] if not i else [],
                    )],
                )
                (path / "measurements.json").write_text(json.dumps(r))
                for name in ["dialogue", "music", "effects"]:
                    with wave.open(str(path / (name + ".wav")), "wb") as f:
                        f.setparams((2, 2, 24000, 0, "NONE", "not compressed"))
                        f.writeframes(bytes(4 * (round((hi - lo) * 24000) - 10)))
            md, report = longform.finish(root, "OA4HJCyNl0g", "Review", 55, bounds)
            self.assertEqual(len(report["selected"]), 55)
            self.assertEqual(report["selected"][-1], 59)
            self.assertEqual(report["frames"], 90)
            self.assertIn("81.251", md)
            profile = json.loads(md.split("```editstyle-profile")[1].split("```")[0])
            self.assertEqual(profile["vlog"]["captionBox"]["opacity"], .55)
            self.assertEqual(profile["vlog"]["camcorder"]["seconds"], 1.45)
            self.assertEqual(profile["captions"]["background"], "rgba(0, 0, 0, 0.55)")
            for name in report["audio"]["files"].values():
                with wave.open(str(root / name), "rb") as f:
                    self.assertEqual(f.getnframes(), round(81.251 * 24000))

    def test_black_tail_keeps_last_visible_caption_and_fade(self):
        shots = [{"screenText": "white"} for _ in range(440)] + [{}] * 4
        indices = longform.select(shots, 55)
        self.assertEqual(indices[-1], 439)
        self.assertEqual(indices, sorted(set(indices)))
        tail = [(0, 140), (0.1, 120), (0.2, 85), (0.3, 35), (0.4, 0), (4, 0)]
        self.assertEqual(longform.ending(tail), 0.4)
