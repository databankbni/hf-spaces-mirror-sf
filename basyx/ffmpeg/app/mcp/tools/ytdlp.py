from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from app.mcp.registry import MCPRegistry, MediaInput


def register_ytdlp_tools(server: FastMCP[Any], registry: MCPRegistry) -> None:
    """Register yt-dlp tools through the shared YTDLPService and resolver."""

    @server.tool(description="Download the best available video with yt-dlp.")
    async def download_video(url: str, format_selector: str | None = None) -> dict[str, Any]:
        """Download one video URL."""
        params: dict[str, Any] = {"mode": "video"}
        if format_selector is not None:
            params["format"] = format_selector
        return await registry.run_ytdlp("download_video", MediaInput(url=url), params)

    @server.tool(description="Download and convert the best audio with yt-dlp.")
    async def download_audio(
        url: str,
        audio_format: str = "mp3",
        format_selector: str | None = None,
    ) -> dict[str, Any]:
        """Download one URL as audio."""
        params: dict[str, Any] = {"mode": "audio", "audio_format": audio_format}
        if format_selector is not None:
            params["format"] = format_selector
        return await registry.run_ytdlp("download_audio", MediaInput(url=url), params)

    @server.tool(
        name="video_metadata", description="Read yt-dlp metadata without downloading media."
    )
    async def ytdlp_video_metadata(url: str) -> dict[str, Any]:
        """Return platform metadata for one video URL."""
        return await registry.run_ytdlp("video_metadata", MediaInput(url=url), {"mode": "metadata"})

    @server.tool(description="Read bounded playlist metadata without downloading entries.")
    async def playlist_metadata(url: str, max_entries: int = 100) -> dict[str, Any]:
        """Return flat metadata for up to max_entries playlist items."""
        return await registry.run_ytdlp(
            "playlist_metadata",
            MediaInput(url=url),
            {
                "mode": "metadata",
                "playlist": True,
                "max_entries": max_entries,
            },
        )

    @server.tool(description="List available yt-dlp video and audio formats for a URL.")
    async def list_formats(url: str) -> dict[str, Any]:
        """Return normalized yt-dlp format summaries."""
        return await registry.run_ytdlp(
            "list_formats",
            MediaInput(url=url),
            {"mode": "metadata", "include_formats": True},
        )
