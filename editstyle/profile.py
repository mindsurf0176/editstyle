"""Portable structured profile blocks (`editstyle-profile`) for EDITSTYLE.md."""

from __future__ import annotations

import math
import re

from editstyle.effects import _require, read_tagged_json

PROFILE_GROUPS = ("pacing", "transitions", "motion", "captions", "audio", "visual", "vlog")
HEX_COLOR = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
RGB_COLOR = re.compile(
    r"^rgba?\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})"
    r"(?:\s*,\s*(0|1|0?\.\d+|1\.0+))?\s*\)$"
)


def _finite_number(value, minimum: float, maximum: float, field: str) -> None:
    _require(
        type(value) in (int, float) and math.isfinite(value) and minimum <= value <= maximum,
        f"Expected {field} between {minimum} and {maximum}",
    )


def _exact_int(value, minimum: int, maximum: int, field: str) -> None:
    _require(
        type(value) is int and minimum <= value <= maximum,
        f"Expected integer {field} between {minimum} and {maximum}",
    )


def _exact_bool(value, field: str) -> None:
    _require(type(value) is bool, f"Expected boolean for {field}")


def _choice(value, allowed: tuple[str, ...], field: str) -> None:
    _require(
        isinstance(value, str) and value in allowed,
        f"Expected {field} to be one of {', '.join(allowed)}",
    )


def _check_keys(obj, allowed: set[str], group: str) -> None:
    _require(isinstance(obj, dict) and bool(obj), f"{group} must be a non-empty object")
    unknown = set(obj) - allowed
    _require(not unknown, f"Unsupported fields in {group}: {', '.join(sorted(unknown))}")


def _validate_hex_color(value, field: str) -> None:
    _require(isinstance(value, str) and HEX_COLOR.fullmatch(value) is not None, f"Invalid hex color for {field}")


def _validate_background_color(value, field: str) -> None:
    _require(isinstance(value, str), f"Invalid background color for {field}")
    if value == "none" or HEX_COLOR.fullmatch(value) is not None:
        return
    match = RGB_COLOR.fullmatch(value)
    _require(match is not None, f"Invalid background color for {field}")
    r, g, b = (int(match.group(1)), int(match.group(2)), int(match.group(3)))
    _require(0 <= r <= 255 and 0 <= g <= 255 and 0 <= b <= 255, f"RGB channel out of range in {field}")
    alpha = match.group(4)
    if alpha is not None:
        _require(0.0 <= float(alpha) <= 1.0, f"Alpha out of range in {field}")


def _validate_pacing(pacing: dict) -> None:
    _check_keys(
        pacing,
        {
            "trimSilence", "cutInternalSilence", "noiseDb", "minSilenceSec",
            "padStartSec", "padEndSec", "internalGapSec", "tailBreathSec", "sceneGapSec",
            "playbackSpeed", "targetCutSec", "beatSync",
        },
        "pacing",
    )
    for key in ("trimSilence", "cutInternalSilence"):
        if key in pacing:
            _exact_bool(pacing[key], f"pacing.{key}")
    bounds = {
        "noiseDb": (-80, -10),
        "minSilenceSec": (0.05, 10),
        "padStartSec": (0, 2),
        "padEndSec": (0, 2),
        "internalGapSec": (0, 2),
        "tailBreathSec": (0, 5),
        "sceneGapSec": (0, 5),
        "playbackSpeed": (0.5, 1.5),
        "targetCutSec": (0.6, 15.0),
    }
    for key, (lo, hi) in bounds.items():
        if key in pacing:
            _finite_number(pacing[key], lo, hi, f"pacing.{key}")
    if "beatSync" in pacing:
        _exact_bool(pacing["beatSync"], "pacing.beatSync")


def _validate_transitions(transitions: dict) -> None:
    _check_keys(transitions, {"fadeInSec", "fadeOutSec", "defaultCut", "dissolveSec"}, "transitions")
    for key in ("fadeInSec", "fadeOutSec"):
        if key in transitions:
            _finite_number(transitions[key], 0, 10, f"transitions.{key}")
    if "defaultCut" in transitions:
        _choice(transitions["defaultCut"], ("hard", "dissolve", "dip-white", "dip-black"), "transitions.defaultCut")
    if "dissolveSec" in transitions:
        _finite_number(transitions["dissolveSec"], 0, 5, "transitions.dissolveSec")


