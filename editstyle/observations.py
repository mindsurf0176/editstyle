"""Portable reference evidence. Never persist recognized words or face descriptors."""

import json
import math
import re
from collections import Counter, defaultdict
from statistics import mean, median

import cv2 as cv
import numpy as np

_PATTERNS = {
    "laugh": r"[ㅋㅎ]{2,}|하하|웃[겨음었]|재밌|lol\b|haha|😂|笑",
    "surprise": r"깜짝|헉|당황|뭐야|대박|[!?]{2}|oops|omg\b|surpris|びっくり",
    "food": r"맛있|한 입|먹[는었어]|요리|메뉴|식당|커피|카페|[0-9]원|food|dinner|coffee|cafe|ランチ|美味",
    "travel": r"도착|출발|이동|가는 길|역에서|공항|기차|비행기|지하철|arriv|station|airport|到着",
    "landscape": r"바다|노을|풍경|일몰|일출|해변|sunset|sunrise|ocean|beach|夕日",
    "couple": r"둘이|우리 둘|데이트|커플|사랑|couple|date night|デート|二人",
}


def phrasing(text):
    text = text.strip()
    result = dict(
        chars=len(re.sub(r"\s", "", text)),
        words=len(text.split()),
        question=int(bool(re.search(r"[?？]", text))),
        exclaim=int(bool(re.search(r"[!！]", text))),
        polite=int(bool(re.search(r"(?:요|니다|세요|ます|です)[^\w]*$", text))),
        laugh=int(bool(re.search(_PATTERNS["laugh"], text, re.I))),
    )
    for kind, pattern in _PATTERNS.items():
        if re.search(pattern, text, re.I):
            result["kind"] = kind
            break
    return result


def glyph_score(target, sample):
    """Score ink placement and bidirectional outline distances at best alignment."""
    corr = cv.matchTemplate(sample, target, cv.TM_CCOEFF_NORMED)
    _, peak, _, (x, y) = cv.minMaxLoc(corr)
    aligned = sample[y : y + target.shape[0], x : x + target.shape[1]]
    a, b = (cv.Canny(mask, 65, 155) for mask in (aligned, target))
    if not a.any() or not b.any():
        return 0.0

    def distance(src, dst):
        return cv.distanceTransform(255 - dst, cv.DIST_L2, 3)[src > 0].mean()

    residual = float(distance(a, b) + distance(b, a)) / 2
    return min(1.0, max(0.0, 0.74 * peak + 0.26 * np.exp(-residual / 2)))


def animation(frames, track, rgba, encode):
    """Extract changed silhouettes around the tracked center using a flat-ink matte."""
    alpha = rgba[:, :, 3] > 0
    if not alpha.any() or len(track) < 3 or track[-1][0] <= track[0][0]:
        return []
    color = np.median(rgba[alpha, :3], axis=0).astype(np.int16)
    h, w = alpha.shape
    stamp = alpha.astype(np.uint8)
    vicinity = cv.dilate(stamp, np.ones((7, 7), np.uint8)) > 0
    last = stamp
    changes = []
    for frame, (time, confidence, cx, cy, scale) in zip(frames, track, strict=True):
        if confidence < 0.55 or scale <= 0:
            continue
        H, W = frame.shape[:2]
        patch = cv.getRectSubPix(
            frame, (round(w * scale), round(h * scale)), (cx * W - 0.5, cy * H - 0.5)
        )
        crop = cv.resize(patch, (w, h))
        mask = (np.abs(crop.astype(np.int16) - color).max(axis=2) < 38) & vicinity
        if (mask & alpha).sum() < alpha.sum() * 0.55 or mask.sum() > alpha.sum() * 1.6:
            continue
        mask = cv.morphologyEx(mask.astype(np.uint8), cv.MORPH_OPEN, np.ones((3, 3), np.uint8))
        # Avoid recording codec flicker or simple translation as a new texture.
        if np.count_nonzero(mask != last) < alpha.sum() * 0.13:
            continue
        at = round((time - track[0][0]) / (track[-1][0] - track[0][0]), 4)
        if not 0 < at < 1 or (changes and at - changes[-1]["at"] < 0.09):
            continue
        fg = np.zeros_like(rgba)
        fg[mask > 0, :3] = color
        fg[:, :, 3] = mask * 255
        changes.append(dict(at=at, **encode(fg)))
        last = mask
        if len(changes) == 3:
            break
    return changes


def scene_stats(rows, lo, hi, kind):
    # Use robust temporal medians so short flashes do not dictate the grade.
    values = np.median(rows, axis=0)
    return dict(
        start=lo,
        end=hi,
        kind=kind,
        light=round(float(values[0]), 2),
        contrast=round(float(values[1]), 2),
        saturation=round(float(values[2]), 2),
        black=round(float(values[3]), 2),
        white=round(float(values[4]), 2),
        rgb=[round(float(x), 2) for x in values[5:8]],
    )


