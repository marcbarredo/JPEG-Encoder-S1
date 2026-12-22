"""
P2: transcoding building blocks (codec converter, encoding ladder, Codec Wars).

Design (P2 exercise 4: "reuse your previous methods, don't repeat code"):

* Inheritance: `VideoEncoder` holds what every encoder shares (bitrate,
  pixel format, audio, container flags). Each codec only overrides what is
  different: the FFmpeg encoder name, the container and its speed options.
* Composition: an `EncodingLadder` is a list of `Rendition`s plus one
  `VideoEncoder`. The ladder doesn't know how to encode; it asks the
  encoder for its arguments, the same ones the converter (exercise 2) and
  Codec Wars (exercise 3) use.

All functions only BUILD FFmpeg argument lists or parse results. Running
them is done by a `runner` (the FFmpeg container in production, a fake in
the unit tests), like the rest of the project.
"""

import json
import os
import time
from dataclasses import dataclass


# ---------------------------------------------------------------------------
# Encoders (inheritance)
# ---------------------------------------------------------------------------

class VideoEncoder:
    """Base class: the parts of an FFmpeg command shared by every codec."""

    name = "base"          # name used in the API (codec=...)
    label = "Base"         # name for humans (tables, GUI)
    ffmpeg_codec = None    # FFmpeg encoder (-c:v ...)
    container = "mp4"      # file extension / muxer
    audio_codec = "aac"
    audio_bitrate_kbps = 128

    def speed_args(self):
        """Encoder-specific speed/compatibility options. Override me."""
        return []

    def video_args(self, bitrate_kbps, index=None):
        """
        Arguments to encode one video stream at a target bitrate.

        index: output stream number when one command writes several video
        streams (the ladder), so each one gets its own bitrate (-b:v:2 ...).
        """
        stream = ":v" if index is None else f":v:{index}"
        return [
            f"-c{stream}", self.ffmpeg_codec,
            f"-b{stream}", f"{bitrate_kbps}k",
            *self.speed_args(),
            # 4:2:0: the format every browser and player can decode
            "-pix_fmt", "yuv420p",
        ]

    def audio_args(self, index=None):
        stream = ":a" if index is None else f":a:{index}"
        return [f"-c{stream}", self.audio_codec,
                f"-b{stream}", f"{self.audio_bitrate_kbps}k"]

    def container_args(self):
        # MP4: put the index at the start so browsers can play while loading
        return ["-movflags", "+faststart"] if self.container == "mp4" else []

    def output_name(self, stem="out"):
        return f"{stem}.{self.container}"

    @property
    def media_type(self):
        return f"video/{self.container}"


class H264Encoder(VideoEncoder):
    """Reference codec. Used by the ladder because every browser plays it."""
    name, label, ffmpeg_codec = "h264", "H.264", "libx264"

    def speed_args(self):
        return ["-preset", "veryfast"]


class VP8Encoder(VideoEncoder):
    """Google's VP8, the original WebM codec."""
    name, label, ffmpeg_codec = "vp8", "VP8", "libvpx"
    container, audio_codec = "webm", "libopus"

    def speed_args(self):
        # deadline=good + cpu-used=4: the usual speed/quality compromise
        return ["-deadline", "good", "-cpu-used", "4"]


class VP9Encoder(VP8Encoder):
    """VP9 is VP8's successor: same container and options, plus row-mt."""
    name, label, ffmpeg_codec = "vp9", "VP9", "libvpx-vp9"

    def speed_args(self):
        # row-mt: encode several rows of the frame in parallel (much faster)
        return super().speed_args() + ["-row-mt", "1"]


class H265Encoder(VideoEncoder):
    """HEVC with x265."""
    name, label, ffmpeg_codec = "h265", "H.265", "libx265"

    def speed_args(self):
        return ["-preset", "fast",
                # hvc1 tag: needed for Safari / Apple players to accept it
                "-tag:v", "hvc1",
                "-x265-params", "log-level=error"]


class AV1Encoder(VideoEncoder):
    """AV1 with SVT-AV1 (much faster than libaom for the same quality)."""
    name, label, ffmpeg_codec = "av1", "AV1", "libsvtav1"

    def speed_args(self):
        # Preset 8: fast enough for a laptop (0 = slowest/best, 13 = fastest)
        return ["-preset", "8"]


