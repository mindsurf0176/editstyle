"""Bounded local measurements from decoded public player frames."""

import json
import os
import re
import shutil
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from editstyle import inspection, observations, overlays, youtube
from editstyle.library import style_title
from editstyle.match import load_assets, shape
from editstyle.stems import separate


def _recognizer():
    env_bin = os.getenv("EDITSTYLE_OCR")
    if env_bin and Path(env_bin).is_file():
        return [env_bin]
    tess = shutil.which("tesseract")
    if not tess:
        for candidate in ("/opt/homebrew/bin/tesseract", "/usr/local/bin/tesseract"):
            if Path(candidate).is_file():
                tess = candidate
                break
    if tess:
        return [tess, "stdin", "stdout", "-l", "kor+eng", "--psm", "7"]
    if getattr(sys, "frozen", False):
        return [str(Path(sys.executable).resolve().parent / "montic-ocr")]
    return ["tesseract", "stdin", "stdout", "-l", "kor+eng", "--psm", "7"]


# A cold or unavailable OCR service must not discard the other measurements.
_ocr_unavailable = False
_READABLE_TEXT_RE = re.compile(r"[가-힣a-zA-Z0-9\u3040-\u30ff\u4e00-\u9fff]")
_OCR_NOISE_RE = re.compile(r"[=~_|\\/<>{}\[\]^`—]")
_WORD_TOKEN_RE = re.compile(r"[가-힣\u3040-\u30ff\u4e00-\u9fff]{2,}|[a-zA-Z]{2,}|[0-9]{2,}")


def _is_readable_caption(text: str) -> bool:
    """Confirm OCR output looks like genuine human caption text rather than ripple/texture punctuation garbage."""
    non_ws = re.sub(r"\s+", "", text or "")
    if len(non_ws) < 2:
        return False
    good = _READABLE_TEXT_RE.findall(non_ws)
    if len(good) < 2:
        return False
    if len(_OCR_NOISE_RE.findall(non_ws)) >= 2:
        return False
    if len(good) / len(non_ws) < 0.72:
        return False
    return bool(_WORD_TOKEN_RE.search(text))


