#!/usr/bin/env python3
"""Prepare bounded local media for a model without touching the editing project."""

import argparse
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

import storage


US_PER_SECOND = 1_000_000
MIB = 1024 * 1024
PROXY_WINDOW_US = 120 * US_PER_SECOND
CACHE_DIR = storage.CACHE_DIR
CHATCUT_HELPERS = Path(
    "/Applications/ChatCut.app/Contents/Frameworks/"
    "Electron Framework.framework/Helpers"
)
# Bump when the encoding or timestamp policy changes.
PROFILE = 2
HDR = {'arib-std-b67':'HLG', 'smpte2084':'PQ'}


def media_tool(name):
    executable = shutil.which(name)
    if executable:
        return executable
    for path in (Path("/opt/homebrew/bin") / name, Path("/usr/local/bin") / name,
                 CHATCUT_HELPERS / name):
        if path.is_file() and os.access(path, os.X_OK):
            return str(path)
    raise ValueError(f"{name} is unavailable. Install FFmpeg with ffprobe or check PATH.")


def run(command):
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode:
        detail = result.stderr.strip()[-1500:] or f"exit status {result.returncode}"
        raise ValueError(f"{Path(command[0]).name}: {detail}")
    return result.stdout


def microseconds(value):
    return int(Decimal(str(value)) * US_PER_SECOND)


def seconds(value):
    return f"{Decimal(value) / US_PER_SECOND:.6f}"


def probe(path, audio_index=None, *, require_video=True):
    raw = run([
        media_tool("ffprobe"), "-v", "error", "-show_format", "-show_streams",
        "-of", "json", str(path),
    ])
    info = json.loads(raw)
    streams = info.get("streams", [])
    videos = [
        stream for stream in streams
        if stream.get("codec_type") == "video"
        and not stream.get("disposition", {}).get("attached_pic")
    ]
    audios = [stream for stream in streams if stream.get("codec_type") == "audio"]
    if require_video and not videos:
        raise ValueError(f"No video stream: {path}")
    video = max(videos, default=None, key=lambda stream: stream.get("disposition", {}).get("default", 0))
    audio = max(
        audios, key=lambda stream: stream.get("disposition", {}).get("default", 0),
        default=None,
    )
    if audio_index is not None:
        audio = next((a for a in audios if a['index'] == audio_index), None)
        if not audio or type(audio_index) is not int:
            raise ValueError("Audio stream index not in source")
    if audio:
        audio['stream_count'] = len(audios)
    try:
        duration_us = microseconds(info["format"]["duration"])
    except (KeyError, InvalidOperation, ValueError, OverflowError):
        raise ValueError(f"No usable media duration: {path}") from None
    if duration_us <= 0:
        raise ValueError(f"No usable media duration: {path}")
    return duration_us, video, audio


def video_format(video):
    """Report stream metadata without guessing a constant cadence or an SDR default."""
    info = {k:video[k] for k in ('width','height','pix_fmt','r_frame_rate','avg_frame_rate',
            'color_primaries','color_transfer','color_space','color_range') if k in video}
    for side in video.get('side_data_list',[]):
        if 'dv_profile' in side:
            info['dolby_vision'] = dict(profile=side['dv_profile'],
                compatibility=side.get('dv_bl_signal_compatibility_id'))
        if 'rotation' in side:
            info['rotation'] = side['rotation']
    return info


@lru_cache(maxsize=4)
def hdr_filter(ffmpeg):
    # Prefer the bundled scaler's perceptual mapping. Older builds may use zimg.
    options = run([ffmpeg, '-hide_banner','-h','filter=scale'])
    if 'out_transfer' in options and 'perceptual' in options:
        return ('scale=out_color_matrix=bt709:out_primaries=bt709:out_transfer=bt709:'
                'out_range=tv:intent=perceptual,format=yuv420p')
    filters = run([ffmpeg, '-hide_banner','-filters'])
    if ' zscale ' in filters and ' tonemap ' in filters:
        return ('zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,'
                'tonemap=tonemap=mobius:desat=2,zscale=t=bt709:m=bt709:r=limited,format=yuv420p')
    raise ValueError('HDR review needs FFmpeg with perceptual scale or zscale + tonemap')


