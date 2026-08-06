from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP


def register_prompts(server: FastMCP[Any]) -> None:
    """Register reusable prompt templates that direct clients to MCP tools."""

    @server.prompt(description="Compress a video for a social media platform.")
    def compress_for_social_media(source: str, platform: str = "instagram") -> str:
        """Guide the model through social-media compression."""
        return (
            f"Use probe_media on {source!r}, then call compress_video for {platform}. "
            "Choose MP4, H.264-compatible settings, CRF 28, veryfast preset, and a platform-appropriate max width. "
            "Return the download_url and summarized output metadata."
        )

    @server.prompt(description="Download a YouTube URL as MP3 audio.")
    def youtube_to_mp3(url: str) -> str:
        """Guide the model through a YouTube-to-MP3 workflow."""
        return f"Call download_audio with url={url!r} and audio_format='mp3'. Return the resulting download_url."

    @server.prompt(description="Download remote media and transcribe it.")
    def download_and_transcribe(url: str, model: str = "small") -> str:
        """Guide the model through download followed by transcription."""
        return (
            f"First call download_audio with url={url!r}. Then call transcribe with the returned output_file as "
            f"temp_path and model={model!r}. Return the transcript text, language, and download_url."
        )

    @server.prompt(description="Generate subtitles from media.")
    def generate_subtitles(source: str, format: str = "srt", language: str = "auto") -> str:
        """Guide the model through subtitle generation."""
        tool = "generate_vtt" if format.lower() == "vtt" else "generate_srt"
        language_instruction = (
            "omit language for automatic detection"
            if language == "auto"
            else f"language={language!r}"
        )
        return f"Call {tool} for {source!r}; {language_instruction}. Return the subtitle download_url and detected language."

    @server.prompt(description="Extract audio from a video.")
    def extract_audio(source: str, format: str = "mp3") -> str:
        """Guide the model through audio extraction."""
        return f"Call extract_audio for {source!r} with format={format!r}, then return output metadata and download_url."

    @server.prompt(description="Create a representative video thumbnail.")
    def make_thumbnail(source: str, timestamp: float = 1.0) -> str:
        """Guide the model through thumbnail generation."""
        return f"Call generate_thumbnail for {source!r} at timestamp={timestamp}. Return the JPEG download_url."

    @server.prompt(description="Inspect complete media metadata.")
    def probe_media(source: str) -> str:
        """Guide the model through FFprobe analysis."""
        return f"Call probe_media for {source!r}. Summarize duration, resolution, FPS, codecs, streams, and container."

    @server.prompt(description="Prepare an Instagram Reel from source media.")
    def instagram_reel(source: str) -> str:
        """Guide the model through Reel preparation."""
        return (
            f"Use probe_media on {source!r}, then resize_video to 1080x1920 with fit='cover', "
            "and compress_video as MP4 with CRF 27 and preset='veryfast'. Return the final download_url."
        )

    @server.prompt(description="Prepare a vertical TikTok video.")
    def tiktok_video(source: str) -> str:
        """Guide the model through TikTok preparation."""
        return (
            f"Use resize_video on {source!r} at 1080x1920 with fit='cover', then compress_video "
            "with MP4, CRF 26, and preset='veryfast'. Return the final download_url."
        )

    @server.prompt(description="Normalize and prepare podcast audio.")
    def podcast_audio(source: str, format: str = "mp3") -> str:
        """Guide the model through podcast audio preparation."""
        return (
            f"Call normalize_audio for {source!r} with target_lufs=-16. If format is not WAV, "
            f"call convert_audio with format={format!r} on the normalized output_file. Return the final download_url."
        )
