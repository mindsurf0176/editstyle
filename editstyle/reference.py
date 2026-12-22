"""Generate an editor-neutral style draft from local scene-change evidence."""

from __future__ import annotations

import json
import math
import re
import subprocess
from pathlib import Path
from statistics import median

from editstyle.library import style_title, write_output

DEMUXERS = {
    ".mp4": "mov", ".mov": "mov", ".m4v": "mov",
    ".mkv": "matroska", ".webm": "matroska", ".avi": "avi",
}
SCAN_SECONDS = 120
SCENE_THRESHOLD = 0.30
DISPLAY_LIMIT = 40
TIMEOUT_SECONDS = 120
TIMESTAMP = re.compile(r"\[Parsed_showinfo_\d+ @ [^\]]+\]\s+n:\s*\d+\s+pts:\s*\S+\s+pts_time:\s*(\S+)")
SILENCE_START = re.compile(r"silence_start:\s*([0-9]+(?:\.[0-9]+)?)")
SILENCE_END = re.compile(r"silence_end:\s*([0-9]+(?:\.[0-9]+)?)")
EBUR_INTEGRATED = re.compile(r"^\s*I:\s*(-?[0-9]+(?:\.[0-9]+)?)\s+LUFS", re.MULTILINE)
EBUR_PEAK = re.compile(r"^\s*Peak:\s*(-?[0-9]+(?:\.[0-9]+)?)\s+dBFS", re.MULTILINE)


def scene_candidates(video: Path) -> list[float]:
    """Return candidate times relative to the first decoded video frame."""
    demuxer = DEMUXERS.get(video.suffix.lower())
    if demuxer is None:
        raise ValueError("Use a local MP4, MOV, M4V, MKV, WebM, or AVI video.")
    if not video.is_file():
        raise ValueError("Video file not found. Choose an existing local video.")
    # Force a standalone media format (not a playlist) and disable external MOV tracks.
    input_options = ["-enable_drefs", "0"] if demuxer == "mov" else []
    filters = (
        "setpts=PTS-STARTPTS,scale=320:-2,"
        f"select='isnan(prev_selected_t)+gt(scene,{SCENE_THRESHOLD})',showinfo"
    )
    command = [
        "ffmpeg", "-hide_banner", "-nostdin", "-nostats", "-loglevel", "info", "-xerror",
        "-protocol_whitelist", "file", "-f", demuxer, *input_options,
        "-t", str(SCAN_SECONDS), "-i", str(video.resolve()), "-map", "0:V:0",
        "-an", "-sn", "-dn", "-vf", filters, "-f", "null", "-",
    ]
    try:
        result = subprocess.run(command, capture_output=True, timeout=TIMEOUT_SECONDS, check=True)
    except FileNotFoundError as exc:
        raise ValueError("FFmpeg is required for reference drafts. Install FFmpeg and try again.") from exc
    except subprocess.TimeoutExpired as exc:
        raise ValueError("Video analysis timed out. Try a shorter or lower-resolution clip.") from exc
    except subprocess.CalledProcessError as exc:
        raise ValueError("Could not decode this video. Try a playable clip exported in a supported format.") from exc

    timestamps = TIMESTAMP.findall(result.stderr.decode("utf-8", errors="replace"))
    if not timestamps:
        raise ValueError("No video frames could be read. Choose a clip with a playable video track.")
    # The filter deliberately includes the first frame, even for a continuous shot.
    seconds = [float(value) for value in timestamps[1:]]
    return sorted({t for t in seconds if math.isfinite(t) and 0 < t < SCAN_SECONDS})


def time_label(seconds: float) -> str:
    minutes, millis = divmod(round(seconds * 1000), 60_000)
    return f"{minutes:02d}:{millis / 1000:06.3f}"


