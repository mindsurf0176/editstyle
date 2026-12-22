"""Tests for editstyle-profile blocks, seconds-based planning, and enriched reference drafts."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from editstyle.catalog import (
    get_style,
    list_styles,
    plan_style_effects_seconds,
    read_style,
)
from editstyle.reference import reference_draft, vlog_profile
from editstyle.scenes import plan_scenes_seconds

ROOT = Path(__file__).resolve().parents[1]

try:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
except ImportError:
    ClientSession = None


def _doc_with_profile(profile: dict) -> str:
    return "# Profile Test\n> EDITSTYLE v1\n## Profile\n```editstyle-profile\n" + json.dumps(profile) + "\n```\n"


class ProfileValidationTests(unittest.TestCase):
    def test_shot_profile_allows_only_known_assets(self):
        profile = vlog_profile([], None)
        shot = dict(art="mint", center=.8, height=.1, mark="stars", mx=.7, my=.2,
                    width=.1, scale=1.05, pop=True)
        profile["vlog"]["shots"] = [shot, {}]
        self.assertEqual(read_style(_doc_with_profile(profile))["profile"], profile)
        for bad in ({"mark": "../path"}, {"height": 0}, {"pop": 1}, {"in": "wipe"},
                    {"url": "external"}, {"scale": 2}, {"art": "unknown"}):
            profile["vlog"]["shots"] = [{**shot, **bad}]
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                read_style(_doc_with_profile(profile))

    def test_vlog_draft_defaults_density_and_validation(self):
        profile = vlog_profile([1, 3, 5], {"true_peak_dbfs": -12})
        self.assertEqual(read_style(_doc_with_profile(profile))["profile"], profile)
        self.assertEqual(profile["vlog"], dict(mood="playful", intervalSec=4, stickers=True, zoom=True, sfx=True))
        self.assertFalse(vlog_profile([1, 3, 5], None)["vlog"]["sfx"])
        self.assertFalse(vlog_profile([1, 3, 5], {"true_peak_dbfs": 0})["vlog"]["sfx"])
        self.assertFalse(vlog_profile([0, 8, 16], None)["vlog"]["stickers"])
        self.assertEqual(vlog_profile([], None)["vlog"]["mood"], "diary")
        for bad in ({"zoom": 1}, {"mood": "unknown"}, {"intervalSec": 1}, {"url": "external"}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                read_style(_doc_with_profile({**profile, "vlog": {**profile["vlog"], **bad}}))


    def test_all_eleven_presets_include_valid_profiles(self):
        presets = list_styles()
        self.assertEqual(len(presets), 11)
        for item in presets:
            style = get_style(item["id"])
            self.assertIn("profile", style, item["id"])
            self.assertEqual(style["profile"]["version"], 1, item["id"])
        punchy = get_style("shorts-punchy")["profile"]
        self.assertEqual(punchy["pacing"]["noiseDb"], -34)
        self.assertEqual(punchy["pacing"]["minSilenceSec"], 0.25)
        self.assertEqual(punchy["captions"]["preset"], "shorts-bold")
        self.assertEqual(punchy["visual"]["aspectRatio"], "9:16")

    def test_partial_profile_preserves_omissions_and_rejects_bad_inputs(self):
        minimal = read_style(_doc_with_profile({
            "version": 1,
            "parameterOrigin": "user-specified",
            "audio": {"targetLufs": -14},
        }))
        self.assertEqual(minimal["profile"], {
            "version": 1,
            "parameterOrigin": "user-specified",
            "audio": {"targetLufs": -14},
        })
        self.assertNotIn("captions", minimal["profile"])

        untagged = "# Plain\n> EDITSTYLE v1\n## Profile\n```json\n{\"version\": 1}\n```\n"
        self.assertNotIn("profile", read_style(untagged))

        bad_profiles = [
            {"version": True, "parameterOrigin": "user-specified", "audio": {"targetLufs": -14}},
            {"version": 1, "parameterOrigin": "user-specified"},
            {"version": 1, "parameterOrigin": "user-specified", "audio": {}},
            {"version": 1, "parameterOrigin": "user-specified", "unknown": {"a": 1}},
            {"version": 1, "parameterOrigin": "user-specified", "pacing": {"trimSilence": 1}},
            {"version": 1, "parameterOrigin": "user-specified", "pacing": {"noiseDb": -2}},
            {"version": 1, "parameterOrigin": "user-specified", "captions": {"color": "red; expression(1)"}},
            {"version": 1, "parameterOrigin": "user-specified", "captions": {"background": "url(https://evil.example)"}},
            {"version": 1, "parameterOrigin": "user-specified", "captions": {"background": "rgba(300, 0, 0, 0.5)"}},
            {"version": 1, "parameterOrigin": "user-specified", "captions": {"fontSizePx": True}},
            {"version": 1, "parameterOrigin": "user-specified", "visual": {"saturate": 9}},
        ]
        for bad in bad_profiles:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                read_style(_doc_with_profile(bad))


class SecondsPlanningTests(unittest.TestCase):
    def setUp(self):
        self.style = get_style("muhan-sangsa-reaction")

    def test_plan_effects_seconds_and_clip_variants(self):
        plan = plan_style_effects_seconds(self.style, 2.5, 4.0)
        self.assertEqual(plan["unit"], "seconds")
        self.assertEqual(plan["target"], {"startSec": 2.5, "endSec": 4.0, "durationSec": 1.5})
        scale, overlay = plan["operations"]
        self.assertEqual(scale["status"], "proposed")
        self.assertEqual(scale["holdUntilSec"], 4.0)
        self.assertEqual(scale["keyframes"], [
            {"offsetSec": 0.0, "atSec": 2.5, "scaleRelativeToBase": 1.0},
            {"offsetSec": 0.16, "atSec": 2.66, "scaleRelativeToBase": 1.12},
        ])
        self.assertEqual(scale["monticMotion"], {
            "scale": [
                {"t": 0.0, "v": 1.0, "ease": "linear"},
                {"t": 0.16, "v": 1.12, "ease": "linear"},
            ],
        })
        self.assertEqual(overlay["startSec"], 2.62)
        self.assertEqual(overlay["endSec"], 3.72)
        self.assertFalse(overlay["clippedToRange"])

        short = plan_style_effects_seconds(self.style, 1.0, 1.15)
        self.assertEqual(short["operations"][0]["status"], "skipped")
        self.assertEqual(short["operations"][1]["endSec"], 1.15)
        self.assertTrue(short["operations"][1]["clippedToRange"])

        custom = read_style(
            "# Clip Punch\n> EDITSTYLE v1\n## Effects\n```editstyle-effects\n"
            + json.dumps({
                "version": 1,
                "trigger": "selected-clip",
                "parameterOrigin": "user-specified",
                "effects": [
                    {
                        "kind": "scale",
                        "anchor": "frame-center",
                        "keyframes": [
                            {"offsetSec": 0, "scaleRelativeToBase": 1.0},
                            {"offsetSec": 0.25, "scaleRelativeToBase": 1.08},
                        ],
                        "holdUntil": "end-of-clip",
                    },
                    {
                        "kind": "text-overlay",
                        "offsetSec": 0.1,
                        "durationSec": 1.0,
                        "position": "upper-center",
                        "exampleText": "핵심 포인트",
                    },
                ],
            })
            + "\n```\n"
        )
        custom["id"] = "clip-punch"
        custom_plan = plan_style_effects_seconds(custom, 0.0, 2.0)
        self.assertEqual(custom_plan["operations"][1]["position"], "upper-center")

        for start, end in ((1.0, 1.0), (-0.1, 2.0), (True, 2.0), (0.0, float("nan"))):
            with self.subTest(start=start, end=end), self.assertRaises(ValueError):
                plan_style_effects_seconds(self.style, start, end)

    def test_plan_scenes_seconds_and_cli(self):
        target = {
            "version": 1,
            "unit": "seconds",
            "selection": [2.0, 6.0],
            "speechReviewed": [[2.0, 6.0]],
            "utterances": [
                {"id": "reply", "seconds": [2.5, 3.0], "unexpected": "yes"},
                {"id": "next-line", "seconds": [4.8, 5.5], "unexpected": "no"},
            ],
            "shots": [
                {"id": "speaker", "seconds": [2.0, 3.1], "locked": False},
                {"id": "reaction-a", "seconds": [3.1, 3.4], "locked": False},
                {"id": "reaction-b", "seconds": [3.4, 5.0], "locked": False},
                {"id": "next-shot", "seconds": [5.0, 6.0], "locked": False},
            ],
            "judgments": [
                {"replyId": "reply", "shotId": "reaction-a", "reaction": "yes", "strength": "subtle", "evidenceRefs": ["g1"]},
                {
                    "replyId": "reply", "shotId": "reaction-b", "reaction": "yes", "strength": "strong",
                    "evidenceRefs": ["g2"], "scaleCheck": "clear", "captionCheck": "clear",
                    "approvedCaption": "지금 분위기 실화?",
                },
            ],
        }
        planned = plan_scenes_seconds(self.style, target, "reply-pause-reaction", allow_trial=True)
        self.assertEqual(planned["unit"], "seconds")
        group = planned["groups"][0]
        self.assertEqual(group["selectedShotId"], "reaction-b")
        winner = group["candidates"][1]
        self.assertEqual(winner["anchorSec"], 3.4)
        scale, caption = winner["effects"]["operations"]
        self.assertEqual(scale["monticMotion"]["scale"][-1]["t"], 0.16)
        self.assertEqual(caption["text"], "지금 분위기 실화?")
        self.assertEqual(caption["startSec"], 3.52)

        with tempfile.TemporaryDirectory() as tmp:
            target_path = Path(tmp) / "target.json"
            target_path.write_text(json.dumps(target), encoding="utf-8")
            cli_scenes = subprocess.run(
                [sys.executable, "-m", "editstyle.catalog", "plan-scenes", "muhan-sangsa-reaction",
                 str(target_path), "--pattern", "reply-pause-reaction", "--allow-trial"],
                cwd=ROOT, capture_output=True, text=True, check=False,
            )
            self.assertEqual(cli_scenes.returncode, 0, cli_scenes.stderr)
            self.assertEqual(json.loads(cli_scenes.stdout), planned)

        cli_effects = subprocess.run(
            [sys.executable, "-m", "editstyle.catalog", "plan-effects", "muhan-sangsa-reaction",
             "--start-sec", "2.5", "--end-sec", "4.0"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(cli_effects.returncode, 0, cli_effects.stderr)
        self.assertEqual(json.loads(cli_effects.stdout)["target"]["durationSec"], 1.5)

        mixed = subprocess.run(
            [sys.executable, "-m", "editstyle.catalog", "plan-effects", "muhan-sangsa-reaction",
             "--start-sec", "0", "--end-sec", "2", "--fps", "30"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(mixed.returncode, 2)


@unittest.skipIf(ClientSession is None, "Install mcp<2 to run protocol integration")
class SecondsMCPTests(unittest.IsolatedAsyncioTestCase):
    async def test_mcp_seconds_tools(self):
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "editstyle.mcp_server"],
            cwd=str(ROOT),
        )
        async with stdio_client(params) as (reader, writer), ClientSession(reader, writer) as client:
            await client.initialize()
            res = await client.call_tool("editstyle_plan_effects_seconds", {
                "style_id": "muhan-sangsa-reaction", "start_sec": 1.0, "end_sec": 3.0,
            })
            self.assertFalse(res.isError)
            payload = json.loads(res.content[0].text)
            self.assertEqual(payload["unit"], "seconds")
            self.assertEqual(payload["operations"][0]["monticMotion"]["scale"][1]["t"], 0.16)

            target = {
                "version": 1,
                "unit": "seconds",
                "selection": [0.0, 4.0],
                "speechReviewed": [[0.0, 4.0]],
                "utterances": [{"id": "u1", "seconds": [0.2, 0.8], "unexpected": "yes"}],
                "shots": [
                    {"id": "s1", "seconds": [0.0, 1.0], "locked": False},
                    {"id": "s2", "seconds": [1.0, 3.5], "locked": False},
                ],
                "judgments": [{
                    "replyId": "u1", "shotId": "s2", "reaction": "yes", "strength": "strong",
                    "evidenceRefs": ["e1"], "scaleCheck": "clear", "captionCheck": "clear",
                    "approvedCaption": "리액션 확인",
                }],
            }
            scene_res = await client.call_tool("editstyle_plan_scenes_seconds", {
                "style_id": "muhan-sangsa-reaction",
                "target": target,
                "pattern_id": "reply-pause-reaction",
                "allow_trial": True,
            })
            self.assertFalse(scene_res.isError)
            self.assertEqual(scene_res.structuredContent["unit"], "seconds")
            self.assertEqual(scene_res.structuredContent["groups"][0]["selectedShotId"], "s2")


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg/ffprobe required")
class EnrichedDraftTests(unittest.TestCase):
    def test_reference_draft_records_media_and_audio_observations_without_leaking_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            clip = Path(tmp) / "secret-reference-name.mp4"
            subprocess.run(
                [
                    "ffmpeg", "-v", "error", "-y",
                    "-f", "lavfi", "-i", "color=black:s=160x90:r=24:d=3",
                    "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=1",
                    "-f", "lavfi", "-i", "anullsrc=channel_layout=mono:sample_rate=48000:d=1",
                    "-f", "lavfi", "-i", "sine=frequency=520:sample_rate=48000:duration=1",
                    "-filter_complex", "[1:a][2:a][3:a]concat=n=3:v=0:a=1[a]",
                    "-map", "0:v", "-map", "[a]",
                    "-c:v", "mpeg4", "-c:a", "aac", str(clip),
                ],
                check=True, capture_output=True,
            )
            draft, count = reference_draft(clip, "Synth Ref")
            self.assertEqual(count, 0)
            self.assertEqual(read_style(draft)["name"], "Synth Ref")
            self.assertIn("Media stream facts: 160x90 (16:9)", draft)
            self.assertIn("audio present", draft)
            self.assertIn("Audio observations", draft)
            self.assertIn("silence intervals: 1", draft)
            self.assertIn("LUFS", draft)
            self.assertNotIn(clip.name, draft)
            self.assertNotIn(tmp, draft)
            self.assertNotIn("editstyle-profile", draft)
