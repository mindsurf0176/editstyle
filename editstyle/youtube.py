"""Build a visual style from public YouTube player samples. No account or source project."""

import json
import re
import subprocess
import tempfile
from pathlib import Path
from statistics import median
from urllib.parse import parse_qs, urlsplit

from editstyle.library import style_title, write_output


def video_id(value):
    url = urlsplit(value)
    if url.scheme != "https" or url.username or url.password:
        raise ValueError("Expected a public HTTPS YouTube link.")
    if url.netloc == "youtu.be":
        key = url.path[1:]
    elif url.netloc in {"youtube.com", "www.youtube.com", "m.youtube.com"}:
        if url.path == "/watch":
            key = parse_qs(url.query).get("v", [""])[0]
        else:
            key = url.path.removeprefix("/shorts/") if url.path.startswith("/shorts/") else ""
    else:
        key = ""
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", key):
        raise ValueError("Expected a single YouTube video, short or share URL.")
    return key


def options(commands):
    cmd = commands.add_parser("youtube", help="Estimate a visual profile from public player frames")
    cmd.add_argument("url")
    cmd.add_argument(
        "--precision-dir", type=Path, help="New directory for WAVs, PNGs and measured frame tracks"
    )
    cmd.add_argument("--start", type=float, default=0)
    cmd.add_argument(
        "--seconds", type=float, help="Duration from --start. Defaults to the remaining video."
    )
    cmd.add_argument(
        "--target-shots",
        type=int,
        help="Number of timeline shots for a long precision profile (3–128)",
    )
    cmd.add_argument("--font-dir", type=Path, help="Trusted extra local font directory")
    cmd.add_argument(
        "--continuous",
        action="store_true",
        help="Scan the entire video at approximately 4 fps (up to one hour)",
    )
    cmd.add_argument("--name", default="YouTube reference")
    cmd.add_argument("-o", "--output", type=Path, default=Path("EDITSTYLE.md"))
    cmd.add_argument(
        "--montic",
        type=Path,
        default=Path(__file__).resolve().parents[2] / "video-genex",
        help="Trusted Montic checkout containing the browser sampler",
    )