def probe_media(video: Path) -> dict | None:
    """Safely inspect container/stream metadata via ffprobe; fail-soft returns None."""
    demuxer = DEMUXERS.get(video.suffix.lower())
    if demuxer is None or not video.is_file():
        return None
    input_options = ["-enable_drefs", "0"] if demuxer == "mov" else []
    command = [
        "ffprobe", "-v", "error", "-protocol_whitelist", "file", "-f", demuxer,
        *input_options, "-show_entries", "format=duration:stream=codec_type,width,height,r_frame_rate",
        "-of", "json", "-i", str(video.resolve()),
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=15, check=True)
        data = json.loads(result.stdout or "{}")
    except (FileNotFoundError, subprocess.TimeoutExpired, subprocess.CalledProcessError, json.JSONDecodeError, OSError):
        return None
    streams = data.get("streams") if isinstance(data.get("streams"), list) else []
    video_stream = next((s for s in streams if isinstance(s, dict) and s.get("codec_type") == "video"), None)
    width = video_stream.get("width") if isinstance(video_stream, dict) else None
    height = video_stream.get("height") if isinstance(video_stream, dict) else None
    ratio = None
    if isinstance(width, int) and isinstance(height, int) and width > 0 and height > 0:
        divisor = math.gcd(width, height)
        ratio = f"{width // divisor}:{height // divisor}"
    raw_duration = data.get("format", {}).get("duration") if isinstance(data.get("format"), dict) else None
    try:
        duration = float(raw_duration) if raw_duration is not None else None
    except (TypeError, ValueError):
        duration = None
    if duration is not None and not (math.isfinite(duration) and duration > 0):
        duration = None
    return {
        "width": width if isinstance(width, int) and width > 0 else None,
        "height": height if isinstance(height, int) and height > 0 else None,
        "aspect_ratio": ratio,
        "duration": duration,
        "has_audio": any(isinstance(s, dict) and s.get("codec_type") == "audio" for s in streams),
        "has_subtitle_stream": any(isinstance(s, dict) and s.get("codec_type") == "subtitle" for s in streams),
    }


def audio_observations(video: Path, duration: float | None = None) -> dict | None:
    """Measure local silence intervals and EBU R128 loudness; fail-soft returns None."""
    demuxer = DEMUXERS.get(video.suffix.lower())
    if demuxer is None or not video.is_file():
        return None
    input_options = ["-enable_drefs", "0"] if demuxer == "mov" else []
    command = [
        "ffmpeg", "-hide_banner", "-nostdin", "-nostats", "-loglevel", "info", "-xerror",
        "-protocol_whitelist", "file", "-f", demuxer, *input_options,
        "-t", str(SCAN_SECONDS), "-i", str(video.resolve()), "-vn", "-sn", "-dn",
        "-af", "silencedetect=noise=-36dB:d=0.35,ebur128=peak=true", "-f", "null", "-",
    ]
    try:
        result = subprocess.run(command, capture_output=True, timeout=TIMEOUT_SECONDS, check=True)
    except (FileNotFoundError, subprocess.TimeoutExpired, subprocess.CalledProcessError, OSError):
        return None
    stderr = result.stderr.decode("utf-8", errors="replace")
    limit = min(duration, float(SCAN_SECONDS)) if duration and duration > 0 else float(SCAN_SECONDS)
    silences: list[tuple[float, float]] = []
    pending: float | None = None
    for line in stderr.splitlines():
        if m_start := SILENCE_START.search(line):
            pending = max(0.0, min(limit, float(m_start.group(1))))
            continue
        if m_end := SILENCE_END.search(line):
            end = max(0.0, min(limit, float(m_end.group(1))))
            start = pending if pending is not None else 0.0
            if end > start:
                silences.append((start, end))
            pending = None
    if pending is not None and limit > pending + 0.01:
        silences.append((pending, limit))
    silence_total = sum(end - start for start, end in silences)
    lufs_matches = EBUR_INTEGRATED.findall(stderr)
    peak_matches = EBUR_PEAK.findall(stderr)
    return {
        "silence_count": len(silences),
        "median_silence_sec": median(end - start for start, end in silences) if silences else None,
        "non_silent_ratio": max(0.0, min(1.0, 1.0 - silence_total / limit)) if limit > 0 else None,
        "integrated_lufs": float(lufs_matches[-1]) if lufs_matches else None,
        "true_peak_dbfs": float(peak_matches[-1]) if peak_matches else None,
    }