# Exercise 2: the codecs the converter offers
CONVERTER_ENCODERS = {e.name: e for e in
                      (VP8Encoder(), VP9Encoder(), H265Encoder(), AV1Encoder())}

ALL_ENCODERS = {"h264": H264Encoder(), **CONVERTER_ENCODERS}


# ---------------------------------------------------------------------------
# Exercise 2: codec converter
# ---------------------------------------------------------------------------

def convert_args(job, encoder, bitrate_kbps, *, max_seconds=None):
    """FFmpeg arguments to convert <job>/in.mp4 with one encoder."""
    limit = ["-t", str(max_seconds)] if max_seconds else []
    return [
        "-loglevel", "error",
        *limit, "-i", f"{job}/in.mp4",
        "-map", "0:V:0", "-map", "0:a:0?",   # first video, first audio if any
        *encoder.video_args(bitrate_kbps),
        *encoder.audio_args(),
        *encoder.container_args(),
        f"{job}/{encoder.output_name()}",
    ]


# ---------------------------------------------------------------------------
# Exercises 4 and 5: encoding ladder + HLS (composition)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Rendition:
    """One step of the ladder: a height and its video bitrate."""
    name: str
    height: int
    video_kbps: int

    def width_for(self, source_width, source_height):
        """Keep the source aspect ratio; H.264 4:2:0 needs even sizes."""
        width = round(source_width * self.height / source_height)
        return width + (width % 2)


# Our ladder (justified in P2_REPORT.md, exercise 4), compared with the
# H.264 16:9 ladder in Apple's HLS authoring specification:
# https://developer.apple.com/documentation/http-live-streaming/hls-authoring-specification-for-apple-devices
DEFAULT_LADDER = (
    Rendition("1080p", 1080, 5000),
    Rendition("720p", 720, 2800),
    Rendition("480p", 480, 1400),
    Rendition("360p", 360, 800),
)


KEYFRAME_SECONDS = 2


class EncodingLadder:
    """
    A ladder = several renditions encoded with the SAME encoder object
    the converter uses (composition, no copied FFmpeg options).
    """

    def __init__(self, renditions=DEFAULT_LADDER, encoder=None,
                 segment_seconds=4):
        self.renditions = tuple(renditions)
        self.encoder = encoder or H264Encoder()
        self.segment_seconds = segment_seconds

    def renditions_for(self, source_height):
        """
        Never upscale: drop the steps taller than the source. A 360p step
        of a 180p source would only waste bits on invented detail.
        If the source is smaller than every step, keep one at its height.
        """
        usable = [r for r in self.renditions if r.height <= source_height]
        if not usable:
            smallest = self.renditions[-1]
            height = source_height - source_height % 2
            usable = [Rendition(f"{height}p", height, smallest.video_kbps)]
        return usable

    def hls_args(self, job, source_width, source_height, fps, has_audio):
        """
        One FFmpeg command that decodes the source once, scales it to every
        rendition and writes an HLS master playlist + one playlist per
        rendition (P2 exercise 5).
        """
        steps = self.renditions_for(source_height)
        count = len(steps)

        # split the decoded video into N copies and scale each one
        outputs = "".join(f"[s{i}]" for i in range(count))
        graph = [f"[0:V:0]split={count}{outputs}"]
        for i, step in enumerate(steps):
            width = step.width_for(source_width, source_height)
            graph.append(f"[s{i}]scale={width}:{step.height},setsar=1[v{i}]")

        args = ["-loglevel", "error", "-i", f"{job}/in.mp4",
                "-filter_complex", ";".join(graph)]

        # A keyframe every 2 s, at the same moments in EVERY rendition (no
        # scene-cut keyframes). Apple recommends IDRs every 2 s, and a
        # 4 s segment then always starts with a keyframe: the player can
        # switch quality at any segment boundary.
        gop = max(1, round(fps * KEYFRAME_SECONDS))
        stream_map = []
        for i, step in enumerate(steps):
            args += ["-map", f"[v{i}]"]
            args += self.encoder.video_args(step.video_kbps, index=i)
            args += [f"-maxrate:v:{i}", f"{round(step.video_kbps * 1.1)}k",
                     f"-bufsize:v:{i}", f"{step.video_kbps * 2}k"]
            entry = f"v:{i}"
            if has_audio:
                args += ["-map", "0:a:0"]
                args += self.encoder.audio_args(index=i)
                entry += f",a:{i}"
            stream_map.append(f"{entry},name:{step.name}")

        args += [
            "-g", str(gop), "-keyint_min", str(gop), "-sc_threshold", "0",
            "-f", "hls",
            "-hls_time", str(self.segment_seconds),
            "-hls_playlist_type", "vod",
            "-hls_flags", "independent_segments",
            "-hls_segment_filename", f"{job}/hls/%v/segment_%03d.ts",
            "-master_pl_name", "master.m3u8",
            "-var_stream_map", " ".join(stream_map),
            f"{job}/hls/%v/index.m3u8",
        ]
        return args, steps