def _validate_motion(motion: dict) -> None:
    _check_keys(motion, {"stillMotion", "kenBurnsScale", "kenBurnsPanPx", "zoomStyle"}, "motion")
    if "stillMotion" in motion:
        _choice(
            motion["stillMotion"],
            ("none", "auto", "zoom-in", "zoom-out", "pan-left", "pan-right"),
            "motion.stillMotion",
        )
    if "kenBurnsScale" in motion:
        pair = motion["kenBurnsScale"]
        _require(isinstance(pair, list) and len(pair) == 2, "motion.kenBurnsScale must be [start, end]")
        _finite_number(pair[0], 0.5, 3.0, "motion.kenBurnsScale[0]")
        _finite_number(pair[1], 0.5, 3.0, "motion.kenBurnsScale[1]")
    if "kenBurnsPanPx" in motion:
        _finite_number(motion["kenBurnsPanPx"], 0, 300, "motion.kenBurnsPanPx")
    if "zoomStyle" in motion:
        _choice(motion["zoomStyle"], ("pulse", "punch-in"), "motion.zoomStyle")


def _validate_captions(captions: dict) -> None:
    _check_keys(
        captions,
        {
            "enabled", "preset", "position", "linePercent", "maxCharsLandscape",
            "maxCharsPortrait", "fontSizePx", "fontWeight", "fontFamily", "color", "background",
            "strokeColor", "italic", "align", "glowColor", "uppercase", "gradient",
            "wordHighlight", "topStyle", "depthCaption", "graphicTemplate", "accentColor",
        },
        "captions",
    )
    if "enabled" in captions:
        _exact_bool(captions["enabled"], "captions.enabled")
    if "preset" in captions:
        _choice(
            captions["preset"],
            ("default", "shorts-bold", "clean-bottom", "cinematic-soft", "bold", "clean", "highlight"),
            "captions.preset",
        )
    if "position" in captions:
        _choice(captions["position"], ("bottom", "middle", "top"), "captions.position")
    if "linePercent" in captions:
        _finite_number(captions["linePercent"], 5, 95, "captions.linePercent")
    int_bounds = {
        "maxCharsLandscape": (6, 80),
        "maxCharsPortrait": (4, 40),
        "fontSizePx": (16, 120),
        "fontWeight": (100, 900),
    }
    for key, (lo, hi) in int_bounds.items():
        if key in captions:
            _exact_int(captions[key], lo, hi, f"captions.{key}")
    if "fontFamily" in captions:
        _choice(captions["fontFamily"], ("gothic", "serif", "handwriting", "rounded", "display"), "captions.fontFamily")
    if "color" in captions:
        _validate_hex_color(captions["color"], "captions.color")
    if "background" in captions:
        _validate_background_color(captions["background"], "captions.background")
    if "strokeColor" in captions:
        _validate_hex_color(captions["strokeColor"], "captions.strokeColor")
    if "italic" in captions:
        _exact_bool(captions["italic"], "captions.italic")
    if "align" in captions:
        _choice(captions["align"], ("left", "center", "right"), "captions.align")
    if "glowColor" in captions:
        _validate_hex_color(captions["glowColor"], "captions.glowColor")
    if "uppercase" in captions:
        _exact_bool(captions["uppercase"], "captions.uppercase")
    if "gradient" in captions:
        grad = captions["gradient"]
        _require(isinstance(grad, list) and len(grad) == 2, "captions.gradient must be [topHex, bottomHex]")
        _validate_hex_color(grad[0], "captions.gradient[0]")
        _validate_hex_color(grad[1], "captions.gradient[1]")
    if "wordHighlight" in captions:
        _validate_hex_color(captions["wordHighlight"], "captions.wordHighlight")
    if "depthCaption" in captions:
        _exact_bool(captions["depthCaption"], "captions.depthCaption")
    if "graphicTemplate" in captions:
        _choice(
            captions["graphicTemplate"],
            (
                "none", "editorial-bar", "glass-pill", "magazine-hero", "cinema-credit",
                "kinetic-badge", "lower-third-pro", "callout-arrow", "chapter-slate",
            ),
            "captions.graphicTemplate",
        )
    if "accentColor" in captions:
        _validate_hex_color(captions["accentColor"], "captions.accentColor")
    if "topStyle" in captions:
        ts = captions["topStyle"]
        _check_keys(ts, {"linePercent", "color", "background", "fontSizePx", "fontWeight"}, "captions.topStyle")
        if "linePercent" in ts:
            _finite_number(ts["linePercent"], 5, 45, "captions.topStyle.linePercent")
        if "color" in ts:
            _validate_hex_color(ts["color"], "captions.topStyle.color")
        if "background" in ts:
            _validate_background_color(ts["background"], "captions.topStyle.background")
        if "fontSizePx" in ts:
            _exact_int(ts["fontSizePx"], 16, 120, "captions.topStyle.fontSizePx")
        if "fontWeight" in ts:
            _exact_int(ts["fontWeight"], 100, 900, "captions.topStyle.fontWeight")