def line(frame, with_box=False):
    """Propose centered captions from small high-contrast glyph components."""
    import cv2 as cv
    import numpy as np

    h, w = frame.shape[:2]
    gray = cv.cvtColor(frame, cv.COLOR_BGR2GRAY)
    # Primary 7x7 top-hat/black-hat plus median-background-gated 15x15 scale so chunky bold Shorts/Reels captions
    # are captured without letting bright gaps between dark letters masquerade as white text.
    local_bg = cv.medianBlur(gray, 25).astype(np.float32)
    bright7 = cv.morphologyEx(gray, cv.MORPH_TOPHAT, np.ones((7, 7), np.uint8))
    bright15 = cv.morphologyEx(gray, cv.MORPH_TOPHAT, np.ones((15, 15), np.uint8))
    bright = np.where(gray.astype(np.float32) > local_bg + 42.0, np.maximum(bright7, bright15), bright7)
    dark7 = cv.morphologyEx(gray, cv.MORPH_BLACKHAT, np.ones((7, 7), np.uint8))
    dark15 = cv.morphologyEx(gray, cv.MORPH_BLACKHAT, np.ones((15, 15), np.uint8))
    dark = np.where(gray.astype(np.float32) < local_bg - 42.0, np.maximum(dark7, dark15), dark7)
    b, g, r = cv.split(frame.astype(np.int16))
    hsv = cv.cvtColor(frame, cv.COLOR_BGR2HSV)
    bg_color = cv.medianBlur(frame, 25).astype(np.int16)
    color_pop = np.max(np.abs(frame.astype(np.int16) - bg_color), axis=2) > 62
    pastel = (hsv[:, :, 1] > 88) & (hsv[:, :, 2] > 168) & (bright7 > 34) & color_pop
    colors = {
        "white": (gray > 164) & (bright > 44) & (np.maximum(abs(r - g), abs(b - g)) < 46),
        "yellow": ((r > 180) & (g > 144) & (b < g - 35) & (bright > 23)) | (pastel & (r >= b)),
        "red": ((r > 100) & (r > g + 40) & (r > b + 35) & (dark > 22)) | (pastel & (b > r)),
        "dark": (gray < 78) & (dark > 44) & (np.maximum(abs(r - g), abs(b - g)) < 42),
    }
    choices = []
    for tone, mask in colors.items():
        grouped = cv.morphologyEx(mask.astype(np.uint8), cv.MORPH_CLOSE, np.ones((4, 12), np.uint8))
        for x, y, bw, bh, _ in cv.connectedComponentsWithStats(grouped)[2][1:].tolist():
            center = (y + bh / 2) / h
            dx = abs((x + bw / 2) / w - 0.5)
            # Support both standard horizontal lines and punchy centered single-word Shorts/Reels captions.
            single_word = (
                dx < 0.14
                and 0.055 <= bh / h < 0.16
                and 0.08 <= bw / w < 0.42
                and bw >= 1.15 * bh
            )
            min_aspect = 1.15 if single_word else (2.0 if dx < 0.09 else (3.0 if dx < 0.14 else 3.4))
            min_w_ratio = 0.08 if single_word else 0.07
            if not (
                0.06 < center < 0.95
                and dx < 0.36
                and 0.018 < bh / h < 0.16
                and min_w_ratio <= bw / w < 0.93
                and bw >= min_aspect * bh
            ):
                continue
            area = mask[y : y + bh, x : x + bw]
            # Dark captions are only legible over genuinely bright surfaces; reject dark fish/stripes/shadows in dim scenes.
            if tone == "dark":
                if float(np.percentile(gray[y : y + bh, x : x + bw], 85)) < 165.0:
                    continue
                # A thick black outline around white/yellow text must not win over the bright interior glyphs
                # (compare interior bright pixels against the strip OUTSIDE the box, not inside it).
                bg_top = gray[max(0, y - 6) : y, x : x + bw].ravel()
                bg_bot = gray[y + bh : min(h, y + bh + 6), x : x + bw].ravel()
                bg_ring = np.concatenate([bg_top, bg_bot]) if (bg_top.size or bg_bot.size) else gray[y : y + bh, x : x + bw].ravel()
                bg_luma = float(np.median(bg_ring))
                sub_gray = gray[y : y + bh, x : x + bw]
                true_white = colors["white"][y : y + bh, x : x + bw] & (sub_gray.astype(np.float32) > bg_luma + 22.0)
                true_yellow = colors["yellow"][y : y + bh, x : x + bw]
                inner_bright = int((true_white | true_yellow).sum())
                if inner_bright >= max(24, int(area.sum() * 0.14)):
                    continue
            density = area.mean()
            min_density = 0.14 if single_word else (0.12 if (dx >= 0.14 or center <= 0.34) else (0.10 if bw <= 3 * bh else 0.075))
            min_col_cov = 0.60 if single_word else 0.54
            if not min_density < density < 0.62 or (area.sum(axis=0) > 0).mean() < min_col_cov:
                continue
            band_w = 1.5 if center > 0.76 else (1.0 if center > 0.34 else 0.78)
            score = max(0.2, 1 - 2.2 * dx) * min(1, bw / (0.32 * w)) * band_w
            choices.append(
                (score, tone, center, bh / h) + ((x, y, bw, bh, area.astype(np.uint8) * 255),)
                if with_box
                else (score, tone, center, bh / h)
            )
    return max(choices, key=lambda v: v[0]) if choices else None


def browser_intro(frames):
    import cv2 as cv
    import numpy as np

    if len(frames) < 6:
        return False
    values = []
    for frame in frames:
        img = cv.resize(frame, (160, 90))
        top = img[10:15, 29:131]
        body = img[18:72, 30:130]
        values.append(
            [float((top.min(axis=2) > 198).mean()), float((body.min(axis=2) > 218).mean())]
        )
    bar, white = np.asarray(values).T
    return bool(np.median(bar) > 0.65 and max(white) > 0.7 and min(white) < 0.42)


