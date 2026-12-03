"""ffmpeg/ffprobe wrappers: probe a video, encode HLS renditions and grab a poster frame.

Commands are built as argument lists (never through a shell) and the inputs are files the
worker downloaded itself, so nothing user-controlled reaches a command line except the
media bytes, which ffmpeg parses anyway.
"""

import asyncio
import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.core.config import get_settings

logger = logging.getLogger(__name__)

# (height, video bits/s, audio bits/s). Renditions above the source height are skipped.
LADDER: tuple[tuple[int, int, int], ...] = (
    (360, 800_000, 96_000),
    (720, 2_800_000, 128_000),
    (1080, 5_000_000, 128_000),
)


class TranscodeError(Exception):
    """ffmpeg/ffprobe failed or the file is not a usable video."""


@dataclass(frozen=True)
class Probe:
    duration: float
    width: int
    height: int


@dataclass(frozen=True)
class Rendition:
    name: str
    width: int
    height: int
    video_bitrate: int
    audio_bitrate: int

    @property
    def bandwidth(self) -> int:
        # Peak estimate for the master playlist: maxrate is 1.07x the target video rate.
        return int(self.video_bitrate * 1.07) + self.audio_bitrate


def _even(value: float) -> int:
    return max(2, round(value / 2) * 2)


def plan_renditions(probe: Probe) -> list[Rendition]:
    """The ladder rungs the source can fill, never upscaled; at least one rendition."""
    ratio = probe.width / probe.height
    rungs = [rung for rung in LADDER if rung[0] <= probe.height]
    if not rungs:
        # Smaller than the lowest rung: one rendition at the source size.
        height = _even(probe.height)
        return [Rendition(f"{height}p", _even(height * ratio), height, 600_000, 96_000)]
    return [
        Rendition(f"{height}p", _even(height * ratio), height, video, audio)
        for height, video, audio in rungs
    ]


def master_playlist(renditions: list[dict[str, Any]], uri: str = "{name}/index.m3u8") -> str:
    """HLS master playlist; `uri` is formatted with each rendition's name."""
    lines = ["#EXTM3U", "#EXT-X-VERSION:3"]
    for r in renditions:
        lines.append(
            f"#EXT-X-STREAM-INF:BANDWIDTH={r['bandwidth']},RESOLUTION={r['width']}x{r['height']}"
        )
        lines.append(uri.format(name=r["name"]))
    return "\n".join(lines) + "\n"


async def _run(args: list[str], limit: float) -> str:
    process = await asyncio.create_subprocess_exec(
        *args,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await asyncio.wait_for(process.communicate(), limit)
    except TimeoutError as exc:
        process.kill()
        await process.wait()
        raise TranscodeError(f"{Path(args[0]).name} timed out") from exc
    if process.returncode != 0:
        tail = stderr.decode("utf-8", "replace").strip().splitlines()[-3:]
        raise TranscodeError(f"{Path(args[0]).name} failed: {' | '.join(tail)}"[:255])
    return stdout.decode("utf-8", "replace")


async def probe(source: Path) -> Probe:
    settings = get_settings()
    out = await _run(
        [
            settings.media_ffprobe_path,
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            "-select_streams",
            "v:0",
            str(source),
        ],
        limit=120,
    )
    try:
        data = json.loads(out)
        stream = data["streams"][0]
        width, height = int(stream["width"]), int(stream["height"])
        duration = float(data["format"].get("duration") or stream.get("duration") or 0)
    except (KeyError, IndexError, ValueError, TypeError) as exc:
        raise TranscodeError("No video stream found") from exc
    if width <= 0 or height <= 0 or duration <= 0:
        raise TranscodeError("No video stream found")
    # Phone videos store portrait as landscape plus a rotation; ffmpeg applies it on encode.
    rotation = 0
    for side in stream.get("side_data_list", []):
        if "rotation" in side:
            rotation = int(side["rotation"])
    rotation = rotation or int(stream.get("tags", {}).get("rotate", 0) or 0)
    if abs(rotation) % 180 == 90:
        width, height = height, width
    return Probe(duration=duration, width=width, height=height)


async def encode(source: Path, out_dir: Path, rendition: Rendition) -> None:
    """One rendition as VOD HLS: out_dir/index.m3u8 plus seg_00000.ts, ..."""
    settings = get_settings()
    seconds = settings.media_hls_segment_seconds
    await asyncio.to_thread(out_dir.mkdir, parents=True, exist_ok=True)
    video = rendition.video_bitrate
    await _run(
        [
            settings.media_ffmpeg_path,
            "-hide_banner",
            "-nostdin",
            "-y",
            "-i",
            str(source),
            "-map",
            "0:v:0",
            "-map",
            "0:a:0?",  # audio is optional
            "-vf",
            f"scale={rendition.width}:{rendition.height}:force_original_aspect_ratio=decrease,"
            "pad=ceil(iw/2)*2:ceil(ih/2)*2",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-profile:v",
            "main",
            "-pix_fmt",
            "yuv420p",
            "-b:v",
            str(video),
            "-maxrate",
            str(int(video * 1.07)),
            "-bufsize",
            str(video * 2),
            # Keyframes on segment boundaries so every segment starts cleanly.
            "-force_key_frames",
            f"expr:gte(t,n_forced*{seconds})",
            "-sc_threshold",
            "0",
            "-c:a",
            "aac",
            "-b:a",
            str(rendition.audio_bitrate),
            "-ac",
            "2",
            "-f",
            "hls",
            "-hls_time",
            str(seconds),
            "-hls_playlist_type",
            "vod",
            "-hls_segment_filename",
            str(out_dir / "seg_%05d.ts"),
            str(out_dir / "index.m3u8"),
        ],
        limit=settings.media_transcode_timeout_seconds,
    )


async def poster(source: Path, target: Path, duration: float) -> None:
    """A JPEG frame from early in the video (10% in, at most 5 seconds)."""
    settings = get_settings()
    at = min(duration * 0.1, 5.0)
    await _run(
        [
            settings.media_ffmpeg_path,
            "-hide_banner",
            "-nostdin",
            "-y",
            "-ss",
            f"{at:.2f}",
            "-i",
            str(source),
            "-frames:v",
            "1",
            "-vf",
            "scale='min(1280,iw)':-2",
            "-q:v",
            "3",
            str(target),
        ],
        limit=300,
    )