def _run_ocr(image):
    """Run local OCR on an encoded PNG without persisting any words. Returns (ok, text)."""
    global _ocr_unavailable
    if _ocr_unavailable:
        return False, ""
    cmd = _recognizer()
    use_tsv = Path(cmd[0]).name == "tesseract" and "tsv" not in cmd
    run_cmd = [*cmd, "tsv"] if use_tsv else cmd
    try:
        out = subprocess.run(
            run_cmd,
            input=cv.imencode(".png", image)[1].tobytes(),
            capture_output=True,
            timeout=12,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        _ocr_unavailable = True
        return False, ""
    raw = out.stdout.decode(errors="ignore").strip()
    if raw.startswith("level\tpage_num\t"):
        kept = []
        for line in raw.splitlines()[1:]:
            cols = line.split("\t")
            if len(cols) >= 12 and cols[11].strip():
                try:
                    conf = float(cols[10])
                except ValueError:
                    conf = 0.0
                if conf >= 45.0:
                    kept.append(cols[11].strip())
        return True, " ".join(kept)
    return True, raw


def identify(mask, fonts, stats=None, crop=None):
    """Rank rendered glyphs locally and verify caption text via OCR. Discard OCR text before returning."""
    if _ocr_unavailable or cv.countNonZero(mask) < 30:
        return []
    text = ""
    checked = False
    if crop is not None and crop.size > 0:
        ch, cw = crop.shape[:2]
        scale_f = 2 if min(ch, cw) < 48 else 1
        rgb_patch = cv.resize(crop, None, fx=scale_f, fy=scale_f, interpolation=cv.INTER_CUBIC) if scale_f > 1 else crop
        rgb_patch = cv.copyMakeBorder(rgb_patch, 14, 14, 14, 14, cv.BORDER_REPLICATE)
        ok, text = _run_ocr(rgb_patch)
        checked = ok
    if not text and not _ocr_unavailable:
        patch = cv.resize(255 - mask, None, fx=3, fy=3, interpolation=cv.INTER_CUBIC)
        patch = cv.copyMakeBorder(patch, 24, 24, 24, 24, cv.BORDER_CONSTANT, value=255)
        ok, mask_text = _run_ocr(patch)
        checked = checked or ok
        if mask_text:
            text = mask_text
    has_readable = _is_readable_caption(text)
    if stats is not None and checked:
        stats["ocrChecked"] = True
        stats["hasText"] = has_readable
    if has_readable and 1 <= len(text) <= 80 and stats is not None:
        stats.update(observations.phrasing(text))
        latin = [ch for ch in text if ("A" <= ch <= "Z") or ("a" <= ch <= "z")]
        if len(latin) >= 3:
            stats["uppercase"] = int(all("A" <= ch <= "Z" for ch in latin))
    if not fonts or not 2 <= len(text) <= 60 or not has_readable:
        return []
    target = shape(mask)
    scores = []
    for name, font in fonts.items():
        layer = Image.new("L", (80 * len(text) + 32, 140))
        ImageDraw.Draw(layer).text((12, 4), text, font=font, fill=255)
        glyph = shape(np.asarray(layer))
        score = -1
        for skew in (0, -0.2):
            sample = cv.warpAffine(
                glyph, np.float32([[1, skew, 8 - 24 * skew], [0, 1, 0]]), (272, 48)
            )
            score = max(score, observations.glyph_score(target, sample))
        scores.append((name, round(score, 4)))
    return sorted(scores, key=lambda x: -x[1])[:3]


def title(frames, times, cue, fonts):
    if not cue.get("screenText"):
        return {}
    options = []
    for i in range(0, len(frames), max(1, len(frames) // 10)):
        result = youtube.line(frames[i], with_box=True)
        if result and result[1] == cue["screenText"] and abs(result[2] - cue["center"]) < 0.10:
            options.append((result[0], i, result[-1]))
    if not options:
        # Candidates from `youtube.emphasis()` may not match `youtube.line()`'s box; still verify via OCR before keeping.
        if frames and not _ocr_unavailable and cue.get("center") is not None and cue.get("height") is not None:
            mid_f = frames[len(frames) // 2]
            fh, fw = mid_f.shape[:2]
            cy = int(cue["center"] * fh)
            ch = max(16, int(cue["height"] * fh * 1.4))
            crop = mid_f[max(0, cy - ch // 2) : min(fh, cy + ch // 2), int(fw * 0.1) : int(fw * 0.9)]
            if crop.size > 0:
                ok, text = _run_ocr(crop)
                if ok and not _is_readable_caption(text):
                    for k in (
                        "art", "center", "height", "screenText", "textInk", "strokeColor",
                        "italic", "align", "in", "loop", "out", "trace", "font",
                    ):
                        cue.pop(k, None)
        return {}
    _, index, (x, y, w, h, mask) = max(options, key=lambda o: o[0])
    height, width = frames[0].shape[:2]
    pad_x, pad_y = max(6, int(w * 0.08)), max(6, int(h * 0.2))
    crop = frames[index][
        max(0, y - pad_y) : min(height, y + h + pad_y),
        max(0, x - pad_x) : min(width, x + w + pad_x),
    ]
    stats = {}
    candidates = identify(mask, fonts, stats, crop=crop)
    # Native Vision OCR false-positive gate: reject water ripples / foliage / patterns when OCR confirms zero readable glyphs.
    if stats.get("ocrChecked") and not stats.get("hasText"):
        for k in (
            "art", "center", "height", "screenText", "textInk", "strokeColor",
            "italic", "align", "in", "loop", "out", "trace", "font",
        ):
            cue.pop(k, None)
        return {}
    if (
        candidates
        and candidates[0][1] > 0.48
        and (len(candidates) == 1 or candidates[0][1] - candidates[1][1] > 0.035)
    ):
        cue["font"] = candidates[0][0]
    bounds = [x / width, y / height, w / width, h / height]
    matches, motion = inspection.track_title(frames, times, bounds, reference=index)
    trace = trajectory(matches, times)
    if trace:
        cue["trace"] = trace
        cue.update({"in": "none", "loop": "none", "out": "none"})
    elif motion and any(v != "none" for v in motion.values()):
        cue.update(motion)
    return {"phrasing": stats, "fontCandidates": candidates, "bounds": bounds, "matches": matches}


def trajectory(matches, times):
    valid = [r for r in matches if r[1] >= 0.72]
    if len(valid) < max(5, len(times) * 0.35) or times[-1] <= times[0]:
        return []
    mid = np.median(np.array(valid)[:, 2:4], axis=0)
    path = []
    for t, _, x, y, s in valid:
        dx, dy = x - mid[0], y - mid[1]
        if max(abs(dx), abs(dy)) > 0.22:
            continue
        path.append(
            [
                round((t - times[0]) / (times[-1] - times[0]), 5),
                round(float(dx), 4),
                round(float(dy), 4),
                s,
            ]
        )
    if len(path) < 5:
        return []
    # Remove single-frame template-matching spikes while keeping endpoints and real pans.
    smoothed = [path[0]]
    for i in range(1, len(path) - 1):
        t, _, _, s = path[i]
        dx = float(np.median([path[i - 1][1], path[i][1], path[i + 1][1]]))
        dy = float(np.median([path[i - 1][2], path[i][2], path[i + 1][2]]))
        smoothed.append([t, round(dx, 4), round(dy, 4), s])
    smoothed.append(path[-1])
    return smoothed


def corners(frames):
    """Find outlined, dark foreground decals on a pale flat intro background."""
    h, w = frames[0].shape[:2]
    sample = np.median(np.stack(frames[:: max(1, len(frames) // 7)]), axis=0).astype(np.uint8)
    for x0 in (0, int(0.70 * w)):
        patch = sample[int(0.60 * h) :, x0 : x0 + int(0.30 * w)]
        dark = (patch.max(axis=2) < 138).astype(np.uint8)
        dark = cv.morphologyEx(dark, cv.MORPH_CLOSE, np.ones((7, 7), np.uint8))
        alpha = np.zeros_like(dark)
        for c in cv.findContours(dark, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE)[0]:
            x, y, bw, bh = cv.boundingRect(c)
            if (
                x > 0
                and y > 0
                and x + bw < patch.shape[1]
                and y + bh < patch.shape[0]
                and cv.contourArea(c) > 0.004 * h * w
            ):
                cv.drawContours(alpha, [c], -1, 255, -1)
        if not alpha.any():
            continue
        # Preserve light interiors without growing into the video panel.
        alpha = cv.morphologyEx(
            alpha,
            cv.MORPH_CLOSE,
            cv.getStructuringElement(cv.MORPH_ELLIPSE, (27, 27)),
            borderType=cv.BORDER_CONSTANT,
            borderValue=0,
        )
        alpha = cv.dilate(alpha, np.ones((3, 3), np.uint8))
        x, y, bw, bh = cv.boundingRect(alpha)
        if not 0.06 * w < bw < 0.3 * w or not 0.06 * h < bh < 0.4 * h:
            continue
        rgba = cv.cvtColor(patch, cv.COLOR_BGR2BGRA)
        rgba[:, :, 3] = alpha
        yield rgba[y : y + bh, x : x + bw], x + x0, y + int(0.60 * h)


def decal(rgba, x, y, frame, output, name):
    """Use a fixed-size indexed raster instead of importing arbitrary HTML or paths."""
    h, w = rgba.shape[:2]
    H, W = frame.shape[:2]
    rgba = rgba.copy()
    rgba[rgba[:, :, 3] == 0] = 0
    cv.imwrite(str(output / (name + ".png")), rgba)
    return {"box": [round(v, 5) for v in (x / W, y / H, w / W, h / H)], **raster(rgba)}


def raster(rgba):
    tiny = cv.resize(rgba, (96, 64), interpolation=cv.INTER_AREA)
    img = Image.fromarray(tiny[:, :, [2, 1, 0]]).quantize(colors=15)
    palette = bytes(img.getpalette()[:45]).hex().ljust(90, "0")
    px = np.where(tiny[:, :, 3] > 100, np.asarray(img) + 1, 0).flatten()
    return {
        "palette": palette,
        "pixels": ((px[::2] << 4) | px[1::2]).astype(np.uint8).tobytes().hex(),
    }


def opening_portraits(cue):
    """Keep only placement for the paired photographic cutouts on a browser intro."""
    items = cue.get("decals", [])
    if not cue.get("window") or len(items) != 2:
        return
    for i, item in enumerate(items):
        x, y, w, h = item["box"]
        if y < 0.5 or w < 0.09 or h < 0.12 or (x < 0.55 if i else x + w > 0.45):
            return
        colors = {int(n, 16) - 1 for n in item["pixels"] if n != "0"}
        if (
            len(colors) < 8
            or max(int(item["palette"][n * 6 : n * 6 + 2], 16) for n in colors) <= 175
        ):
            return
    for item in items:
        del item["pixels"], item["palette"]
        item["portrait"] = True


@lru_cache(maxsize=1)
def _fonts(library, font_dir):
    builtin, _ = load_assets(library)
    fonts = {
        "Gowun Batang": builtin["postcard"],
        "Gamja Flower": builtin["pencil"],
        "Do Hyeon": builtin["ocean"],
    }
    apple = Path("/System/Library/Fonts/AppleSDGothicNeo.ttc")
    if apple.is_file():
        fonts["Apple SD Gothic Neo"] = ImageFont.truetype(str(apple), 64)
    fonts.update(inspection.external_fonts(font_dir))
    return fonts


def analyze(root, output, key, name, library, font_dir=None, *, section=False, visual_only=False):
    from editstyle.catalog import read_style

    cv.setNumThreads(2)
    meta = json.loads((root / "capture.json").read_text())
    times = meta["timestamps"]
    if visual_only:
        import shutil

        audio = None
        fonts = (
            _fonts(library, font_dir) if library.is_dir() and shutil.which(_recognizer()[0]) else {}
        )
    else:
        rate = meta["rate"]
        pcm = np.fromfile(root / "mix.pcm", dtype="<i2").reshape(-1, 2).astype(np.float32) / 32768
        if abs(len(pcm) / rate - (meta["end"] - meta["start"])) > 0.5:
            raise ValueError("Audio and playback durations differ. Retry the selected range.")
        audio = separate(pcm, rate, output)
        fonts = _fonts(library, font_dir)
    report = {"audio": audio, "frames": len(times), "dropped": meta["dropped"], "slots": []}
    report["maximumGapSeconds"] = round(
        max((b - a for a, b in zip(times, times[1:], strict=False)), default=0), 5
    )
    report["interval"] = [meta["start"], meta["end"]]
    report["fontsCompared"] = list(fonts)
    shots = []
    intro = []
    stride = max(1, len([t for t in times if t - times[0] <= 6]) // 48)
    for i in range(0, len(times), stride):
        if times[i] - times[0] > 6:
            break
        intro.append(cv.imread(str(root / f"{i}.jpg")))
    window = meta["start"] == 0 and youtube.browser_intro(intro)
    layers = 0
    for index in range(int(np.ceil((meta["end"] - meta["start"]) / 2))):
        start = meta["start"] + 2 * index
        ids = [i for i, t in enumerate(times) if start - 0.02 <= t < start + 1.98]
        if len(ids) < 4:
            shots.append({})
            continue
        frames = [cv.imread(str(root / f"{i}.jpg")) for i in ids]
        ts = [times[i] for i in ids]
        cue, measures = youtube.summarize(frames, ts, False, True)
        report.setdefault("overlays", []).append(measures["overlays"])
        if measures.get("motion"):
            report.setdefault("motions", []).append(measures["motion"])
        # Player captures have fewer samples per second than local files.
        # Include the preceding slot for the optical-flow check only.
        if visual_only and len(ids) < 17 and ids[-1] >= 16 and not measures["cutTimes"]:
            lo = ids[-1] - 16
            before = [cv.imread(str(root / f"{i}.jpg")) for i in range(lo, ids[0])]
            motion = inspection.camera(before + frames, times[lo : ids[-1] + 1])
            if motion.get("kind") == "zoom-candidate":
                cue["scale"] = motion["scale"]
                if motion.get("style") == "punch-in":
                    cue["zoomStyle"] = "punch-in"
            elif motion.get("motionKind"):
                report.setdefault("motions", []).append(
                    {
                        k: motion[k]
                        for k in ("motionKind", "motionScale", "motionPanPx")
                        if k in motion
                    }
                )
        record = {"slot": index, "times": ts}
        if index == 0 and window:
            cue, _ = youtube.summarize(
                intro,
                [t - times[0] for t in times[::stride][: len(intro)]],
                True,
                True,
            )
            if cue.get("reveal"):
                # Track the blank panel fading out, retaining the presentation time of each observation.
                series = []
                for k, t in enumerate(times):
                    if t > 6:
                        break
                    f = cv.imread(str(root / f"{k}.jpg"))
                    h, w = f.shape[:2]
                    level = float(
                        (f[h // 4 : 3 * h // 4, w // 4 : 3 * w // 4].min(axis=2) > 218).mean()
                    )
                    series.append([round(t / min(6, meta["end"]), 5), round(level, 4)])
                if len(series) > 2 and series[0][1] > 0.7:
                    cue["panel"] = series
            for rgba, x, y in corners(intro):
                cue.setdefault("decals", []).append(
                    decal(rgba, x, y, frames[0], output, f"sticker-{index}-{layers}")
                )
                layers += 1
            opening_portraits(cue)
        else:
            record.update(title(frames, ts, cue, fonts))
            if layers < 8:
                found = inspection.graphic(frames, record.get("bounds"))
                if found:
                    rgba, info = found
                    h, w = rgba.shape[:2]
                    H, W = frames[0].shape[:2]
                    x, y = round(info["mx"] * W - w / 2), round(info["my"] * H - h / 2)
                    if min(h, w) < 14 or max(w / h, h / w) > 2.6:
                        shots.append(cue)
                        report["slots"].append(record)
                        continue
                    item = decal(rgba, x, y, frames[0], output, f"sticker-{index}-{layers}")
                    track, _ = inspection.track_title(
                        frames, ts, item["box"], reference=min(6, len(frames) - 1)
                    )
                    record["stickerMatches"] = track
                    trace = trajectory(track, ts)
                    if trace:
                        item["trace"] = trace
                        cue["decals"] = [item]
                        if section:
                            record["animation"] = observations.animation(
                                frames, track, rgba, raster
                            )
                        layers += 1
                    else:
                        (output / f"sticker-{index}-{layers}.png").unlink()
        report["slots"].append(record)
        shots.append(cue)
    if section:
        report["first"] = times[0]
        report["last"] = times[-1]
        report["shots"] = shots
        # Preserve time and luminance for the final fade, without keeping images.
        report["tail"] = [
            [times[i], round(float(cv.imread(str(root / f"{i}.jpg"), 0).mean()), 2)]
            for i in range(len(times))
            if times[-1] - times[i] <= 10
        ]
        (output / "measurements.json").write_text(json.dumps(report, separators=(",", ":")))
        return report
    effects = overlays.estimate(report.get("overlays", []), meta["end"] - meta["start"])
    if meta["start"] > 0:
        effects.pop("camcorder", None)
    if not any(shots) and not effects:
        raise ValueError("No supported visual cues in this interval.")
    profile = {
        "version": 1,
        "parameterOrigin": "estimated-from-reference",
        "vlog": {
            "mood": "diary",
            "intervalSec": 2,
            "sfx": False,
            "zoom": any("scale" in c for c in shots),
            "stickers": any(c.get("window") or c.get("decals") for c in shots),
            "shots": shots,
        },
    }
    overlays.attach(profile, effects)
    markdown = "\n".join(
        [
            style_title(name),
            "",
            "> EDITSTYLE v1",
            f"> Source: https://youtu.be/{key}",
            "",
            "## Evidence",
            f"Player interval {meta['start']}–{meta['end']} seconds. {len(times)} observations. Estimated fonts, cutouts and motion. See measurements.json for raw tracks.",
            "",
            "## Profile",
            "",
            "```editstyle-profile",
            json.dumps(profile, separators=(",", ":")),
            "```",
            "",
        ]
    )
    if len(markdown) > 100000:
        raise ValueError("Profile exceeds Montic limits. Select a shorter interval.")
    read_style(markdown)
    (output / "measurements.json").write_text(json.dumps(report, indent=2))
    return markdown, report
