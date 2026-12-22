"""Local, bounded matching against a trusted Montic library. Never serialize OCR text."""

import io
import subprocess

import cv2 as cv
import numpy as np
import resvg_py
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

FONTS = {
    "postcard": "GowunBatang-Bold",
    "pencil": "GamjaFlower-Regular",
    "ocean": "DoHyeon-Regular",
}
COLORS = {
    "lemon": "ffea85",
    "peach": "ffdee1",
    "ocean": "174ca9",
    "berry": "ff596b",
    "mint": "affbe1",
}
MARKS = {"stars": "ffce41", "heart": "ff5779", "circle": "ff7180", "arrow": "ff7759"}


def near(image, color, tolerance):
    bgr = np.array(list(bytes.fromhex(color))[::-1], dtype=int)
    return cv.inRange(
        image,
        np.maximum(0, bgr - tolerance).astype("uint8"),
        np.minimum(255, bgr + tolerance).astype("uint8"),
    )


def load_assets(root):
    fonts, marks = {}, {}
    for key, name in FONTS.items():
        face = TTFont(root / "text/text/files/fonts" / (name + ".woff2"))
        face.flavor = None
        buf = io.BytesIO()
        face.save(buf)
        buf.seek(0)
        fonts[key] = ImageFont.truetype(buf, 64)
    for name, color in MARKS.items():
        svg = (root / "stickers" / ("vlog-" + name) / "files/mark.svg").read_text()
        data = resvg_py.svg_to_bytes(svg_string=svg, width=220, skip_system_fonts=True)
        img = cv.imdecode(np.frombuffer(data, np.uint8), cv.IMREAD_UNCHANGED)
        marks[name] = near(img[:, :, :3], color, 28)
    return fonts, marks


def shape(mask):
    x, y, w, h = cv.boundingRect(mask)
    return (
        cv.resize(mask[y : y + h, x : x + w], (256, 48), interpolation=cv.INTER_AREA)
        if w * h
        else np.zeros((48, 256), np.uint8)
    )


def typography(frame, fonts, details=None, extra=None):
    H, W = frame.shape[:2]
    unit = min(H, W) / 720
    kernel = np.ones((max(1, round(14 * unit)), max(1, round(52 * unit))), np.uint8)
    # Search for subtitle-sized groups of similarly coloured strokes and backing plates.
    options = []
    for key, color in {**COLORS, "white": "fffdf5"}.items():
        mask = near(frame, color, 22)
        blobs = cv.morphologyEx(mask, cv.MORPH_CLOSE, kernel)
        for x, y, w, h, _ in cv.connectedComponentsWithStats(blobs)[2][1:].tolist():
            if not (w > 0.075 * W and 0.025 * H < h < 0.22 * H and w > 1.65 * h):
                continue
            density = cv.countNonZero(mask[y : y + h, x : x + w]) / (w * h)
            if key in ("ocean", "lemon", "peach"):
                if density < 0.42:
                    continue
                # A solid-colour object alone is not evidence of a caption plate.
                ink = frame[y : y + h, x : x + w]
                contrast = (
                    (near(ink, "ffffff", 48) > 0).mean()
                    if key == "ocean"
                    else (ink.max(axis=2) < 162).mean()
                )
                if contrast < 0.035 or contrast > 0.48:
                    continue
                weight = 3
            else:
                if density < 0.055 or density > 0.62:
                    continue
                weight = 1 if key == "white" else 2
            score = weight * (1 - abs((x + w / 2) / W - 0.5)) * min(w / h, 6)
            options.append((score, key, x, y, w, h))
    for _, art, x, y, w, h in sorted(options, reverse=True)[:4]:
        patch = frame[max(0, y - 3) : y + h + 3, max(0, x - 3) : x + w + 3]
        if art == "white":
            mask = near(patch, "fffdf5", 32)
            img = cv.copyMakeBorder(255 - mask, 18, 18, 18, 18, cv.BORDER_CONSTANT, value=255)
            result = subprocess.run(
                ["tesseract", "stdin", "stdout", "-l", "kor+eng", "--psm", "7"],
                input=cv.imencode(".png", img)[1].tobytes(),
                capture_output=True,
                timeout=10,
                check=True,
            )
            text = result.stdout.decode().strip()
            if not 1 < len(text) <= 60:
                continue
            target = shape(mask)
            similarity = {}
            for key, font in fonts.items():
                glyphs = Image.new("L", (80 * len(text), 110))
                ImageDraw.Draw(glyphs).text((0, 0), text, font=font, fill=255)
                similarity[key] = cv.matchTemplate(
                    target, shape(np.asarray(glyphs)), cv.TM_CCOEFF_NORMED
                ).item()
            if extra:
                for name, font in extra.items():
                    glyphs = Image.new("L", (80 * len(text), 110))
                    ImageDraw.Draw(glyphs).text((0, 0), text, font=font, fill=255)
                    similarity["local:" + name] = cv.matchTemplate(
                        target, shape(np.asarray(glyphs)), cv.TM_CCOEFF_NORMED
                    ).item()
            art = max(FONTS, key=similarity.get)
            winner = max(similarity, key=similarity.get)
            if details is not None:
                details["fontCandidates"] = sorted(similarity.items(), key=lambda v: -v[1])[:3]
                if (
                    winner.startswith("local:")
                    and similarity[winner] > 0.52
                    and similarity[winner] > similarity[art] + 0.035
                ):
                    details["font"] = winner[6:]
            if similarity[art] < 0.36 and not (details and details.get("font")):
                continue
            if art == "postcard" and (patch.max(axis=2) < 90).mean() > 0.58:
                art = "film"
        if details is not None:
            details["bounds"] = [x / W, y / H, w / W, h / H]
        factor = {"lemon": 1.4, "peach": 1.1, "ocean": 1.25, "mint": 1.85}.get(art, 1.8)
        return {
            "art": art,
            "center": round((y + h / 2) / H, 4),
            "height": round(min(0.4, h / H * factor), 4),
        }
    return {}