def emphasis(frames):
    # Colored lettering must stay in the same screen coordinates over several frames.
    import cv2 as cv
    import numpy as np

    h, w = frames[0].shape[:2]
    best = None
    for begin in range(0, len(frames) - 4, 3):
        batch = frames[begin : begin + 5]
        masks = []
        for f in batch:
            b, g, r = cv.split(f.astype(np.int16))
            dark = cv.morphologyEx(
                cv.cvtColor(f, cv.COLOR_BGR2GRAY), cv.MORPH_BLACKHAT, np.ones((7, 7), np.uint8)
            )
            masks.append(
                [(r > g + 26) & (r > b + 26) & (dark > 23), (r > 180) & (g > 150) & (g > b + 43)]
            )
        for tone, mask in zip(("red", "yellow"), np.sum(masks, axis=0) >= 4, strict=True):
            density = mask[:, w // 5 : 4 * w // 5].sum(axis=1) / w
            peak = int(np.argmax(density[int(0.45 * h) : int(0.92 * h)]) + 0.45 * h)
            if density[peak] < 0.10:
                continue
            lo = hi = peak
            while lo > 0 and density[lo - 1] > 0.035:
                lo -= 1
            while hi < h - 1 and density[hi + 1] > 0.035:
                hi += 1
            if 0.02 * h < hi - lo < 0.125 * h and (best is None or density[peak] > best[0]):
                best = (density[peak], tone, (lo + hi) / 2 / h, (hi - lo + 1) / h)
    return best


def measured_ink(frames, cue):
    """Measure bright glyph interiors or dark red strokes in the detected band."""
    import cv2 as cv
    import numpy as np

    h, w = frames[0].shape[:2]
    y = cue["center"]
    radius = cue["height"] * 0.32
    tone = cue["screenText"]
    samples = []
    kernel = np.ones((7, 7), np.uint8)
    for f in frames:
        patch = f[max(0, int(h * (y - radius))) : int(h * (y + radius)), w // 4 : 3 * w // 4]
        b, g, r = cv.split(patch.astype(np.int16))
        gray = cv.cvtColor(patch, cv.COLOR_BGR2GRAY)
        if tone == "red":
            mask = (
                (r > 100)
                & (r > g + 35)
                & (r > b + 35)
                & (cv.morphologyEx(gray, cv.MORPH_BLACKHAT, kernel) > 25)
            )
        elif tone == "dark":
            mask = (
                (gray < 85)
                & (abs(r - b) < 35)
                & (cv.morphologyEx(gray, cv.MORPH_BLACKHAT, kernel) > 38)
            )
        else:
            mask = (cv.morphologyEx(gray, cv.MORPH_TOPHAT, kernel) > 38) & (r > 185) & (g > 155)
            mask &= (b < g - 40) if tone == "yellow" else ((b > 185) & (abs(r - b) < 28))
        if mask.sum() > w * 0.09:
            samples.append(np.median(patch[mask], axis=0))
    if len(samples) >= 3:
        rgb = np.median(samples, axis=0)[::-1]
        if tone == "white" and rgb.min() < 220:
            return None
        return "".join(f"{int(c):02x}" for c in rgb)


def representative(cues, records, limit=40):
    """Keep the opening and ending, then choose a supported treatment per time band."""
    if len(cues) <= limit:
        return cues
    chosen = [cues[0]]
    for i in range(limit - 2):
        lo = 1 + i * (len(cues) - 2) // (limit - 2)
        hi = 1 + (i + 1) * (len(cues) - 2) // (limit - 2)

        def quality(j, lo=lo, hi=hi):
            c = cues[j]
            return (
                int("screenText" in c),
                int("textInk" in c),
                int(c.get("center", 0) > 0.72),
                records[j]["stable"] + 3 * int("scale" in c),
                -abs(j - (lo + hi - 1) / 2),
            )

        chosen.append(cues[max(range(lo, hi), key=quality)])
    return [*chosen, cues[-1]]


def summarize(frames, times, first, continuous=False):
    import cv2 as cv

    from editstyle.inspection import camera
    from editstyle.overlays import observe

    results = [line(f, with_box=True) for f in frames]
    overlays = observe(frames, times, results)
    stable = []
    for i, item in enumerate(results):
        if item is None:
            continue
        score, tone, y, size = item[:4]
        hits = [
            r
            for r in results[max(0, i - 5) : i + 6]
            if r and r[1] == tone and abs(r[2] - y) < 0.018 and abs(r[3] - size) < 0.018
        ]
        if len(hits) >= 4:
            stable.append((score * len(hits), tone, y, size, i))
    cue = {}
    if stable:
        _, tone, y, size, index = max(stable)
        group = [r for r in stable if r[1] == tone and abs(r[2] - y) < 0.025]
        size = median(r[3] for r in group)
        cue = {
            "art": "pencil" if y < 0.68 else "postcard",
            "center": round(median(r[2] for r in group), 4),
            "height": round(max(0.067, min(0.205, size * 1.95)), 4),
            "screenText": tone,
            "in": "none",
            "loop": "none",
            "out": "none",
        }
        boxes = [results[r[4]][-1] for r in group if results[r[4]] is not None]
        if boxes and frames[0].shape[1] > 0:
            fw = frames[0].shape[1]
            cx = median((b[0] + b[2] / 2) / fw for b in boxes)
            if cx < 0.36:
                cue["align"] = "left"
            elif cx > 0.64:
                cue["align"] = "right"
    accent = emphasis(frames)
    # Warm backgrounds often occupy more pixels than a small white caption.
    # Do not promote them over a well-supported lower third.
    if accent and (not continuous or first or (accent[2] > 0.72 and len(stable) < 12)):
        _, tone, y, size = accent
        same_band = cue.get("screenText") == tone and abs(cue.get("center", -1) - y) < 0.04
        if not same_band:
            cue = {
                "art": "postcard",
                "screenText": tone,
                "center": round(min(0.875, y), 4),
                "height": round(min(0.135, max(0.09, size * 1.7)), 4),
                "in": "none",
                "loop": "none",
                "out": "none",
            }
    if first and browser_intro(frames):
        cue.update(
            window=True,
            art="postcard",
            center=0.70,
            height=0.106,
            screenText=cue.get("screenText", "white"),
            **{"in": "rise", "loop": "none", "out": "fade-out"},
        )
    if continuous and "screenText" in cue:
        ink = measured_ink(frames, cue)
        if ink:
            cue["textInk"] = ink
        if cue.get("window"):
            # Track the bright blank canvas before the first image resolves.
            coverage = [
                float(
                    (
                        f[
                            f.shape[0] // 4 : 3 * f.shape[0] // 4,
                            f.shape[1] // 4 : 3 * f.shape[1] // 4,
                        ].min(axis=2)
                        > 218
                    ).mean()
                )
                for f in frames
            ]
            reveal = next((t for t, c in zip(times, coverage, strict=True) if c < 0.48), None)
            if coverage[0] > 0.7 and reveal is not None:
                cue["reveal"] = round(min(0.65, max(0.1, reveal / max(times[-1], 0.1))), 3)
        if cue["screenText"] == "white" and cue["height"] < 0.11:
            cue["height"] = max(0.09, cue["height"])
    thumb = [cv.resize(cv.cvtColor(f, cv.COLOR_BGR2GRAY), (80, 45)) for f in frames]
    deltas = [float(cv.absdiff(a, b).mean()) for a, b in zip(thumb, thumb[1:], strict=False)]
    cuts = [
        i + 1
        for i, diff in enumerate(deltas)
        if diff > 45
        and (
            not continuous
            or diff > max(1.6 * median(deltas), max(deltas[max(0, i - 1) : i + 2]) - 0.001)
        )
    ]
    motion_hint = None
    if len(frames) >= 17 and not any(i < 17 for i in cuts) and not cue.get("window"):
        movement = camera(frames[:17], times[:17]) if continuous else camera(frames[:17])
        if movement.get("kind") == "zoom-candidate":
            cue["scale"] = movement["scale"]
            if movement.get("style") == "punch-in":
                cue["zoomStyle"] = "punch-in"
        elif movement.get("motionKind"):
            motion_hint = {
                k: movement[k]
                for k in ("motionKind", "motionScale", "motionPanPx")
                if k in movement
            }
    return cue, {
        "start": round(times[0], 2),
        "end": round(times[-1], 2),
        "frames": len(times),
        "stable": len(stable),
        "overlays": overlays,
        "motion": motion_hint,
        "changes": len(cuts),
        "cutTimes": [round(times[i], 3) for i in cuts],
    }


def build(directory, key, name):
    import cv2 as cv

    from editstyle.catalog import read_style

    meta = json.loads((directory / "frames.json").read_text())
    cues, records = [], []
    continuous = meta.get("continuous", False)
    tail = []
    if continuous:
        samples = [t for window in meta["timestamps"] for t in window]
        if (
            not samples
            or samples[0] > 1.5
            or meta["duration"] - samples[-1] > 1.5
            or any(not 0 < b - a <= 2 for a, b in zip(samples, samples[1:], strict=False))
        ):
            raise ValueError("Incomplete continuous scan. Retry playback.")
    cv.setNumThreads(2)
    for i, times in enumerate(meta["timestamps"]):
        frames = [cv.imread(str(directory / f"{i}-{j}.jpg")) for j in range(len(times))]
        if not frames or any(f is None for f in frames):
            raise ValueError("Missing player frames.")
        cue, record = summarize(frames, times, i == 0, continuous)
        cues.append(cue)
        records.append(record)
        levels = [float(f.mean()) for f in frames]
        tail.extend(zip(times, levels, strict=True))
        tail = tail[-36:]
        del frames
    if continuous:
        cues = representative(cues, records)
        times, levels = zip(*tail, strict=True)
    # Estimate a fade only at the end; do not darken every edit.
    from editstyle.overlays import attach, estimate

    effects = estimate([r.pop("overlays") for r in records], meta["duration"])
    if not any(cues) and not effects:
        raise ValueError("No stable supported style elements detected in these samples.")
    text = [c for c in cues if "art" in c and not c.get("window")]
    profile = {
        "version": 1,
        "parameterOrigin": "estimated-from-reference",
        "vlog": {
            "mood": "diary",
            "intervalSec": 8,
            "sfx": False,
            "zoom": any("scale" in c for c in cues),
            "stickers": any(c.get("window") for c in cues),
            "shots": cues,
        },
    }
    if levels and levels[-1] < 10 and max(levels) > 55:
        black = next((i for i in range(len(levels)) if max(levels[i:]) < 12), len(levels) - 1)
        start = black
        while (
            start > 0
            and levels[start - 1] >= levels[start] - 3
            and levels[start] < 0.9 * max(levels)
        ):
            start -= 1
        if black - start >= (2 if continuous else 3):
            profile["vlog"]["endFade"] = round(min(2, max(0.05, times[black] - times[start])), 3)
    if text:
        center = median(c["center"] for c in text)
        profile["captions"] = {
            "enabled": True,
            "preset": "clean-bottom",
            "linePercent": round(100 * center),
            "fontSizePx": max(16, round(720 * 0.62 * median(c["height"] for c in text))),
        }
    attach(profile, effects)
    lines = [
        style_title(name),
        "",
        "> EDITSTYLE v1",
        f"> Source: https://www.youtube.com/watch?v={key}",
        "> Status: review required",
        "",
        "## Evidence",
        "",
        f"Duration {meta['duration']:.2f}s. Visual samples in playback order. No source audio, dialogue or artwork embedded.",
        "Each slot represents one sampled window. Font, motion and frame treatments are estimates. Empty slots preserve the target.",
    ]
    if continuous:
        lines[-1] = (
            "Continuous visual scan. The profile condenses the timeline into chronological style slots. Fonts and colors are estimates."
        )
        lines.append(
            f"{len(samples)} samples, {len(cues)} slots. Largest interval {max((b - a for a, b in zip(samples, samples[1:], strict=False)), default=0):.3f}s."
        )
        changes = [t for r in records for t in r["cutTimes"]]
        if changes:
            lines.append("Possible cuts or flashes (seconds): " + ", ".join(map(str, changes)))
    for i, r in enumerate(records):
        lines.append(
            f"- {i + 1}. {r['start']}–{r['end']}s, {r['frames']} frames, {r['stable']} caption candidates, {r['changes']} visual changes."
        )
    lines += [
        "",
        "## Profile",
        "",
        "```editstyle-profile",
        json.dumps(profile, indent=2),
        "```",
        "",
    ]
    markdown = "\n".join(lines)
    read_style(markdown)
    return markdown, records


def run(args):
    key = video_id(args.url)
    if args.output.exists() or args.output.is_symlink():
        raise ValueError("Choose a new output file.")
    sampler = args.montic.resolve() / "scripts/editstyle-youtube.mjs"
    if not sampler.is_file():
        raise ValueError("Supply the trusted Montic source directory with --montic.")
    try:
        import cv2  # noqa: F401
    except ImportError as exc:
        raise ValueError("Install editstyle[match] before analyzing video.") from exc
    if getattr(args, "precision_dir", None) is not None:
        import math
        import shutil

        if (
            args.continuous
            or not math.isfinite(args.start)
            or args.start < 0
            or (args.seconds is not None and (not math.isfinite(args.seconds) or args.seconds < 1))
            or (args.target_shots is not None and not 3 <= args.target_shots <= 128)
        ):
            raise ValueError(
                "Use a positive precision interval of at least one second and 3–128 target shots without --continuous."
            )
        if not shutil.which("tesseract"):
            raise ValueError("Precision requires Tesseract with Korean and English language data.")
        if args.seconds is None or args.seconds > 60 or args.target_shots is not None:
            from editstyle import longform

            try:
                return longform.run(args, key, sampler)
            except subprocess.SubprocessError as exc:
                raise ValueError(
                    "Playback or OCR interrupted. Retry with the same arguments to resume."
                ) from exc
        from editstyle.precision import analyze

        dest = args.precision_dir.resolve()
        dest.mkdir(parents=True, exist_ok=False)
        try:
            with tempfile.TemporaryDirectory(dir=dest) as temp:
                root = Path(temp)
                subprocess.run(
                    ["node", sampler, key, temp, "--precision", str(args.start), str(args.seconds)],
                    check=True,
                    timeout=200,
                )
                md, report = analyze(
                    root,
                    dest,
                    key,
                    args.name,
                    args.montic.resolve() / "packages/openfilm/library",
                    args.font_dir,
                )
                args.output.parent.mkdir(parents=True, exist_ok=True)
                write_output(args.output, md)
                return {
                    "path": str(args.output),
                    "directory": str(dest),
                    "frames": report["frames"],
                    "audio": report["audio"],
                    "review_required": True,
                }
        except subprocess.SubprocessError as exc:
            raise ValueError(
                "Precision capture or OCR failed. Check playback and installed language data."
            ) from exc
    if (
        getattr(args, "font_dir", None)
        or getattr(args, "start", 0)
        or getattr(args, "seconds", None) is not None
        or getattr(args, "target_shots", None) is not None
    ):
        raise ValueError("Range and font options require --precision-dir.")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.output.parent) as folder:
        try:
            continuous = getattr(args, "continuous", False)
            cmd = ["node", sampler, key, folder]
            if continuous:
                cmd.append("--continuous")
            subprocess.run(cmd, check=True, timeout=2400 if continuous else 420)
        except subprocess.SubprocessError as exc:
            raise ValueError(
                "Could not sample public playback. Check Chrome, Playwright and video availability."
            ) from exc
        markdown, records = build(Path(folder), key, args.name)
        write_output(args.output, markdown)
    return {
        "path": str(args.output),
        "windows": len(records),
        "frames": sum(r["frames"] for r in records),
        "review_required": True,
    }
