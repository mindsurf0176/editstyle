"""Process long precision references in restartable, time-ordered sections."""

import json
import math
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def intervals(start, end):
    if not (math.isfinite(start) and math.isfinite(end) and start >= 0 and end - start >= 1):
        raise ValueError("Select at least one second of playable video.")
    while end - start > 41:
        yield start, start + 40
        start += 40
    yield start, end


def duration(sampler, key):
    info = subprocess.run(
        ["node", sampler, key, ".", "--duration"], capture_output=True, check=True, timeout=100
    )
    return float(json.loads(info.stdout)["duration"])


def grab(sampler, key, parent, item):
    i, (start, end) = item
    result = parent / f"part-{i:05d}"
    if result.exists():
        meta = json.loads((result / "capture.json").read_text())
        if meta["start"] != start or abs(meta["end"] - end) > 0.01:
            raise ValueError("Conflicting capture interval")
        return result
    for attempt in range(3):
        try:
            with tempfile.TemporaryDirectory(dir=parent) as tmp:
                folder = Path(tmp)
                subprocess.run(
                    ["node", sampler, key, tmp, "--precision", str(start), str(end - start)],
                    check=True,
                    timeout=180,
                )
                meta = json.loads((folder / "capture.json").read_text())
                if (
                    abs(meta["end"] - end) > 0.01
                    or abs((folder / "mix.pcm").stat().st_size / 96000 - (end - start)) > 0.5
                ):
                    raise ValueError("Playback length mismatch")
                folder.rename(result)
                return result
        except (subprocess.SubprocessError, ValueError):
            if attempt == 2:
                raise


def collect(sampler, key, parent, start=0, seconds=None, workers=2, sections=None):
    parent.mkdir(parents=True, exist_ok=True)
    plan = parent / "source.json"
    if plan.exists():
        state = json.loads(plan.read_text())
        if (state["key"], state["start"], state["seconds"]) != (key, start, seconds):
            raise ValueError("Choose a new directory for a different video or interval.")
        end = state["end"]
    else:
        end = duration(sampler, key)
        if seconds is not None:
            end = min(end, start + seconds)
        list(intervals(start, end))
        with plan.open("x") as f:
            json.dump(dict(key=key, start=start, end=end, seconds=seconds), f)
    parts = list(intervals(start, end))

    def process(i):
        if sections is not None and (sections / f"part-{i:05d}" / "measurements.json").is_file():
            return None
        return grab(sampler, key, parent, (i, parts[i]))

    with ThreadPoolExecutor(max_workers=workers) as pool:
        pending = {i: pool.submit(process, i) for i in range(min(workers, len(parts)))}
        for i in range(len(parts)):
            item = pending.pop(i).result()
            if i + workers < len(parts):
                pending[i + workers] = pool.submit(process, i + workers)
            yield item


def analyze_part(raw, sections, key, library, font_dir):
    from editstyle.precision import analyze

    sections.mkdir(exist_ok=True, parents=True)
    target = sections / raw.name
    if target.is_dir():
        return json.loads((target / "measurements.json").read_text())
    with tempfile.TemporaryDirectory(dir=sections) as tmp:
        stage = Path(tmp)
        result = analyze(raw, stage, key, "Section", library, font_dir, section=True)
        stage.rename(target)
    return result


def stitch(sections, records, folder):
    """Align each WAV to the video clock without accumulating WebAudio block rounding."""
    import wave

    import numpy as np

    rate = 24000
    files = {}
    for name in ("dialogue", "music", "effects"):
        filename = name + ".wav"
        with wave.open(str(folder / filename), "wb") as out:
            out.setparams((2, 2, rate, 0, "NONE", "not compressed"))
            for part, record in zip(sections, records, strict=True):
                a, b = record["interval"]
                count = round(b * rate) - round(a * rate)
                with wave.open(str(part / filename), "rb") as src:
                    if (src.getframerate(), src.getnchannels(), src.getsampwidth()) != (rate, 2, 2):
                        raise ValueError("Invalid stem format.")
                    samples = np.frombuffer(src.readframes(src.getnframes()), dtype="<i2").reshape(
                        -1, 2
                    )
                if not len(samples) or abs(len(samples) - count) > rate * 0.5:
                    raise ValueError("Incomplete stem.")
                if len(samples) != count:
                    times = np.linspace(0, len(samples) - 1, count)
                    base = np.arange(len(samples))
                    samples = np.stack(
                        [np.interp(times, base, c) for c in samples.T], axis=1
                    ).astype("<i2")
                out.writeframesraw(samples.tobytes())
        files[name] = filename
    return dict(files=files, sample_rate=rate, approximate=True, method="numpy_stft")