def review_scale(video, scale):
    if video.get('color_transfer') not in HDR:
        return scale
    mapping = hdr_filter(media_tool('ffmpeg'))
    if mapping.startswith('scale='):
        return scale + ':' + mapping[len('scale='):]
    return scale + ',format=yuv420p10le,' + mapping


def valid_proxy(video, proxy):
    return video.get('color_transfer') not in HDR or all(
        proxy.get(k) == 'bt709' for k in ('color_transfer','color_primaries','color_space'))


def compare_render(path, fps, frames, expect_audio):
    """Check the full render against a snapshot, without claiming mix or picture equivalence."""
    duration, video, audio = probe(path.resolve(strict=True))
    fps = Fraction(str(fps))
    actual = video.get('avg_frame_rate')
    count = video.get('nb_frames', '')
    count = int(count) if str(count).isdigit() else None
    issues = []
    if actual in (None, 'N/A', '0/0') or Fraction(actual) != fps:
        issues.append('rate_unverified_or_changed')
    if count != frames:
        issues.append('frame_count_unavailable' if count is None else 'frame_count_mismatch')
    if abs(duration * fps / US_PER_SECOND - frames) > 1:
        issues.append('duration_mismatch')
    if expect_audio and not audio:
        issues.append('missing_audio_stream')
    return dict(frames=count, expected_frames=frames, fps=actual, duration_us=duration,
                audio_streams=audio['stream_count'] if audio else 0, issues=issues)


def source_identity(path):
    status = path.stat()
    return (
        str(path), status.st_dev, status.st_ino, status.st_size,
        status.st_mtime_ns, status.st_ctime_ns,
    )


def source_range(args, duration_us):
    start = args.start_us if args.start_us is not None else 0
    end = args.end_us if args.end_us is not None else duration_us
    if not 0 <= start < end <= duration_us:
        raise ValueError(f"Expected 0 <= start-us < end-us <= {duration_us}.")
    return start, end


def windows(args, start, end):
    length = microseconds(args.window_seconds)
    overlap = microseconds(args.overlap_seconds)
    if length <= 0 or not 0 <= overlap < length:
        raise ValueError("Expected 0 <= overlap-seconds < window-seconds.")
    result = []
    while start < end:
        stop = min(start + length, end)
        result.append({"start_us": start, "end_us": stop})
        if stop == end:
            break
        start = stop - overlap
    return result


def compatible(path, video, audio):
    # The reader takes MP4 or WebM. Use common codecs and stream layout for direct input.
    suffix = path.suffix.lower()
    video_codec = video.get("codec_name")
    audio_codec = audio.get("codec_name") if audio is not None else None
    return (
        suffix == ".mp4" and video_codec == "h264" and audio_codec in (None, "aac")
    ) or (
        suffix == ".webm" and video_codec in ("vp8", "vp9", "av1")
        and audio_codec in (None, "opus", "vorbis")
    )


def encoder(executable):
    listing = run([executable, "-hide_banner", "-encoders"])
    available = {line.split()[1] for line in listing.splitlines() if line.startswith(" V")}
    if "libx264" in available:
        return "libx264"
    if "h264_videotoolbox" in available:
        return "h264_videotoolbox"
    raise ValueError("FFmpeg needs either libx264 or h264_videotoolbox.")


