"""Refine a matched profile against the same clean cuts, text and music."""

import argparse
import base64
import json
import re
import subprocess
from pathlib import Path

import cv2 as cv
import numpy as np
import resvg_py

from editstyle.catalog import read_style
from editstyle.library import write_output
from editstyle.match import MARKS, near
from editstyle.reference import DEMUXERS


def local(project, name):
    path = (project / name).resolve()
    if not path.is_relative_to(project) or not path.is_file():
        raise ValueError("Only local files inside the supplied project are supported.")
    return path


def decode(path, start, options):
    fmt = {**DEMUXERS, ".wav": "wav", ".mp3": "mp3", ".m4a": "mov"}.get(path.suffix.lower())
    if not fmt or not path.is_file():
        raise ValueError("Expected a standalone local video or audio file.")
    args = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-threads",
        "2",
        "-protocol_whitelist",
        "file",
        "-f",
        fmt,
    ]
    if fmt == "mov":
        args += ["-enable_drefs", "0"]
    args += ["-ss", str(start), "-i", str(path), *options, "-"]
    return subprocess.run(args, stdout=subprocess.PIPE, timeout=45, check=True).stdout


def frames(path, start, numbers, size):
    w, h = size
    picks = "+".join(f"eq(n,{n})" for n in numbers)
    data = decode(
        path,
        start,
        [
            "-an",
            "-vf",
            f"fps=30,select='{picks}',scale={w}:{h}",
            "-frames:v",
            str(len(numbers)),
            "-fps_mode",
            "vfr",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "bgr24",
        ],
    )
    result = np.frombuffer(data, np.uint8).reshape(-1, h, w, 3)
    if len(result) != len(numbers):
        raise ValueError("Reference and clean cuts have different lengths.")
    return dict(zip(numbers, result, strict=True))


def measure(clean, ref):
    """Match the same instant in both videos, excluding moving overlays by consensus."""
    a, b = [cv.cvtColor(f, cv.COLOR_BGR2GRAY) for f in (clean, ref)]
    points = cv.goodFeaturesToTrack(a, 450, 0.01, 12)
    if points is None or len(points) < 24:
        return None
    target, ok, _ = cv.calcOpticalFlowPyrLK(a, b, points, None)
    keep = ok.ravel() == 1
    if keep.sum() < 24:
        return None
    matrix, mask = cv.estimateAffinePartial2D(points[keep], target[keep], ransacReprojThreshold=1.5)
    if matrix is None or mask.sum() < 24 or mask.mean() < 0.35:
        return None
    center = np.array([a.shape[1], a.shape[0]]) / 2
    if (
        np.linalg.norm(matrix[:, :2] @ center + matrix[:, 2] - center) > 3
        or abs(matrix[1, 0]) > 0.005
    ):
        return None
    return float(np.hypot(*matrix[0, :2]))


def sound(ref, background, start):
    def read(path):
        return np.frombuffer(
            decode(path, start, ["-t", "0.25", "-ac", "1", "-ar", "44100", "-f", "f32le"]), "<f4"
        )

    audio, music = read(ref), read(background)
    if len(audio) != len(music) or len(audio) < 8000 or np.linalg.norm(music) < 0.01:
        return None
    residual = audio - music * np.dot(audio, music) / np.dot(music, music)
    if np.linalg.norm(residual) > 0.8 * np.linalg.norm(audio):
        return None
    t = np.arange(7938) / 44100
    pop = (
        np.minimum(1, t * 300) * np.exp(-42 * t) * np.sin(2 * np.pi * (790 * t - 1600 * t * t))
    ).astype("float32")
    return float(cv.matchTemplate(residual, pop, cv.TM_CCORR_NORMED)[:45].max())