def select(shots, count):
    """Sample supported treatments across the timeline, keeping opening and closing slots."""
    if count >= len(shots):
        return list(range(len(shots)))
    slots = [0]
    for i in range(count - 2):
        lo = 1 + (len(shots) - 2) * i // (count - 2)
        hi = 1 + (len(shots) - 2) * (i + 1) // (count - 2)

        def rank(j, lo=lo, hi=hi):
            cue = shots[j]
            return (
                int("screenText" in cue),
                int(0.715 <= cue.get("center", 0) <= 0.91),
                int("font" in cue),
                int("textInk" in cue),
                int(any(row[1:] != [0, 0, 1] for row in cue.get("trace", []))),
                int("scale" in cue),
                -abs((hi + lo - 1) * 0.5 - j),
            )

        slots.append(max(range(lo, hi), key=rank))
    # A silent black tail can follow the final visible caption.
    last = len(shots) - 1
    if not shots[last]:
        last = next((j for j in range(last - 1, slots[-1], -1) if shots[j].get("screenText")), last)
    return [*slots, last]


def ending(tail):
    if len(tail) < 5 or tail[-1][1] > 12 or max(y for _, y in tail) < 55:
        return None
    black = len(tail) - 1
    while black and tail[black - 1][1] < 12:
        black -= 1
    start = black
    while (
        start
        and tail[start - 1][1] >= tail[start][1] - 3
        and tail[start][1] < 0.9 * max(y for _, y in tail)
    ):
        start -= 1
    if black - start >= 3:
        return round(min(2, max(0.05, tail[black][0] - tail[start][0])), 3)
    return None


def flat_graphic(item):
    """A stable colored region alone is often scenery. Require a flat ink interior."""
    raw = bytes.fromhex(item["palette"])
    palette = [raw[i : i + 3] for i in range(0, len(raw), 3)]
    counts = [item["pixels"].count(format(i + 1, "x")) for i in range(len(palette))]
    total = sum(counts)
    if not total:
        return False
    best = max(
        palette,
        key=lambda base: sum(
            n for n, color in zip(counts, palette, strict=True) if math.dist(color, base) < 10
        ),
    )
    matching = {
        format(i + 1, "x") for i, color in enumerate(palette) if math.dist(color, best) < 10
    }
    ratio = sum(item["pixels"].count(c) for c in matching) / total
    if ratio >= 0.9:
        return True
    if ratio < 0.75:
        return False
    # Compression and resampling mix the border with the video. Only relax the
    # test there. A patch with a textured interior must still be rejected.
    px = item["pixels"]
    core = [
        px[i]
        for i in range(192, len(px) - 192)
        if 2 <= i % 96 < 94 and all(px[i + k] != "0" for k in (-192, -96, -2, -1, 0, 1, 2, 96, 192))
    ]
    return len(core) >= 0.4 * total and sum(c in matching for c in core) >= 0.93 * len(core)