def _validate_audio(audio: dict) -> None:
    _check_keys(audio, {"targetLufs", "bgmVolume", "duckTo", "fadeInSec", "fadeOutSec"}, "audio")
    bounds = {
        "targetLufs": (-36, -6),
        "bgmVolume": (0, 1),
        "duckTo": (0, 1),
        "fadeInSec": (0, 10),
        "fadeOutSec": (0, 10),
    }
    for key, (lo, hi) in bounds.items():
        if key in audio:
            _finite_number(audio[key], lo, hi, f"audio.{key}")


def _validate_visual(visual: dict) -> None:
    _check_keys(
        visual,
        {
            "aspectRatio", "framing", "brightness", "contrast", "saturate", "hueDeg",
            "letterbox", "pillarbox", "frameBorder", "toneCurve", "colorStats",
            "vignette", "grain", "bloom",
            "warmth", "tint", "blackLift", "shadowTint", "highlightTint",
        },
        "visual",
    )
    if "aspectRatio" in visual:
        _choice(visual["aspectRatio"], ("9:16", "16:9", "1:1", "4:5", "3:4", "preserve"), "visual.aspectRatio")
    if "framing" in visual:
        _choice(visual["framing"], ("fill", "fit"), "visual.framing")
    bounds = {
        "brightness": (0.2, 2.5),
        "contrast": (0.2, 2.5),
        "saturate": (0, 3.0),
        "hueDeg": (-180, 180),
        "letterbox": (0, 0.22),
        "pillarbox": (0, 0.35),
        "vignette": (0, 0.85),
        "grain": (0, 0.35),
        "bloom": (0, 0.45),
        "warmth": (-0.35, 0.35),
        "tint": (-0.25, 0.25),
        "blackLift": (0, 0.22),
    }
    for key, (lo, hi) in bounds.items():
        if key in visual:
            _finite_number(visual[key], lo, hi, f"visual.{key}")
    for key in ("shadowTint", "highlightTint"):
        if key in visual:
            _validate_hex_color(visual[key], f"visual.{key}")
    if "frameBorder" in visual:
        fb = visual["frameBorder"]
        _check_keys(fb, {"width", "color", "radius"}, "visual.frameBorder")
        _finite_number(fb.get("width"), 0.005, 0.15, "visual.frameBorder.width")
        _validate_hex_color(fb.get("color"), "visual.frameBorder.color")
        if "radius" in fb:
            _finite_number(fb["radius"], 0, 0.1, "visual.frameBorder.radius")
    if "toneCurve" in visual:
        tc = visual["toneCurve"]
        _require(isinstance(tc, list) and len(tc) == 5, "visual.toneCurve must be 5 normalized points")
        prev = -1.0
        for idx, pt in enumerate(tc):
            _finite_number(pt, 0.0, 1.0, f"visual.toneCurve[{idx}]")
            _require(pt >= prev, "visual.toneCurve must be non-decreasing")
            prev = pt
    if "colorStats" in visual:
        cs = visual["colorStats"]
        _check_keys(cs, {"labMean", "labStd", "lumaQ", "shadowRgb", "midRgb", "highRgb", "hueZones"}, "visual.colorStats")
        for key, bounds_list in (
            ("labMean", ((0, 100), (-128, 128), (-128, 128))),
            ("labStd", ((0, 65), (0, 100), (0, 100))),
            ("shadowRgb", ((0, 1), (0, 1), (0, 1))),
            ("midRgb", ((0, 1), (0, 1), (0, 1))),
            ("highRgb", ((0, 1), (0, 1), (0, 1))),
        ):
            if key in cs:
                arr = cs[key]
                _require(isinstance(arr, list) and len(arr) == 3, f"visual.colorStats.{key} must have 3 numbers")
                for idx, (lo, hi) in enumerate(bounds_list):
                    _finite_number(arr[idx], lo, hi, f"visual.colorStats.{key}[{idx}]")
        if "lumaQ" in cs:
            lq = cs["lumaQ"]
            _require(isinstance(lq, list) and len(lq) == 7, "visual.colorStats.lumaQ must have 7 points")
            prev = -1.0
            for idx, pt in enumerate(lq):
                _finite_number(pt, 0.0, 1.0, f"visual.colorStats.lumaQ[{idx}]")
                _require(pt >= prev, "visual.colorStats.lumaQ must be non-decreasing")
                prev = pt
        if "hueZones" in cs:
            hz = cs["hueZones"]
            _check_keys(hz, {"skyLab", "foliageLab", "warmLab"}, "visual.colorStats.hueZones")
            for zkey in ("skyLab", "foliageLab", "warmLab"):
                if zkey in hz:
                    zarr = hz[zkey]
                    _require(isinstance(zarr, list) and len(zarr) == 3, f"visual.colorStats.hueZones.{zkey} must have 3 numbers")
                    for idx, (lo, hi) in enumerate(((0, 100), (-128, 128), (-128, 128))):
                        _finite_number(zarr[idx], lo, hi, f"visual.colorStats.hueZones.{zkey}[{idx}]")


