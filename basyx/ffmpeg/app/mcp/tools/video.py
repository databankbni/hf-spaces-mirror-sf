from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from app.mcp.registry import MCPRegistry, MediaInput
from app.operations.compress import compress_video as compress_video_operation
from app.operations.concat import concat_video
from app.operations.convert import convert_video as convert_video_operation
from app.operations.crop import crop_video as crop_video_operation
from app.operations.extract_audio import extract_audio as extract_audio_operation
from app.operations.extract_audio import remove_audio as remove_audio_operation
from app.operations.extract_audio import replace_audio as replace_audio_operation
from app.operations.merge import merge_video
from app.operations.resize import resize_video as resize_video_operation
from app.operations.subtitles import burn_subtitles as burn_subtitles_operation
from app.operations.thumbnails import extract_frames as extract_frames_operation
from app.operations.thumbnails import thumbnail as thumbnail_operation
from app.operations.trim import trim_video as trim_video_operation
from app.operations.watermark import overlay_video as overlay_video_operation
from app.operations.watermark import watermark_video as watermark_video_operation


def register_video_tools(server: FastMCP[Any], registry: MCPRegistry) -> None:
    """Register video MCP tools backed by existing operation functions."""

    @server.tool(description="Compress a video with CPU-optimized FFmpeg settings.")
    async def compress_video(
        input: MediaInput,
        crf: int = 28,
        preset: str = "medium",
        format: str = "mp4",
        max_width: int | None = None,
        bitrate: str | None = None,
    ) -> dict[str, Any]:
        """Compress one video and publish the output."""
        params = _without_none(
            {
                "crf": crf,
                "preset": preset,
                "format": format,
                "max_width": max_width,
                "bitrate": bitrate,
            }
        )
        return await registry.run_operation(
            "compress_video", [input], params, compress_video_operation
        )

    @server.tool(description="Resize a video using contain, cover, or fill behavior.")
    async def resize_video(
        input: MediaInput,
        width: int = 1280,
        height: int = 720,
        fit: str = "contain",
        format: str = "mp4",
    ) -> dict[str, Any]:
        """Resize one video through the shared resize operation."""
        return await registry.run_operation(
            "resize_video",
            [input],
            {"width": width, "height": height, "fit": fit, "format": format},
            resize_video_operation,
        )

    @server.tool(description="Crop a rectangular region from a video.")
    async def crop_video(
        input: MediaInput,
        width: int,
        height: int,
        x: int = 0,
        y: int = 0,
    ) -> dict[str, Any]:
        """Crop one video through the shared crop operation."""
        return await registry.run_operation(
            "crop_video",
            [input],
            {"width": width, "height": height, "x": x, "y": y},
            crop_video_operation,
        )

    @server.tool(description="Trim a video by start, end, or duration.")
    async def trim_video(
        input: MediaInput,
        start: float = 0,
        duration: float | None = None,
        end: float | None = None,
    ) -> dict[str, Any]:
        """Trim one video through the shared trim operation."""
        return await registry.run_operation(
            "trim_video",
            [input],
            _without_none({"start": start, "duration": duration, "end": end}),
            trim_video_operation,
        )

    @server.tool(description="Convert a video to another supported container.")
    async def convert_video(input: MediaInput, format: str = "mp4") -> dict[str, Any]:
        """Convert one video through the shared conversion operation."""
        return await registry.run_operation(
            "convert_video", [input], {"format": format}, convert_video_operation
        )

    @server.tool(description="Normalize and merge multiple videos in sequence.")
    async def merge_videos(
        inputs: list[MediaInput], width: int = 1280, height: int = 720
    ) -> dict[str, Any]:
        """Merge videos with normalized dimensions and stream layout."""
        return await registry.run_operation(
            "merge_videos",
            inputs,
            {"width": width, "height": height},
            merge_video,
        )

    @server.tool(description="Concatenate videos, optionally using stream copy.")
    async def concat_videos(inputs: list[MediaInput], stream_copy: bool = False) -> dict[str, Any]:
        """Concatenate multiple videos through the shared concat operation."""
        return await registry.run_operation(
            "concat_videos", inputs, {"stream_copy": stream_copy}, concat_video
        )

    @server.tool(description="Add an image watermark to a video.")
    async def watermark_video(
        video: MediaInput,
        watermark: MediaInput,
        position: str = "bottom-right",
        opacity: float = 1.0,
        watermark_scale: float = 1.0,
    ) -> dict[str, Any]:
        """Apply a watermark using the existing overlay operation."""
        return await registry.run_operation(
            "watermark_video",
            [video, watermark],
            {
                "position": position,
                "opacity": opacity,
                "watermark_scale": watermark_scale,
            },
            watermark_video_operation,
        )

    @server.tool(description="Overlay an image or video layer on a video.")
    async def overlay_video(
        video: MediaInput,
        overlay: MediaInput,
        position: str = "center",
        opacity: float = 1.0,
        watermark_scale: float = 1.0,
    ) -> dict[str, Any]:
        """Overlay media through the shared video overlay operation."""
        return await registry.run_operation(
            "overlay_video",
            [video, overlay],
            {
                "position": position,
                "opacity": opacity,
                "watermark_scale": watermark_scale,
            },
            overlay_video_operation,
        )

    @server.tool(description="Extract an audio track from video.")
    async def extract_audio(input: MediaInput, format: str = "mp3") -> dict[str, Any]:
        """Extract audio through the existing extraction operation."""
        return await registry.run_operation(
            "extract_audio", [input], {"format": format}, extract_audio_operation
        )

    @server.tool(description="Replace a video's audio track with another media input.")
    async def replace_audio(video: MediaInput, audio: MediaInput) -> dict[str, Any]:
        """Replace audio through the shared operation."""
        return await registry.run_operation(
            "replace_audio", [video, audio], {}, replace_audio_operation
        )

    @server.tool(description="Remove all audio streams from a video.")
    async def remove_audio(input: MediaInput) -> dict[str, Any]:
        """Remove audio through the shared operation."""
        return await registry.run_operation("remove_audio", [input], {}, remove_audio_operation)

    @server.tool(description="Generate a JPEG thumbnail from a video timestamp.")
    async def generate_thumbnail(
        input: MediaInput, timestamp: float = 0, quality: int = 3
    ) -> dict[str, Any]:
        """Generate a thumbnail through the shared thumbnail operation."""
        return await registry.run_operation(
            "generate_thumbnail",
            [input],
            {"timestamp": timestamp, "quality": quality},
            thumbnail_operation,
        )

    @server.tool(description="Extract video frames into a ZIP archive.")
    async def extract_frames(
        input: MediaInput, fps: float = 1, max_frames: int | None = None
    ) -> dict[str, Any]:
        """Extract frames through the shared frame operation."""
        return await registry.run_operation(
            "extract_frames",
            [input],
            _without_none({"fps": fps, "max_frames": max_frames}),
            extract_frames_operation,
        )

    @server.tool(description="Burn SRT, VTT, ASS, or SSA subtitles into video pixels.")
    async def burn_subtitles(
        video: MediaInput,
        subtitles: MediaInput,
        style: str | None = None,
    ) -> dict[str, Any]:
        """Burn subtitles through the existing subtitle operation."""
        return await registry.run_operation(
            "burn_subtitles",
            [video, subtitles],
            _without_none({"style": style}),
            burn_subtitles_operation,
        )


def _without_none(values: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in values.items() if value is not None}
