"""Turn a local movie or public player link into a reusable, self-contained style."""

import ipaddress
import json
import math
import os
import re
import shutil
import socket
import subprocess
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from editstyle import longform, youtube
from editstyle.library import StyleLibrary, style_title

_SUPPORTED_VIDEO_HOSTS = frozenset(
    {
        "youtu.be",
        "youtube.com",
        "www.youtube.com",
        "m.youtube.com",
        "music.youtube.com",
        "instagram.com",
        "www.instagram.com",
        "tiktok.com",
        "www.tiktok.com",
        "m.tiktok.com",
        "vm.tiktok.com",
        "vt.tiktok.com",
        "vimeo.com",
        "www.vimeo.com",
        "player.vimeo.com",
        "x.com",
        "www.x.com",
        "twitter.com",
        "www.twitter.com",
        "mobile.twitter.com",
        "bilibili.com",
        "www.bilibili.com",
        "m.bilibili.com",
        "b23.tv",
        "tv.naver.com",
        "m.tv.naver.com",
        "chzzk.naver.com",
        "dailymotion.com",
        "www.dailymotion.com",
        "dai.ly",
        "twitch.tv",
        "www.twitch.tv",
        "clips.twitch.tv",
        "reddit.com",
        "www.reddit.com",
        "v.redd.it",
        "threads.net",
        "www.threads.net",
        "threads.com",
        "www.threads.com",
        "facebook.com",
        "www.facebook.com",
        "fb.watch",
        "pinterest.com",
        "www.pinterest.com",
        "pin.it",
    }
)
_DIRECT_VIDEO_EXT = re.compile(r"\.(?:mp4|mov|m4v|webm|mkv)$", re.IGNORECASE)
_BLOCKED_HOST_SUFFIX = re.compile(
    r"\.(?:local|internal|localhost|arpa|example|example\.com|example\.org|example\.net|test|invalid)$",
    re.IGNORECASE,
)
_MAX_REMOTE_BYTES = 250 * 1024 * 1024


def _is_ip_literal(host: str) -> bool:
    try:
        ipaddress.ip_address(host.strip("[]"))
        return True
    except ValueError:
        return False


def _verify_public_host(host: str) -> None:
    if not host or host == "localhost" or _is_ip_literal(host) or _BLOCKED_HOST_SUFFIX.search(host):
        raise ValueError("Refused non-public host.")
    try:
        infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ValueError("Could not resolve public host.") from exc
    if not infos:
        raise ValueError("Could not resolve public host.")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise ValueError("Refused private or non-routable IP address.")


