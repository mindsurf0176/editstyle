"""Estimate a camcorder opening and light captions over translucent dark strips."""

from statistics import median


def _strip(frame, bounds, *, dim=False):
    import cv2 as cv
    import numpy as np

    x, y, w, h, _ = bounds
    height, width = frame.shape[:2]
    # Look for opposite, almost horizontal jumps just outside the glyphs.
    margin = max(3, round(0.85 * h))
    if y < margin or y + h + margin > height or h < 6:
        return None
    gray = cv.cvtColor(frame[y - margin : y + h + margin], cv.COLOR_BGR2GRAY).astype(np.float32)
    patch = gray[:, x : x + w]

    def edge(block):
        steps = np.median(block[:-1] - block[1:], axis=1)
        k = int(steps.argmax()) + 1
        if k < 2 or k >= len(block) - 1 or steps[k - 1] < (5 if dim else 10):
            return None
        outside = block[k - 2 : k].mean(axis=0)
        inside = block[k : k + 2].mean(axis=0)
        valid = outside > (17 if dim else 40)
        if (
            valid.mean() < 0.4
            or np.mean(outside[valid] - inside[valid] > (6 if dim else 12)) < 0.68
        ):
            return None
        alpha = float(np.median(1 - inside[valid] / outside[valid]))
        if 0.15 <= alpha <= 0.95:
            return len(block) - k, alpha

    top = edge(patch[:margin])
    bottom = edge(patch[-margin:][::-1])
    if (
        not top
        or not bottom
        or abs(top[1] - bottom[1]) > 0.25
        or abs(top[0] - bottom[0]) > 0.32 * h
    ):
        return None
    # A bar should also stop near both ends of the line (exclude letterboxing).
    sides = []
    for line in [gray[margin : margin + h, :x][:, ::-1], gray[margin : margin + h, x + w :]]:
        line = line[:, : round(1.6 * h)]
        if line.shape[1] < 5:
            return None
        jumps = np.median(line[:, 1:] - line[:, :-1], axis=0)
        i = int(jumps.argmax()) + 1
        if i < 2 or jumps[i - 1] < (5 if dim else 10):
            return None
        sides.append(i)
    if abs(sides[0] - sides[1]) > 0.52 * h:
        return None
    em = h * 1.12
    pad_x = round(median(sides) / em, 2)
    pad_y = round(max(0.04, ((h + top[0] + bottom[0]) / em - 1.15) / 2), 2)
    opacity = round((top[1] + bottom[1]) / 2, 2)
    # Sample interior box color & corner rounding.
    bx0 = max(0, x - int(median(sides)))
    bx1 = min(width, x + w + int(median(sides)))
    by0 = max(0, y - int(top[0]))
    by1 = min(height, y + h + int(bottom[0]))
    bg_hex = "000000"
    radius = 0.0
    if bx1 - bx0 >= 8 and by1 - by0 >= 6:
        strip_bgr = frame[by0:by1, bx0:bx1]
        # Use top/bottom padding rows (avoiding glyphs) to measure box fill color.
        top_pad = strip_bgr[: max(1, int(top[0]) // 2), :]
        if top_pad.size >= 12:
            med_bgr = np.median(top_pad.reshape(-1, 3), axis=0)
            bg_hex = f"{int(med_bgr[2]):02x}{int(med_bgr[1]):02x}{int(med_bgr[0]):02x}"
        # Corner rounding: compare 2x2 corners against inner mid-edge luminance.
        sg = cv.cvtColor(strip_bgr, cv.COLOR_BGR2GRAY).astype(np.float32)
        sh, sw = sg.shape
        if sh >= 8 and sw >= 12:
            mid_edge = float(np.median([sg[1, sw // 2], sg[sh - 2, sw // 2]]))
            corners_v = [sg[0, 0], sg[0, sw - 1], sg[sh - 1, 0], sg[sh - 1, sw - 1]]
            if float(np.median(corners_v)) - mid_edge > 14.0:
                radius = round(min(0.65, max(0.18, 0.35)), 2)
    return [
        round((y + h / 2) / height, 4),
        round(em / height, 4),
        pad_x,
        pad_y,
        opacity,
        bg_hex,
        radius,
        "ffffff",
    ]


def _light_strip(frame, bounds):
    """Detect light/cream/colored pill boxes behind dark text captions."""
    import cv2 as cv
    import numpy as np

    x, y, w, h, _ = bounds
    height, width = frame.shape[:2]
    margin = max(3, round(0.85 * h))
    if y < margin or y + h + margin > height or h < 6:
        return None
    gray = cv.cvtColor(frame[y - margin : y + h + margin], cv.COLOR_BGR2GRAY).astype(np.float32)
    patch = gray[:, x : x + w]

    def edge(block):
        steps = np.median(block[1:] - block[:-1], axis=1)
        k = int(steps.argmax()) + 1
        if k < 2 or k >= len(block) - 1 or steps[k - 1] < 16:
            return None
        outside = block[k - 2 : k].mean(axis=0)
        inside = block[k : k + 2].mean(axis=0)
        if float(np.median(inside)) < 165 or float(np.mean(inside - outside > 16)) < 0.65:
            return None
        return len(block) - k

    top = edge(patch[:margin])
    bottom = edge(patch[-margin:][::-1])
    if top is None or bottom is None or abs(top - bottom) > 0.35 * h:
        return None
    sides = []
    for line in [gray[margin : margin + h, :x][:, ::-1], gray[margin : margin + h, x + w :]]:
        line = line[:, : round(1.6 * h)]
        if line.shape[1] < 5:
            return None
        jumps = np.median(line[:, :-1] - line[:, 1:], axis=0)
        i = int(jumps.argmax()) + 1
        if i < 2 or jumps[i - 1] < 14:
            return None
        sides.append(i)
    if abs(sides[0] - sides[1]) > 0.55 * h:
        return None
    em = h * 1.12
    bx0 = max(0, x - int(median(sides)))
    bx1 = min(width, x + w + int(median(sides)))
    by0 = max(0, y - int(top))
    by1 = min(height, y + h + int(bottom))
    bg_hex = "f6f3ec"
    radius = 0.0
    if bx1 - bx0 >= 8 and by1 - by0 >= 6:
        strip_bgr = frame[by0:by1, bx0:bx1]
        top_pad = strip_bgr[: max(1, int(top) // 2), :]
        if top_pad.size >= 12:
            med_bgr = np.median(top_pad.reshape(-1, 3), axis=0)
            bg_hex = f"{int(med_bgr[2]):02x}{int(med_bgr[1]):02x}{int(med_bgr[0]):02x}"
        sg = cv.cvtColor(strip_bgr, cv.COLOR_BGR2GRAY).astype(np.float32)
        sh, sw = sg.shape
        if sh >= 8 and sw >= 12:
            mid_edge = float(np.median([sg[1, sw // 2], sg[sh - 2, sw // 2]]))
            corners_v = [sg[0, 0], sg[0, sw - 1], sg[sh - 1, 0], sg[sh - 1, sw - 1]]
            if mid_edge - float(np.median(corners_v)) > 14.0:
                radius = 0.35
    return [
        round((y + h / 2) / height, 4),
        round(em / height, 4),
        round(median(sides) / em, 2),
        round(max(0.04, ((h + top + bottom) / em - 1.15) / 2), 2),
        0.92,
        bg_hex,
        radius,
        "1c1b20",
    ]


def _camera(frame):
    import cv2 as cv
    import numpy as np

    h, w = frame.shape[:2]
    if w < 160 or h < 90:
        return None
    # Detect a compact recording light beside a two-line white display, plus a timer.
    patch = frame[: int(0.31 * h), : int(0.32 * w)]
    b, g, r = cv.split(patch.astype(np.int16))
    red = ((r > 136) & (r - g > 58) & (r - b > 50)).astype(np.uint8)
    for x, y, bw, bh, area in cv.connectedComponentsWithStats(red)[2][1:]:
        if not (
            0.009 * h <= bh <= 0.047 * h and 0.62 <= bw / bh <= 1.55 and area >= 0.48 * bw * bh
        ):
            continue
        u, v = (x + bw / 2) / w, (y + bh / 2) / h
        if not (0.06 < u < 0.28 and 0.09 < v < 0.29):
            continue
        size = float(np.clip(bh / h * 2.65, 0.04, 0.07))
        left = max(0.012, u - 1.32 * size)

        def ink(x0, t, r, b):
            crop = frame[int(h * max(0, t)) : int(h * b), int(w * max(0, x0)) : int(w * r)]
            if min(crop.shape[:2]) < 3:
                return 0
            gray = cv.cvtColor(crop, cv.COLOR_BGR2GRAY)
            high = cv.morphologyEx(gray, cv.MORPH_TOPHAT, np.ones((7, 7), np.uint8))
            return float(((high > 23) & (crop.min(axis=2) > 155)).mean())

        if (
            min(
                ink(left - 0.01, v - 0.42 * size, u - 0.005, v + 0.42 * size),
                ink(left - 0.01, v - 1.7 * size, u + 0.01, v - 0.65 * size),
            )
            < 0.037
        ):
            continue
        if ink(0.69, 0.83, 0.99, 0.98) < 0.012 or ink(0.015, 0.83, 0.22, 0.98) < 0.006:
            continue
        return [round(float(left), 3), round(max(0.01, float(v - 1.78 * size)), 3), round(size, 3)]


def observe(frames, times, lines):
    bars = []
    lights = []
    white = 0
    # Bound extra work on full-rate captures.
    last = -1
    for f, t, line in zip(frames, times, lines, strict=True):
        if t - last < 0.115:
            continue
        last = t
        if t < 60:
            light = _camera(f)
            if light:
                lights.append([float(t), *light])
        if line and line[1] in ("white", "yellow") and line[2] > 0.66:
            white += 1
            box = _strip(f, line[-1]) or _strip(f, line[-1], dim=True)
            if box:
                bars.append(box)
        elif line and line[1] == "dark" and line[2] > 0.55:
            white += 1
            box = _light_strip(f, line[-1])
            if box:
                bars.append(box)
    return dict(bars=bars, white=white, lights=lights)


def estimate(records, duration):
    from collections import Counter

    bars = [b for r in records for b in r.get("bars", [])]
    count = sum(r.get("white", 0) for r in records)
    result = {}
    if len(bars) >= max(4, count * 0.16):
        center = median(b[0] for b in bars)
        group = [b for b in bars if abs(b[0] - center) < 0.024]
        if len(group) >= max(4, 0.65 * len(bars)):
            y, size, px, py, opacity = [
                round(median(b[k] for b in group), 4) for k in range(5)
            ]
            box_obj = dict(
                center=min(0.94, y),
                size=max(0.025, min(0.08, size)),
                padX=min(1.5, px),
                padY=min(0.6, py),
                opacity=opacity,
            )
            bgs = [b[5] for b in group if len(b) > 5 and isinstance(b[5], str)]
            if bgs:
                dom_bg = Counter(bgs).most_common(1)[0][0]
                if dom_bg != "000000":
                    box_obj["bg"] = dom_bg
            radii = [b[6] for b in group if len(b) > 6 and isinstance(b[6], (int, float))]
            if radii:
                med_r = round(float(median(radii)), 2)
                if med_r > 0:
                    box_obj["radius"] = min(0.8, med_r)
            tcs = [b[7] for b in group if len(b) > 7 and isinstance(b[7], str)]
            if tcs:
                dom_tc = Counter(tcs).most_common(1)[0][0]
                if dom_tc != "ffffff":
                    box_obj["textColor"] = dom_tc
            result["captionBox"] = box_obj
    lights = [v for r in records for v in r.get("lights", [])]
    if len(lights) >= 3:
        x, y, size = [median(k) for k in list(zip(*lights, strict=True))[1:]]
        group = [t for t, pos, top, _ in lights if abs(pos - x) < 0.025 and abs(top - y) < 0.04]
        if len(group) >= 3 and group[-1] - group[0] >= 0.45 and group[0] < min(30, duration * 0.6):
            end = group[0]
            hits = 1
            for t in group[1:]:
                if t - end > 7.5:
                    break
                hits += 1
                end = t
            if hits >= 3 and end - group[0] >= 0.45:
                sec = round(min(60, duration, end + 0.45), 3)
                result["camcorder"] = dict(
                    seconds=sec,
                    fraction=max(0.001, round(sec / duration, 5)),
                    insetX=round(x, 3),
                    insetY=round(y, 3),
                    size=round(size, 3),
                )
    return result


def attach(profile, overlays):
    vlog = profile["vlog"]
    vlog.update(overlays)
    if "camcorder" in overlays:
        vlog["stickers"] = True
    if box := overlays.get("captionBox"):
        bg_hex = box.get("bg", "000000")
        br, bg_g, bb = int(bg_hex[0:2], 16), int(bg_hex[2:4], 16), int(bg_hex[4:6], 16)
        tc_hex = box.get("textColor", "ffffff")
        profile.setdefault("captions", dict(enabled=True, preset="clean-bottom")).update(
            linePercent=round(box["center"] * 100),
            fontSizePx=round(box["size"] * 720),
            fontWeight=400,
            color=f"#{tc_hex}",
            background=f"rgba({br}, {bg_g}, {bb}, {box['opacity']})",
        )
