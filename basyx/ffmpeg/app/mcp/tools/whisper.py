from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from app.mcp.registry import MCPRegistry, MediaInput


def register_whisper_tools(server: FastMCP[Any], registry: MCPRegistry) -> None:
    """Register faster-whisper MCP tools using the shared WhisperService."""

    @server.tool(description="Transcribe speech with faster-whisper on CPU/int8.")
    async def transcribe(
        input: MediaInput,
        model: str | None = None,
        language: str | None = None,
        output_format: str = "txt",
        beam_size: int = 5,
        vad_filter: bool = True,
    ) -> dict[str, Any]:
        """Transcribe media in its source language."""
        return await registry.run_whisper(
            "transcribe",
            input,
            _options(model, language, "transcribe", output_format, beam_size, vad_filter),
        )

    @server.tool(description="Translate speech to English with faster-whisper.")
    async def translate(
        input: MediaInput,
        model: str | None = None,
        language: str | None = None,
        output_format: str = "txt",
        beam_size: int = 5,
        vad_filter: bool = True,
    ) -> dict[str, Any]:
        """Translate and transcribe media into English."""
        return await registry.run_whisper(
            "translate",
            input,
            _options(model, language, "translate", output_format, beam_size, vad_filter),
        )

    @server.tool(description="Detect spoken language and return transcription metadata.")
    async def detect_language(input: MediaInput, model: str | None = None) -> dict[str, Any]:
        """Detect language using Whisper's transcription information."""
        return await registry.run_whisper(
            "detect_language",
            input,
            _options(model, None, "transcribe", "json", 1, True),
        )

    @server.tool(description="Generate SubRip (SRT) subtitles from speech.")
    async def generate_srt(
        input: MediaInput,
        model: str | None = None,
        language: str | None = None,
        task: str = "transcribe",
    ) -> dict[str, Any]:
        """Generate an SRT subtitle file."""
        return await registry.run_whisper(
            "generate_srt", input, _options(model, language, task, "srt", 5, True)
        )

    @server.tool(description="Generate WebVTT subtitles from speech.")
    async def generate_vtt(
        input: MediaInput,
        model: str | None = None,
        language: str | None = None,
        task: str = "transcribe",
    ) -> dict[str, Any]:
        """Generate a WebVTT subtitle file."""
        return await registry.run_whisper(
            "generate_vtt", input, _options(model, language, task, "vtt", 5, True)
        )

    @server.tool(description="Generate structured JSON transcript data.")
    async def generate_json(
        input: MediaInput,
        model: str | None = None,
        language: str | None = None,
        task: str = "transcribe",
    ) -> dict[str, Any]:
        """Generate a JSON transcript with timestamped segments."""
        return await registry.run_whisper(
            "generate_json", input, _options(model, language, task, "json", 5, True)
        )


def _options(
    model: str | None,
    language: str | None,
    task: str,
    output_format: str,
    beam_size: int,
    vad_filter: bool,
) -> dict[str, Any]:
    options: dict[str, Any] = {
        "task": task,
        "output_format": output_format,
        "beam_size": beam_size,
        "vad_filter": vad_filter,
    }
    if model is not None:
        options["model"] = model
    if language is not None:
        options["language"] = language
    return options