def parse_public_url(value: str):
    """Validate and classify a public HTTPS video URL into (kind, url, label, youtube_key)."""
    if not isinstance(value, str) or len(value) < 10 or len(value) > 2048:
        raise ValueError("Expected a public HTTPS video link.")
    parsed = urlsplit(value.strip())
    if parsed.scheme != "https" or parsed.username or parsed.password:
        raise ValueError("Expected a public HTTPS video link.")
    if parsed.port not in (None, 443):
        raise ValueError("Expected a standard HTTPS video link.")
    host = (parsed.hostname or "").lower().rstrip(".")
    if not host or host == "localhost" or _is_ip_literal(host):
        raise ValueError("Expected a public video host.")
    if host in {"youtu.be", "youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}:
        # Normalize music.youtube.com -> www.youtube.com for video_id
        yt_val = value.replace("://music.youtube.com/", "://www.youtube.com/", 1)
        key = youtube.video_id(yt_val)
        return "youtube", f"https://www.youtube.com/watch?v={key}", f"YouTube {key}", key
    if host in _SUPPORTED_VIDEO_HOSTS and len(parsed.path) > 1:
        platform = host.removeprefix("www.").removeprefix("m.").removeprefix("mobile.").split(".")[0].title()
        slug = re.sub(r"[^A-Za-z0-9_-]+", " ", parsed.path.strip("/").split("/")[-1]).strip()[:40]
        label = f"{platform} {slug}".strip() if slug else f"{platform} reference"
        return "platform", value.strip(), label[:80], None
    if _DIRECT_VIDEO_EXT.search(parsed.path) and "." in host and not _BLOCKED_HOST_SUFFIX.search(host):
        stem = Path(parsed.path).stem or "Remote video"
        label = re.sub(r"[^A-Za-z0-9가-힣 _-]+", " ", stem).strip()[:80] or "Remote video"
        return "direct", value.strip(), label, None
    raise ValueError("Unsupported reference URL. Use YouTube, Reels, TikTok, Vimeo, X, or a direct MP4 link.")


def _find_ytdlp() -> str | None:
    found = shutil.which("yt-dlp")
    if found:
        return found
    for candidate in ("/opt/homebrew/bin/yt-dlp", "/usr/local/bin/yt-dlp"):
        if Path(candidate).is_file():
            return candidate
    return None


def _download_direct(url: str, scratch: Path) -> Path:
    parsed = urlsplit(url)
    _verify_public_host((parsed.hostname or "").lower().rstrip("."))

    class _SafeRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            np = urlsplit(newurl)
            if np.scheme != "https" or np.username or np.password or np.port not in (None, 443):
                raise ValueError("Refused unsafe redirect.")
            _verify_public_host((np.hostname or "").lower().rstrip("."))
            return super().redirect_request(req, fp, code, msg, headers, newurl)

    opener = urllib.request.build_opener(_SafeRedirect())
    req = urllib.request.Request(url, headers={"User-Agent": "EditStyle/1.0"})
    ext = Path(parsed.path).suffix.lower() or ".mp4"
    dest = scratch / f"remote{ext}"
    total = 0
    try:
        with opener.open(req, timeout=90) as resp:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if ctype and not any(k in ctype for k in ("video/", "application/octet-stream", "binary/octet-stream")):
                raise ValueError("Remote URL did not return video media.")
            clen = resp.headers.get("Content-Length")
            if clen and clen.isdigit() and int(clen) > _MAX_REMOTE_BYTES:
                raise ValueError("Remote video exceeds 250 MB limit.")
            with dest.open("wb") as out:
                while True:
                    chunk = resp.read(262144)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > _MAX_REMOTE_BYTES:
                        raise ValueError("Remote video exceeds 250 MB limit.")
                    out.write(chunk)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ValueError("Could not download public video link.") from exc
    if total < 1024:
        raise ValueError("Downloaded video is empty.")
    return dest


def _download_ytdlp(url: str, scratch: Path) -> Path | None:
    binary = _find_ytdlp()
    if not binary:
        return None
    template = str(scratch / "remote.%(ext)s")
    cmd = [
        binary,
        "--no-playlist",
        "--no-cookies",
        "--no-warnings",
        "--socket-timeout",
        "20",
        "--max-filesize",
        "250M",
        "--match-filter",
        "!is_live",
        "-f",
        "bv*[height<=720][vcodec!^=av01]+ba/b[height<=720]/bv*[height<=720]+ba/b",
        "--merge-output-format",
        "mp4",
        "-o",
        template,
        "--",
        url,
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=180)
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    for cand in sorted(scratch.glob("remote.*")):
        if cand.suffix.lower() in {".mp4", ".mov", ".m4v", ".webm", ".mkv"} and cand.stat().st_size > 1024:
            return cand
    return None


def options(commands):
    cmd = commands.add_parser("learn", help=__doc__)
    cmd.add_argument("source")
    cmd.add_argument("--name")
    cmd.add_argument(
        "--player-audio",
        action="store_true",
        help="Capture public playback in real time with sound",
    )
    cmd.add_argument("--gpu", action="store_true", help="Use VideoToolbox on compatible Macs")
    cmd.add_argument("--font-dir", type=Path, help="Trusted local fonts for glyph comparison")
    cmd.add_argument(
        "--montic", type=Path, default=Path(__file__).resolve().parents[2] / "video-genex"
    )
    cmd.add_argument(
        "--stdout", action="store_true", help="Return the document for host validation"
    )


def _resume(start):
    cache = os.getenv("EDITSTYLE_CHECKPOINTS")
    return Path(cache) / f"part-{int(start)}.json" if cache else None


def _learn_intervals(duration):
    """Bound long-form reference scans to a contiguous opening span (default 90s, 0 = full) so
    multi-minute YouTube URLs finish promptly without distorting per-minute cut/overlay densities."""
    raw = (os.getenv("EDITSTYLE_MAX_LEARN_SEC") or "90").strip()
    try:
        cap = float(raw)
    except ValueError:
        cap = 90.0
    effective = min(duration, cap) if cap > 0 else duration
    return longform.intervals(0, max(1.0, effective))


def _local(path, scratch):
    # No playlist, nested URL or network access for a local reference.
    flags = [
        "-v",
        "error",
        "-protocol_whitelist",
        "file",
        "-format_whitelist",
        "mov,matroska,webm,avi,mpeg,mpegts,flv",
    ]
    probe = subprocess.run(
        [
            "ffprobe",
            *flags,
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height,duration:format=duration",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        check=True,
        timeout=45,
    )
    info = json.loads(probe.stdout)
    if not info.get("streams"):
        raise ValueError("No video stream.")
    stream = info["streams"][0]
    duration = float(stream.get("duration") or info.get("format", {}).get("duration", 0))
    if not math.isfinite(duration) or duration < 1 or stream["width"] * stream["height"] > 36000000:
        raise ValueError("Invalid video dimensions or duration.")
    for start, end in _learn_intervals(duration):
        if (saved := _resume(start)) and saved.is_file():
            yield None, start, end, []
            continue
        with tempfile.TemporaryDirectory(dir=scratch) as tmp:
            root = Path(tmp)
            subprocess.run(
                [
                    "ffmpeg",
                    "-nostdin",
                    *flags,
                    "-threads",
                    "2",
                    *(["-hwaccel", "videotoolbox"] if os.getenv("EDITSTYLE_GPU") == "1" else []),
                    "-ss",
                    str(start),
                    "-i",
                    str(path),
                    "-t",
                    str(end - start),
                    "-map",
                    "0:v:0",
                    "-an",
                    "-filter_threads",
                    "1",
                    "-vf",
                    "fps=10,scale=640:640:force_original_aspect_ratio=decrease",
                    "-threads",
                    "1",
                    "-q:v",
                    "2",
                    "-start_number",
                    "0",
                    str(root / "%d.jpg"),
                ],
                check=True,
                timeout=600,
                stderr=subprocess.DEVNULL,
            )
            times = [start + i / 10 for i in range(len(list(root.glob("*.jpg"))))]
            if not times or abs(len(times) / 10 - (end - start)) > 0.5:
                raise ValueError("Incomplete video scan.")
            yield root, start, end, times


def _precise_player(key, montic, scratch):
    sampler = montic / "scripts/editstyle-youtube.mjs"
    duration = longform.duration(sampler, key)
    if duration > 3600:
        raise ValueError("Playback limit is one hour")
    for i, (start, end) in enumerate(_learn_intervals(duration)):
        if (saved := _resume(start)) and saved.is_file():
            yield None, start, end, []
            continue
        with tempfile.TemporaryDirectory(dir=scratch) as tmp:
            root = longform.grab(sampler, key, Path(tmp), (i, (start, end)))
            meta = json.loads((root / "capture.json").read_text())
            yield root, start, end, meta["timestamps"]


def _player(key, montic, scratch):
    if os.getenv("EDITSTYLE_PLAYER_AUDIO") == "1":
        yield from _precise_player(key, montic, scratch)
        return
    sampler = montic / "scripts/editstyle-youtube.mjs"
    if not sampler.is_file():
        raise ValueError("Montic player sampler missing.")
    subprocess.run(
        ["node", sampler, key, scratch, "--continuous"],
        check=True,
        stdout=subprocess.DEVNULL,
        timeout=4200,
    )
    meta = json.loads((scratch / "frames.json").read_text())
    samples = [
        (t, scratch / f"{i}-{j}.jpg")
        for i, row in enumerate(meta["timestamps"])
        for j, t in enumerate(row)
    ]
    duration = meta["duration"]
    if (
        not samples
        or samples[0][0] > 1.5
        or duration - samples[-1][0] > 1.5
        or any(not 0 < b[0] - a[0] <= 2 for a, b in zip(samples, samples[1:], strict=False))
    ):
        raise ValueError("Incomplete player scan.")
    cursor = 0
    for start, end in _learn_intervals(duration):
        if (saved := _resume(start)) and saved.is_file():
            while cursor < len(samples) and samples[cursor][0] < end:
                samples[cursor][1].unlink()
                cursor += 1
            yield None, start, end, []
            continue
        with tempfile.TemporaryDirectory(dir=scratch) as tmp:
            root = Path(tmp)
            times = []
            while cursor < len(samples) and samples[cursor][0] < end:
                t, src = samples[cursor]
                src.rename(root / f"{len(times)}.jpg")
                times.append(t)
                cursor += 1
            if times:
                yield root, start, end, times


def _save_contact_sheet_video(video_path: Path, out_path: Path) -> bool:
    """Render a 960x540 2x2 JPEG contact sheet from 4 representative timestamps of a video."""
    try:
        probe = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=nw=1:nk=1",
                str(video_path),
            ],
            capture_output=True,
            text=True,
            timeout=8,
        )
        duration = float(probe.stdout.strip()) if probe.stdout.strip() else 12.0
        if not math.isfinite(duration) or duration <= 0.5:
            duration = 12.0
    except (OSError, subprocess.SubprocessError, ValueError):
        duration = 12.0
    fracs = (0.15, 0.40, 0.65, 0.85)
    inputs: list[str] = []
    for f in fracs:
        inputs.extend(["-ss", f"{max(0.0, round(duration * f, 2))}", "-i", str(video_path)])
    tile = "scale=480:270:force_original_aspect_ratio=decrease,pad=480:270:(ow-iw)/2:(oh-ih)/2:color=#0e0e12"
    filt = f"[0:v]{tile}[a];[1:v]{tile}[b];[2:v]{tile}[c];[3:v]{tile}[d];[a][b]hstack=inputs=2[top];[c][d]hstack=inputs=2[bot];[top][bot]vstack=inputs=2"
    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        proc = subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-y",
                "-v",
                "error",
                *inputs,
                "-filter_complex",
                filt,
                "-frames:v",
                "1",
                "-q:v",
                "4",
                str(out_path),
            ],
            capture_output=True,
            timeout=20,
        )
        return proc.returncode == 0 and out_path.is_file() and out_path.stat().st_size >= 2000
    except (OSError, subprocess.SubprocessError):
        return False


