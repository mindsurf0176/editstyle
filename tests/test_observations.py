import json
import tempfile
import unittest
from pathlib import Path

import cv2 as cv
import numpy as np

from editstyle import longform, observations, precision, signals


def read(md):
    serialized = md.split("## Observations\n")[1].splitlines()[0]
    assert len(serialized) <= 33_000
    return json.loads(serialized)


class ObservationsTest(unittest.TestCase):
    def test_scene_cuts_are_normalized_and_caption_words_do_not_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for i in range(8):
                img = np.full((90, 160, 3), (10, 50, 90) if i < 2 else (200, 160, 120), np.uint8)
                cv.imwrite(str(folder / f"{i}.jpg"), img)
            report = dict(
                interval=[10, 14],
                frames=8,
                dropped=0,
                tail=[],
                shots=[dict(scale=1.12), {}],
                slots=[
                    dict(
                        slot=0,
                        times=[10, 10.5, 11],
                        matches=[[10, 1], [10.5, 1], [11, 1]],
                        phrasing=observations.phrasing("비공개 자막입니다 ㅋㅋ!"),
                        fontCandidates=[["A", 0.5], ["B", 0.8]],
                    ),
                    dict(slot=1, times=[12, 12.5], matches=[[12, 1], [12.5, 1]]),
                ],
            )
            report["signals"] = signals.measure(
                folder, [10 + i * 0.5 for i in range(8)], report, None
            )
            md, _ = longform.compile_style([report], None, "Grade", 96, portable=True)
            self.assertNotIn("비공개", md + json.dumps(report, ensure_ascii=False))
            info = read(md)
            self.assertEqual(info["fonts"][0]["name"], "B")
            self.assertEqual(info["rules"]["laugh"]["count"], 1)
            self.assertEqual(info["rules"]["laugh"]["zoom"], 1)
            self.assertEqual(info["captions"]["gap"], 0.5)
            self.assertEqual(info["captions"]["seconds"], 1.25)
            self.assertEqual(info["captions"]["laugh"], 1)
            self.assertEqual(info["scenes"][0]["end"], 0.25)
            self.assertEqual(info["scenes"][1]["at"], 0.25)
            self.assertEqual(info["scenes"][-1]["end"], 1)
            np.testing.assert_allclose(info["scenes"][0]["rgb"], [90, 50, 10], atol=2)

    def test_animated_flat_ink_excludes_background_and_untrusted_tracks(self):
        frames = []
        for i in range(10):
            frame = np.full((90, 160, 3), 20 + i * 3, np.uint8)
            frame[30:60, 60:90] = (0, 0, 255)
            if 3 <= i <= 6:
                frame[30:40, 60:90] = i
            frames.append(frame)
        track = [[i / 10, 0.99, 75 / 160, 0.5, 1] for i in range(10)]
        rgba = np.full((30, 30, 4), (0, 0, 255, 255), np.uint8)
        updates = observations.animation(frames, track, rgba, precision.raster)
        self.assertEqual(len(updates), 2)
        self.assertAlmostEqual(updates[0]["at"], 1 / 3, places=3)
        self.assertEqual(updates[0]["pixels"][:96], "0" * 96)
        self.assertEqual(len(updates[0]["pixels"]), 6144)
        for row in track:
            row[1] = 0.2
        self.assertEqual(observations.animation(frames, track, rgba, precision.raster), [])

    def test_animation_budgets_and_selected_indices(self):
        frame = dict(at=0.5, pixels="1" * 6144, palette="f" * 90)
        cue = dict(
            decals=[
                dict(box=[0.1, 0.1, 0.1, 0.1], pixels=frame["pixels"], palette=frame["palette"])
            ]
        )
        obs = dict(animation=[frame], segments=[dict(start=0, end=2, kind="travel")])
        record = dict(interval=[0, 20], shots=[cue] * 10, signals=dict(observations=[obs] * 10))
        result = observations.export([record], list(range(1, 10)), [{}, *[cue] * 8])
        self.assertEqual(result["animations"][0]["shot"], 1)
        self.assertLessEqual(len(json.dumps(result, separators=(",", ":"))), 33000)
        self.assertEqual(result["rules"]["travel"]["count"], 10)

    def test_animated_jpeg_cutout_survives_portable_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            times = [i / 10 for i in range(20)]
            (root / "capture.json").write_text(
                json.dumps(dict(start=0, end=2, dropped=0, timestamps=times))
            )
            for i in range(20):
                frame = np.full((180, 320, 3), 30 + (i % 4) * 35, np.uint8)
                cv.circle(frame, (100, 96), 29, (0, 0, 255), -1)
                if 12 <= i < 17:
                    cv.circle(frame, (100, 96), 13, (40, 40, 40), -1)
                cv.imwrite(str(root / f"{i}.jpg"), frame, [cv.IMWRITE_JPEG_QUALITY, 100])
            report = precision.analyze(
                root, root, None, "Ink", root / "empty", section=True, visual_only=True
            )
            report["signals"] = signals.measure(root, times, report, None)
            md, _ = longform.compile_style([report], None, "Ink", 96, portable=True)
            anim = read(md)["animations"][0]
            self.assertEqual((anim["shot"], anim["layer"]), (0, 0))
            self.assertEqual(len(anim["frames"]), 2)

    def test_anonymous_caption_style(self):
        self.assertEqual(observations.phrasing("이제 도착했어요!")["polite"], 1)
        self.assertEqual(observations.phrasing("OMG!!")["kind"], "surprise")
        self.assertEqual(observations.phrasing("커피 한 잔?")["kind"], "food")
        self.assertEqual(observations.phrasing("바다")["kind"], "landscape")
        self.assertEqual(observations.phrasing("한 입만 먹어보자")["kind"], "food")
        self.assertEqual(observations.phrasing("오늘 데이트 코스")["kind"], "couple")
        self.assertEqual(observations.phrasing("일출 보러 지하철 탐")["kind"], "travel")

    def test_downsampled_scenes_preserve_labeled_kind_and_font_support_ranking(self):
        segments = [
            dict(
                start=i * 2,
                end=(i + 1) * 2,
                kind="food" if i % 3 == 0 else "",
                light=100,
                contrast=40,
                saturation=60,
                black=10,
                white=220,
                rgb=[100, 100, 100],
            )
            for i in range(60)
        ]
        obs_rows = [
            dict(
                segments=[seg],
                fonts=[["ConsistentFont", 0.60]] + ([["FlukeFont", 0.63]] if i == 0 else []),
            )
            for i, seg in enumerate(segments)
        ]
        record = dict(
            interval=[0, 120],
            shots=[{}] * 60,
            signals=dict(observations=obs_rows),
        )
        exported = observations.export([record], list(range(60)), [{}] * 60)
        self.assertTrue(any(s["kind"] == "food" for s in exported["scenes"]))
        self.assertEqual(exported["fonts"][0]["name"], "ConsistentFont")
