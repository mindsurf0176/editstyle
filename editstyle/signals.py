"""Bounded measurements. Only numerical summaries leave the scratch directory."""

import json
import os
import subprocess
import sys
import wave
from pathlib import Path

import cv2 as cv
import numpy as np


def sound(path, start, duration, root):
    from editstyle.stems import separate

    rate = 16000
    args = [
        "ffmpeg",
        "-nostdin",
        "-loglevel",
        "error",
        "-protocol_whitelist",
        "file",
        "-format_whitelist",
        "mov,matroska,webm,avi,mpeg,mpegts,flv",
        "-threads",
        "2",
        "-ss",
        str(start),
        "-i",
        str(path),
        "-t",
        str(duration),
        "-map",
        "0:a:0?",
        "-ar",
        str(rate),
        "-ac",
        "2",
        "-f",
        "s16le",
        "-",
    ]
    if path is None:
        args = [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "s16le",
            "-ar",
            "24000",
            "-ac",
            "2",
            "-i",
            str(root / "mix.pcm"),
            "-ar",
            str(rate),
            "-f",
            "s16le",
            "-",
        ]
    data = subprocess.run(args, capture_output=True, timeout=150)
    if data.returncode or len(data.stdout) < rate:
        return {}
    stereo = np.frombuffer(data.stdout, "<i2").reshape(-1, 2).astype("float32") / 32768
    if np.max(np.abs(stereo)) < 0.001:
        return {}
    method = "stft"
    # Optional local Demucs CLI. Only use a configured executable and local model repo.
    binary, models = os.getenv("EDITSTYLE_DEMUCS"), os.getenv("EDITSTYLE_MODELS")
    if binary and models and Path(binary).is_file() and Path(models).is_dir():
        with wave.open(str(root / "mix.wav"), "wb") as out:
            out.setparams((2, 2, rate, 0, "NONE", ""))
            out.writeframes(data.stdout)
        run = subprocess.run(
            [
                binary,
                "--repo",
                models,
                "-n",
                "htdemucs",
                "--two-stems",
                "vocals",
                "-d",
                "cpu",
                "-j",
                "0",
                "-o",
                str(root),
                str(root / "mix.wav"),
            ],
            timeout=600,
            stdout=subprocess.DEVNULL,
        )
        backing = root / "htdemucs/mix/no_vocals.wav"
        if not run.returncode and backing.is_file():
            raw = subprocess.check_output(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-i",
                    str(backing),
                    "-ar",
                    str(rate),
                    "-ac",
                    "2",
                    "-f",
                    "s16le",
                    "-",
                ],
                timeout=60,
            )
            stereo = np.frombuffer(raw, "<i2").reshape(-1, 2).astype("float32") / 32768
            method = "demucs+stft"
    separate(stereo, rate, root)
    levels = {}
    eff_pcm = None
    for name in ("dialogue", "music", "effects"):
        with wave.open(str(root / (name + ".wav")), "rb") as f:
            samples = np.frombuffer(f.readframes(f.getnframes()), "<i2").astype("float32") / 32768
        if name == "effects":
            eff_pcm = samples
        chunks = samples[: len(samples) // 1600 * 1600].reshape(-1, 1600)
        levels[name] = np.sqrt(np.mean(chunks**2, axis=1))
    e = levels["effects"]
    hits = []
    hit_kinds = []
    for i in range(2, len(e) - 1):
        baseline = float(np.median(e[max(0, i - 6) : i]))
        if e[i] > max(0.008, 2.5 * baseline, e[i - 1], e[i + 1]):
            if not hits or i - hits[-1] >= 5:
                hits.append(i)
                kind = "pop"
                if eff_pcm is not None and len(eff_pcm) >= 1600:
                    s0 = max(0, i * 1600 - 400)
                    s1 = min(len(eff_pcm), i * 1600 + 2800)
                    seg = eff_pcm[s0:s1]
                    if len(seg) >= 256:
                        mono = seg[::2] if len(seg) >= 512 else seg
                        spec = np.abs(np.fft.rfft(mono * np.hanning(len(mono)))) + 1e-9
                        freqs = np.fft.rfftfreq(len(mono), d=1.0 / rate)
                        power = spec**2
                        total_p = float(np.sum(power))
                        if total_p > 1e-12:
                            low_ratio = float(np.sum(power[freqs < 350])) / total_p
                            centroid = float(np.sum(freqs * power)) / total_p
                            flatness = float(np.exp(np.mean(np.log(spec))) / np.mean(spec))
                            wide = (
                                i + 2 < len(e)
                                and e[i + 1] > e[i] * 0.45
                                and e[i + 2] > e[i] * 0.25
                            )
                            rising = (
                                i >= 3
                                and e[i] > e[i - 1] > e[i - 2] > e[i - 3] * 1.15
                                and e[i - 1] > e[i] * 0.35
                            )
                            ultra_short = i + 1 < len(e) and e[i + 1] < e[i] * 0.25
                            if rising and flatness > 0.20:
                                kind = "riser"
                            elif low_ratio > 0.48:
                                kind = "impact"
                            elif flatness > 0.38 or (wide and flatness > 0.24):
                                kind = "whoosh"
                            elif ultra_short and centroid > 1800.0 and flatness > 0.24:
                                kind = "click"
                            elif centroid > 1800.0 and flatness < 0.18 and i + 1 < len(e) and e[i + 1] > e[i] * 0.30:
                                kind = "ding"
                            elif centroid > 2600.0:
                                kind = "chime"
                hit_kinds.append(kind)
    info = dict(
        method=method,
        music=float(np.mean(levels["music"])),
        hits=[i * 0.05 for i in hits],
        hitKinds=hit_kinds,
    )
    # Estimate integrated LUFS loudness over active (non-silent) stereo frames.
    mono_sq = np.mean(stereo**2, axis=1)
    win_n = max(1, len(mono_sq) // 1600)
    if win_n >= 2:
        win_ms = mono_sq[: win_n * 1600].reshape(win_n, 1600).mean(axis=1)
        active_ms = win_ms[win_ms > 3.16e-6]  # > -55 dBFS gate
        if len(active_ms) >= 2:
            lufs = -0.691 + 10.0 * float(np.log10(float(np.mean(active_ms)) + 1e-12))
            info["lufs"] = round(float(np.clip(lufs, -28.0, -8.0)), 2)
    d, m = levels["dialogue"], levels["music"]
    if len(d) >= 12:
        speech_mask = d > max(0.015, float(np.median(d)) * 1.6)
        quiet_mask = d < 0.008
        if int(speech_mask.sum()) >= 6 and int(quiet_mask.sum()) >= 6:
            m_quiet = float(np.median(m[quiet_mask]))
            m_speech = float(np.median(m[speech_mask]))
            if m_quiet > 0.005 and m_speech < m_quiet * 0.92:
                info["duck"] = round(float(np.clip(m_speech / m_quiet, 0.12, 0.92)), 3)
        voiced = d > max(0.012, float(np.percentile(d, 25)) * 1.8)
        info["speechRatio"] = round(float(voiced.mean()), 4)
        idx = np.flatnonzero(voiced)
        if len(idx) >= 2:
            interior_silent = ~voiced[idx[0] : idx[-1] + 1]
            silent_idx = np.flatnonzero(interior_silent)
            if len(silent_idx):
                runs = np.split(silent_idx, np.flatnonzero(np.diff(silent_idx) > 1) + 1)
                gaps = [len(r) * 0.05 for r in runs if len(r) >= 2]
                if len(gaps) >= 2:
                    info["silenceGap"] = round(float(np.median(gaps)), 3)
    for key, arr in (("musicFadeIn", m[:20]), ("musicFadeOut", m[-20:][::-1])):
        if len(arr) >= 6:
            peak = float(np.max(arr))
            if peak > 0.015 and float(arr[0]) < 0.25 * peak:
                reached = int(np.argmax(arr >= 0.8 * peak))
                if reached >= 2 and float(np.min(np.diff(arr[: reached + 1]))) > -0.02 * peak:
                    info[key] = round(reached * 0.05, 3)
    if len(m) >= 61:
        onset = np.maximum(0.0, np.diff(m))
        if float(np.std(onset)) > 0.002:
            x = onset - float(np.mean(onset))
            denom = float(np.dot(x, x))
            if denom > 1e-9:
                corrs = {
                    lag: float(np.dot(x[:-lag], x[lag:])) / denom
                    for lag in range(6, min(21, len(x) // 2))
                }
                if corrs:
                    best_lag = max(corrs, key=corrs.get)
                    if corrs[best_lag] >= 0.25:
                        delta = 0.0
                        if (best_lag - 1) in corrs and (best_lag + 1) in corrs:
                            c0, c1, c2 = corrs[best_lag - 1], corrs[best_lag], corrs[best_lag + 1]
                            curv = c0 - 2.0 * c1 + c2
                            if abs(curv) > 1e-6:
                                delta = float(np.clip(0.5 * (c0 - c2) / curv, -0.5, 0.5))
                        bpm = 60.0 / ((best_lag + delta) * 0.05)
                        while bpm < 70.0:
                            bpm *= 2.0
                        while bpm > 160.0:
                            bpm /= 2.0
                        info["bpm"] = round(float(bpm), 1)
    return info


def measure(root, times, report, path):
    start, end = report["interval"]
    from editstyle import observations
    from editstyle.youtube import line

    kinds, samples = {}, {}

    rows, edges, faces, typography = [], [], [], []
    grays, gray_times, rgb_rows = [], [], []
    lb_samples, pb_samples, vig_samples, grain_samples, bloom_samples = [], [], [], [], []
    border_samples, curve_samples, chroma_samples = [], [], []
    lab_means, lab_stds, luma_q_samples, sh_rgb_f, mid_rgb_f, hi_rgb_f = [], [], [], [], [], []
    sky_lab_f, fol_lab_f, warm_lab_f = [], [], []
    lift_samples, warmth_samples, tint_samples = [], [], []
    shadow_rgbs, highlight_rgbs = [], []
    stroke_colors, glow_colors, gradient_pairs, highlight_colors, italic_flags, weight_samples, align_samples, font_families = [], [], [], [], [], [], [], []
    look_frames = 0
    aspect = None
    cascade = getattr(getattr(cv, "data", None), "haarcascades", "")
    detector = None
    if cascade and Path(cascade, "haarcascade_frontalface_default.xml").exists():
        detector = cv.CascadeClassifier(cascade + "haarcascade_frontalface_default.xml")
    helper = os.getenv("EDITSTYLE_SCENES")
    if getattr(sys, "frozen", False):
        helper = str(Path(sys.executable).parent / "montic-scenes")
    face_checked = False
    if helper and Path(helper).is_file():
        ids = list(range(0, len(times), max(1, len(times) // 16)))
        request = [dict(file=str(root / f"{i}.jpg"), time=0, classify=True) for i in ids]
        try:
            result = subprocess.check_output(
                [helper], input=json.dumps(request).encode(), timeout=45
            )
            for i, row in zip(ids, json.loads(result), strict=True):
                if row.get("kind"):
                    kinds.setdefault(int((times[i] - start) / 2), []).append(row["kind"])
                for top, bottom in row["faces"]:
                    faces.append([times[i] - start, top, bottom])
            face_checked = True
            detector = None
        except (OSError, subprocess.SubprocessError, ValueError):
            faces.clear()
    last = None
    for i, t in enumerate(times):
        frame = cv.imread(str(root / f"{i}.jpg"))
        if frame is None:
            continue
        if aspect is None and frame.shape[0] > 0:
            aspect = round(float(frame.shape[1] / frame.shape[0]), 4)
        small = cv.resize(frame, (96, 54), interpolation=cv.INTER_AREA)
        gray = cv.cvtColor(small, cv.COLOR_BGR2GRAY)
        grays.append(gray.astype(np.float32))
        gray_times.append(float(t))
        rgb_rows.append(small.mean(axis=(0, 1))[::-1])
        if i % max(1, len(times) // 16) == 0 and min(frame.shape[:2]) >= 64:
            fg = cv.cvtColor(frame, cv.COLOR_BGR2GRAY)
            fh, fw = fg.shape
            mid_band = fg[fh // 4 : 3 * fh // 4, :]
            if float(mid_band.mean()) > 24.0 and float(mid_band.std()) > 10.0:
                look_frames += 1
                # Detect uniform 4-sided polaroid / gallery / colored frame borders first.
                min_dim = min(fh, fw)
                fb_detected = False
                crop_y0, crop_y1, crop_x0, crop_x1 = 0, fh, 0, fw
                if min_dim >= 96:
                    edge_top = frame[0:2, fw // 6 : 5 * fw // 6].reshape(-1, 3)
                    edge_bot = frame[-2:, fw // 6 : 5 * fw // 6].reshape(-1, 3)
                    edge_lft = frame[fh // 6 : 5 * fh // 6, 0:2].reshape(-1, 3)
                    edge_rgt = frame[fh // 6 : 5 * fh // 6, -2:].reshape(-1, 3)
                    edge_all = np.concatenate([edge_top, edge_bot, edge_lft, edge_rgt], axis=0)
                    if float(edge_all.std(axis=0).max()) < 9.0:
                        b_col = np.median(edge_all, axis=0)
                        max_thick = int(min_dim * 0.12)
                        def _border_depth(strip_bgr):
                            # strip_bgr: (depth, length, 3)
                            diffs = np.max(np.abs(strip_bgr.astype(np.float32) - b_col), axis=2).mean(axis=1)
                            non_match = np.flatnonzero(diffs > 14.0)
                            return int(non_match[0]) if len(non_match) else 0
                        dt = _border_depth(frame[:max_thick, fw // 6 : 5 * fw // 6])
                        db = _border_depth(frame[-max_thick:, fw // 6 : 5 * fw // 6][::-1])
                        dl = _border_depth(frame[fh // 6 : 5 * fh // 6, :max_thick].transpose(1, 0, 2))
                        dr = _border_depth(frame[fh // 6 : 5 * fh // 6, -max_thick:][:, ::-1].transpose(1, 0, 2))
                        depths = [dt, db, dl, dr]
                        if min(depths) >= max(3, int(min_dim * 0.014)) and max(depths) - min(depths) <= max(4, int(min_dim * 0.025)):
                            interior = frame[dt : fh - db, dl : fw - dr]
                            if interior.size > 0 and float(np.linalg.norm(interior.mean(axis=(0, 1)) - b_col)) >= 22.0:
                                w_norm = float(np.median(depths)) / min_dim
                                b_hex = f"#{int(b_col[2]):02x}{int(b_col[1]):02x}{int(b_col[0]):02x}"
                                # Check if inner corner is rounded (pixels at inner corner match border color).
                                inner_h, inner_w = interior.shape[:2]
                                c_sz = max(3, min(12, int(min(inner_h, inner_w) * 0.05)))
                                c_patch = interior[:c_sz, :c_sz]
                                corner_match = float((np.max(np.abs(c_patch.astype(np.float32) - b_col), axis=2) < 16.0).mean())
                                rad = round(min(0.06, c_sz / min_dim), 4) if corner_match >= 0.22 else 0.0
                                border_samples.append((w_norm, b_hex, rad))
                                crop_y0, crop_y1, crop_x0, crop_x1 = dt, fh - db, dl, fw - dr
                                fb_detected = True
                pillarboxed = False
                if not fb_detected:
                    row_means = fg.mean(axis=1)
                    row_stds = fg.std(axis=1)
                    dark_row = (row_means < 14.0) & (row_stds < 8.0)
                    top_bar = int(np.argmin(dark_row)) if not dark_row.all() else 0
                    bot_bar = int(np.argmin(dark_row[::-1])) if not dark_row.all() else 0
                    top_f, bot_f = top_bar / fh, bot_bar / fh
                    if 0.04 <= top_f <= 0.20 and 0.04 <= bot_f <= 0.20 and abs(top_f - bot_f) <= 0.025:
                        lb_samples.append((top_f + bot_f) / 2.0)
                        crop_y0, crop_y1 = top_bar, fh - bot_bar
                    # Detect vertical pillarbox bars (e.g. 4:3 / vertical clips inside a 16:9 canvas).
                    col_means = fg[crop_y0:crop_y1, :].mean(axis=0)
                    col_stds = fg[crop_y0:crop_y1, :].std(axis=0)
                    dark_col = (col_means < 14.0) & (col_stds < 8.0)
                    left_bar = int(np.argmin(dark_col)) if not dark_col.all() else 0
                    right_bar = int(np.argmin(dark_col[::-1])) if not dark_col.all() else 0
                    left_f, right_f = left_bar / fw, right_bar / fw
                    pillarboxed = (
                        0.06 <= left_f <= 0.34
                        and 0.06 <= right_f <= 0.34
                        and abs(left_f - right_f) <= 0.04
                    )
                    if pillarboxed:
                        pb_samples.append((left_f + right_f) / 2.0)
                        crop_x0, crop_x1 = left_bar, fw - right_bar
                active = fg[crop_y0:crop_y1, crop_x0:crop_x1]
                active_bgr = frame[crop_y0:crop_y1, crop_x0:crop_x1]
                ah, aw = active.shape
                if ah >= 40 and aw >= 40:
                    ch0, ch1 = int(ah * 0.30), int(ah * 0.70)
                    cw0, cw1 = int(aw * 0.30), int(aw * 0.70)
                    center_luma = float(active[ch0:ch1, cw0:cw1].mean())
                    if not pillarboxed and center_luma >= 45.0:
                        kh, kw = max(4, int(ah * 0.15)), max(4, int(aw * 0.15))
                        corners = [
                            float(active[:kh, :kw].mean()),
                            float(active[:kh, -kw:].mean()),
                            float(active[-kh:, :kw].mean()),
                            float(active[-kh:, -kw:].mean()),
                        ]
                        falloffs = [(center_luma - c) / center_luma for c in corners]
                        vig_samples.append((min(falloffs), float(np.median(falloffs))))
                    af = active.astype(np.float32)
                    gx = cv.Sobel(af, cv.CV_32F, 1, 0, ksize=3)
                    gy = cv.Sobel(af, cv.CV_32F, 0, 1, ksize=3)
                    flat = (np.hypot(gx, gy) < 12.0) & (af > 25.0) & (af < 230.0)
                    if float(flat.mean()) >= 0.12:
                        blur3 = cv.GaussianBlur(af, (3, 3), 0)
                        grain_samples.append(float(np.median(np.abs(af[flat] - blur3[flat]))))
                    # Detect soft highlight bloom / film halation around bright specular zones.
                    hi_mask_b = (active > 218).astype(np.uint8)
                    hi_frac = float(hi_mask_b.mean())
                    if 0.008 <= hi_frac <= 0.25:
                        outer_h = cv.dilate(hi_mask_b, np.ones((11, 11), np.uint8)) > 0
                        inner_h = cv.dilate(hi_mask_b, np.ones((3, 3), np.uint8)) > 0
                        halo = outer_h & ~inner_h
                        if int(halo.sum()) >= 20:
                            halo_luma = float(active[halo].mean())
                            mid_luma = float(np.median(active))
                            halo_grad = float(np.median(np.hypot(gx[halo], gy[halo])))
                            if halo_luma > mid_luma + 30.0 and halo_grad < 28.0:
                                bloom_samples.append(float(np.clip((halo_luma - mid_luma - 22.0) / 160.0, 0.04, 0.35)))
                            else:
                                bloom_samples.append(0.0)
                    # Film matte black-lift, 5-point luminance tone curve, CIELAB perceptual stats & 3-way RGB zones.
                    p02, p05, p15, p25, p35, p50, p65, p75, p85, p95, p98 = np.percentile(active, [2, 5, 15, 25, 35, 50, 65, 75, 85, 95, 98])
                    curve_samples.append([float(p05) / 255.0, float(p25) / 255.0, float(p50) / 255.0, float(p75) / 255.0, float(p95) / 255.0])
                    luma_q_samples.append([float(v) / 255.0 for v in (p02, p15, p35, p50, p65, p85, p98)])
                    if p50 <= 185.0:
                        lift_samples.append(float(p02))
                    ab_small = cv.resize(active_bgr, (64, 36), interpolation=cv.INTER_AREA)
                    ag_small = cv.cvtColor(ab_small, cv.COLOR_BGR2GRAY)
                    lab_small = cv.cvtColor(ab_small, cv.COLOR_BGR2LAB).astype(np.float32)
                    l_ch = lab_small[:, :, 0] * (100.0 / 255.0)
                    a_ch = lab_small[:, :, 1] - 128.0
                    b_ch = lab_small[:, :, 2] - 128.0
                    lab_means.append([float(l_ch.mean()), float(a_ch.mean()), float(b_ch.mean())])
                    lab_stds.append([float(l_ch.std()), float(a_ch.std()), float(b_ch.std())])
                    # Semantic hue zones (sky/water, foliage, warm/golden) for targeted 3D LUT refinement.
                    px_total = l_ch.size
                    sky_m = (b_ch < -10.0) & (l_ch > 22.0)
                    fol_m = (a_ch < -9.0) & (l_ch > 15.0)
                    warm_m = (b_ch > 14.0) & (a_ch > -2.0) & (l_ch > 22.0)
                    if int(sky_m.sum()) >= max(24, int(px_total * 0.03)):
                        sky_lab_f.append([float(np.median(l_ch[sky_m])), float(np.median(a_ch[sky_m])), float(np.median(b_ch[sky_m]))])
                    if int(fol_m.sum()) >= max(24, int(px_total * 0.03)):
                        fol_lab_f.append([float(np.median(l_ch[fol_m])), float(np.median(a_ch[fol_m])), float(np.median(b_ch[fol_m]))])
                    if int(warm_m.sum()) >= max(24, int(px_total * 0.03)):
                        warm_lab_f.append([float(np.median(l_ch[warm_m])), float(np.median(a_ch[warm_m])), float(np.median(b_ch[warm_m]))])
                    chroma_diff = ab_small.max(axis=2).astype(np.int16) - ab_small.min(axis=2).astype(np.int16)
                    chroma_samples.append(float(np.median(chroma_diff)))
                    mean_rgb = ab_small.mean(axis=(0, 1))[::-1]
                    tot_rgb = max(30.0, float(mean_rgb.sum()))
                    warmth_samples.append(float((mean_rgb[0] - mean_rgb[2]) / tot_rgb))
                    tint_samples.append(float((mean_rgb[1] - (mean_rgb[0] + mean_rgb[2]) * 0.5) / tot_rgb))
                    sh_mask = ag_small <= max(20, p25)
                    mid_mask = (ag_small > max(20, p25)) & (ag_small < min(235, p75))
                    hi_mask = ag_small >= min(235, p75)
                    if int(sh_mask.sum()) >= 16:
                        sh_rgb_f.append(np.median(ab_small[sh_mask][:, ::-1], axis=0) / 255.0)
                    if int(mid_mask.sum()) >= 16:
                        mid_rgb_f.append(np.median(ab_small[mid_mask][:, ::-1], axis=0) / 255.0)
                    if int(hi_mask.sum()) >= 16:
                        hi_rgb_f.append(np.median(ab_small[hi_mask][:, ::-1], axis=0) / 255.0)
                    if p25 <= 95.0 and int(sh_mask.sum()) >= 24:
                        shadow_rgbs.append(np.median(ab_small[sh_mask][:, ::-1], axis=0))
                    if p75 >= 155.0 and int(hi_mask.sum()) >= 24:
                        highlight_rgbs.append(np.median(ab_small[hi_mask][:, ::-1], axis=0))
        if i % max(1, len(times) // 16) == 0 and detector is not None:
            for _x, y, _w, h in detector.detectMultiScale(
                cv.cvtColor(frame, cv.COLOR_BGR2GRAY), 1.15, 5, minSize=(24, 24)
            ):
                faces.append(
                    [round(float(t - start), 3), y / frame.shape[0], (y + h) / frame.shape[0]]
                )
        change = float(cv.absdiff(gray, last).mean()) if last is not None else 0
        if i % max(1, len(times) // 12) == 0:
            found = line(frame, with_box=True)
            if found:
                x, y, w, h, mask = found[-1]
                box = frame[y : y + h, x : x + w]
                if box.shape[:2] == mask.shape and h > 4:
                    ink = mask > 0
                    cols = np.flatnonzero(ink.any(axis=0))
                    if len(cols) >= 2:
                        interior = ~ink.any(axis=0)[cols[0] : cols[-1] + 1]
                        gaps = np.flatnonzero(interior)
                        runs = (
                            np.split(gaps, np.flatnonzero(np.diff(gaps) > 1) + 1)
                            if len(gaps)
                            else []
                        )
                        char_gaps = [len(r) for r in runs if 0 < len(r) < 0.45 * h]
                        spacing = (float(np.median(char_gaps)) / h - 0.055) if char_gaps else 0.0
                    else:
                        spacing = 0.0
                    shade = cv.cvtColor(box, cv.COLOR_BGR2GRAY) < 75
                    border = (cv.dilate(mask, np.ones((3, 3), np.uint8)) > 0) & ~ink
                    outer_ring = (cv.dilate(mask, np.ones((5, 5), np.uint8)) > 0) & ~(cv.dilate(mask, np.ones((3, 3), np.uint8)) > 0)
                    stroke_in = float(np.mean(shade[border])) if border.any() else 0.0
                    stroke_out = float(np.mean(shade[outer_ring])) if outer_ring.any() else 0.0
                    stroke = max(stroke_in, stroke_out)
                    shifted = np.zeros_like(ink)
                    if h > 2:
                        shifted[2:] = ink[:-2]
                    shadow_band = shifted & ~ink
                    shadow = float(np.mean(shade[shadow_band])) if shadow_band.any() else 0.0
                    lines = np.flatnonzero(ink.any(axis=1))
                    blank = int(np.max(np.diff(lines))) - 1 if len(lines) > 1 else 0
                    leading = (
                        1.0 + min(0.6, blank / h * 2.0)
                        if blank >= max(3, int(0.14 * h))
                        else 1.18
                    )
                    typography.append([spacing, stroke * 0.09, min(0.95, shadow), leading])
                    # Measure stroke color from outer stroke ring (avoid anti-aliased gray fringe), soft glow halo, weight, alignment, and italic.
                    if stroke * 0.09 >= 0.015 and (outer_ring.any() or border.any()):
                        ring_px = box[outer_ring] if outer_ring.any() else box[border]
                        ring_luma = 0.299 * ring_px[:, 2] + 0.587 * ring_px[:, 1] + 0.114 * ring_px[:, 0]
                        if found[1] in ("white", "yellow"):
                            # True dark outline sits in the darkest quartile of the stroke ring, not the anti-aliased gray edge.
                            cut_l = float(np.percentile(ring_luma, 25))
                            sbgr = np.median(ring_px[ring_luma <= cut_l + 1.0], axis=0)
                        else:
                            cut_l = float(np.percentile(ring_luma, 75))
                            sbgr = np.median(ring_px[ring_luma >= cut_l - 1.0], axis=0)
                        stroke_colors.append(f"{int(sbgr[2]):02x}{int(sbgr[1]):02x}{int(sbgr[0]):02x}")
                    outer_aura = (cv.dilate(mask, np.ones((9, 9), np.uint8)) > 0) & ~(cv.dilate(mask, np.ones((3, 3), np.uint8)) > 0)
                    if outer_aura.any():
                        aura_bgr = np.median(box[outer_aura], axis=0)
                        aura_hsv = cv.cvtColor(np.uint8([[aura_bgr]]), cv.COLOR_BGR2HSV)[0][0]
                        if int(aura_hsv[1]) >= 95 and int(aura_hsv[2]) >= 165:
                            glow_colors.append(f"{int(aura_bgr[2]):02x}{int(aura_bgr[1]):02x}{int(aura_bgr[0]):02x}")
                    if h >= 24 and int(ink.sum()) >= 48:
                        top_ink = box[: h // 3][ink[: h // 3]]
                        bot_ink = box[h - h // 3 :][ink[h - h // 3 :]]
                        if len(top_ink) >= 12 and len(bot_ink) >= 12:
                            t_rgb = np.median(top_ink, axis=0)[::-1]
                            b_rgb = np.median(bot_ink, axis=0)[::-1]
                            bright_tone = found[1] in ("white", "yellow")
                            dark_tone = found[1] == "dark"
                            tone_ok = (
                                (float(t_rgb.max()) >= 140.0 and float(b_rgb.max()) >= 140.0) if bright_tone
                                else (float(t_rgb.max()) <= 125.0 and float(b_rgb.max()) <= 125.0) if dark_tone
                                else True
                            )
                            if tone_ok and float(np.linalg.norm(t_rgb - b_rgb)) >= 52.0:
                                gradient_pairs.append(
                                    (
                                        f"#{int(t_rgb[0]):02x}{int(t_rgb[1]):02x}{int(t_rgb[2]):02x}",
                                        f"#{int(b_rgb[0]):02x}{int(b_rgb[1]):02x}{int(b_rgb[2]):02x}",
                                    )
                                )
                    line_x0, line_x1 = x, x + w
                    # Detect kinetic active-word highlight (accent-colored word sharing the same horizontal caption band with bright white/yellow words).
                    if found[1] in ("white", "yellow") and h >= 14 and int(ink.sum()) >= 28 and frame.shape[1] > 0:
                        primary_bgr = np.median(box[ink], axis=0)
                        primary_rgb = primary_bgr[::-1]
                        primary_hsv = cv.cvtColor(np.uint8([[primary_bgr]]), cv.COLOR_BGR2HSV)[0][0]
                        band_x0 = max(0, int(frame.shape[1] * 0.08))
                        band_x1 = min(frame.shape[1], int(frame.shape[1] * 0.92))
                        band = frame[y : y + h, band_x0:band_x1]
                        if band.size > 0:
                            bhsv = cv.cvtColor(band, cv.COLOR_BGR2HSV)
                            bgray = cv.cvtColor(band, cv.COLOR_BGR2GRAY)
                            btop = np.maximum(
                                cv.morphologyEx(bgray, cv.MORPH_TOPHAT, np.ones((7, 7), np.uint8)),
                                cv.morphologyEx(bgray, cv.MORPH_TOPHAT, np.ones((15, 15), np.uint8)),
                            )
                            brgb = band[:, :, ::-1].astype(np.float32)
                            cdiff = np.linalg.norm(brgb - primary_rgb.astype(np.float32), axis=2)
                            if int(primary_hsv[1]) < 65:
                                # Primary line is white/neutral -> look for a vibrant accent word on the same line
                                acc_mask = (bhsv[:, :, 1] >= 115) & (bhsv[:, :, 2] >= 175) & (btop >= 26) & (cdiff >= 85.0)
                                acc_n = int(acc_mask.sum())
                                if acc_n >= max(16, int(ink.sum() * 0.06)) and acc_n <= int(ink.sum() * 1.4):
                                    acc_rgb = np.median(brgb[acc_mask], axis=0)
                                    highlight_colors.append(f"#{int(acc_rgb[0]):02x}{int(acc_rgb[1]):02x}{int(acc_rgb[2]):02x}")
                                    acc_cols = np.flatnonzero(acc_mask.any(axis=0))
                                    if len(acc_cols):
                                        line_x0 = min(line_x0, band_x0 + int(acc_cols[0]))
                                        line_x1 = max(line_x1, band_x0 + int(acc_cols[-1]))
                            elif int(primary_hsv[1]) >= 105 and int(primary_hsv[2]) >= 175:
                                # Primary detected chunk is the colored accent word -> confirm white base words share the line
                                white_mask = (bhsv[:, :, 1] <= 48) & (bhsv[:, :, 2] >= 185) & (btop >= 26) & (cdiff >= 85.0)
                                if int(white_mask.sum()) >= max(24, int(ink.sum() * 0.25)):
                                    highlight_colors.append(f"#{int(primary_rgb[0]):02x}{int(primary_rgb[1]):02x}{int(primary_rgb[2]):02x}")
                                    w_cols = np.flatnonzero(white_mask.any(axis=0))
                                    if len(w_cols):
                                        line_x0 = min(line_x0, band_x0 + int(w_cols[0]))
                                        line_x1 = max(line_x1, band_x0 + int(w_cols[-1]))
                    if frame.shape[1] > 0:
                        align_samples.append(((line_x0 + line_x1) * 0.5) / frame.shape[1])
                    if h >= 10 and int(ink.sum()) >= 20:
                        dist = cv.distanceTransform(ink.astype(np.uint8), cv.DIST_L2, 3)
                        thick = float(np.median(dist[ink])) * 2.0 / h
                        w_est = 400 if thick < 0.10 else 500 if thick < 0.13 else 600 if thick < 0.17 else 700 if thick < 0.22 else 800
                        weight_samples.append(w_est)
                        # Italic slant + 5-family geometric font classification (gothic / serif / handwriting / rounded / display).
                        n_cc, labels_cc, stats_cc, _ = cv.connectedComponentsWithStats(ink.astype(np.uint8))
                        shears = []
                        glyph_bottoms, glyph_heights, glyph_solids = [], [], []
                        for ci_cc in range(1, n_cc):
                            ch_cc = stats_cc[ci_cc, cv.CC_STAT_HEIGHT]
                            cw_cc = stats_cc[ci_cc, cv.CC_STAT_WIDTH]
                            if ch_cc < max(8, h * 0.45) or cw_cc < 3:
                                continue
                            ys_cc, xs_cc = np.where(labels_cc == ci_cc)
                            y_lo, y_hi = int(ys_cc.min()), int(ys_cc.max())
                            span_cc = max(1, y_hi - y_lo)
                            glyph_bottoms.append(y_hi / h)
                            glyph_heights.append(ch_cc / h)
                            area_cc = float(stats_cc[ci_cc, cv.CC_STAT_AREA])
                            glyph_solids.append(area_cc / max(1.0, float(ch_cc * cw_cc)))
                            top_m = ys_cc <= y_lo + span_cc * 0.33
                            bot_m = ys_cc >= y_hi - span_cc * 0.33
                            if int(top_m.sum()) >= 2 and int(bot_m.sum()) >= 2:
                                shears.append(float((xs_cc[top_m].mean() - xs_cc[bot_m].mean()) / span_cc))
                        if len(shears) >= 2:
                            italic_flags.append(1.0 if float(np.median(shears)) >= 0.085 else 0.0)
                        if len(glyph_bottoms) >= 2:
                            dt_vals = dist[ink]
                            dt_top = dt_vals[dt_vals >= np.percentile(dt_vals, 55)]
                            stroke_cv = float(dt_top.std() / max(1e-3, dt_top.mean())) if len(dt_top) >= 8 else 0.0
                            base_jitter = float(np.std(glyph_bottoms))
                            h_cv = float(np.std(glyph_heights) / max(1e-3, np.mean(glyph_heights)))
                            solid_med = float(np.median(glyph_solids)) if glyph_solids else 0.3
                            # Classify into 5 canonical families for bundled open-source font mapping.
                            if thick >= 0.215 or (w_est >= 800 and solid_med >= 0.44):
                                fam = "display"
                            elif (base_jitter >= 0.055 or h_cv >= 0.16) and thick < 0.185:
                                fam = "handwriting"
                            elif stroke_cv >= 0.33 and base_jitter < 0.065:
                                fam = "serif"
                            elif 0.145 <= thick < 0.215 and stroke_cv < 0.28 and solid_med >= 0.36:
                                fam = "rounded"
                            else:
                                fam = "gothic"
                            font_families.append(fam)
        if last is not None and 8 < change < 48:
            (dx, dy), score = cv.phaseCorrelate(last.astype("float32"), gray.astype("float32"))
            if score > 0.35 and (abs(dx) >= 8.5 or abs(dy) >= 6.0):
                last_whip = next((et for et, ek in reversed(edges) if ek == "whip"), -1.0)
                if t - start - last_whip >= 0.35:
                    edges.append([t - start, "whip"])
            elif score > 0.5 and 3 < abs(dx) + abs(dy) < 10 and len(rows) > 1:
                previous = rows[-1][-1]
                if previous and dx * previous < 0:
                    edges.append([t - start, "shake"])
            drift = dx if score > 0.5 else 0
        else:
            drift = 0
        last = gray
        light = float(gray.mean())
        slot = int((t - start) / 2)
        saturation = float(cv.cvtColor(small, cv.COLOR_BGR2HSV)[:, :, 1].mean())
        samples.setdefault(slot, []).append(
            (
                t,
                change,
                [
                    light,
                    float(gray.std()),
                    saturation,
                    *np.percentile(gray, [5, 95]),
                    *small.mean(axis=(0, 1))[::-1],
                ],
            )
        )
        recent_changes = [r[4] for r in rows[-12:] if r[4] > 0]
        cut_thresh = (
            max(24.0, min(42.0, float(np.median(recent_changes)) * 3.2 + 12.0))
            if len(recent_changes) >= 4
            else 32.0
        )
        if rows and change > cut_thresh:
            warm = (small[:, :, 2] > 220) & (small[:, :, 1] > 90) & (small[:, :, 0] < 95)
            kind_edge = "burn" if warm.mean() > 0.35 else "flash" if light > 225 else "cut"
            # Detect rapid scale-in zoom-cut right before a cut boundary.
            if kind_edge == "cut" and len(grays) >= 4:
                prev2, prev1 = grays[-3], grays[-2]
                gh, gw = prev2.shape
                cy0, cy1 = int(gh * 0.06), int(gh * 0.94)
                cx0, cx1 = int(gw * 0.06), int(gw * 0.94)
                zoomed = cv.resize(prev2[cy0:cy1, cx0:cx1], (gw, gh), interpolation=cv.INTER_LINEAR)
                d_raw = float(np.mean(np.abs(prev2 - prev1)))
                d_zoom = float(np.mean(np.abs(zoomed - prev1)))
                if d_raw >= 6.0 and d_zoom < d_raw * 0.72:
                    kind_edge = "zoomCut"
            edges.append([t - start, kind_edge])
        elif (
            len(rows) > 1
            and rows[-1][3] > 50
            and cv.Laplacian(gray, cv.CV_32F).var() < 12
            and change > 10
        ):
            edges.append([t - start, "blur"])
        rows.append(
            [
                light,
                float(gray.std()),
                saturation,
                float(cv.Laplacian(gray, cv.CV_32F).var()),
                change,
                drift,
            ]
        )
    if not rows:
        raise ValueError("No readable frames")
    dissolve_durs = []
    last_dissolve_t = -1.0
    if len(grays) >= 6:
        for j in range(5, len(grays)):
            t_cur = gray_times[j] - start
            if last_dissolve_t >= 0 and t_cur - last_dissolve_t < 0.6:
                continue
            win = np.stack(grays[j - 5 : j + 1])
            delta = win[-1] - win[0]
            mean_abs = float(np.mean(np.abs(delta)))
            if mean_abs < 8.0 or min(float(win[0].std()), float(win[-1].std())) < 6.0:
                continue
            denom = float(np.sum(delta**2))
            if denom <= 1e-6:
                continue
            changes = win - win[0]
            weights = np.sum(changes * delta, axis=(1, 2)) / denom
            if (np.diff(weights) < -0.05).any() or int(((weights > 0.12) & (weights < 0.88)).sum()) < 2:
                continue
            err = float(np.mean(np.abs(changes - weights[:, None, None] * delta)))
            if err < 0.14 * mean_abs:
                span = max(0.15, gray_times[j] - gray_times[j - 5])
                frac = float(((weights > 0.04) & (weights < 0.96)).sum() + 1) / len(weights)
                dissolve_durs.append(round(span * frac, 3))
                last_dissolve_t = t_cur
    def _fade_ramp(seq, ts_seq):
        if len(seq) < 4 or float(seq[0]) >= 25.0:
            return None
        # Walk strictly along the initial rising ramp and stop at the first plateau.
        idx = 0
        flat = 0
        while idx + 1 < len(seq):
            step = float(seq[idx + 1] - seq[idx])
            if step < -4.0:
                return None
            if step <= 1.5:
                flat += 1
                if flat >= 2 or (idx >= 2 and float(seq[idx]) >= max(35.0, float(seq[0]) + 32.0)):
                    break
            else:
                flat = 0
            idx += 1
        # Backtrack trailing flat frames included before break.
        while idx > 0 and float(seq[idx] - seq[idx - 1]) <= 1.5:
            idx -= 1
        if idx >= 2 and float(seq[idx]) >= max(35.0, float(seq[0]) + 32.0):
            return round(max(0.05, abs(float(ts_seq[idx] - ts_seq[0]))), 3)
        return None

    luma_seq = np.array([r[0] for r in rows], dtype=np.float32)
    fade_in_sec = _fade_ramp(luma_seq[: min(25, len(luma_seq))], gray_times[: min(25, len(gray_times))]) if start == 0 else None
    fade_out_sec = _fade_ramp(luma_seq[-min(25, len(luma_seq)) :][::-1], gray_times[-min(25, len(gray_times)) :][::-1])
    # Detect dip-to-white and dip-to-black scene transitions (1–5 frame bright/dark bridges between distinct shots).
    dip_white = 0
    dip_black = 0
    j_dip = 1
    while j_dip < len(luma_seq) - 2:
        if float(luma_seq[j_dip]) >= 234.0 and float(luma_seq[j_dip - 1]) < 215.0:
            k_dip = j_dip
            while k_dip < len(luma_seq) - 1 and k_dip - j_dip < 5 and float(luma_seq[k_dip]) >= 230.0:
                k_dip += 1
            if k_dip < len(luma_seq) and float(luma_seq[k_dip]) < 215.0 and float(cv.absdiff(grays[j_dip - 1], grays[k_dip]).mean()) >= 12.0:
                dip_white += 1
            j_dip = k_dip + 1
            continue
        if float(luma_seq[j_dip]) <= 14.0 and float(luma_seq[j_dip - 1]) > 26.0:
            k_dip = j_dip
            while k_dip < len(luma_seq) - 1 and k_dip - j_dip < 5 and float(luma_seq[k_dip]) <= 16.0:
                k_dip += 1
            if k_dip < len(luma_seq) and float(luma_seq[k_dip]) > 26.0 and float(cv.absdiff(grays[j_dip - 1], grays[k_dip]).mean()) >= 12.0:
                dip_black += 1
            j_dip = k_dip + 1
            continue
        j_dip += 1
    audio = sound(path, start, end - start, root) if path or (root / "mix.pcm").exists() else {}
    hit_kinds = audio.get("hitKinds", [])
    for idx_h, t in enumerate(audio.get("hits", [])):
        if int(t / 2) < len(report["shots"]):
            shot_h = report["shots"][int(t / 2)]
            shot_h["pop"] = True
            if idx_h < len(hit_kinds) and "sfxKind" not in shot_h:
                shot_h["sfxKind"] = hit_kinds[idx_h]
    overlaps = 0
    for t, top, bottom in faces:
        cue = report["shots"][min(int(t / 2), len(report["shots"]) - 1)]
        if (
            cue.get("screenText")
            and top - cue["height"] / 2 < cue["center"] < bottom + cue["height"] / 2
        ):
            overlaps += 1
    rgb_med = np.median(rgb_rows, axis=0).tolist() if rgb_rows else None
    letterbox = (
        round(float(np.median(lb_samples)), 4)
        if look_frames >= 3 and len(lb_samples) >= look_frames * 0.7
        else None
    )
    pillarbox = (
        round(float(np.median(pb_samples)), 4)
        if look_frames >= 3 and len(pb_samples) >= look_frames * 0.7
        else None
    )
    frame_border = None
    if look_frames >= 3 and len(border_samples) >= look_frames * 0.65:
        from collections import Counter as _BCount
        dom_col = _BCount(b[1] for b in border_samples).most_common(1)[0][0]
        med_w = round(float(np.clip(np.median([b[0] for b in border_samples]), 0.008, 0.14)), 4)
        med_r = round(float(np.median([b[2] for b in border_samples])), 4)
        frame_border = dict(width=med_w, color=dom_col)
        if med_r >= 0.008:
            frame_border["radius"] = min(0.08, med_r)
    tone_curve = None
    if len(curve_samples) >= 3:
        med_tc = [round(float(v), 4) for v in np.median(curve_samples, axis=0)]
        # Ensure strictly non-decreasing after rounding
        for idx_tc in range(1, 5):
            if med_tc[idx_tc] < med_tc[idx_tc - 1]:
                med_tc[idx_tc] = med_tc[idx_tc - 1]
        tone_curve = med_tc
    color_stats = None
    if len(lab_means) >= 3 and len(luma_q_samples) >= 3:
        med_lq = [round(float(v), 4) for v in np.median(luma_q_samples, axis=0)]
        for idx_q in range(1, 7):
            if med_lq[idx_q] < med_lq[idx_q - 1]:
                med_lq[idx_q] = med_lq[idx_q - 1]
        med_lm = [round(float(v), 2) for v in np.median(lab_means, axis=0)]
        med_ls = [round(float(v), 2) for v in np.median(lab_stds, axis=0)]
        color_stats = dict(
            labMean=[max(0.0, min(100.0, med_lm[0])), max(-128.0, min(128.0, med_lm[1])), max(-128.0, min(128.0, med_lm[2]))],
            labStd=[max(0.0, min(65.0, med_ls[0])), max(0.0, min(100.0, med_ls[1])), max(0.0, min(100.0, med_ls[2]))],
            lumaQ=med_lq,
        )
        if sh_rgb_f:
            color_stats["shadowRgb"] = [round(max(0.0, min(1.0, float(v))), 4) for v in np.median(sh_rgb_f, axis=0)]
        if mid_rgb_f:
            color_stats["midRgb"] = [round(max(0.0, min(1.0, float(v))), 4) for v in np.median(mid_rgb_f, axis=0)]
        if hi_rgb_f:
            color_stats["highRgb"] = [round(max(0.0, min(1.0, float(v))), 4) for v in np.median(hi_rgb_f, axis=0)]
        hue_zones = {}
        for zkey, zlist in (("skyLab", sky_lab_f), ("foliageLab", fol_lab_f), ("warmLab", warm_lab_f)):
            if zlist:
                med_z = [round(float(v), 2) for v in np.median(zlist, axis=0)]
                hue_zones[zkey] = [max(0.0, min(100.0, med_z[0])), max(-128.0, min(128.0, med_z[1])), max(-128.0, min(128.0, med_z[2]))]
        if hue_zones:
            color_stats["hueZones"] = hue_zones
    vignette = None
    if len(vig_samples) >= 3:
        min_f = float(np.median([v[0] for v in vig_samples]))
        med_f = float(np.median([v[1] for v in vig_samples]))
        if min_f >= 0.10 and med_f >= 0.18:
            vignette = round(float(np.clip((med_f - 0.10) * 1.4, 0.12, 0.75)), 3)
    grain = None
    if len(grain_samples) >= 3:
        med_g = float(np.median(grain_samples))
        if med_g >= 2.4:
            grain = round(float(np.clip((med_g - 1.8) / 14.0, 0.04, 0.28)), 3)
    bloom = None
    if len(bloom_samples) >= 3:
        med_bl = float(np.median(bloom_samples))
        if med_bl >= 0.05:
            bloom = round(float(np.clip(med_bl, 0.05, 0.35)), 3)
    black_lift = None
    if len(lift_samples) >= 3:
        min_p02 = float(np.min(lift_samples))
        med_p02 = float(np.median(lift_samples))
        # A genuine matte black-lift filter raises the shadow floor consistently (never crushed to 0, not a bright skylit shot).
        if min_p02 >= 14.0 and 14.0 <= med_p02 <= 44.0:
            black_lift = round(float(np.clip((med_p02 - 12.0) / 180.0, 0.02, 0.16)), 4)
    warmth = None
    if len(warmth_samples) >= 3:
        med_w = float(np.median(warmth_samples))
        if abs(med_w) >= 0.035:
            warmth = round(float(np.clip(med_w, -0.35, 0.35)), 4)
    tint = None
    if len(tint_samples) >= 3:
        med_t = float(np.median(tint_samples))
        if abs(med_t) >= 0.03:
            tint = round(float(np.clip(med_t, -0.25, 0.25)), 4)
    def _zone_tint(rgbs_list):
        if len(rgbs_list) < 3:
            return None
        med = np.median(rgbs_list, axis=0)
        spread = float(np.max(med) - np.min(med))
        if spread < 14.0:
            return None
        return f"#{int(med[0]):02x}{int(med[1]):02x}{int(med[2]):02x}"
    shadow_tint = _zone_tint(shadow_rgbs)
    highlight_tint = _zone_tint(highlight_rgbs)
    from collections import Counter as _Counter
    stroke_color = (
        f"#{_Counter(stroke_colors).most_common(1)[0][0]}" if stroke_colors else None
    )
    glow_color = (
        f"#{_Counter(glow_colors).most_common(1)[0][0]}" if len(glow_colors) >= 2 else None
    )
    gradient_val = (
        list(_Counter(gradient_pairs).most_common(1)[0][0]) if len(gradient_pairs) >= 2 else None
    )
    word_highlight = (
        _Counter(highlight_colors).most_common(1)[0][0] if len(highlight_colors) >= 2 else None
    )
    font_weight = int(round(float(np.median(weight_samples)) / 100) * 100) if weight_samples else None
    font_family = _Counter(font_families).most_common(1)[0][0] if font_families else None
    italic_ratio = round(float(np.mean(italic_flags)), 3) if italic_flags else None
    align_val = None
    if align_samples:
        med_ax = float(np.median(align_samples))
        align_val = "left" if med_ax < 0.36 else "right" if med_ax > 0.64 else "center"
    return dict(
        observations=observations.section(report, samples, kinds),
        values=np.mean(rows, axis=0).tolist(),
        rgb=rgb_med,
        aspect=aspect,
        letterbox=letterbox,
        pillarbox=pillarbox,
        frameBorder=frame_border,
        toneCurve=tone_curve,
        colorStats=color_stats,
        activeChroma=round(float(np.median(chroma_samples)), 3) if chroma_samples else None,
        vignette=vignette,
        grain=grain,
        bloom=bloom,
        blackLift=black_lift,
        warmth=warmth,
        tint=tint,
        shadowTint=shadow_tint,
        highlightTint=highlight_tint,
        strokeColor=stroke_color,
        glowColor=glow_color,
        gradient=gradient_val,
        wordHighlight=word_highlight,
        fontWeight=font_weight,
        fontFamily=font_family,
        italic=italic_ratio,
        align=align_val,
        typography=typography,
        cuts=len(edges),
        flash=sum(k == "flash" for _, k in edges),
        shake=sum(k == "shake" for _, k in edges),
        burn=sum(k == "burn" for _, k in edges),
        blur=sum(k == "blur" for _, k in edges),
        whip=sum(k == "whip" for _, k in edges),
        zoomCut=sum(k == "zoomCut" for _, k in edges),
        dipWhite=dip_white,
        dipBlack=dip_black,
        dissolves=len(dissolve_durs),
        dissolveSec=round(float(np.median(dissolve_durs)), 3) if dissolve_durs else None,
        fadeInSec=fade_in_sec,
        fadeOutSec=fade_out_sec,
        overlaps=overlaps if detector is not None or face_checked else None,
        audio=audio,
    )


def summarize(records):
    duration = sum(r["interval"][1] - r["interval"][0] for r in records)
    metrics = [r["signals"] for r in records]
    light, contrast, sat, _, motion, _ = np.average(
        [m["values"] for m in metrics], weights=[r["frames"] for r in records], axis=0
    )
    shots = [s for r in records for s in r["shots"]]
    text = [s for s in shots if s.get("screenText")]
    result = dict(
        light=light,
        contrast=contrast,
        saturation=sat,
        motion=motion,
        cuts=sum(m["cuts"] for m in metrics) * 60 / duration,
        accents=sum(bool(s.get("scale") or s.get("decals") or s.get("mark")) for s in shots)
        * 60
        / duration,
        flash=sum(m["flash"] for m in metrics),
        shake=sum(m["shake"] for m in metrics),
        burn=sum(m["burn"] for m in metrics),
        blur=sum(m["blur"] for m in metrics),
        whip=sum(m.get("whip", 0) for m in metrics),
        zoomCut=sum(m.get("zoomCut", 0) for m in metrics),
        dipWhite=sum(m.get("dipWhite", 0) for m in metrics),
        dipBlack=sum(m.get("dipBlack", 0) for m in metrics),
        dissolves=sum(m.get("dissolves", 0) for m in metrics),
        frames=sum(r["frames"] for r in records),
        duration=duration,
    )
    rgbs = [m["rgb"] for m in metrics if m.get("rgb")]
    if rgbs:
        r_m, g_m, b_m = np.median(rgbs, axis=0)
        result.update(rMean=r_m, gMean=g_m, bMean=b_m)
    aspects = [m["aspect"] for m in metrics if m.get("aspect")]
    if aspects:
        result["aspect"] = float(np.median(aspects))
    d_secs = [m["dissolveSec"] for m in metrics if m.get("dissolveSec")]
    if d_secs:
        result["dissolveSec"] = float(np.median(d_secs))
    if metrics[0].get("fadeInSec"):
        result["fadeInSec"] = float(metrics[0]["fadeInSec"])
    if metrics[-1].get("fadeOutSec"):
        result["fadeOutSec"] = float(metrics[-1]["fadeOutSec"])
    for key in ("letterbox", "pillarbox", "vignette", "grain", "bloom", "blackLift", "warmth", "tint", "activeChroma"):
        vals = [m[key] for m in metrics if m.get(key) is not None]
        if vals and len(vals) >= len(metrics) * 0.5:
            result[key] = float(np.median(vals))
    italics = [m["italic"] for m in metrics if m.get("italic") is not None]
    if italics:
        result["italic"] = float(np.mean(italics))
    weights = [m["fontWeight"] for m in metrics if m.get("fontWeight") is not None]
    if weights:
        result["fontWeight"] = float(round(float(np.median(weights)) / 100) * 100)
    styles = [s for m in metrics for s in m.get("typography", [])]
    if styles:
        result.update(
            zip(("spacing", "stroke", "shadow", "leading"), np.median(styles, axis=0), strict=True)
        )
    if all(m["overlaps"] is not None for m in metrics):
        result["faceRisk"] = sum(m["overlaps"] for m in metrics)
    tracks = [
        np.array(layer["trace"])
        for shot in shots
        for layer in [shot, *shot.get("decals", [])]
        if layer.get("trace")
    ]
    if tracks:
        for i in range(8):
            for j, axis in enumerate("xyz", 1):
                result[f"curve{axis}{i}"] = np.median(
                    [np.interp(i / 7, t[:, 0], t[:, j]) for t in tracks]
                )
    if text:
        result.update(
            height=np.median([s["height"] for s in text]),
            center=np.median([s["center"] for s in text]),
            fonts=sum("font" in s for s in text) / len(text),
        )
    audio = [m["audio"] for m in metrics if m["audio"]]
    if audio:
        result["music"] = np.mean([a["music"] for a in audio])
        result["hits"] = sum(len(a["hits"]) for a in audio) * 60 / duration
        result["ai"] = int(all(a["method"] == "demucs+stft" for a in audio))
        ducks = [a["duck"] for a in audio if "duck" in a]
        if ducks:
            result["duck"] = float(np.median(ducks))
        ratios = [a["speechRatio"] for a in audio if "speechRatio" in a]
        if ratios:
            result["speechRatio"] = float(np.mean(ratios))
        gaps = [a["silenceGap"] for a in audio if "silenceGap" in a]
        if gaps:
            result["silenceGap"] = float(np.median(gaps))
        if "musicFadeIn" in audio[0]:
            result["musicFadeIn"] = float(audio[0]["musicFadeIn"])
        if "musicFadeOut" in audio[-1]:
            result["musicFadeOut"] = float(audio[-1]["musicFadeOut"])
        bpms = [a["bpm"] for a in audio if "bpm" in a]
        if bpms:
            result["bpm"] = float(np.median(bpms))
        lufses = [a["lufs"] for a in audio if "lufs" in a]
        if lufses:
            result["lufs"] = float(np.median(lufses))
    return {k: round(float(v), 5) for k, v in result.items()}


def refine(path, report, root):
    """Decode active overlay windows again without the 10fps sampling filter."""
    from editstyle.inspection import track_title
    from editstyle.precision import trajectory

    for row in report["slots"]:
        slot = row["slot"]
        cue = report["shots"][slot]
        layers = [(c, c["box"]) for c in cue.get("decals", []) if c.get("trace")]
        if row.get("bounds") and cue.get("screenText"):
            layers.append((cue, row["bounds"]))
        if not layers:
            continue
        start = report["interval"][0] + slot * 2
        span = min(2, report["interval"][1] - start)
        args = [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            "mov,matroska,webm,avi,mpeg,mpegts,flv",
            "-threads",
            "2",
            "-ss",
            str(start),
            "-i",
            str(path),
            "-t",
            str(span),
            "-an",
            "-fps_mode",
            "vfr",
            "-frames:v",
            "180",
            "-filter_threads",
            "1",
            "-vf",
            "scale=640:640:force_original_aspect_ratio=decrease,setpts=N",
            "-threads",
            "1",
            str(root / "fine-%d.jpg"),
        ]
        subprocess.run(args, check=True, timeout=90)
        files = list(root.glob("fine-*.jpg"))
        frames = [cv.imread(str(root / f"fine-{i + 1}.jpg")) for i in range(len(files))]
        for p in files:
            p.unlink()
        if len(frames) <= len(row["times"]) or len(frames) >= 180:
            continue
        times = np.linspace(0, span, len(frames)).tolist()
        for layer, bounds in layers:
            matches, _ = track_title(frames, times, bounds, reference=len(times) // 2)
            trace = trajectory(matches, times)
            if trace:
                layer["trace"] = trace
                if layer is cue:
                    cue.update({"in": "none", "loop": "none", "out": "none"})


def checkpoint(path, record):
    import tempfile

    text = json.dumps(record, allow_nan=False, separators=(",", ":"))
    cap = max(16, min(512, int(os.getenv("EDITSTYLE_CACHE_MB", "128")))) * 1048576
    if sum(p.stat().st_size for p in path.parent.glob("part-*.json")) + len(text) > cap:
        return
    with tempfile.NamedTemporaryFile(
        dir=path.parent, prefix="part-", suffix=".tmp", delete=False, mode="w"
    ) as tmp:
        tmp.write(text)
    Path(tmp.name).replace(path)