def encode(source, output, start, end, bitrate, video, audio):
    ffmpeg = media_tool("ffmpeg")
    codec = encoder(ffmpeg)
    # Accurate input seeking decodes from the preceding keyframe, then discards preroll.
    # Keep video cadence and preserve the audio/video relationship in the selected range.
    cmd = [
        ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error",
        "-ss", seconds(start), "-i", str(source), "-t", seconds(end - start),
        "-map", f"0:{video['index']}",
    ]
    if audio is not None:
        cmd += ["-map", f"0:{audio['index']}", "-c:a", "aac", "-b:a", "96k", "-ac", "2"]
    scale = (
        "scale=w='min(iw,if(gte(iw,ih),1280,720))':"
        "h='min(ih,if(gte(iw,ih),720,1280))':"
        "force_original_aspect_ratio=decrease:force_divisible_by=2"
    )
    cmd += ["-vf", review_scale(video,scale), "-fps_mode", "vfr", "-c:v", codec, "-pix_fmt", "yuv420p"]
    if video.get('color_transfer') in HDR:
        cmd += ['-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709','-color_range','tv']
    if codec == "libx264":
        cmd += ["-preset", "fast", "-crf", "24", "-maxrate", f"{bitrate}k",
                "-bufsize", f"{2 * bitrate}k"]
    else:
        cmd += ["-b:v", f"{bitrate}k", "-maxrate", f"{bitrate}k"]
    cmd += ["-movflags", "+faststart", str(output)]
    run(cmd)


def read_info(path, out, origin, start, end, duration, length, hit, audio):
    return {
        "input_path": str(path), "path": str(out),
        "media_id": hashlib.sha256(json.dumps([str(out), out.stat().st_ino,
            out.stat().st_size, out.stat().st_mtime_ns if out == path else None]).encode()).hexdigest(),
        "delivery": "original" if out == path else "proxy",
        "cache_hit": hit, "size_bytes": out.stat().st_size,
        "has_audio": audio is not None, "input_duration_us": duration,
        "audio_index": audio["index"] if audio else None,
        "media_duration_us": length, "input_origin_us": origin,
        "read_start_us": start - origin, "read_end_us": min(end - origin, length)
    }


