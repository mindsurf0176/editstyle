"""Local measurements for rendered references. No OCR strings in reports."""

import json
import re
import subprocess
from statistics import median

import cv2 as cv
import numpy as np
from PIL import ImageFont

from editstyle.stems import separate


def external_fonts(directory):
    fonts = {}
    if directory is None:
        return fonts
    if not directory.is_dir():
        raise ValueError("Choose a folder containing trusted TTF or OTF fonts.")
    paths = sorted(p for p in directory.iterdir() if p.suffix.lower() in {".ttf", ".otf", ".ttc"})
    for file in paths[:64]:
        try:
            font = ImageFont.truetype(str(file), 64)
            name = font.getname()[0]
            if re.fullmatch(r"[A-Za-z0-9가-힣][A-Za-z0-9가-힣 _-]{0,63}", name):
                fonts.setdefault(name, font)
        except OSError:
            continue
    if not fonts:
        raise ValueError("No usable local fonts found.")
    return fonts


def samples(inputs, video, start, length, shape):
    # Up to 3 seconds at 12 fps per shot. Include an exit window for long shots.
    h, w = shape[:2]
    k = 480 / max(w, h)
    w, h = max(2, round(w * k)), max(2, round(h * k))
    windows = [(0, length)] if length <= 3 else [(0, 2), (length - 1, 1)]
    times, frames = [], []
    for offset, dur in windows:
        cmd = inputs + [
            "-ss",
            str(start + offset),
            "-i",
            str(video.resolve()),
            "-t",
            str(dur),
            "-map",
            "0:V:0",
            "-an",
            "-sn",
            "-dn",
            "-vf",
            f"fps=12,scale={w}:{h}",
            "-pix_fmt",
            "bgr24",
            "-f",
            "rawvideo",
            "-",
        ]
        data = subprocess.run(cmd, capture_output=True, timeout=25, check=True).stdout
        for i, frame in enumerate(np.frombuffer(data, np.uint8).reshape(-1, h, w, 3)):
            times.append(round(offset + i / 12, 3))
            frames.append(frame)
    return times, frames


