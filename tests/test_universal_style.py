import tempfile
import unittest
from pathlib import Path

import cv2 as cv
import numpy as np

from editstyle import learn, longform, signals, youtube
from editstyle.catalog import read_style


class UniversalStyleTests(unittest.TestCase):
    def test_parse_public_url_supports_platforms_and_blocks_unsafe(self):
        kind, url, label, key = learn.parse_public_url("https://www.youtube.com/shorts/dQw4w9WgXcQ")
        self.assertEqual((kind, key), ("youtube", "dQw4w9WgXcQ"))
        self.assertIn("watch?v=dQw4w9WgXcQ", url)

        for sample, expected_kind in (
            ("https://www.instagram.com/reel/C8xYz12345/", "platform"),
            ("https://www.tiktok.com/@creator/video/7381234567890", "platform"),
            ("https://vimeo.com/123456789", "platform"),
            ("https://x.com/user/status/1800000000000", "platform"),
            ("https://www.bilibili.com/video/BV1xx411c7mD", "platform"),
            ("https://tv.naver.com/v/12345678", "platform"),
            ("https://cdn.myvideos.io/samples/demo.mp4", "direct"),
        ):
            k, _, _, yk = learn.parse_public_url(sample)
            self.assertEqual(k, expected_kind)
            self.assertIsNone(yk)

        for bad in (
            "/tmp/a.mp4",
            "file:///tmp/a.mp4",
            "http://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "https://youtube.com.example.org/video",
            "https://youtube.com.example.org/video.mp4",
            "https://127.0.0.1/video.mp4",
            "https://[::1]/video.mp4",
            "https://user:pass@vimeo.com/123",
            "https://host.local/clip.mp4",
        ):
            with self.assertRaises(ValueError, msg=f"should reject {bad}"):
                learn.parse_public_url(bad)

    def test_single_word_kinetic_shorts_caption_detected(self):
        frame = np.full((720, 405, 3), (38, 42, 48), dtype=np.uint8)
        # Centered bold single word "WAIT!" in yellow (BGR) with dark stroke
        cv.putText(frame, "WAIT!", (105, 390), cv.FONT_HERSHEY_DUPLEX, 2.0, (12, 12, 12), 10, cv.LINE_AA)
        cv.putText(frame, "WAIT!", (105, 390), cv.FONT_HERSHEY_DUPLEX, 2.0, (90, 240, 255), 5, cv.LINE_AA)
        found = youtube.line(frame, with_box=True)
        self.assertIsNotNone(found, "should detect centered bold single-word caption")
        _, tone, center, height, _ = found
        self.assertIn(tone, ("yellow", "white"))
        self.assertGreater(center, 0.4)
        self.assertLess(center, 0.65)
        self.assertGreater(height, 0.04)

    def test_dark_texture_in_dim_scene_is_not_mistaken_for_dark_caption(self):
        frame = np.full((360, 640, 3), (110, 85, 30), dtype=np.uint8)
        # Draw dark horizontal stripes/fish silhouettes in a dim underwater scene (p85 < 165)
        for x in range(180, 440, 22):
            cv.ellipse(frame, (x, 290), (8, 5), 0, 0, 360, (12, 10, 6), -1)
        found = youtube.line(frame)
        self.assertIsNone(found, "dim-scene dark shapes must not trigger false dark caption")

    def test_bw_monochrome_frame_border_and_tone_curve(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rng = np.random.default_rng(7)
            times = [i * 0.2 for i in range(15)]
            for i in range(len(times)):
                # High-contrast B&W interior framed by a crisp white gallery border (16px on 320x180)
                img = np.full((180, 320, 3), 245, dtype=np.uint8)
                inner = np.zeros((148, 288), dtype=np.uint8)
                # Checker/gradient grayscale scene
                grad = np.linspace(15, 225, 288, dtype=np.uint8)[None, :]
                inner[:, :] = grad
                inner[20:90, 40:150] = 28
                inner[50:120, 170:250] = 215
                noise = rng.integers(-6, 7, size=inner.shape)
                inner = np.clip(inner.astype(np.int16) + noise, 0, 255).astype(np.uint8)
                img[16:164, 16:304] = cv.cvtColor(inner, cv.COLOR_GRAY2BGR)
                cv.imwrite(str(root / f"{i}.jpg"), img)
            report = {"interval": [0.0, 3.0], "shots": [{} for _ in range(2)], "frames": len(times), "dropped": 0, "tail": [], "overlays": []}
            sig = signals.measure(root, times, report, None)
            self.assertIsNotNone(sig["frameBorder"])
            self.assertAlmostEqual(sig["frameBorder"]["width"], 16 / 180, delta=0.02)
            self.assertEqual(sig["frameBorder"]["color"], "#f5f5f5")
            self.assertIsNotNone(sig["toneCurve"])
            report["signals"] = sig
            md, _ = longform.compile_style([report], None, "Noir Border", 12, portable=True, source_url="https://vimeo.com/123456")
            parsed = read_style(md)
            self.assertEqual(parsed["profile"]["visual"]["saturate"], 0.0)
            self.assertEqual(parsed["profile"]["visual"]["frameBorder"]["color"], "#f5f5f5")
            self.assertIn("> Source: https://vimeo.com/123456", md)

    def test_pillarbox_and_dip_to_white_detection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            times = [i * 0.1 for i in range(24)]
            for i in range(len(times)):
                img = np.zeros((180, 320, 3), dtype=np.uint8)
                if i in (10, 11):
                    # Brief dip-to-white cut bridge
                    img[:, :] = 250
                elif i < 10:
                    # 4:3 pillarboxed colorful scene A (left/right 40px black bars)
                    img[:, 40:280] = (40, 130, 190)
                    cv.rectangle(img, (70, 30), (210, 140), (200, 180, 80), -1)
                else:
                    # 4:3 pillarboxed distinct scene B
                    img[:, 40:280] = (170, 80, 60)
                    cv.circle(img, (160, 90), 50, (90, 210, 120), -1)
                cv.imwrite(str(root / f"{i}.jpg"), img)
            report = {"interval": [0.0, 2.4], "shots": [{} for _ in range(2)], "frames": len(times), "dropped": 0, "tail": [], "overlays": []}
            sig = signals.measure(root, times, report, None)
            self.assertIsNotNone(sig["pillarbox"])
            self.assertAlmostEqual(sig["pillarbox"], 40 / 320, delta=0.02)
            self.assertGreaterEqual(sig["dipWhite"], 1)
            report["signals"] = sig
            md, _ = longform.compile_style([report], None, "Retro 4x3 Flash", 12, portable=True)
            parsed = read_style(md)
        self.assertGreater(parsed["profile"]["visual"]["pillarbox"], 0.1)
        self.assertEqual(parsed["profile"]["transitions"]["defaultCut"], "dip-white")

    def test_ocr_gate_rejects_non_text_and_detects_uppercase(self):
        from unittest.mock import patch
        from editstyle import precision

        frame = np.full((360, 640, 3), (35, 38, 42), dtype=np.uint8)
        cv.putText(frame, "HELLO WORLD", (140, 300), cv.FONT_HERSHEY_SIMPLEX, 1.3, (250, 250, 250), 3, cv.LINE_AA)
        frames = [frame.copy() for _ in range(6)]
        times = [i * 0.2 for i in range(6)]

        # 1. When OCR confirms empty text, false-positive screenText is stripped from cue
        cue_false = {"art": "postcard", "center": 0.81, "height": 0.1, "screenText": "white", "in": "none", "loop": "none", "out": "none"}
        with patch.object(precision, "_ocr_unavailable", False), patch.object(precision, "_run_ocr", return_value=(True, "")):
            res = precision.title(frames, times, cue_false, {})
        self.assertEqual(res, {})
        self.assertNotIn("screenText", cue_false)
        self.assertNotIn("art", cue_false)

        # 2. When OCR recognizes ALL-CAPS English text, uppercase=1 is recorded without persisting words
        cue_real = {"art": "postcard", "center": 0.81, "height": 0.1, "screenText": "white", "in": "none", "loop": "none", "out": "none"}
        with patch.object(precision, "_ocr_unavailable", False), patch.object(precision, "_run_ocr", return_value=(True, "HELLO WORLD")):
            res = precision.title(frames, times, cue_real, {})
        self.assertEqual(cue_real.get("screenText"), "white")
        self.assertEqual(res["phrasing"].get("uppercase"), 1)
        self.assertNotIn("HELLO", str(res))

    def test_word_highlight_dual_zone_and_playback_speed_schema(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            times = [i * 0.2 for i in range(10)]
            for i in range(len(times)):
                # White phrase with a bright yellow kinetic highlighted word in the same horizontal band
                img = np.full((360, 640, 3), (30, 34, 40), dtype=np.uint8)
                cv.putText(img, "WAIT FOR", (120, 285), cv.FONT_HERSHEY_DUPLEX, 1.3, (250, 250, 250), 3, cv.LINE_AA)
                cv.putText(img, "THIS!", (380, 285), cv.FONT_HERSHEY_DUPLEX, 1.3, (40, 235, 255), 4, cv.LINE_AA)
                cv.imwrite(str(root / f"{i}.jpg"), img)
            shots = [
                {"art": "postcard", "center": 0.16, "height": 0.08, "screenText": "yellow", "textInk": "ffe44d"},
                {"art": "postcard", "center": 0.80, "height": 0.10, "screenText": "white", "textInk": "ffffff"},
            ]
            report = {"interval": [0.0, 2.0], "shots": shots, "frames": len(times), "dropped": 0, "tail": [], "overlays": []}
            sig = signals.measure(root, times, report, None)
            self.assertIsNotNone(sig.get("wordHighlight"), "should detect yellow active-word highlight beside white words")
            report["signals"] = sig
            md, _ = longform.compile_style([report], None, "Kinetic Dual Zone", 12, portable=True)
            parsed = read_style(md)
            cap = parsed["profile"]["captions"]
            self.assertIn("wordHighlight", cap)
            self.assertIn("topStyle", cap)
            self.assertLessEqual(cap["topStyle"]["linePercent"], 35)
            self.assertGreaterEqual(cap["linePercent"], 65)
            # Perceptual colorStats must be emitted cleanly for 3D .cube LUT synthesis
            cs = parsed["profile"]["visual"].get("colorStats")
            self.assertIsNotNone(cs, "visual.colorStats must be emitted")
            self.assertEqual(len(cs["labMean"]), 3)
            self.assertEqual(len(cs["labStd"]), 3)
            self.assertEqual(len(cs["lumaQ"]), 7)
            self.assertEqual(len(cs["shadowRgb"]), 3)
            # Centered two-color kinetic line must report align='center' (union span, not white-only 'left')
            self.assertEqual(cap.get("align", "center"), "center")

    def test_crisp_dark_stroke_sampling_avoids_muddy_gray_fringe(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            times = [i * 0.25 for i in range(6)]
            # Build crisp white+yellow glyphs with a genuine 3px solid black outline + anti-aliased inner fringe
            white_m = np.zeros((360, 640), dtype=np.uint8)
            yellow_m = np.zeros((360, 640), dtype=np.uint8)
            cv.putText(white_m, "WAIT FOR", (110, 290), cv.FONT_HERSHEY_DUPLEX, 1.3, 255, 4, cv.LINE_AA)
            cv.putText(yellow_m, "THIS!", (365, 290), cv.FONT_HERSHEY_DUPLEX, 1.3, 255, 4, cv.LINE_AA)
            all_ink = np.maximum(white_m, yellow_m)
            outline = cv.dilate(all_ink, np.ones((7, 7), np.uint8)) > 0
            for i in range(len(times)):
                img = np.full((360, 640, 3), (185, 175, 165), dtype=np.uint8)
                img[outline] = (6, 6, 10)
                w_alpha = white_m.astype(np.float32)[:, :, None] / 255.0
                y_alpha = yellow_m.astype(np.float32)[:, :, None] / 255.0
                img = np.clip(img * (1.0 - w_alpha) + np.array([255, 255, 255]) * w_alpha, 0, 255).astype(np.uint8)
                img = np.clip(img * (1.0 - y_alpha) + np.array([30, 240, 255]) * y_alpha, 0, 255).astype(np.uint8)
                cv.imwrite(str(root / f"{i}.jpg"), img)
            shots = [{"art": "postcard", "center": 0.80, "height": 0.11, "screenText": "white", "textInk": "ffffff"}]
            report = {"interval": [0.0, 1.5], "shots": shots, "frames": len(times), "dropped": 0, "tail": [], "overlays": []}
            sig = signals.measure(root, times, report, None)
            sc = sig.get("strokeColor")
            self.assertIsNotNone(sc)
            hx = sc.lstrip("#")
            r, g, b = int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16)
            luma = 0.299 * r + 0.587 * g + 0.114 * b
            self.assertLess(luma, 45, f"stroke color should be crisp dark black, not muddy gray: {sc}")
            self.assertEqual(sig.get("align"), "center", "union horizontal span of centered 2-color line must be center")
            self.assertIn(sig.get("fontFamily"), ("gothic", "serif", "handwriting", "rounded", "display"))

    def test_five_family_font_classification_and_named_font_mapping(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            times = [i * 0.25 for i in range(4)]
            # Synthetic handwriting-like glyphs with irregular baseline and varying heights
            txt_m = np.zeros((360, 640), dtype=np.uint8)
            for ci, (ch, dy, sc) in enumerate([("H", 0, 1.0), ("e", 4, 0.8), ("l", -4, 1.3), ("l", 3, 1.2), ("o", -2, 0.85), ("w", 4, 1.0), ("o", -3, 0.8), ("r", 4, 1.05), ("l", -3, 1.25), ("d", 2, 0.9)]):
                cv.putText(txt_m, ch, (205 + ci * 22, 286 + dy), cv.FONT_HERSHEY_DUPLEX, sc, 255, 2, cv.LINE_AA)
            txt_m = cv.dilate(txt_m, np.ones((2, 2), np.uint8))
            for i in range(len(times)):
                img = np.full((360, 640, 3), (30, 34, 42), dtype=np.uint8)
                img[txt_m > 0] = (250, 250, 250)
                cv.imwrite(str(root / f"{i}.jpg"), img)
            shots = [{"art": "postcard", "center": 0.78, "height": 0.11, "screenText": "white", "textInk": "ffffff", "font": "Gowun Batang"}]
            report = {"interval": [0.0, 1.0], "shots": shots, "frames": len(times), "dropped": 0, "tail": [], "overlays": []}
            sig = signals.measure(root, times, report, None)
            self.assertEqual(sig.get("fontFamily"), "handwriting")
            report["signals"] = sig
            md, _ = longform.compile_style([report], None, "Serif Named Override", 4, portable=True)
            parsed = read_style(md)
            self.assertEqual(parsed["profile"]["captions"]["fontFamily"], "serif")

    def test_hue_zones_and_beat_synced_target_cut_extraction(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            times = [i * 0.2 for i in range(15)]
            # Alternating bright blue sky + green grass scenes so cuts & hueZones (skyLab, foliageLab) are extracted
            for i in range(len(times)):
                img = np.zeros((360, 640, 3), dtype=np.uint8)
                if (i // 3) % 2 == 0:
                    img[:180, :] = (230, 170, 90)   # bright blue sky (BGR)
                    img[180:, :] = (35, 115, 40)   # rich green foliage (BGR)
                else:
                    img[:180, :] = (195, 130, 50)   # deeper blue sky (BGR)
                    img[180:, :] = (60, 145, 225)   # golden sunset sand (BGR)
                cv.imwrite(str(root / f"{i}.jpg"), img)
            report = {"interval": [0.0, 3.0], "shots": [{}], "frames": len(times), "dropped": 0, "tail": [], "overlays": []}
            sig = signals.measure(root, times, report, None)
            cs = sig.get("colorStats")
            self.assertIsNotNone(cs)
            self.assertIn("hueZones", cs)
            self.assertIn("skyLab", cs["hueZones"])
            self.assertIn("foliageLab", cs["hueZones"])
            sig["audio"] = {"music": 0.12, "hits": [], "method": "stft", "bpm": 120.0}
            report["signals"] = sig
            md, _ = longform.compile_style([report], None, "Sky Beat Recut", 15, portable=True)
            parsed = read_style(md)
            self.assertIn("hueZones", parsed["profile"]["visual"]["colorStats"])
            pacing = parsed["profile"].get("pacing", {})
            self.assertIn("targetCutSec", pacing)
            self.assertTrue(pacing.get("beatSync"))

    def test_contact_sheet_frames_generation_for_url_vision_director(self):
        from editstyle.learn import _save_contact_sheet_frames

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            frames = []
            colors = [(220, 120, 40), (40, 180, 90), (60, 80, 210), (190, 170, 50)]
            for idx, bgr in enumerate(colors):
                img = np.full((360, 640, 3), bgr, dtype=np.uint8)
                cv.putText(img, f"TILE {idx}", (180, 200), cv.FONT_HERSHEY_SIMPLEX, 1.5, (255, 255, 255), 3)
                p = root / f"{idx}.jpg"
                cv.imwrite(str(p), img)
                frames.append(p)
            out_sheet = root / "contact-sheet.jpg"
            self.assertTrue(_save_contact_sheet_frames(frames, out_sheet))
            sheet = cv.imread(str(out_sheet))
            self.assertIsNotNone(sheet)
            self.assertEqual(sheet.shape[:2], (540, 960))


if __name__ == "__main__":
    unittest.main()