def vlog_profile(candidates: list[float], audio: dict | None) -> dict:
    """Map candidate density to editorial suggestions without claiming font or sound recognition."""
    gaps = [b - a for a, b in zip(candidates, candidates[1:], strict=False)]
    interval = median(gaps) if len(gaps) >= 2 else None
    mood = "diary"
    if interval is not None:
        if interval < 3.5:
            mood = "playful"
        elif interval >= 7:
            mood = "cinema"
    peak = (audio or {}).get("true_peak_dbfs")
    return {
        "version": 1, "parameterOrigin": "estimated-from-reference",
        "vlog": {
            "mood": mood, "intervalSec": round(max(3, min(18, 2 * interval)), 2) if interval else 8,
            "stickers": mood != "cinema", "zoom": True,
            "sfx": mood == "playful" and peak is not None and peak < -1,
        },
    }


def reference_draft(video: Path, name: str, *, auto_vlog: bool = False, match_library: Path | None = None, analysis_dir: Path | None = None, font_dir: Path | None = None, include_graphics=False) -> tuple[str, int]:
    title = style_title(name)
    candidates = scene_candidates(video)
    media = probe_media(video)
    audio = audio_observations(video, media.get("duration") if media else None) if media and media.get("has_audio") else None
    lines = [
        title, "", "> EDITSTYLE v1", "> Source: local reference video; machine-generated draft",
        "> Status: review required; measurements are not editing instructions", "",
        "## Rhythm", "",
        "<!-- After checking the evidence, write the pacing rules you want to reuse here. -->", "",
        "## Evidence", "",
        f"- Method: FFmpeg frame-change score above {SCENE_THRESHOLD:.2f}; first {SCAN_SECONDS}s at most.",
        f"- Detected visual-change candidates: {len(candidates)}. These are not verified cuts.",
    ]
    if len(candidates) >= 2:
        gap = median(b - a for a, b in zip(candidates, candidates[1:], strict=False))
        lines.append(f"- Median interval between consecutive candidates: {gap:.3f}s (not a target shot length).")
    if candidates:
        times = ", ".join(time_label(t) for t in candidates[:DISPLAY_LIMIT])
        lines.append(f"- Candidate times from the first video frame (MM:SS.mmm): {times}.")
        if len(candidates) > DISPLAY_LIMIT:
            lines.append(f"- Showing the first {DISPLAY_LIMIT} candidates. The count and median use all candidates.")
    else:
        lines.append("- No candidate passed the threshold. This does not establish that the video has no cuts.")
    if media is not None:
        dims = f"{media['width']}x{media['height']} ({media['aspect_ratio']})" if media.get("width") and media.get("height") else "unknown dimensions"
        dur_text = f"{media['duration']:.3f}s" if media.get("duration") is not None else "unknown duration"
        lines.append(
            f"- Media stream facts: {dims}, duration {dur_text}, "
            f"audio {'present' if media.get('has_audio') else 'absent'}, "
            f"subtitle stream {'present' if media.get('has_subtitle_stream') else 'absent'}."
        )
    if audio is not None:
        parts = [f"silence intervals: {audio['silence_count']}"]
        if audio["median_silence_sec"] is not None:
            parts.append(f"median silence: {audio['median_silence_sec']:.3f}s")
        if audio["non_silent_ratio"] is not None:
            parts.append(f"non-silent share: {audio['non_silent_ratio'] * 100:.1f}%")
        if audio["integrated_lufs"] is not None:
            parts.append(f"integrated loudness: {audio['integrated_lufs']:.1f} LUFS")
        if audio["true_peak_dbfs"] is not None:
            parts.append(f"true peak: {audio['true_peak_dbfs']:.1f} dBFS")
        lines.append(f"- Audio observations (first {SCAN_SECONDS}s at most, -36dB / 0.35s): {'; '.join(parts)}.")
    lines += [
        "- Review the candidate frames: motion and flashes can register as changes, and real cuts can be missed.",
        "- Not assessed: transition types, color grading, subtitle typography, audio mix intent, or editorial structure.",
        "- Note: Measured media and audio figures are observations only, not automatic editing instructions.",
        "",
    ]
    if match_library:
        try:
            from editstyle.match import analyze
        except ImportError as exc:
            raise ValueError(
                "Install editstyle[match] and Tesseract (kor+eng) to match a Montic library."
            ) from exc
        duration = min(SCAN_SECONDS, (media or {}).get("duration") or SCAN_SECONDS)
        try:
            shots, groups = analyze(
                video,
                match_library,
                candidates,
                duration,
                DEMUXERS[video.suffix.lower()],
                (media or {}).get("has_audio"),
                analysis_dir,
                font_dir,
                include_graphics,
            )
        except (subprocess.SubprocessError, OSError) as exc:
            raise ValueError(
                "Cannot analyze frames. Check Tesseract, the video and the Montic library folder."
            ) from exc
        if not any(shots) and not groups:
            raise ValueError("No matching Montic styles found. Try another reference clip.")
        profile = vlog_profile(candidates, audio)
        profile.update(groups)
        profile["vlog"].update(
            shots=shots,
            stickers=any("mark" in c for c in shots),
            zoom=any("scale" in c for c in shots),
            sfx=any(c.get("pop") for c in shots),
        )
        lines = [line for line in lines if not line.startswith("- Not assessed:")]
        lines += [
            f"- Sampled {len(shots)} candidate shots. Matches are estimates against bundled Montic assets.",
            (
                "- Analysis estimates motion, transitions, and color. Inspect the local report before applying. Font names require local installation. No audio files embedded."
                if analysis_dir
                else "- Only Montic pop sounds are matched. No source audio, exact font identity, original motion keyframes or transition types recovered."
            ),
            "",
            "## Profile",
            "",
            "```editstyle-profile",
            json.dumps(profile, indent=2),
            "```",
            "",
        ]
    elif auto_vlog:
        profile = vlog_profile(candidates, audio)
        lines += [
            "## Profile",
            "",
            "Montic vlog suggestions based on candidate spacing. Mood, decoration spacing and sound",
            "are editing choices. No fonts, stickers or sound recordings were extracted.",
            "",
            "```editstyle-profile",
            json.dumps(profile, indent=2),
            "```",
            "",
        ]
    return "\n".join(lines), len(candidates)