def _save_contact_sheet_frames(frame_paths: list[Path], out_path: Path) -> bool:
    """Stitch 4 sampled JPEG frame paths into a 960x540 2x2 contact sheet via OpenCV."""
    if not frame_paths:
        return False
    try:
        import cv2 as cv
        import numpy as np

        picks = [frame_paths[min(len(frame_paths) - 1, int(round(f * (len(frame_paths) - 1))))] for f in (0.15, 0.40, 0.65, 0.85)]
        tiles = []
        for p in picks:
            img = cv.imread(str(p))
            if img is None or img.size == 0:
                continue
            ih, iw = img.shape[:2]
            scale = min(480.0 / max(1, iw), 270.0 / max(1, ih))
            nw = max(1, int(round(iw * scale)))
            nh = max(1, int(round(ih * scale)))
            resized = cv.resize(img, (nw, nh), interpolation=cv.INTER_AREA)
            canvas = np.full((270, 480, 3), (18, 14, 14), dtype=np.uint8)
            ox = (480 - nw) // 2
            oy = (270 - nh) // 2
            canvas[oy : oy + nh, ox : ox + nw] = resized
            tiles.append(canvas)
        if not tiles:
            return False
        while len(tiles) < 4:
            tiles.append(tiles[-1].copy())
        top = np.hstack((tiles[0], tiles[1]))
        bot = np.hstack((tiles[2], tiles[3]))
        sheet = np.vstack((top, bot))
        out_path.parent.mkdir(parents=True, exist_ok=True)
        ok = bool(cv.imwrite(str(out_path), sheet, [int(cv.IMWRITE_JPEG_QUALITY), 88]))
        return ok and out_path.is_file() and out_path.stat().st_size >= 2000
    except Exception:
        return False


