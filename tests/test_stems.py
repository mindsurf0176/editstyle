"""Synthetic checks for local stereo separation."""

import importlib.util
import json
import tempfile
import unittest
import wave
from pathlib import Path


@unittest.skipUnless(importlib.util.find_spec("numpy"), "Install editstyle[match]")
class StemTests(unittest.TestCase):
    def split(self, samples):
        import numpy as np

        from editstyle.stems import separate

        with tempfile.TemporaryDirectory() as tmp:
            result = separate(samples, 22050, Path(tmp))
            json.dumps(result, allow_nan=False)
            stems = []
            for name in ("dialogue", "music", "effects"):
                self.assertEqual(result["files"][name], name + ".wav")
                with wave.open(str(Path(tmp) / result["files"][name])) as wav:
                    self.assertEqual(wav.getparams()[:4], (2, 2, 22050, len(samples)))
                    data = wav.readframes(len(samples))
                    stems.append(np.frombuffer(data, "<i2").reshape(-1, 2) / 32768)
            np.testing.assert_allclose(sum(stems), samples, atol=1.51 / 32768)
            return stems

    def test_short_silence_and_edges(self):
        import numpy as np

        for length in (0, 1, 137):
            stems = self.split(np.zeros((length, 2), dtype=np.float32))
            self.assertFalse(np.any(stems))
        self.split(np.full((37, 2), 0.25, dtype=np.float32))

    def test_center_repetition_and_attack_across_batches(self):
        import numpy as np

        t = np.arange(4 * 22050 + 13) / 22050
        tone = np.sin(2 * np.pi * 440 * t) * 0.1
        samples = np.column_stack((tone, tone)).astype(np.float32)
        samples[25000:31000] += 0.3 * np.sin(2 * np.pi * 900 * t[25000:31000, None])
        samples[45000:51000] += tone[45000:51000, None] * np.array([3, -3])
        samples[64768] += 0.7
        dialogue, music, effects = self.split(samples)
        self.assertGreater(np.std(music[35000:40000]), 0.06)
        self.assertGreater(np.std(dialogue[26000:30000]), 0.17)
        self.assertLess(np.std(dialogue[46000:50000]), 0.02)
        self.assertGreater(effects[64768, 0], 0.55)