def add_reference_command(commands) -> None:
    draft = commands.add_parser(
        "draft", help="Draft a style from a local reference video (requires FFmpeg)"
    )
    mode = draft.add_mutually_exclusive_group()
    mode.add_argument("--match-library", type=Path, help="Match frames to a trusted Montic library")
    mode.add_argument(
        "--auto-vlog",
        action="store_true",
        help="Suggest a Montic vlog profile for preview and application",
    )
    draft.add_argument(
        "--analysis-dir",
        type=Path,
        help="New folder for local measurements, PNGs and separated WAVs",
    )
    draft.add_argument(
        "--font-dir", type=Path, help="Trusted local TTF/OTF candidates for title matching"
    )
    draft.add_argument(
        "--include-graphics",
        action="store_true",
        help="Embed simplified silhouettes of detected graphics in the profile",
    )
    draft.add_argument("video", type=Path)
    draft.add_argument("--name", required=True, help="Display name for the new style")
    draft.add_argument("--output", "-o", type=Path, default=Path("EDITSTYLE.md"))


def run_reference_command(args) -> dict:
    if args.output.exists() or args.output.is_symlink():
        raise ValueError(f"Output already exists: {args.output}. Choose a different output path.")
    import tempfile
    from contextlib import ExitStack

    directory = getattr(args, "analysis_dir", None)
    font_dir = getattr(args, "font_dir", None)
    graphics = getattr(args, "include_graphics", False)
    library = getattr(args, "match_library", None)
    if (font_dir or graphics) and not directory:
        raise ValueError("--font-dir and --include-graphics require --analysis-dir")
    with ExitStack() as stack:
        temp = None
        if directory:
            if not library:
                raise ValueError("--analysis-dir requires --match-library")
            if (
                directory.exists()
                or directory.is_symlink()
                or directory.resolve() in (args.output.resolve(), *args.output.resolve().parents)
            ):
                raise ValueError("Choose an unused analysis folder separate from the output.")
            directory.parent.mkdir(parents=True, exist_ok=True)
            temp = Path(stack.enter_context(tempfile.TemporaryDirectory(dir=directory.parent)))
        markdown, count = reference_draft(
            args.video,
            args.name,
            auto_vlog=getattr(args, "auto_vlog", False),
            match_library=library,
            analysis_dir=temp,
            font_dir=font_dir,
            include_graphics=graphics,
        )
        if temp:
            from editstyle.catalog import read_style

            read_style(markdown)
        write_output(args.output, markdown)
        if temp:
            temp.rename(directory)
    return {
        "path": str(args.output),
        "candidate_count": count,
        "review_required": True,
        **({"analysis": str(directory)} if directory else {}),
    }