# ---------------------------------------------------------------------------
# Exercise 3: Codec Wars
# ---------------------------------------------------------------------------

def codec_wars_encode_args(job, encoder, bitrate_kbps, seconds):
    """Encode only the video, the first `seconds`, at the target bitrate."""
    return [
        "-loglevel", "error",
        "-t", str(seconds), "-i", f"{job}/in.mp4",
        "-map", "0:V:0", "-an",
        *encoder.video_args(bitrate_kbps),
        *encoder.container_args(),
        f"{job}/wars_{encoder.name}.{encoder.container}",
    ]


def vmaf_args(job, encoder, seconds, fps, threads=4):
    """
    Compare the encoded file with the same seconds of the source.
    libvmaf: first input = distorted, second input = reference.
    Docs: https://ffmpeg.org/ffmpeg-filters.html#libvmaf

    Frames are paired by their NUMBER, not by their timestamp: WebM stores
    times in milliseconds, so at 30 fps a frame is at 33 or 34 ms, and
    pairing by timestamp sometimes compared a frame with its neighbour.
    That made VP8/VP9 look much worse than they are (found in our first
    real run: VP9 at 1.9 Mb/s got VMAF 64 while H.265 got 93).
    """
    renumber = f"settb=AVTB,setpts=N/{fps}/TB"
    graph = (
        f"[0:v]format=yuv420p,{renumber}[dist];"
        f"[1:v]format=yuv420p,{renumber}[ref];"
        f"[dist][ref]libvmaf=log_fmt=json:log_path={job}/vmaf_{encoder.name}.json"
        f":n_threads={threads}"
    )
    return [
        "-loglevel", "error",
        "-i", f"{job}/wars_{encoder.name}.{encoder.container}",
        "-t", str(seconds), "-i", f"{job}/in.mp4",
        "-lavfi", graph, "-f", "null", "-",
    ]


def read_vmaf(path):
    """Mean VMAF score from libvmaf's JSON log."""
    with open(path, encoding="utf-8") as log:
        data = json.load(log)
    return float(data["pooled_metrics"]["vmaf"]["mean"])


def codec_wars(job, job_path, bitrate_kbps, seconds, run_step,
               fps=25.0, encoders=None, clock=time.perf_counter):
    """
    Encode the same clip with every codec at the same bitrate and measure
    encoding time, file size and VMAF.

    run_step(args) runs one FFmpeg command (and updates the job progress).
    """
    encoders = encoders or list(CONVERTER_ENCODERS.values())
    results = []
    for encoder in encoders:
        start = clock()
        run_step(codec_wars_encode_args(job, encoder, bitrate_kbps, seconds))
        encode_seconds = clock() - start

        name = f"wars_{encoder.name}.{encoder.container}"
        size = os.path.getsize(os.path.join(job_path, name))

        run_step(vmaf_args(job, encoder, seconds, fps))
        vmaf = read_vmaf(os.path.join(job_path, f"vmaf_{encoder.name}.json"))

        results.append({
            "codec": encoder.label,
            "encoder": encoder.ffmpeg_codec,
            "file": name,
            "encode_seconds": round(encode_seconds, 2),
            "size_bytes": size,
            # Real bitrate: did the encoder respect the target?
            "real_kbps": round(size * 8 / seconds / 1000),
            "vmaf": round(vmaf, 2),
        })
    return results