def sticker(frame, marks):
    H, W = frame.shape[:2]
    scale = 420 / max(H, W)
    small = cv.resize(frame, None, fx=scale, fy=scale, interpolation=cv.INTER_AREA)
    h, w = small.shape[:2]
    best, found = 0.58, {}
    for name, template in marks.items():
        mask = near(small, MARKS[name], 48)
        if cv.countNonZero(mask) < 25:
            continue
        for width in np.geomspace(0.09 * min(h, w), 0.52 * min(h, w), 22):
            k = width / template.shape[1]
            pattern = cv.resize(template, None, fx=k, fy=k, interpolation=cv.INTER_AREA)
            _, score, _, (x, y) = cv.minMaxLoc(cv.matchTemplate(mask, pattern, cv.TM_CCOEFF_NORMED))
            if score > best:
                best = score
                found = {
                    "mark": name,
                    "mx": round((x + pattern.shape[1] / 2) / w, 4),
                    "my": round((y + pattern.shape[0] / 2) / h, 4),
                    "width": round(float(width) / w, 4),
                }
    return found


def zoom(frames):
    # Only a short scale excursion followed by a return, never continuous camera travel.
    gray = [cv.cvtColor(f, cv.COLOR_BGR2GRAY) for f in frames]
    points = cv.goodFeaturesToTrack(gray[0], 180, 0.015, 12)
    if points is None or len(points) < 20:
        return {}
    scales = []
    for other in gray[1:]:
        end, valid, _ = cv.calcOpticalFlowPyrLK(gray[0], other, points, None)
        ok = valid.ravel() == 1
        if ok.sum() < 16:
            return {}
        mat, inside = cv.estimateAffinePartial2D(points[ok], end[ok])
        if mat is None or inside.sum() < 12:
            return {}
        scales.append(float(np.hypot(*mat[0, :2])))
    peak, final = scales
    if 1.018 < peak <= 1.18 and abs(final - 1) < 0.02 and peak - final > 0.015:
        return {"scale": round(peak, 4)}
    return {}


