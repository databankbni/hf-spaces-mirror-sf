from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from app.models.media import InputMedia, OperationResult
from app.operations.common import (
    audio_codec,
    even,
    execute,
    output_path,
    require_inputs,
    video_codecs,
)
from app.services.ffmpeg_service import FFmpegService
from app.services.validator import positive_int


async def merge_video(
    ffmpeg: FFmpegService,
    inputs: Sequence[InputMedia],
    params: dict[str, Any],
    output_dir: Path,
    *,
    operation: str = "video.merge",
    stem: str = "merged",
) -> OperationResult:
    require_inputs(inputs, 2)
    width = even(positive_int(params, "width", 1280))
    height = even(positive_int(params, "height", 720))
    command: list[str | Path] = []
    for media in inputs:
        command += ["-i", media.temp_path]
    filters = [
        f"[{index}:v]scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,setpts=PTS-STARTPTS[v{index}]"
        for index in range(len(inputs))
    ]
    all_audio = all(bool(media.metadata.get("audio_streams")) for media in inputs)
    if all_audio:
        filters.extend(
            f"[{index}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"asetpts=PTS-STARTPTS[a{index}]"
            for index in range(len(inputs))
        )
        links = "".join(f"[v{index}][a{index}]" for index in range(len(inputs)))
        filters.append(f"{links}concat=n={len(inputs)}:v=1:a=1[v][a]")
    else:
        links = "".join(f"[v{index}]" for index in range(len(inputs)))
        filters.append(f"{links}concat=n={len(inputs)}:v=1:a=0[v]")
    output = output_path(output_dir, stem, "mp4")
    command += ["-filter_complex", ";".join(filters), "-map", "[v]"]
    if all_audio:
        command += ["-map", "[a]"]
    else:
        command += ["-an"]
    command += [*video_codecs("mp4"), output]
    return await execute(ffmpeg, command, output, operation, {"inputs": len(inputs)})


async def merge_audio(
    ffmpeg: FFmpegService,
    inputs: Sequence[InputMedia],
    params: dict[str, Any],
    output_dir: Path,
    *,
    operation: str = "audio.merge",
    stem: str = "merged",
) -> OperationResult:
    require_inputs(inputs, 2)
    command: list[str | Path] = []
    for media in inputs:
        command += ["-i", media.temp_path]
    filters = [
        f"[{index}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
        f"asetpts=PTS-STARTPTS[a{index}]"
        for index in range(len(inputs))
    ]
    links = "".join(f"[a{index}]" for index in range(len(inputs)))
    filters.append(f"{links}concat=n={len(inputs)}:v=0:a=1[a]")
    output = output_path(output_dir, stem, "mp3")
    command += [
        "-filter_complex",
        ";".join(filters),
        "-map",
        "[a]",
        *audio_codec("mp3"),
        output,
    ]
    return await execute(ffmpeg, command, output, operation, {"inputs": len(inputs)})