def _trace(rows):
    _require(isinstance(rows,list) and 2<=len(rows)<=180,"Invalid motion length")
    last=-1
    for row in rows:
        _require(isinstance(row,list) and len(row)==4,"Invalid motion point")
        for value,(lo,hi) in zip(row,[(0,1),(-.25,.25),(-.25,.25),(.5,1.5)],strict=True):
            _finite_number(value,lo,hi,"motion")
        _require(row[0]>last,"Unordered motion")
        last=row[0]


def _validate_vlog(vlog: dict) -> None:
    _check_keys(vlog, {"mood", "intervalSec", "stickers", "zoom", "sfx", "shots", "endFade", "captionBox", "camcorder"}, "vlog")
    _choice(vlog.get("mood"), ("diary", "playful", "cinema"), "vlog.mood")
    _finite_number(vlog.get("intervalSec"), 2, 30, "vlog.intervalSec")
    for key in ("stickers", "zoom", "sfx"):
        _exact_bool(vlog.get(key), f"vlog.{key}")
    if "captionBox" in vlog:
        box = vlog["captionBox"]
        _require(isinstance(box, dict), "Invalid captionBox")
        box_ranges = {"center": (.5, .95), "size": (.025, .08), "padX": (0, 1.5),
                      "padY": (0, .6), "opacity": (.15, .95)}
        _check_keys(box, set(box_ranges) | {"bg", "radius", "textColor"}, "captionBox")
        for key, (lo, hi) in box_ranges.items():
            _finite_number(box.get(key), lo, hi, f"captionBox.{key}")
        if "radius" in box:
            _finite_number(box["radius"], 0, 0.8, "captionBox.radius")
        for key in ("bg", "textColor"):
            if key in box:
                _require(
                    isinstance(box[key], str) and re.fullmatch(r"[0-9a-f]{6}", box[key]) is not None,
                    f"Invalid captionBox.{key}",
                )
    if "camcorder" in vlog:
        effect = vlog["camcorder"]
        _require(isinstance(effect, dict), "Invalid camcorder")
        cam_ranges = {"seconds": (.1, 60), "fraction": (.001, 1), "insetX": (.01, .25),
                      "insetY": (.01, .25), "size": (.035, .075)}
        _check_keys(effect, set(cam_ranges), "camcorder")
        for key, (lo, hi) in cam_ranges.items():
            _finite_number(effect.get(key), lo, hi, f"camcorder.{key}")
    if "endFade" in vlog:
        _finite_number(vlog["endFade"], .05, 2, "vlog.endFade")
    if "shots" in vlog:
        shots = vlog["shots"]
        _require(isinstance(shots, list) and 1 <= len(shots) <= 128, "Expected 1–128 vlog shots")
        for cue in shots:
            if cue == {}:
                continue
            _check_keys(
                cue,
                {
                    "screenText", "window", "textInk", "reveal", "trace", "decals", "panel",
                    "art",
                    "center",
                    "height",
                    "mark",
                    "mx",
                    "my",
                    "width",
                    "scale",
                    "zoomStyle",
                    "pop",
                    "sfxKind",
                    "strokeColor",
                    "italic",
                    "align",
                    "in",
                    "loop",
                    "out",
                    "mh",
                    "seconds",
                    "font",
                    "mask",
                    "ink",
                },
                "vlog shot",
            )
            if {"art", "center", "height"} & cue.keys():
                _choice(
                    cue.get("art"),
                    ("pencil", "postcard", "ocean", "berry", "mint", "film", "lemon", "peach"),
                    "art",
                )
                _finite_number(cue.get("center"), 0, 1, "center")
                _finite_number(cue.get("height"), 0.01, 0.4, "height")
            if {"mark", "mx", "my", "width"} & cue.keys():
                _choice(
                    cue.get("mark"), ("heart", "circle", "stars", "arrow", "silhouette"), "mark"
                )
                for key in ("mx", "my"):
                    _finite_number(cue.get(key), 0, 1, key)
                _finite_number(cue.get("width"), 0.01, 0.6, "width")
            if {"in", "loop", "out"} & cue.keys():
                _require("art" in cue, "Text motion requires word art")
                _choice(
                    cue.get("in"),
                    ("none", "fade", "rise", "drop", "pop", "zoom", "blur", "slide-left", "slide-right", "wipe", "stamp", "bounce-in"),
                    "in",
                )
                _choice(
                    cue.get("loop"),
                    ("none", "pulse", "float", "wiggle", "shake", "breathe", "swing"),
                    "loop",
                )
                _choice(
                    cue.get("out"),
                    ("none", "fade-out", "sink", "lift", "shrink", "blur-out", "zoom-out"),
                    "out",
                )
            if {"mh", "seconds"} & cue.keys():
                _require("mark" in cue, "Sticker required")
            if "mh" in cue:
                _finite_number(cue["mh"], 0.01, 1, "mh")
            if "seconds" in cue:
                _finite_number(cue["seconds"], 0.05, 30, "seconds")
            if "screenText" in cue:
                _require("art" in cue, "Expected title")
                _choice(cue["screenText"], ("white", "red", "yellow", "dark"), "screenText")
            if "panel" in cue:
                panel=cue["panel"]
                _require(cue.get("window") is True and "reveal" in cue and isinstance(panel,list) and 2<=len(panel)<=420,"Invalid opening curve")
                last=-1
                for point in panel:
                    _require(isinstance(point,list) and len(point)==2,"Invalid opening point")
                    for value in point:
                        _finite_number(value,0,1,"opening point")
                    _require(point[0]>last,"Unordered opening curve")
                    last=point[0]
            if "trace" in cue:
                _require("art" in cue,"Expected title")
                _trace(cue["trace"])
            if "decals" in cue:
                layers=cue["decals"]
                _require(isinstance(layers,list) and 1<=len(layers)<=2,"Invalid stickers")
                for item in layers:
                    if "portrait" in item:
                        _check_keys(item, {"box", "portrait", "trace"}, "portrait")
                        _require(cue.get("window") is True and len(layers)==2 and all(
                            isinstance(layer,dict) and layer.get("portrait") is True for layer in layers
                        ), "Expected paired opening portraits")
                    else:
                        _check_keys(item,{"box","palette","pixels","trace"},"decal")
                    box=item.get("box")
                    _require(isinstance(box,list) and len(box)==4,"Expected decal box")
                    for i,v in enumerate(box):
                        _finite_number(v,0 if i<2 else .001,1,"decal bounds")
                    _require(box[0]+box[2]<=1.0001 and box[1]+box[3]<=1.0001,"Outside stage")
                    if "portrait" not in item:
                        for k,n in (("pixels",6144),("palette",90)):
                            _require(isinstance(item.get(k),str) and len(item[k])==n and re.fullmatch("[a-f0-9]+",item[k]),"Invalid sticker pixels")
                    if "trace" in item:
                        _trace(item["trace"])
            if "textInk" in cue:
                _require("screenText" in cue and isinstance(cue["textInk"],str) and re.fullmatch(r"[0-9a-f]{6}",cue["textInk"]), "Expected text color")
            if "reveal" in cue:
                _require(cue.get("window") is True,"Expected opening window")
                _finite_number(cue["reveal"],0.1,0.65,"reveal")
            if "window" in cue:
                _exact_bool(cue["window"],"window")
                _require("mark" not in cue,"Only one graphic per shot")
            if "font" in cue:
                _require(
                    "art" in cue
                    and isinstance(cue["font"], str)
                    and re.fullmatch(r"[A-Za-z0-9가-힣][A-Za-z0-9가-힣 _-]{0,63}", cue["font"]),
                    "Invalid font family",
                )
            if "mask" in cue or "ink" in cue or cue.get("mark") == "silhouette":
                _require(
                    cue.get("mark") == "silhouette" and "mh" in cue,
                    "Expected silhouette dimensions",
                )
                for k, n in (("mask", 256), ("ink", 6)):
                    _require(
                        isinstance(cue.get(k), str)
                        and len(cue[k]) == n
                        and re.fullmatch("[0-9a-f]+", cue[k]),
                        "Invalid silhouette",
                    )
            if "pop" in cue:
                _exact_bool(cue["pop"], "pop")
            if "sfxKind" in cue:
                _choice(cue["sfxKind"], ("pop", "whoosh", "chime", "impact", "click", "ding", "riser"), "sfxKind")
            if "scale" in cue:
                _finite_number(cue["scale"], 1, 1.18, "scale")
            if "zoomStyle" in cue:
                _require("scale" in cue, "zoomStyle requires scale")
                _choice(cue["zoomStyle"], ("pulse", "punch-in"), "zoomStyle")
            if "strokeColor" in cue:
                _require(
                    "screenText" in cue
                    and isinstance(cue["strokeColor"], str)
                    and re.fullmatch(r"[0-9a-f]{6}", cue["strokeColor"]) is not None,
                    "Expected stroke color",
                )
            if "italic" in cue:
                _require("art" in cue, "italic requires art")
                _exact_bool(cue["italic"], "italic")
            if "align" in cue:
                _require("art" in cue, "align requires art")
                _choice(cue["align"], ("left", "center", "right"), "align")