def compile_style(records, key, name, slots, *, portable=False, source_url=None):
    from copy import deepcopy

    from editstyle.catalog import read_style
    from editstyle.library import style_title

    shots = [c for record in records for c in record["shots"]]
    from editstyle.overlays import attach, estimate

    start = records[0]["interval"][0]
    end = records[-1]["interval"][1]
    effects = estimate([row for r in records for row in r.get("overlays", [])], end - start)
    if start > 0:
        effects.pop("camcorder", None)
    fade = ending(records[-1]["tail"])
    measured = all("signals" in row for row in records)
    if not measured and not any(shots) and not effects and not fade:
        raise ValueError("No supported visual treatments detected.")
    selected = select(shots, slots)
    cues = [deepcopy(shots[i]) for i in selected]
    # Preserve full-resolution measurements in the section reports. Repeated static
    # keyframes and excess cutouts need not consume the portable profile budget.
    for cue in cues:
        # Portable styles keep tracked cutouts inline. Detailed review exports
        # keep non-intro candidates in the per-section assets.
        if not cue.get("window") and "decals" in cue:
            candidates = cue.pop("decals")
            if portable:
                graphics = [item for item in candidates if item.get("trace") and flat_graphic(item)]
                if graphics:
                    cue["decals"] = graphics
        for layer in [cue, *cue.get("decals", [])]:
            trace = layer.get("trace")
            if trace and all(p[1:] == [0, 0, 1] for p in trace):
                del layer["trace"]
    if not measured and not any(cues) and not effects and not fade:
        raise ValueError("No supported visual treatments detected.")
    vlog = dict(
        mood="diary",
        intervalSec=2,
        sfx=False,
        shots=cues,
        zoom=any("scale" in c for c in cues),
        stickers=any(c.get("decals") or c.get("window") or c.get("mark") for c in cues),
    )
    if fade:
        vlog["endFade"] = fade
    frames = sum(r["frames"] for r in records)
    drops = sum(r["dropped"] for r in records)
    profile = dict(version=1, parameterOrigin="estimated-from-reference", vlog=vlog)

    text = [c for c in shots if c.get("screenText") and not c.get("window")]
    if text:
        from collections import Counter
        from statistics import median

        cap = dict(
            enabled=True,
            preset="clean-bottom",
            linePercent=round(100 * median(c["center"] for c in text)),
            fontSizePx=max(16, round(720 * 0.62 * median(c["height"] for c in text))),
        )
        inks = [c["textInk"] for c in text if c.get("textInk")]
        if inks:
            cap["color"] = "#" + Counter(inks).most_common(1)[0][0]
        else:
            dom_tone = Counter(c["screenText"] for c in text).most_common(1)[0][0]
            if dom_tone in ("yellow", "red", "dark"):
                cap["color"] = {"yellow": "#fff285", "red": "#ac3038", "dark": "#1c1b20"}[dom_tone]
        profile["captions"] = cap
    attach(profile, effects)
    metrics = {}
    if measured:
        from editstyle.signals import summarize

        metrics = summarize(records)
        if (
            not any(cues)
            and not effects
            and not fade
            and metrics["contrast"] < 1
            and "music" not in metrics
        ):
            raise ValueError("No supported visual treatments detected.")

        def clamp_num(v, lo, hi):
            return round(max(lo, min(hi, v)), 3)

        # Full-spectrum grading bounds: support true B&W monochrome (saturate=0), noir, neon pop, and high-key looks.
        is_mono = (
            (metrics.get("activeChroma") is not None and metrics["activeChroma"] <= 8.0)
            or metrics["saturation"] < 12.0
        )
        sat_val = (
            0.0
            if is_mono
            else clamp_num(1 + (metrics["saturation"] - 75) / 180, 0.0, 2.2)
        )
        # Normalize contrast against dark-scene luminance so moody dark films don't get contrast<1 gray-lifted blacks.
        eff_contrast = metrics["contrast"] * (120.0 / max(55.0, min(120.0, metrics["light"])))
        visual = dict(
            brightness=clamp_num(1 + (metrics["light"] - 120) / 280, 0.45, 1.65),
            contrast=clamp_num(1 + (eff_contrast - 50) / 130, 0.55, 1.85),
            saturate=sat_val,
        )
        if "aspect" in metrics:
            for label, target in (
                ("9:16", 9 / 16),
                ("16:9", 16 / 9),
                ("1:1", 1.0),
                ("4:5", 0.8),
                ("3:4", 0.75),
            ):
                if abs(metrics["aspect"] - target) / target <= 0.06:
                    visual["aspectRatio"] = label
                    break
        if all(k in metrics for k in ("rMean", "gMean", "bMean")):
            r_m, g_m, b_m = metrics["rMean"], metrics["gMean"], metrics["bMean"]
            total_rgb = max(1.0, r_m + g_m + b_m)
            rb = (r_m - b_m) / total_rgb
            gm = (g_m - (r_m + b_m) / 2.0) / total_rgb
            if abs(rb) > 0.045 or abs(gm) > 0.04:
                hue = round(max(-18.0, min(18.0, gm * -90.0 + rb * -25.0)), 1)
                if abs(hue) >= 1.0:
                    visual["hueDeg"] = hue
        for look_key, hi in (("letterbox", 0.22), ("pillarbox", 0.35), ("vignette", 0.85), ("grain", 0.35), ("bloom", 0.45), ("blackLift", 0.22)):
            if metrics.get(look_key):
                visual[look_key] = round(min(hi, max(0.0, metrics[look_key])), 4)
        fb_list = [r["signals"].get("frameBorder") for r in records if r["signals"].get("frameBorder")]
        if fb_list and len(fb_list) >= len(records) * 0.5:
            from collections import Counter as _FBCounter
            from statistics import median as _fb_med
            dom_fb_col = _FBCounter(fb["color"] for fb in fb_list).most_common(1)[0][0]
            fb_out = dict(
                width=round(max(0.005, min(0.15, float(_fb_med(fb["width"] for fb in fb_list)))), 4),
                color=dom_fb_col,
            )
            rads = [fb["radius"] for fb in fb_list if fb.get("radius")]
            if rads and len(rads) >= len(fb_list) * 0.5:
                fb_out["radius"] = round(max(0.0, min(0.1, float(_fb_med(rads)))), 4)
            visual["frameBorder"] = fb_out
        tc_list = [r["signals"].get("toneCurve") for r in records if r["signals"].get("toneCurve")]
        if tc_list:
            from statistics import median as _tc_med
            med_tc = [round(float(_tc_med(tc[idx] for tc in tc_list)), 4) for idx in range(5)]
            for idx_tc in range(1, 5):
                if med_tc[idx_tc] < med_tc[idx_tc - 1]:
                    med_tc[idx_tc] = med_tc[idx_tc - 1]
            # Emit toneCurve when tonal distribution meaningfully departs from linear neutral.
            if max(abs(a - b) for a, b in zip(med_tc, (0.05, 0.25, 0.5, 0.75, 0.95), strict=True)) >= 0.08:
                visual["toneCurve"] = med_tc
        cs_list = [r["signals"].get("colorStats") for r in records if r["signals"].get("colorStats")]
        if cs_list:
            from statistics import median as _cs_med
            med_lq = [round(float(_cs_med(cs["lumaQ"][idx] for cs in cs_list)), 4) for idx in range(7)]
            for idx_q in range(1, 7):
                if med_lq[idx_q] < med_lq[idx_q - 1]:
                    med_lq[idx_q] = med_lq[idx_q - 1]
            cs_out = dict(
                labMean=[round(float(_cs_med(cs["labMean"][i] for cs in cs_list)), 2) for i in range(3)],
                labStd=[round(float(_cs_med(cs["labStd"][i] for cs in cs_list)), 2) for i in range(3)],
                lumaQ=med_lq,
            )
            for zkey in ("shadowRgb", "midRgb", "highRgb"):
                zvals = [cs[zkey] for cs in cs_list if zkey in cs]
                if zvals:
                    cs_out[zkey] = [round(float(_cs_med(z[i] for z in zvals)), 4) for i in range(3)]
            hz_out = {}
            for hkey in ("skyLab", "foliageLab", "warmLab"):
                hvals = [cs["hueZones"][hkey] for cs in cs_list if cs.get("hueZones") and hkey in cs["hueZones"]]
                if hvals:
                    hz_out[hkey] = [round(float(_cs_med(h[i] for h in hvals)), 2) for i in range(3)]
            if hz_out:
                cs_out["hueZones"] = hz_out
            visual["colorStats"] = cs_out
        if metrics.get("warmth") is not None and abs(metrics["warmth"]) >= 0.035:
            visual["warmth"] = round(max(-0.35, min(0.35, metrics["warmth"])), 4)
        if metrics.get("tint") is not None and abs(metrics["tint"]) >= 0.03:
            visual["tint"] = round(max(-0.25, min(0.25, metrics["tint"])), 4)
        from collections import Counter as _Counter
        for zkey in ("shadowTint", "highlightTint"):
            zvals = [r["signals"].get(zkey) for r in records if r["signals"].get(zkey)]
            if zvals and len(zvals) >= len(records) * 0.5:
                visual[zkey] = _Counter(zvals).most_common(1)[0][0]
        profile["visual"] = visual
        if profile.get("captions"):
            cap = profile["captions"]
            if metrics.get("fontWeight") and "fontWeight" not in cap:
                cap["fontWeight"] = int(max(100, min(900, round(metrics["fontWeight"]))))
            # Map verified font names or geometric glyph signatures into 5 canonical font families.
            def _family_from_font_name(name: str):
                low = name.lower()
                if any(k in low for k in ("batang", "myungjo", "serif", "garamond", "times", "georgia", "mincho", "songti")):
                    return "serif"
                if any(k in low for k in ("flower", "pen", "brush", "hand", "script", "cursive", "gaegu", "hi melody", "poor story", "dongle")):
                    return "handwriting"
                if any(k in low for k in ("round", "smiley", "kuaile", "jua", "gulim", "comic", "maru", "cafe24")):
                    return "rounded"
                if any(k in low for k in ("dohyeon", "do hyeon", "black han", "impact", "bebas", "anton", "bangers", "display", "poster")):
                    return "display"
                if any(k in low for k in ("gothic", "sans", "pretendard", "noto", "helvetica", "arial", "inter")):
                    return "gothic"
                return None
            named_fams = [_family_from_font_name(c["font"]) for c in text if c.get("font")]
            named_fams = [f for f in named_fams if f]
            geo_fams = [r["signals"].get("fontFamily") for r in records if r["signals"].get("fontFamily")]
            if named_fams:
                cap["fontFamily"] = _Counter(named_fams).most_common(1)[0][0]
            elif geo_fams:
                cap["fontFamily"] = _Counter(geo_fams).most_common(1)[0][0]
            if metrics.get("italic") is not None:
                cap["italic"] = bool(metrics["italic"] >= 0.45)
            # Aggregate OCR-verified ALL-CAPS ratio across Latin-letter captions without persisting words.
            uc_flags = [
                item["caption"]["uppercase"]
                for r in records
                for item in r.get("signals", {}).get("observations", [])
                if item.get("caption") and "uppercase" in item["caption"]
            ]
            if uc_flags and (sum(uc_flags) / len(uc_flags)) >= 0.65:
                cap["uppercase"] = True
            cap_hex = str(cap.get("color", "")).lstrip("#")
            cap_is_dark = (
                len(cap_hex) == 6
                and (0.299 * int(cap_hex[0:2], 16) + 0.587 * int(cap_hex[2:4], 16) + 0.114 * int(cap_hex[4:6], 16)) < 115.0
            )
            sc_vals = [r["signals"].get("strokeColor") for r in records if r["signals"].get("strokeColor")]
            if sc_vals:
                dom_sc = _Counter(sc_vals).most_common(1)[0][0]
                sc_hx = str(dom_sc).lstrip("#")
                sc_luma = (
                    0.299 * int(sc_hx[0:2], 16) + 0.587 * int(sc_hx[2:4], 16) + 0.114 * int(sc_hx[4:6], 16)
                    if len(sc_hx) == 6
                    else 128.0
                )
                if not (cap_is_dark and sc_luma < 120.0):
                    cap["strokeColor"] = dom_sc
            gc_vals = [r["signals"].get("glowColor") for r in records if r["signals"].get("glowColor")]
            if gc_vals and not cap_is_dark:
                cap["glowColor"] = _Counter(gc_vals).most_common(1)[0][0]
            gr_vals = [tuple(r["signals"]["gradient"]) for r in records if r["signals"].get("gradient")]
            if gr_vals and not cap_is_dark:
                cap["gradient"] = list(_Counter(gr_vals).most_common(1)[0][0])
            wh_vals = [r["signals"].get("wordHighlight") for r in records if r["signals"].get("wordHighlight")]
            if wh_vals and not cap_is_dark:
                cap["wordHighlight"] = _Counter(wh_vals).most_common(1)[0][0]
            al_vals = [r["signals"].get("align") for r in records if r["signals"].get("align")]
            if al_vals:
                dom_al = _Counter(al_vals).most_common(1)[0][0]
                if dom_al in ("left", "right"):
                    cap["align"] = dom_al
            # Dual-zone captions: detect distinct upper-zone header/tag style alongside lower narrative subtitle.
            top_text = [c for c in text if c.get("center", 0.8) <= 0.34]
            bot_text = [c for c in text if c.get("center", 0.8) >= 0.58]
            if top_text and bot_text:
                top_inks = [c["textInk"] for c in top_text if c.get("textInk")]
                top_style = dict(
                    linePercent=max(5, min(45, round(100 * median(c["center"] for c in top_text)))),
                    fontSizePx=max(16, min(120, round(720 * 0.62 * median(c["height"] for c in top_text)))),
                )
                if top_inks:
                    top_style["color"] = "#" + _Counter(top_inks).most_common(1)[0][0]
                else:
                    top_dom = _Counter(c["screenText"] for c in top_text).most_common(1)[0][0]
                    top_style["color"] = {"white": "#ffffff", "yellow": "#fff285", "red": "#ac3038", "dark": "#1c1b20"}[top_dom]
                cap["topStyle"] = top_style
                # Anchor primary subtitle metrics to the lower narrative zone when dual-zone is present.
                cap["linePercent"] = max(5, min(95, round(100 * median(c["center"] for c in bot_text))))
                bot_inks = [c["textInk"] for c in bot_text if c.get("textInk")]
                if bot_inks:
                    cap["color"] = "#" + _Counter(bot_inks).most_common(1)[0][0]
        if metrics.get("bpm") and 60 <= metrics["bpm"] <= 200:
            beat = 60.0 / metrics["bpm"]
            vlog["intervalSec"] = round(min(8.0, max(2.0, max(1, round(2.0 / beat)) * beat)), 3)

        pacing = {}
        if metrics["cuts"] > 0:
            pacing["sceneGapSec"] = round(min(5, 60 / metrics["cuts"]), 3)
        if metrics["cuts"] >= 6:
            raw_cut = 60.0 / metrics["cuts"]
            if metrics.get("bpm") and 60 <= metrics["bpm"] <= 200 and metrics["cuts"] >= 10:
                beat = 60.0 / metrics["bpm"]
                beat_choices = [b * beat for b in (2, 3, 4, 6, 8, 12, 16) if 0.6 <= b * beat <= 12.0]
                if beat_choices:
                    snapped = min(beat_choices, key=lambda x: abs(x - raw_cut))
                    pacing["targetCutSec"] = round(max(0.6, min(15.0, snapped)), 3)
                    pacing["beatSync"] = True
            elif 0.6 <= raw_cut <= 10.0:
                pacing["targetCutSec"] = round(raw_cut, 3)
        if metrics.get("speechRatio", 0) >= 0.55 and 0 < metrics.get("silenceGap", 9) <= 0.35:
            pacing.update(
                trimSilence=True,
                cutInternalSilence=True,
                minSilenceSec=round(max(0.15, min(0.6, metrics["silenceGap"])), 3),
            )
        if metrics.get("cuts", 0) >= 30 and metrics.get("speechRatio", 0) >= 0.55:
            pacing["playbackSpeed"] = 1.08
        elif metrics.get("motion", 99) < 1.8 and metrics.get("cuts", 99) < 8 and metrics.get("dissolves", 0) >= 1:
            pacing["playbackSpeed"] = 0.88
        if pacing:
            profile["pacing"] = pacing

        if "music" in metrics:
            bgm = round(min(0.65, max(0.08, metrics["music"] * 3)), 3)
            duck_to = (
                round(min(bgm, max(0.05, bgm * metrics["duck"])), 3)
                if "duck" in metrics
                else round(min(bgm, 0.35), 3)
            )
            audio = dict(bgmVolume=bgm, duckTo=duck_to)
            if metrics.get("musicFadeIn"):
                audio["fadeInSec"] = round(min(3.0, max(0.05, metrics["musicFadeIn"])), 3)
            if metrics.get("musicFadeOut"):
                audio["fadeOutSec"] = round(min(3.0, max(0.05, metrics["musicFadeOut"])), 3)
            if metrics.get("lufs") is not None:
                audio["targetLufs"] = round(max(-36.0, min(-6.0, metrics["lufs"])), 2)
            profile["audio"] = audio
            vlog["sfx"] = any(s.get("pop") for s in cues)

        transitions = {}
        total_cuts = metrics["cuts"] * metrics["duration"] / 60 if metrics.get("duration") else 0
        if metrics.get("dipWhite", 0) >= max(1, total_cuts * 0.2) and metrics.get("dipWhite", 0) >= metrics.get("dissolves", 0):
            transitions["defaultCut"] = "dip-white"
            transitions["dissolveSec"] = 0.28
        elif metrics.get("dipBlack", 0) >= max(1, total_cuts * 0.2) and metrics.get("dipBlack", 0) >= metrics.get("dissolves", 0):
            transitions["defaultCut"] = "dip-black"
            transitions["dissolveSec"] = 0.35
        elif metrics.get("dissolves", 0) >= max(1, total_cuts * 0.18):
            transitions["defaultCut"] = "dissolve"
            transitions["dissolveSec"] = round(min(1.5, max(0.15, metrics.get("dissolveSec", 0.35))), 3)
        if metrics.get("fadeInSec"):
            transitions["fadeInSec"] = round(min(3.0, max(0.05, metrics["fadeInSec"])), 3)
        if metrics.get("fadeOutSec"):
            transitions["fadeOutSec"] = round(min(3.0, max(0.05, metrics["fadeOutSec"])), 3)
        if not transitions and any(metrics.get(k, 0) for k in ("blur", "flash", "shake", "burn", "whip", "zoomCut")):
            transitions = dict(fadeInSec=0.13, fadeOutSec=0.13)
        if transitions:
            profile["transitions"] = transitions

        motions = [m for r in records for m in r.get("motions", []) if m and m.get("motionKind")]
        has_punch = any(c.get("zoomStyle") == "punch-in" for c in cues)
        if motions or has_punch:
            from collections import Counter
            from statistics import median as _median

            motion_profile = {}
            if motions:
                dom_kind = Counter(m["motionKind"] for m in motions).most_common(1)[0][0]
                motion_profile["stillMotion"] = dom_kind
                scales = [m["motionScale"] for m in motions if m.get("motionScale")]
                if scales:
                    motion_profile["kenBurnsScale"] = [
                        round(_median(s[0] for s in scales), 3),
                        round(_median(s[1] for s in scales), 3),
                    ]
                pans = [m["motionPanPx"] for m in motions if m.get("motionPanPx")]
                if pans:
                    motion_profile["kenBurnsPanPx"] = round(min(120.0, max(8.0, _median(pans))), 1)
            if has_punch:
                motion_profile["zoomStyle"] = "punch-in"
            profile["motion"] = motion_profile

    evidence = (
        "Visual and audio estimates."
        if "music" in metrics
        else "Visual estimates only."
        if portable
        else "See measurements.json for source indices and gaps."
    )
    sound = "No source audio included." if portable else "Source audio is separate."

    observed = {}
    if measured and portable:
        from editstyle.observations import export

        observed = export(records, selected, cues)

    def render():
        if observed.get("animations"):
            observed["animations"] = [
                a for a in observed["animations"] if cues[a["shot"]].get("decals")
            ]
        return "\n".join(
            [
                style_title(name),
                "",
                "> EDITSTYLE v1",
                f"> Source: https://youtu.be/{key}" if key else (f"> Source: {source_url}" if source_url else "> Source: local video"),
                "",
                *(
                    ["## Measurements", json.dumps(metrics, separators=(",", ":")), ""]
                    if metrics
                    else []
                ),
                *(
                    ["## Observations", json.dumps(observed, separators=(",", ":")), ""]
                    if observed
                    else []
                ),
                "## Evidence",
                f"Player interval {start:.3f}–{end:.3f}s. {frames} frames observed, {drops} reported drops.",
                f"{len(shots)} measured slots mapped to {len(cues)} treatments. {evidence}",
                f"Font and sticker matches are estimates. {sound}",
                "",
                "## Profile",
                "",
                "```editstyle-profile",
                json.dumps(profile, separators=(",", ":")),
                "```",
                "",
            ]
        )

    md = render()
    for length in (24, 12, 6):
        if len(md) <= 100000:
            break
        for cue in cues:
            for layer in [cue, *cue.get("decals", [])]:
                rows = layer.get("trace", [])
                if len(rows) > length:
                    layer["trace"] = [
                        rows[round(j * (len(rows) - 1) / (length - 1))] for j in range(length)
                    ]
        md = render()
    while len(md) > 100000 and observed.get("animations"):
        observed["animations"].pop()
        md = render()
    for cue in reversed(cues):
        if len(md) <= 100000:
            break
        if cue.pop("decals", None):
            md = render()
    read_style(md)
    return md, selected