def proxy_layout(root, identity, duration_us, limit, audio=None, video=None):
    if video and video.get('color_transfer') in HDR:
        identity = (*identity, 'hdr-review-709-v1')
    if audio and audio.get("stream_count", 1) > 1:
        identity = (*identity, "audio", audio["index"])
    key = hashlib.sha256(json.dumps([PROFILE, identity, limit]).encode()).hexdigest()
    # Use one file for ordinary short sources. Longer sources have stable
    # source-aligned parts. A read across a seam returns both local ranges.
    span = min(PROXY_WINDOW_US, limit * 8 * US_PER_SECOND * 85 // (100 * 1000 * 1100))
    count = (duration_us + span - 1) // span
    # Spread the work evenly to avoid an undecodable sub-frame final part.
    span = (duration_us + count - 1) // count
    outputs = [root / f"v2-{key}-{i:04d}.mp4" for i in range(count)]
    return span, outputs


def prepare(args, path, identity, start, end, duration_us, video, audio):
    limit = args.max_mib * MIB
    if limit <= 0:
        raise ValueError("Expected a positive max-mib.")
    if source_identity(path) != identity:
        raise ValueError("The source changed while reading metadata.")
    if (not args.proxy and video.get('color_transfer') not in HDR
            and identity[3] <= limit and compatible(path, video, audio)
            and (not audio or audio.get("stream_count", 1) == 1)):
        return read_info(path, path, 0, start, end, duration_us, duration_us, False, audio)
    root = args.cache_dir.expanduser().resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    span, outputs = proxy_layout(root, identity, duration_us, limit, audio, video)
    parts = []
    # Serialize local encodes, including cleanup, across simultaneous requests.
    with storage.pool_lock(root):
        if source_identity(path) != identity:
            raise ValueError("The source changed while waiting for the cache.")
        # A killed encoder may have left its private staging file behind.
        for folder in root.glob(".video-editor-*"):
            if folder.is_symlink() or not folder.is_dir() or not re.fullmatch(r"\.video-editor-[a-z0-9_]{8}",folder.name):
                continue
            scratch = folder / "part.mp4"
            if scratch.is_file() and not scratch.is_symlink():
                scratch.unlink()
            if not any(folder.iterdir()):
                folder.rmdir()
        with tempfile.TemporaryDirectory(prefix=".video-editor-", dir=root) as tmp:
            protected = set(outputs[start // span:(end - 1) // span + 1]) | {path}
            storage.reserve_space(root, protected)
            for i, out in enumerate(outputs):
                lo, hi = i * span, min(duration_us, (i + 1) * span)
                a, b = max(start, lo), min(end, hi)
                if a >= b:
                    continue
                hit = False
                if out.is_symlink():
                    raise ValueError("Unexpected symlink in proxy cache.")
                if out.is_file() and 0 < out.stat().st_size <= limit:
                    try:
                        length, proxy, sound = probe(out)
                        hit = (valid_proxy(video,proxy) and (audio is None) == (sound is None)
                               and abs(length - (hi - lo)) <= 250000 and length > a - lo)
                    except ValueError:
                        pass
                if not hit:
                    storage.reserve_space(root, protected, limit)
                    bitrate = min(1600, limit * 8 * 85 * US_PER_SECOND //
                                  (100 * 1000 * (hi - lo)) - (96 if audio else 0))
                    scratch = Path(tmp) / "part.mp4"
                    for rate in (bitrate, bitrate * 3 // 4, bitrate // 2):
                        scratch.unlink(missing_ok=True)
                        encode(path, scratch, lo, hi, rate, video, audio)
                        if 0 < scratch.stat().st_size <= limit:
                            break
                    else:
                        raise ValueError("Proxy exceeds file budget after bitrate retries.")
                    length, proxy, sound = probe(scratch)
                    if not valid_proxy(video,proxy):
                        raise ValueError('HDR review proxy is missing Rec. 709 color tags')
                    if (audio is None) != (sound is None) or abs(length - (hi - lo)) > 250000:
                        raise ValueError("Proxy duration or audio differs from source.")
                    if source_identity(path) != identity:
                        raise ValueError("The source changed during encoding.")
                    os.replace(scratch, out)
                if a < b:
                    if length <= a - lo:
                        raise ValueError("Read falls beyond last decodable proxy frame.")
                    os.utime(out, None)
                    parts.append(read_info(path, out, lo, a, b, duration_us, length, hit, audio))
        if source_identity(path) != identity:
            raise ValueError("The source changed during preparation.")
        if getattr(args, 'workspace', None):
            storage.claim(args.workspace, [Path(p['path']) for p in parts])
    if len(parts) == 1:
        return parts[0]
    return {"input_path": str(path), "input_duration_us": duration_us, "parts": parts,
            "cache_hit": all(part["cache_hit"] for part in parts)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    plan = commands.add_parser("windows", help="List candidate ranges without transcoding")
    process = commands.add_parser("prepare", help="Return a direct path or an on-demand proxy")
    for command in (plan, process):
        command.add_argument("path", type=Path, help="Local video file")
        command.add_argument("--audio-index", type=int, help="Absolute source stream index")
        command.add_argument("--start-us", type=int, help="Inclusive input position")
        command.add_argument("--end-us", type=int, help="Exclusive input position")
    plan.add_argument("--window-seconds", default="120")
    plan.add_argument("--overlap-seconds", default="2")
    process.add_argument("--max-mib", type=int, default=24)
    process.add_argument("--proxy", action="store_true", help="Force proxy generation for the source")
    target = process.add_mutually_exclusive_group()
    target.add_argument("--cache-dir", type=Path, default=CACHE_DIR)
    target.add_argument("--project")
    args = parser.parse_args()
    try:
        path = args.path.expanduser().resolve(strict=True)
        if not path.is_file():
            raise ValueError(f"Expected a local regular file: {path}")
        identity = source_identity(path)
        duration_us, video, audio = probe(path, args.audio_index)
        start, end = source_range(args, duration_us)
        if args.command == "windows":
            result = {
                "input_path": str(path), "input_duration_us": duration_us, "video": video_format(video),
                "has_audio": audio is not None, "windows": windows(args, start, end),
            }
        else:
            if args.project:
                with storage.workspace(args.project) as args.workspace:
                    result = prepare(args, path, identity, start, end, duration_us, video, audio)
            else:
                result = prepare(args, path, identity, start, end, duration_us, video, audio)
            if video.get('color_transfer') in HDR:
                result['review_color'] = dict(source=HDR[video['color_transfer']], proxy='bt709')
        print(json.dumps(result, ensure_ascii=False))
    except (OSError, ValueError, InvalidOperation, OverflowError) as error:
        print(f"media.py: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