def extract(source, name, montic):
    try:
        from editstyle.precision import analyze
    except ImportError as exc:
        raise ValueError("Install editstyle[match] for reference extraction.") from exc
    url_kind = None
    clean_url = None
    key = None
    path = None
    if "://" in source:
        url_kind, clean_url, default_name, key = parse_public_url(source)
        name = name or default_name
    else:
        path = Path(source).resolve(strict=True)
        if not path.is_file():
            raise ValueError("Choose a video file.")
        name = name or path.stem[:80]
    style_title(name)
    records = []
    with tempfile.TemporaryDirectory() as tmp:
        scratch = Path(tmp)
        local_path = path
        if url_kind == "direct":
            local_path = _download_direct(clean_url, scratch)
        elif url_kind == "platform":
            local_path = _download_ytdlp(clean_url, scratch)
            if local_path is None:
                raise ValueError("Could not fetch public platform video. Ensure yt-dlp is installed or upload the file.")
        elif url_kind == "youtube" and os.getenv("EDITSTYLE_YTDLP", "1") != "0":
            local_path = _download_ytdlp(clean_url, scratch)
        sheet_env = (os.getenv("EDITSTYLE_CONTACT_SHEET") or "").strip()
        sheet_out = Path(sheet_env) if sheet_env else None
        sheet_written = False
        if sheet_out is not None and local_path is not None:
            sheet_written = _save_contact_sheet_video(local_path, sheet_out)
        sheet_samples: list[Path] = []
        chunks = _local(local_path, scratch) if local_path is not None else _player(key, montic, scratch)
        try:
            from editstyle import signals

            for root, start, end, times in chunks:
                saved = _resume(start)
                if root is None:
                    record = json.loads(saved.read_text())
                    if record["interval"] != [start, end]:
                        raise ValueError("Checkpoint mismatch")
                    records.append(record)
                    continue
                if sheet_out is not None and not sheet_written and len(sheet_samples) < 4:
                    jpgs = sorted(root.glob("*.jpg"), key=lambda p: int(p.stem) if p.stem.isdigit() else 0)
                    if jpgs:
                        pick = jpgs[len(jpgs) // 2]
                        kept = scratch / f"sheet-tile-{len(sheet_samples)}.jpg"
                        shutil.copy2(pick, kept)
                        sheet_samples.append(kept)
                dropped = (
                    json.loads((root / "capture.json").read_text())["dropped"]
                    if (root / "mix.pcm").exists()
                    else 0
                )
                meta = dict(start=start, end=end, timestamps=times, dropped=dropped)
                (root / "capture.json").write_text(json.dumps(meta))
                report = analyze(
                    root,
                    root,
                    key,
                    name,
                    montic / "packages/openfilm/library",
                    section=True,
                    font_dir=Path(os.environ["EDITSTYLE_FONTS"])
                    if os.getenv("EDITSTYLE_FONTS")
                    else None,
                    visual_only=True,
                )
                if local_path:
                    signals.refine(local_path, report, root)
                report["signals"] = signals.measure(root, times, report, local_path)
                records.append(
                    {
                        k: report[k]
                        for k in (
                            "interval",
                            "shots",
                            "frames",
                            "dropped",
                            "tail",
                            "overlays",
                            "motions",
                            "signals",
                        )
                        if k in report
                    }
                )
                if saved:
                    signals.checkpoint(saved, records[-1])
        except subprocess.SubprocessError as exc:
            raise ValueError("Could not analyze public playback or decode this video.") from exc
        finally:
            chunks.close()
        if sheet_out is not None and not sheet_written and sheet_samples:
            _save_contact_sheet_frames(sheet_samples, sheet_out)
    md, _ = longform.compile_style(
        records, key, name, 96, portable=True, source_url=(clean_url if url_kind in ("platform", "direct") else None)
    )
    return md


def run(args):
    settings = {}
    if getattr(args, "player_audio", False):
        settings["EDITSTYLE_PLAYER_AUDIO"] = "1"
    if getattr(args, "gpu", False):
        settings["EDITSTYLE_GPU"] = "1"
    if getattr(args, "font_dir", None):
        settings["EDITSTYLE_FONTS"] = str(args.font_dir.resolve(strict=True))
    old = {k: os.getenv(k) for k in settings}
    try:
        os.environ.update(settings)
        md = extract(args.source, args.name, args.montic.resolve())
    finally:
        for key, value in old.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
    if args.stdout:
        return md
    return StyleLibrary().add("ref-" + uuid4().hex[:16], md)