def finish(dest, key, name, slots, bounds):
    from editstyle.library import write_output

    paths = [dest / "sections" / f"part-{i:05d}" for i in range(len(bounds))]
    records = []
    for path, (start, end) in zip(paths, bounds, strict=True):
        record = json.loads((path / "measurements.json").read_text())
        if any(abs(a - b) > 0.01 for a, b in zip(record["interval"], (start, end), strict=True)):
            raise ValueError("Inconsistent section boundaries.")
        record.pop("slots", None)
        records.append(record)
    md, selected = compile_style(records, key, name, slots)
    sections = [
        {k: r[k] for k in ("interval", "first", "last", "frames", "dropped", "maximumGapSeconds")}
        for r in records
    ]
    gaps = [b["first"] - a["last"] for a, b in zip(records, records[1:], strict=False)]
    report = dict(
        key=key,
        interval=[bounds[0][0], bounds[-1][1]],
        sections=sections,
        frames=sum(r["frames"] for r in records),
        dropped=sum(r["dropped"] for r in records),
        maximumGapSeconds=round(max(gaps + [r["maximumGapSeconds"] for r in records]), 5),
        sourceSlots=sum(len(r["shots"]) for r in records),
        selected=selected,
    )
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        staging = Path(tmp)
        report["audio"] = stitch(paths, records, staging)
        write_output(staging / "measurements.json", json.dumps(report, indent=2))
        for f in staging.iterdir():
            f.replace(dest / f.name)
    return md, report