_VALIDATORS = {
    "vlog": _validate_vlog,
    "pacing": _validate_pacing,
    "transitions": _validate_transitions,
    "motion": _validate_motion,
    "captions": _validate_captions,
    "audio": _validate_audio,
    "visual": _validate_visual,
}


def validate_profile(profile: dict) -> dict:
    """Validate an editstyle-profile JSON object without filling missing fields."""
    _require(isinstance(profile, dict), "Profile must be a JSON object")
    allowed = {"version", "parameterOrigin", *PROFILE_GROUPS}
    unknown = set(profile) - allowed
    _require(not unknown, f"Unsupported profile fields: {', '.join(sorted(unknown))}")
    _require("version" in profile and "parameterOrigin" in profile, "Profile requires version and parameterOrigin")
    _exact_int(profile["version"], 1, 1, "version")
    _choice(
        profile["parameterOrigin"],
        ("authored-trial-values", "estimated-from-reference", "user-specified"),
        "parameterOrigin",
    )
    present_groups = [name for name in PROFILE_GROUPS if name in profile]
    _require(bool(present_groups), "Profile must include at least one section (pacing, transitions, motion, captions, audio, visual, or vlog)")
    for name in present_groups:
        _VALIDATORS[name](profile[name])
    return profile


def read_profile(sections: list[dict]) -> dict | None:
    """Read and validate the optional `editstyle-profile` fence inside `## Profile`."""
    profile = read_tagged_json(sections, "profile", "editstyle-profile")
    if profile is not None:
        validate_profile(profile)
    return profile
