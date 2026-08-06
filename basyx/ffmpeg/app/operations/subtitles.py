from __future__ import annotations

import re
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from app.models.media import InputMedia, OperationResult
from app.operations.common import (
    execute,
    output_path,
    require_inputs,
    subtitle_filter_path,
    video_codecs,
)
from app.services.ffmpeg_service import FFmpegService


async def burn_subtitles(
    ffmpeg: FFmpegService, inputs: Sequence[InputMedia], params: dict[str, Any], output_dir: Path
) -> OperationResult:
    require_inputs(inputs, 2)
    output = output_path(output_dir, "subtitled", "mp4")
    subtitle_path = subtitle_filter_path(inputs[1].temp_path)
    force_style = params.get("style")
    vf = f"subtitles=filename='{subtitle_path}'"
    if force_style:
        safe_style = str(force_style)
        if len(safe_style) > 500 or not re.fullmatch(r"[A-Za-z0-9 ,=.&#+_-]+", safe_style):
            from app.core.exceptions import InputError

            raise InputError("Subtitle style contains unsupported characters")
        vf += f":force_style='{safe_style}'"
    return await execute(
        ffmpeg,
        ["-i", inputs[0].temp_path, "-vf", vf, *video_codecs("mp4"), output],
        output,
        "video.subtitles.burn",
    )


async def soft_subtitles(
    ffmpeg: FFmpegService, inputs: Sequence[InputMedia], params: dict[str, Any], output_dir: Path
) -> OperationResult:
    require_inputs(inputs, 2)
    output = output_path(output_dir, "soft-subtitled", "mkv")
    language = str(params.get("language", "eng"))[:12]
    args = [
        "-i",
        inputs[0].temp_path,
        "-i",
        inputs[1].temp_path,
        "-map",
        "0:v?",
        "-map",
        "0:a?",
        "-map",
        "1:0",
        "-c:v",
        "copy",
        "-c:a",
        "copy",
        "-c:s",
        "srt",
        "-metadata:s:s:0",
        f"language={language}",
        output,
    ]
    return await execute(ffmpeg, args, output, "video.subtitles.soft", {"language": language})