def run(args, key, sampler):
    import shutil

    from editstyle.library import write_output

    dest = args.precision_dir.resolve()
    if dest.exists() and not (dest / "raw/source.json").is_file():
        raise ValueError("Use a new precision folder or resume one with a matching source.json.")
    dest.mkdir(exist_ok=True, parents=True)
    raw = dest / "raw"
    sections = dest / "sections"
    reserved = {"dialogue.wav", "effects.wav", "music.wav", "measurements.json"}
    if any((dest / f).exists() for f in reserved):
        raise ValueError("This result already exists. Choose another precision folder.")
    if (
        args.output.resolve().is_relative_to(raw)
        or args.output.resolve().is_relative_to(sections)
        or args.output.resolve() in {dest / f for f in reserved}
    ):
        raise ValueError("Choose a separate Markdown output path.")
    if not shutil.which("tesseract"):
        raise ValueError("Install Tesseract with Korean and English language data.")
    if raw.is_symlink() or sections.is_symlink():
        raise ValueError("Use local checkpoint directories.")
    existing = set(raw.glob("part-*"))
    for part in collect(sampler, key, raw, args.start, args.seconds, sections=sections):
        if part is None:
            continue
        analyze_part(
            part, sections, key, args.montic.resolve() / "packages/openfilm/library", args.font_dir
        )
        # Only remove sampler outputs, and only after publishing the section.
        if part in existing or part.is_symlink():
            continue
        for f in part.iterdir():
            if (f.stem.isdecimal() and f.suffix == ".jpg") or f.name in {"capture.json", "mix.pcm"}:
                f.unlink()
        if not any(part.iterdir()):
            part.rmdir()
    state = json.loads((raw / "source.json").read_text())
    bounds = list(intervals(args.start, state["end"]))
    md, report = finish(dest, key, args.name, args.target_shots or 40, bounds)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    write_output(args.output, md)
    return dict(
        path=str(args.output),
        directory=str(dest),
        frames=report["frames"],
        interval=report["interval"],
        audio=report["audio"],
        review_required=True,
    )