def sticker(cue, ref, library):
    name = cue.get("mark")
    if name not in MARKS:
        return
    h, w = ref.shape[:2]
    mask = near(ref, MARKS[name], 51)
    width = round(w * cue["width"])
    svg = (library / "stickers" / ("vlog-" + name) / "files/mark.svg").read_text()
    best = 0.58
    for k in range(max(8, round(0.94 * width)), round(1.07 * width) + 1):
        data = resvg_py.svg_to_bytes(svg_string=svg, width=k, skip_system_fonts=True)
        image = cv.imdecode(np.frombuffer(data, np.uint8), cv.IMREAD_COLOR)
        pattern = near(image, MARKS[name], 40)
        ph, pw = pattern.shape
        if ph > h or pw > w:
            continue
        _, value, _, (x, y) = cv.minMaxLoc(cv.matchTemplate(mask, pattern, cv.TM_CCOEFF_NORMED))
        if value > best:
            best = value
            cue.update(mx=(x + pw / 2) / w, my=(y + ph / 2) / h, width=pw / w, mh=ph / h)


def align_title(cue, job, render, clean, ref, scales, last):
    h, w = ref[0].shape[:2]
    left = round(job["box"]["x"])
    width = round(job["box"]["w"])
    if h < 60 or left < 0 or left + width > w or width < 10:
        return
    center = round(cue["center"] * h)
    height = max(12, round(cue["height"] * h))

    def pair(n):
        scale = scales[n]
        if scale is None:
            return None
        bg = cv.warpAffine(clean[n], cv.getRotationMatrix2D((w / 2, h / 2), 0, scale), (w, h))
        return [f[:, left : left + width].astype(np.float32) for f in (bg, ref[n])]

    def cost(images, layer, y):
        bg, target = images
        if y < 0 or y + len(layer) > h:
            return float("inf")
        alpha = layer[:, :, 3:4].astype(np.float32) / 255
        base = bg[y : y + len(layer)]
        diff = target[y : y + len(layer)] - base
        added = (layer[:, :, :3] - base) * alpha
        return float(np.sum(added * (added - 2 * diff)))

    images = pair(16)
    if images is None:
        return

    # Find the best vertical shift by cross-correlation of the alpha composite error.
    def fit(layer):
        bg, target = images
        size = len(layer)
        y0 = max(0, center - size // 2 - round(0.07 * h))
        y1 = min(h, center + size // 2 + round(0.07 * h))
        if y1 - y0 < size:
            return (float("inf"), 0, size)
        a = layer[:, :, 3].astype(np.float32) / 255
        t = cv.cvtColor(layer[:, :, :3], cv.COLOR_BGR2GRAY).astype(np.float32)
        b, r = [cv.cvtColor(f[y0:y1], cv.COLOR_BGR2GRAY) for f in (bg, target)]

        def corr(x, y):
            return cv.matchTemplate(x, y, cv.TM_CCORR).ravel()

        score = (
            np.sum((a * t) ** 2)
            + corr(b * b, a * a)
            + 2 * corr(b, a * t * (1 - a))
            - 2 * corr(r, a * t)
            + 2 * corr(b * (r - b), a)
        )
        # b*a*t term and the residual are included separately above.
        idx = int(np.argmin(score))
        return float(score[idx]), y0 + idx, size

    initial = render(height, 16, {})
    rough = min(
        fit(cv.resize(initial, (width, k)))
        for k in range(max(12, int(0.68 * height)), min(int(0.4 * h), int(1.38 * height)) + 1)
    )
    best, y, size = min(
        fit(render(k, 16, {}))
        for k in range(max(10, rough[2] - 5), min(int(0.4 * h), rough[2] + 5) + 1)
    )
    if best >= 0:
        return
    cue.update(center=(y + size / 2) / h, height=size / h)
    picked = {}
    for slot, n, names in [
        ("in", 4, ["none", "stamp", "rise", "wipe"]),
        ("loop", 26, ["none", "pulse", "float", "wiggle"]),
        ("out", last, ["none", "fade-out", "shrink", "lift"]),
    ]:
        images = pair(n)
        if images is None:
            continue
        options = []
        for name in names:
            layer = render(size, n, {**picked, slot: name})
            options.append((cost(images, layer, y), name))
        picked[slot] = min(options)[1]
    # A pulsing caption can be wider than the static type at the measuring frame.
    # Refit the box with its chosen animation active.
    if picked.get("loop", "none") != "none":
        images = pair(16)
        _, top, actual = min(
            fit(render(k, 16, picked))
            for k in range(max(10, size - 4), min(int(0.4 * h), size + 4) + 1)
        )
        cue.update(center=(top + actual / 2) / h, height=actual / h)
    for key in ["in", "loop", "out"]:
        cue[key] = picked.get(key, cue.get(key, "none"))


def refine(args):
    project = args.project.resolve()
    reference = args.video.resolve()
    if args.output.exists() or args.output.is_symlink():
        raise ValueError("Choose a new output file.")
    text = args.style.read_text(encoding="utf-8")
    profile = read_style(text).get("profile") or {}
    vlog = profile.get("vlog") or {}
    if not vlog.get("shots"):
        raise ValueError("Start with a matched profile containing shot cues.")
    library = args.montic / "packages/openfilm/library"
    cv.setNumThreads(2)
    with subprocess.Popen(
        ["node", args.montic / "scripts/editstyle-templates.mjs", local(project, "film.html")],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as bridge:
        try:
            meta = json.loads(bridge.stdout.readline())
            size = meta["stage"]["w"], meta["stage"]["h"]
            if not (min(size) > 0 and max(size) <= 1920):
                raise ValueError("Use an aligned preview project up to 1920 pixels per side.")
            if len(meta["jobs"]) != len(vlog["shots"]):
                raise ValueError("Shot counts differ. Align the clean timeline first.")
            for i, (job, cue) in enumerate(zip(meta["jobs"], vlog["shots"], strict=True)):
                if job["unsupported"] or not 1.3 <= job["duration"] <= 30:
                    raise ValueError(
                        "Only forward normal-speed cuts between 1.3 and 30 seconds are supported."
                    )
                last = round(job["duration"] * 30) - 5
                indices = sorted({0, 4, 11, 12, 16, 26, 34, last})
                clean = frames(local(project, job["src"]), job["trim"], indices, size)
                ref = frames(reference, job["start"], indices, size)
                scales = {n: measure(clean[n], ref[n]) for n in indices}
                if scales[0] is None or abs(scales[0] - 1) > 0.01:
                    raise ValueError(f"Unmatched clean footage at shot {i + 1}.")
                if all(scales[n] for n in (11, 12, 34)) and abs(scales[34] - 1) < 0.01:
                    peak = max(scales[11], scales[12])
                    if 1.01 < peak <= 1.18:
                        cue["scale"] = round(peak * 200) / 200
                    elif abs(peak - 1) < 0.004:
                        cue.pop("scale", None)
                if meta["music"]:
                    confidence = sound(reference, local(project, meta["music"]), job["start"])
                    if confidence is not None:
                        cue["pop"] = confidence > 0.65
                sticker(cue, ref[16], library)
                if job["box"] and cue.get("art") and not cue.get("font"):

                    def render(height, frame, motion, index=i, art=cue["art"]):
                        request = dict(
                            index=index, art=art, h=height, time=frame / 30, motion=motion
                        )
                        bridge.stdin.write(json.dumps(request) + "\n")
                        bridge.stdin.flush()
                        data = base64.b64decode(bridge.stdout.readline())
                        return cv.imdecode(np.frombuffer(data, np.uint8), cv.IMREAD_UNCHANGED)

                    align_title(cue, job, render, clean, ref, scales, last)
                print("Matched shot", i + 1, cue, flush=True)
        finally:
            bridge.stdin.close()
    if bridge.returncode:
        raise ValueError("Template renderer failed")
    vlog.update(
        zoom=any(c.get("scale") for c in vlog["shots"]),
        sfx=any(c.get("pop") for c in vlog["shots"]),
    )
    # Do not grade the same source twice.
    profile.pop("visual", None)
    block = json.dumps(profile, ensure_ascii=False, indent=2)
    output = re.sub(
        r"(```editstyle-profile\s*\n).*?(\n```)",
        lambda m: m[1] + block + m[2],
        text,
        count=1,
        flags=re.S,
    )
    output = output.replace(
        "## Evidence",
        "## Evidence\n\nRefined using aligned clean cuts and local templates. Global grading omitted to preserve the original footage.",
        1,
    )
    if read_style(output)["profile"] != profile:
        raise ValueError("Could not update profile")
    write_output(args.output, output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ["video", "project", "style", "montic", "output"]:
        parser.add_argument("--" + key, type=Path, required=True)
    args = parser.parse_args()
    try:
        refine(args)
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))