def camera(frames, times=None):
    """Estimate a transient radial scale after removing steady camera drift."""
    changes = []
    prior = None
    for f in frames[:17]:
        gray = cv.cvtColor(f, cv.COLOR_BGR2GRAY)
        if prior is not None:
            pts = cv.goodFeaturesToTrack(prior, 180, 0.012, 6)
            if pts is None or len(pts) < 16:
                break
            target, valid, _ = cv.calcOpticalFlowPyrLK(prior, gray, pts, None)
            ok = valid.ravel() == 1
            if ok.sum() < 16:
                break
            matrix, mask = cv.estimateAffinePartial2D(pts[ok], target[ok], ransacReprojThreshold=2)
            if matrix is None or mask.sum() < 16 or mask.mean() < 0.3:
                break
            center = np.array([gray.shape[1] / 2, gray.shape[0] / 2])
            delta = matrix[:, :2] @ center + matrix[:, 2] - center
            changes.append(
                [
                    float(np.hypot(*matrix[0, :2])),
                    float(np.linalg.norm(delta) / min(gray.shape)),
                    float(abs(matrix[1, 0])),
                    float(delta[0] / max(1, gray.shape[1])),
                    float(delta[1] / max(1, gray.shape[0])),
                ]
            )
        prior = gray
    if len(changes) < 9:
        return {"kind": "uncertain", "pairs": len(changes)}
    s, shift, angle, dx_arr, dy_arr = np.asarray(changes).T
    trace = np.cumprod(s)
    peak = int(np.argmax(trace[:7]))
    tail = trace[min(12, len(trace) - 1)]
    excess = float(trace[peak] - 1)
    movement = float(np.median(shift))
    result = {
        "kind": "steady",
        "scaleTrace": np.round(trace, 4).tolist(),
        "centerDrift": round(movement, 4),
    }
    if movement > 0.006 or np.median(angle) > 0.003 or abs(tail - 1) > 0.018:
        result["kind"] = "camera-or-mixed"
    if (
        1 <= peak <= 6
        and 0.018 < excess <= 0.18
        and trace[peak] - tail > 0.014
        and movement < 0.014
        and np.median(angle) < 0.005
        and abs(tail - 1) < max(0.02, excess * 0.55)
    ):
        result.update(kind="zoom-candidate", scale=round(1 + excess, 4))
    # Detect step punch-in zoom (sudden 1-frame jump that holds at a tighter framing).
    step_idx = int(np.argmax(s))
    step_jump = float(s[step_idx] - 1)
    if (
        result["kind"] != "zoom-candidate"
        and 0 < step_idx < len(s) - 2
        and 0.045 <= step_jump <= 0.22
        and float(tail) >= 1.04
        and float(tail) <= 1.24
        and float(np.median(np.abs(s[:step_idx] - 1))) < 0.012
        and float(np.median(np.abs(s[step_idx + 1 :] - 1))) < 0.012
        and float(np.median(angle)) < 0.008
    ):
        result.update(kind="zoom-candidate", scale=round(min(1.18, float(tail)), 4), style="punch-in")
    # Detect steady push-in / pull-out / horizontal pan for Ken Burns motion extraction.
    if result["kind"] != "zoom-candidate" and float(np.median(angle)) < 0.006:
        net_scale = float(tail - 1)
        pos_steps = int(np.sum(s > 1.0015))
        neg_steps = int(np.sum(s < 0.9985))
        if net_scale >= 0.025 and pos_steps >= len(s) * 0.65 and neg_steps <= 1:
            result.update(
                motionKind="zoom-in",
                motionScale=[1.0, round(min(1.25, float(tail)), 3)],
            )
        elif net_scale <= -0.025 and neg_steps >= len(s) * 0.65 and pos_steps <= 1:
            result.update(
                motionKind="zoom-out",
                motionScale=[round(min(1.25, 1.0 / max(0.75, float(tail))), 3), 1.0],
            )
        else:
            med_dx = float(np.median(dx_arr))
            med_dy = float(np.median(dy_arr))
            if abs(med_dx) >= 0.0035 and abs(med_dx) > 2.2 * abs(med_dy) and abs(net_scale) < 0.02:
                result.update(
                    motionKind="pan-right" if med_dx < 0 else "pan-left",
                    motionPanPx=round(min(120, abs(med_dx) * len(s) * 720), 1),
                )
    # Fit an editing pulse on top of linear camera travel. Require meaningful
    # improvement over the constant-speed model and support across both slopes.
    if len(trace) >= 13 and movement < 0.022 and np.median(angle) < 0.012:
        ticks = np.arange(14) / 12 if times is None else np.asarray(times[:14]) - times[0]
        observed = np.r_[0, np.log(trace[:13])]
        pulse = np.interp(ticks, [0, 0.33, 1.08], [0, 1, 0])
        base = np.linalg.norm(observed - ticks * np.dot(ticks, observed) / np.dot(ticks, ticks))
        model = np.stack([ticks, pulse], axis=1)
        fit = np.linalg.lstsq(model, observed, rcond=None)[0]
        residual = np.linalg.norm(observed - model @ fit)
        if 0.022 < fit[1] < 0.15 and residual < 0.56 * base and residual < 0.065:
            result.update(kind="zoom-candidate", scale=round(float(np.exp(fit[1])), 4))
    return result