def detect_pop(audio, start):
    """Phase correlation with Montic's synthetic chirp, not general sound separation."""
    rate = 44100
    offset = round(start * rate)
    samples = audio[offset : offset + rate // 4]
    if len(samples) != rate // 4:
        return False
    t = np.arange(7938) / rate
    tone = np.minimum(1, t * 300) * np.exp(-42 * t) * np.sin(2 * np.pi * (790 * t - 1600 * t * t))
    a = np.fft.rfft(samples)
    b = np.fft.rfft(tone, len(samples))
    hz = np.fft.rfftfreq(len(samples), 1 / rate)
    spectrum = a * np.conj(b) / (abs(a) * abs(b) + 1e-3)
    correlation = np.fft.irfft(spectrum * ((hz > 400) & (hz < 1200)), len(samples))
    peak = max(correlation[:45].max(), correlation[-45:].max())
    return bool(peak > 8 * correlation.std())


def analyze(
    video,
    library,
    candidates,
    duration,
    demuxer,
    has_audio,
    directory=None,
    font_dir=None,
    graphics=False,
):
    from editstyle import inspection

    records = []
    extra = inspection.external_fonts(font_dir)
    languages = subprocess.run(
        ["tesseract", "--list-langs"], capture_output=True, timeout=10, check=True
    ).stdout.split()
    if not {b"kor", b"eng"}.issubset(languages):
        raise ValueError("Install Korean and English Tesseract language data.")
    cv.setNumThreads(2)
    fonts, marks = load_assets(library)
    starts = [0.0]
    for t in candidates:
        if t - starts[-1] >= 0.65 and duration - t >= 0.5:
            starts.append(t)
    inputs = ["ffmpeg", "-nostdin", "-v", "error", "-protocol_whitelist", "file", "-f", demuxer]
    if demuxer == "mov":
        inputs += ["-enable_drefs", "0"]
    events = inspection.transition_scan(inputs, video, duration) if directory else []
    for event in events:
        if min(abs(t - event["time"]) for t in starts + [duration]) > 0.65:
            starts.append(event["time"])
    starts.sort()
    audio = np.array([])
    if has_audio:
        command = inputs + [
            "-i",
            str(video.resolve()),
            "-t",
            str(duration),
            "-map",
            "0:a:0",
            "-ac",
            "1",
            "-ar",
            "44100",
            "-f",
            "f32le",
            "-",
        ]
        audio = np.frombuffer(
            subprocess.run(command, capture_output=True, timeout=45, check=True).stdout, "<f4"
        )
    shots = []
    for start, stop in list(zip(starts, starts[1:] + [duration], strict=True))[:40]:
        span = min(1.18, (stop - start) * 0.86)
        args = inputs + [
            "-ss",
            str(start),
            "-i",
            str(video.resolve()),
            "-map",
            "0:V:0",
            "-an",
            "-sn",
            "-dn",
            "-vf",
            f"scale=1280:720:force_original_aspect_ratio=decrease,select='isnan(prev_selected_t)+gte(t-prev_selected_t,{span / 3 - 0.01})'",
            "-frames:v",
            "4",
            "-fps_mode",
            "vfr",
            "-c:v",
            "png",
            "-f",
            "image2pipe",
            "-",
        ]
        raw = subprocess.run(args, capture_output=True, timeout=25, check=True).stdout
        sig = b"\x89PNG\r\n\x1a\n"
        frames = [
            cv.imdecode(np.frombuffer(sig + b, np.uint8), cv.IMREAD_COLOR)
            for b in raw.split(sig)[1:]
        ]
        if not frames or any(f is None for f in frames):
            raise ValueError("Could not decode reference frames.")
        record = {"start": start, "end": stop}
        cue = typography(
            frames[min(2, len(frames) - 1)], fonts, record if directory else None, extra
        )
        if cue.get("art") == "mint" and cue["height"] > 0.15:
            cue["height"] = round(cue["height"] * 0.55, 4)
        if len(frames) >= 3:
            first, second = (sticker(f, marks) for f in frames[1:3])
            if (
                first
                and first.get("mark") == second.get("mark")
                and abs(first["mx"] - second["mx"]) + abs(first["my"] - second["my"]) < 0.035
            ):
                cue.update(first)
        if detect_pop(audio, start):
            cue["pop"] = True
        if len(frames) == 4:
            cue.update(zoom([frames[0], frames[1], frames[3]]))
        if directory:
            times, seq = inspection.samples(inputs, video, start, stop - start, frames[0].shape)
            if len(seq) >= 3:
                record["camera"] = inspection.camera(seq)
                record["color"] = inspection.color_and_fades(seq)
                cue.pop("scale", None)
                if "scale" in record["camera"]:
                    cue["scale"] = record["camera"]["scale"]
                if "bounds" in record:
                    track, motion = inspection.track_title(seq, times, record["bounds"])
                    record["titleTrack"] = track
                    cue.update(motion)
                    if "font" in record:
                        cue["font"] = record["font"]
                obj = inspection.graphic(seq, record.get("bounds"))
                if obj:
                    pixels, geometry = obj
                    name = f"graphic-{len(shots) + 1:02}.png"
                    (directory / name).write_bytes(cv.imencode(".png", pixels)[1].tobytes())
                    record["graphic"] = name
                    if (
                        graphics
                        and not cue.get("mark")
                        and geometry["width"] >= 0.01
                        and geometry["mh"] >= 0.01
                    ):
                        cue.update(geometry)
            records.append(record)
        shots.append(cue)
    if directory:
        return shots, inspection.finish(
            directory, records, inputs, video, duration, has_audio, events
        )
    return shots, {}
