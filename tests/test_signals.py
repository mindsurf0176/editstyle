import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2 as cv
import numpy as np

from editstyle import learn, longform, signals


class SignalTests(unittest.TestCase):
    def test_visual_audio_and_transitions(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for i, level in enumerate([15, 255, 20, 10]):
                cv.imwrite(str(folder / f"{i}.jpg"), np.full((180, 320, 3), level, np.uint8))
            wave = np.sin(np.arange(48000) * 2 * np.pi * 220 / 24000)
            np.repeat((wave * 9000).astype("<i2"), 2).tofile(folder / "mix.pcm")
            report = dict(interval=[0, 2], shots=[{}], frames=4, dropped=0, tail=[])
            with patch.dict(os.environ, EDITSTYLE_DEMUCS=""):
                report["signals"] = signals.measure(folder, [0, 0.5, 1, 1.5], report, None)
            metrics = signals.summarize([report])
            self.assertEqual(metrics["flash"], 1)
            self.assertEqual(metrics["ai"], 0)
            self.assertGreater(metrics["music"], 0)
            md, _ = longform.compile_style([report], None, "Tape", 96, portable=True)
            self.assertIn("## Measurements", md)
            self.assertNotIn(str(folder), md)
            self.assertNotIn("mix.pcm", md)

    def test_resume_skips_completed_section(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with patch.dict(os.environ, EDITSTYLE_CHECKPOINTS=tmp):
                signals.checkpoint(learn._resume(0), {"interval": [0, 40]})
                with (
                    patch.object(longform, "duration", return_value=60),
                    patch.object(longform, "grab") as grab,
                ):
                    it = learn._precise_player("abcdefghijk", folder, folder)
                    self.assertEqual(next(it), (None, 0, 40, []))
                    grab.assert_not_called()
                    it.close()
                self.assertEqual(json.loads(learn._resume(0).read_text())["interval"], [0, 40])
                self.assertFalse(list(folder.glob("*.tmp")))

    def test_no_audio_has_no_invented_score(self):
        record = dict(
            interval=[0, 2],
            frames=2,
            shots=[{}],
            signals=dict(
                values=[60, 40, 50, 0, 10, 0],
                cuts=1,
                flash=0,
                blur=0,
                burn=0,
                shake=0,
                overlaps=None,
                audio={},
            ),
        )
        metrics = signals.summarize([record])
        self.assertNotIn("music", metrics)
        self.assertNotIn("faceRisk", metrics)
        self.assertEqual(metrics["cuts"], 30)

    def test_adaptive_cut_threshold_detects_low_contrast_cut(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            # Quiet dark footage (change ~1..2) followed by a moody cut (change ~26 < 32)
            levels = [20, 21, 20, 21, 20, 21, 48, 49, 48, 49]
            for i, level in enumerate(levels):
                cv.imwrite(str(folder / f"{i}.jpg"), np.full((90, 160, 3), level, np.uint8))
            report = dict(interval=[0, 2], shots=[{}], frames=len(levels), dropped=0, tail=[])
            sig = signals.measure(folder, [i * 0.2 for i in range(len(levels))], report, None)
            self.assertGreaterEqual(sig["cuts"], 1)

    def test_sound_hits_enforce_refractory_spacing(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            rate = 24000
            pcm = np.zeros((rate * 2, 2), dtype=np.float32)
            # Single multi-peak pop around 0.80s..0.92s should count as 1 hit, not 2
            t = np.arange(int(rate * 0.04)) / rate
            burst = (0.4 * np.sin(2 * np.pi * 1200 * t)).astype(np.float32)
            pcm[int(rate * 0.80) : int(rate * 0.84), :] = burst[:, None]
            pcm[int(rate * 0.88) : int(rate * 0.92), :] = burst[:, None]
            (pcm * 32767).astype("<i2").tofile(folder / "mix.pcm")
            with patch.dict(os.environ, EDITSTYLE_DEMUCS=""):
                res = signals.sound(None, 0, 2, folder)
            hits = res.get("hits", [])
            self.assertEqual(len(hits), 1, f"expected 1 debounced hit, got {hits}")

    def test_extracts_dissolve_fades_aspect_hue_and_whip_into_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            rng = np.random.default_rng(7)
            scene_a = np.clip(rng.integers(30, 120, (180, 102, 3)), 0, 255).astype(np.uint8)
            scene_a[:, :, 2] = np.clip(scene_a[:, :, 2].astype(int) + 70, 0, 255).astype(np.uint8)
            scene_b = np.clip(rng.integers(110, 210, (180, 102, 3)), 0, 255).astype(np.uint8)
            scene_b[:, :, 2] = np.clip(scene_b[:, :, 2].astype(int) + 40, 0, 255).astype(np.uint8)
            frames = []
            # 0.5s fade-in from black
            for k in range(6):
                frames.append((scene_a.astype(np.float32) * (k / 5.0)).astype(np.uint8))
            # Hold scene_a
            frames.extend([scene_a.copy() for _ in range(4)])
            # 0.5s linear dissolve scene_a -> scene_b
            for k in range(6):
                alpha = k / 5.0
                frames.append(cv.addWeighted(scene_a, 1 - alpha, scene_b, alpha, 0))
            # Hold scene_b + whip pan shift
            frames.extend([scene_b.copy() for _ in range(4)])
            frames.append(np.roll(scene_b, 14, axis=1))
            frames.extend([scene_b.copy() for _ in range(3)])
            # 0.4s fade-out to black
            for k in range(5):
                frames.append((scene_b.astype(np.float32) * (1 - k / 4.0)).astype(np.uint8))
            for i, img in enumerate(frames):
                cv.imwrite(str(folder / f"{i}.jpg"), img)
            times = [i * 0.1 for i in range(len(frames))]
            report = dict(
                interval=[0, times[-1] + 0.1],
                shots=[{}, {}],
                frames=len(frames),
                dropped=0,
                tail=[],
                motions=[dict(motionKind="zoom-in", motionScale=[1.0, 1.08])],
            )
            report["signals"] = signals.measure(folder, times, report, None)
            self.assertGreaterEqual(report["signals"]["dissolves"], 1)
            self.assertIsNotNone(report["signals"]["fadeInSec"])
            self.assertIsNotNone(report["signals"]["fadeOutSec"])
            self.assertGreaterEqual(report["signals"]["whip"], 1)
            md, _ = longform.compile_style([report], None, "Effects", 96, portable=True)
            profile_json = md.split("```editstyle-profile\n")[1].split("\n```")[0]
            profile = json.loads(profile_json)
            self.assertEqual(profile["visual"]["aspectRatio"], "9:16")
            self.assertIn("hueDeg", profile["visual"])
            self.assertEqual(profile["transitions"]["defaultCut"], "dissolve")
            self.assertIn("fadeInSec", profile["transitions"])
            self.assertIn("fadeOutSec", profile["transitions"])
            self.assertEqual(profile["motion"]["stillMotion"], "zoom-in")
            self.assertEqual(profile["motion"]["kenBurnsScale"], [1.0, 1.08])

    def test_extracts_letterbox_vignette_grain_and_bpm(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            rng = np.random.default_rng(99)
            h, w = 180, 320
            bar = 22  # ~12.2% letterbox top & bottom
            yy, xx = np.mgrid[0 : h - 2 * bar, 0:w]
            dist = np.hypot((xx - w / 2) / (w / 2), (yy - (h - 2 * bar) / 2) / ((h - 2 * bar) / 2))
            vig_mask = np.clip(1.0 - 0.38 * (dist**2), 0.35, 1.0)
            for i in range(16):
                inner = np.full((h - 2 * bar, w, 3), 160.0, dtype=np.float32) * vig_mask[:, :, None]
                noise = rng.normal(0.0, 9.0, inner.shape).astype(np.float32)
                inner = np.clip(inner + noise, 0, 255).astype(np.uint8)
                frame = np.zeros((h, w, 3), dtype=np.uint8)
                frame[bar : h - bar, :] = inner
                cv.imwrite(str(folder / f"{i}.jpg"), frame)
            # 120 BPM pulsed musical chord (0.5s beat period over 4s)
            rate = 24000
            t = np.arange(rate * 4) / rate
            beat_env = 0.25 + 0.75 * np.exp(-((t % 0.5) * 14.0))
            stereo = np.stack(
                [
                    0.35 * beat_env * np.sin(2 * np.pi * 220 * t),
                    0.35 * beat_env * np.sin(2 * np.pi * 330 * t),
                ],
                axis=1,
            )
            (stereo * 32767).astype("<i2").tofile(folder / "mix.pcm")
            times = [i * 0.25 for i in range(16)]
            report = dict(interval=[0, 4], shots=[{}, {}], frames=16, dropped=0, tail=[])
            with patch.dict(os.environ, EDITSTYLE_DEMUCS=""):
                report["signals"] = signals.measure(folder, times, report, None)
            self.assertAlmostEqual(report["signals"]["letterbox"], bar / h, delta=0.02)
            self.assertGreater(report["signals"]["vignette"], 0.15)
            self.assertGreater(report["signals"]["grain"], 0.05)
            self.assertAlmostEqual(report["signals"]["audio"]["bpm"], 120.0, delta=6.0)
            md, _ = longform.compile_style([report], None, "Cinema", 96, portable=True)
            profile = json.loads(md.split("```editstyle-profile\n")[1].split("\n```")[0])
            self.assertAlmostEqual(profile["visual"]["letterbox"], bar / h, delta=0.02)
            self.assertGreater(profile["visual"]["vignette"], 0.15)
            self.assertGreater(profile["visual"]["grain"], 0.05)

    def test_pillarbox_prevents_false_vignette_and_extracts_warmth_and_black_lift(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            h, w = 180, 320
            side = 90
            # Vertical bright warm clip inside 16:9 black pillarbox bars + matte lifted blacks
            frame = np.zeros((h, w, 3), dtype=np.uint8)
            inner = np.full((h, w - 2 * side, 3), (75, 115, 165), dtype=np.uint8)  # BGR warm
            # Add gentle texture so mid_band.std > 10 and p02 sits in realistic matte black-lift range (26..36)
            yy, xx = np.mgrid[0:h, 0 : w - 2 * side]
            delta = ((xx * 3 + yy * 2) % 30).astype(np.uint8)
            inner[:, :, 0] = np.clip(inner[:, :, 0].astype(int) + delta - 15, 28, 255)
            inner[:, :, 1] = np.clip(inner[:, :, 1].astype(int) + delta - 15, 32, 255)
            inner[:, :, 2] = np.clip(inner[:, :, 2].astype(int) + delta - 15, 40, 255)
            # Include a lifted dark shadow band (~28 luma) so p02 reflects genuine matte black floor
            inner[: h // 5, :] = (24, 28, 34)
            frame[:, side : w - side] = inner
            for i in range(12):
                cv.imwrite(str(folder / f"{i}.jpg"), frame)
            times = [i * 0.25 for i in range(12)]
            report = dict(interval=[0, 3], shots=[{}, {}], frames=12, dropped=0, tail=[])
            report["signals"] = signals.measure(folder, times, report, None)
            self.assertIsNone(report["signals"]["vignette"], "Pillarbox bars must not trigger false vignette")
            self.assertIsNotNone(report["signals"]["warmth"])
            self.assertGreater(report["signals"]["warmth"], 0.1)
            self.assertIsNotNone(report["signals"]["blackLift"])
            self.assertGreater(report["signals"]["blackLift"], 0.04)
            md, _ = longform.compile_style([report], None, "WarmFilm", 96, portable=True)
            profile = json.loads(md.split("```editstyle-profile\n")[1].split("\n```")[0])
            self.assertGreater(profile["visual"]["warmth"], 0.1)
            self.assertGreater(profile["visual"]["blackLift"], 0.04)
            self.assertNotIn("vignette", profile["visual"])

    def test_light_pill_caption_box_detection(self):
        from editstyle import overlays, youtube

        h, w = 360, 640
        frame = np.full((h, w, 3), (55, 65, 75), dtype=np.uint8)
        # Cream rounded pill box at lower third symmetrically padded around dark text
        cv.rectangle(frame, (170, 267), (399, 315), (236, 243, 246), -1)
        # Round corners by darkening corner pixels outside pill
        for cy, cx in ((267, 170), (267, 398), (314, 170), (314, 398)):
            frame[cy : cy + 2, cx : cx + 2] = (55, 65, 75)
        cv.putText(frame, "HELLO VLOG", (195, 300), cv.FONT_HERSHEY_SIMPLEX, 1.0, (25, 24, 28), 3)
        found = youtube.line(frame, with_box=True)
        self.assertIsNotNone(found)
        self.assertEqual(found[1], "dark")
        box = overlays._light_strip(frame, found[-1])
        self.assertIsNotNone(box)
        self.assertEqual(box[7], "1c1b20")
        self.assertGreater(box[6], 0.0)

    def test_universal_caption_top_left_and_lufs_and_motion_presets(self):
        from editstyle import inspection, youtube

        # 1. Top-third left-aligned white title is now detected (previously ignored by center>0.34 & dx<0.12)
        h, w = 360, 640
        frame = np.full((h, w, 3), (30, 35, 42), dtype=np.uint8)
        cv.putText(frame, "CHAPTER 01", (48, 56), cv.FONT_HERSHEY_SIMPLEX, 0.9, (245, 245, 245), 3)
        found = youtube.line(frame, with_box=True)
        self.assertIsNotNone(found)
        self.assertLess(found[2], 0.25)

        # 2. LUFS loudness extraction in sound() and targetLufs in compile_style()
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            sr = 24000
            t = np.arange(sr * 3) / sr
            tone = (0.25 * np.sin(2 * np.pi * 440 * t) * 32767).astype("<i2")
            np.stack([tone, tone], axis=1).tofile(folder / "mix.pcm")
            with patch.dict(os.environ, EDITSTYLE_DEMUCS=""):
                info = signals.sound(None, 0, 3, folder)
            self.assertIn("lufs", info)
            self.assertTrue(-24.0 <= info["lufs"] <= -10.0)

        # 3. track_title detects slide-left / drop / sink motions
        frames = []
        times = [i * 0.1 for i in range(10)]
        for i in range(10):
            f = np.full((180, 320, 3), 24, dtype=np.uint8)
            x_off = 40 if i == 0 else 80
            cv.putText(f, "TITLE", (x_off, 95), cv.FONT_HERSHEY_SIMPLEX, 0.9, (250, 250, 250), 2)
            frames.append(f)
        _, motion = inspection.track_title(frames, times, [80 / 320, 70 / 180, 100 / 320, 32 / 180], reference=5)
        self.assertEqual(motion.get("in"), "slide-left")