def track_title(frames, times, bounds, reference=None):
    x, y, w, h = bounds
    H, W = frames[0].shape[:2]
    x, y, w, h = round(W * x), round(H * y), max(3, round(W * w)), max(3, round(H * h))
    ref = frames[min(9, len(frames) // 2) if reference is None else reference]
    template = cv.cvtColor(ref[y : y + h, x : x + w], cv.COLOR_BGR2GRAY)
    matches = []
    x0, y0 = max(0, x - w // 4), max(0, y - h)
    for t, f in zip(times, frames, strict=True):
        roi = cv.cvtColor(f[y0 : y + 2 * h, x0 : x + w + w // 4], cv.COLOR_BGR2GRAY)
        best = (-1.0, 0, 0, 1)
        base_score = -1.0
        for scale in (1, 0.95, 1.05, 0.85, 1.15, 0.7):
            part = template if scale == 1 else cv.resize(template, None, fx=scale, fy=scale)
            if any(a > b for a, b in zip(part.shape, roi.shape, strict=True)) or part.std() < 5:
                continue
            _, v, _, (u, r) = cv.minMaxLoc(cv.matchTemplate(roi, part, cv.TM_CCOEFF_NORMED))
            if scale == 1:
                base_score = v
            # Require a small margin over neutral scale=1 so codec noise does not fake stamps/pulses.
            threshold = best[0] + (0.012 if scale != 1 and best[3] == 1 and base_score > 0 else 0)
            if v > threshold:
                best = (v, x0 + u + part.shape[1] / 2, y0 + r + part.shape[0] / 2, scale)
        score, cx, cy, k = best
        matches.append([t, round(score, 3), round(cx / W, 4), round(cy / H, 4), k])
    visible = [m for m in matches if m[1] > 0.5]
    if len(visible) < 3:
        return matches, {}
    first, last = visible[0], visible[-1]
    middle = visible[len(visible) // 2]
    early_peak = max((m[4] for m in visible[: max(2, len(visible) // 2)]), default=1)
    enter = "none"
    if first[4] < 0.88 and early_peak >= 1.02:
        enter = "pop"
    elif first[4] < 0.95:
        enter = "stamp"
    elif first[3] - middle[3] > 0.06 * h / H:
        enter = "rise"
    elif middle[3] - first[3] > 0.06 * h / H:
        enter = "drop"
    elif middle[2] - first[2] > 0.04:
        enter = "slide-left"
    elif first[2] - middle[2] > 0.04:
        enter = "slide-right"
    elif first[0] - times[0] > 0.06:
        enter = "fade" if first[1] < middle[1] - 0.15 else "wipe"
    leave = (
        "shrink"
        if last[4] < 0.95
        else "lift"
        if middle[3] - last[3] > 0.06 * h / H
        else "sink"
        if last[3] - middle[3] > 0.06 * h / H
        else "fade-out"
        if times[-1] - last[0] > 0.06
        else "none"
    )
    dys = [b[3] - a[3] for a, b in zip(visible, visible[1:], strict=False) if abs(b[3] - a[3]) > 0.004]
    dxs = [b[2] - a[2] for a, b in zip(visible, visible[1:], strict=False) if abs(b[2] - a[2]) > 0.004]
    y_flips = sum(1 for a, b in zip(dys, dys[1:], strict=False) if a * b < 0)
    x_flips = sum(1 for a, b in zip(dxs, dxs[1:], strict=False) if a * b < 0)
    loop = (
        "pulse"
        if sum(m[4] > 1 for m in visible) >= 3
        else "shake"
        if x_flips >= 3
        else "float"
        if y_flips >= 2
        else "none"
    )
    return matches, {"in": enter, "loop": loop, "out": leave}


def graphic(frames, bounds):
    # Screen-locked shapes that persist over a changing surround. Reject textured detail.
    if len(frames) < 5:
        return None
    stack = np.stack(frames[2 : min(11, len(frames))])
    H, W = stack.shape[1:3]
    spread = np.ptp(stack, axis=0).max(axis=2)
    sample = stack[len(stack) // 2]
    hsv = cv.cvtColor(sample, cv.COLOR_BGR2HSV)
    mask = ((spread < 32) & (hsv[:, :, 1] > 95) & (hsv[:, :, 2] > 145)).astype(np.uint8) * 255
    if bounds:
        x, y, w, h = bounds
        mask[
            max(0, int((y - 0.01) * H)) : int((y + h + 0.01) * H),
            max(0, int((x - 0.01) * W)) : int((x + w + 0.01) * W),
        ] = 0
    mask = cv.morphologyEx(mask, cv.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    candidates = []
    for contour in cv.findContours(mask, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE)[0]:
        x, y, w, h = cv.boundingRect(contour)
        if not (
            9 <= w <= W * 0.38
            and 9 <= h <= H * 0.45
            and 0.25 < w / h < 4
            and x > 1
            and y > 1
            and x + w < W - 1
            and y + h < H - 1
        ):
            continue
        area = cv.contourArea(contour)
        if area < w * h * 0.22 or area > H * W * 0.08:
            continue
        rim = spread[max(0, y - 5) : y + h + 5, max(0, x - 5) : x + w + 5]
        if (rim > 45).mean() < 0.12:
            continue
        alpha = np.zeros((H, W), np.uint8)
        cv.drawContours(alpha, [contour], -1, 255, -1)
        alpha[spread > 40] = 0
        # A real overlay should have a sharp perimeter against the scene.
        outside = cv.dilate(alpha, np.ones((5, 5), np.uint8)) > 0
        border = outside & (alpha == 0)
        if not border.any() or (spread[border] > 32).mean() < 0.36:
            continue
        colors = sample[alpha > 0]
        if (
            len(colors) < 60
            or np.median(np.std(colors, axis=0)) > 35
            or np.median(hsv[:, :, 1][alpha > 0]) < 130
        ):
            continue
        rgba = cv.cvtColor(sample[y : y + h, x : x + w], cv.COLOR_BGR2BGRA)
        rgba[:, :, 3] = alpha[y : y + h, x : x + w]
        rgba[rgba[:, :, 3] == 0] = 0
        candidates.append((area, rgba, x, y))
    if not candidates:
        return None
    _, rgba, x, y = max(candidates, key=lambda c: c[0])
    h, w = rgba.shape[:2]
    tiny = cv.resize(rgba, (32, 32), interpolation=cv.INTER_NEAREST)
    color = np.median(rgba[rgba[:, :, 3] > 0, :3], axis=0).astype(np.uint8)
    return rgba, {
        "mark": "silhouette",
        "mx": round((x + w / 2) / W, 4),
        "my": round((y + h / 2) / H, 4),
        "width": round(w / W, 4),
        "mh": round(h / H, 4),
        "ink": bytes(color[::-1]).hex(),
        "mask": np.packbits(tiny[:, :, 3] > 0).tobytes().hex(),
    }


def color_and_fades(frames):
    gray = [cv.cvtColor(f, cv.COLOR_BGR2GRAY) for f in frames]
    levels = np.array([g.mean() for g in gray])
    mid = gray[len(gray) // 2]
    sat = cv.cvtColor(frames[len(gray) // 2], cv.COLOR_BGR2HSV)[:, :, 1].mean()
    facts = {
        "luma": round(float(mid.mean()), 2),
        "contrast": round(float(mid.std()), 2),
        "saturation": round(float(sat), 2),
    }
    for name, values in (("fadeInSec", levels), ("fadeOutSec", levels[::-1])):
        run = values[:10]
        if len(run) >= 4 and run[0] < 30 and max(run) - run[0] > 35:
            end = int(np.argmax(run >= 0.88 * max(run)))
            if end >= 2 and min(np.diff(run[: end + 1])) > -3:
                facts[name] = round(end / 12, 3)
    return facts


def transition_scan(inputs, video, duration):
    args = inputs + [
        "-i",
        str(video.resolve()),
        "-t",
        str(duration),
        "-map",
        "0:V:0",
        "-an",
        "-vf",
        "fps=12,scale=240:135",
        "-pix_fmt",
        "gray",
        "-f",
        "rawvideo",
        "-",
    ]
    frames = np.frombuffer(
        subprocess.run(args, capture_output=True, timeout=60, check=True).stdout, np.uint8
    ).reshape(-1, 135, 240)
    events = []
    # An intermediate dissolve resembles a monotonic mixture of two endpoints.
    for j in range(7, len(frames)):
        if events and j / 12 - events[-1]["time"] < 0.65:
            continue
        window = frames[j - 7 : j + 1].astype(np.float32)
        delta = window[-1] - window[0]
        if np.mean(abs(delta)) < 7 or min(window[0].std(), window[-1].std()) < 6:
            continue
        changes = window - window[0]
        weights = np.sum(changes * delta, axis=(1, 2)) / np.sum(delta**2)
        if (np.diff(weights) < -0.035).any() or ((weights > 0.12) & (weights < 0.88)).sum() < 3:
            continue
        error = np.mean(np.abs(changes - weights[:, None, None] * delta))
        if error < 0.13 * np.mean(abs(delta)):
            events.append(
                {
                    "time": round((j - 7 + int(np.argmin(abs(weights - 0.5)))) / 12, 3),
                    "kind": "dissolve",
                    "seconds": round(
                        float(((weights > 0.04) & (weights < 0.96)).sum() + 1) / 12, 3
                    ),
                }
            )
    return events


def finish(directory, records, inputs, video, duration, has_audio, events):
    report = {"transitions": events, "estimated": True, "sampleFps": 12, "shots": records}
    if has_audio:
        cmd = inputs + [
            "-i",
            str(video.resolve()),
            "-t",
            str(duration),
            "-map",
            "0:a:0",
            "-ac",
            "2",
            "-ar",
            "22050",
            "-f",
            "f32le",
            "-",
        ]
        data = subprocess.run(cmd, capture_output=True, timeout=60, check=True).stdout
        report["audio"] = separate(np.frombuffer(data, "<f4").reshape(-1, 2), 22050, directory)
    measurements = [r["color"] for r in records if "color" in r]
    groups = {}
    if measurements:
        groups["visual"] = {
            key: round(
                float(
                    np.clip(
                        1 + 0.35 * (median(m[metric] for m in measurements) / base - 1), 0.75, 1.25
                    )
                ),
                3,
            )
            for key, metric, base in [
                ("brightness", "luma", 118),
                ("contrast", "contrast", 56),
                ("saturate", "saturation", 85),
            ]
        }
        fades = {
            key: median(m[key] for m in measurements if key in m)
            for key in ("fadeInSec", "fadeOutSec")
            if any(key in m for m in measurements)
        }
        if events:
            fades.update(
                defaultCut="dissolve", dissolveSec=median(event["seconds"] for event in events)
            )
        if fades:
            groups["transitions"] = fades
    (directory / "analysis.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return groups