def section(report, samples, kinds):
    """Associate caption, scene and observed edit decisions within two-second slots."""
    start, end = report["interval"]
    slots = {row["slot"]: row for row in report.get("slots", [])}
    out = []
    for i in range(len(report["shots"])):
        row = slots.get(i, {})
        entry = {}
        if row.get("fontCandidates"):
            entry["fonts"] = row["fontCandidates"]
        if row.get("animation"):
            entry["animation"] = row["animation"]
        spoken = row.get("phrasing", {})
        if spoken:
            entry["caption"] = spoken.copy()
        matches = [m[0] for m in row.get("matches", []) if m[1] >= 0.65]
        if len(matches) >= 2:
            times = row["times"]
            dt = median(np.diff(times)) if len(times) > 1 else 0
            entry["timing"] = [matches[0], min(end, float(matches[-1] + dt))]
        labels = [k for k in kinds.get(i, []) if k]
        kind = spoken.get("kind") or (Counter(labels).most_common(1)[0][0] if labels else "")
        if samples.get(i):
            lo = start + i * 2
            hi = min(end, lo + 2)
            # Split a two-second slot at strong cuts, with a dwell to avoid flash frames.
            group = []
            entry["segments"] = []
            for t, change, values in samples[i]:
                if group and change > 32 and lo + 0.25 < t < hi - 0.25:
                    entry["segments"].append(scene_stats(group, lo, t, kind))
                    group = []
                    lo = t
                group.append(values)
            entry["segments"].append(scene_stats(group, lo, hi, kind))
        out.append(entry)
    return out


def export(records, selected, cues):
    """Bounded aggregate. Store no transcript or paths. Keep decal indices stable."""
    base = records[0]["interval"][0]
    duration = records[-1]["interval"][1] - base
    if duration <= 0:
        return {}
    fonts, rules = defaultdict(list), defaultdict(list)
    captions, times, scenes, animations = [], [], [], []
    chosen = {slot: i for i, slot in enumerate(selected)}
    offset = 0
    for rec in records:
        for slot, item in enumerate(rec.get("signals", {}).get("observations", [])):
            for name, score in item.get("fonts", []):
                fonts[name].append(score)
            if item.get("caption"):
                captions.append(item["caption"])
            if "timing" in item:
                times.append(item["timing"])
            for segment in item.get("segments", []):
                scene = segment.copy()
                scene["at"] = round((scene.pop("start") - base) / duration, 6)
                scene["end"] = round((scene["end"] - base) / duration, 6)
                scenes.append(scene)
            if item.get("segments") and item["segments"][0]["kind"]:
                rules[item["segments"][0]["kind"]].append(rec["shots"][slot])
            index = chosen.get(slot + offset)
            if (
                index is not None
                and item.get("animation")
                and cues[index].get("decals")
                and not cues[index].get("window")
            ):
                animations.append(dict(shot=index, layer=0, frames=item["animation"]))
        offset += len(rec["shots"])
    result = {}
    if scenes:
        # Aggregate contiguous intervals; no holes when a long video is downsampled.
        groups = []
        n = min(40, len(scenes))
        for j in range(n):
            group = scenes[j * len(scenes) // n : (j + 1) * len(scenes) // n]
            sample = group[len(group) // 2].copy()
            if len(group) > 1:
                # Preserve the grade of the group, not the brightness of a single flash.
                cols = ["light", "contrast", "saturation", "black", "white"]
                for field in cols:
                    sample[field] = round(median(s[field] for s in group), 2)
                sample["rgb"] = [round(median(s["rgb"][i] for s in group), 2) for i in range(3)]
                labeled = [s["kind"] for s in group if s.get("kind")]
                sample["kind"] = Counter(labeled).most_common(1)[0][0] if labeled else ""
            sample.update(at=group[0]["at"], end=group[-1]["end"])
            groups.append(sample)
        result["scenes"] = groups
    if fonts:
        def font_rank(name):
            scores = fonts[name]
            return mean(scores) * (1.0 - 0.15 / math.sqrt(len(scores)))

        ranked = sorted(fonts, key=font_rank, reverse=True)
        result["fonts"] = [
            dict(name=name, score=round(mean(fonts[name]), 4)) for name in ranked[:5]
        ]
    style = {}
    if captions:
        for k in ("chars", "words", "question", "exclaim", "laugh", "polite"):
            vals = [c[k] for c in captions if k in c]
            if vals:
                style[k] = round(mean(vals), 4)
    if times:
        style["seconds"] = round(median(b - a for a, b in times), 4)
        gaps = [max(0, b[0] - a[1]) for a, b in zip(times, times[1:], strict=False)]
        if gaps:
            style["gap"] = round(median(gaps), 4)
    if style:
        result["captions"] = style
    if rules:
        learned = {}
        for kind, group in rules.items():
            learned[kind] = dict(
                count=len(group),
                zoom=round(mean(int("scale" in c) for c in group), 4),
                pop=round(mean(int(bool(c.get("pop"))) for c in group), 4),
                sticker=round(mean(int(bool(c.get("decals") or c.get("mark"))) for c in group), 4),
                scale=round(median([c["scale"] for c in group if "scale" in c] or [1]), 4),
            )
        result["rules"] = learned
    if animations:
        result["animations"] = []
        for anim in animations:
            layer = dict(shot=anim["shot"], layer=0, frames=[])
            result["animations"].append(layer)
            for frame in anim["frames"]:
                layer["frames"].append(frame)
                if len(json.dumps(result, separators=(",", ":"))) > 33000:
                    layer["frames"].pop()
                    if not layer["frames"]:
                        result["animations"].pop()
                    return result
    return result
