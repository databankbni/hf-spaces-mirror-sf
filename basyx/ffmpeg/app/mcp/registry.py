from __future__ import annotations

import importlib.metadata
import importlib.util
import os
import platform
import shutil
import time
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path
from typing import Any, Literal
from urllib.parse import unquote, urlparse
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.container import Container
from app.core.exceptions import InputError, MediaAPIError
from app.core.logger import get_logger, request_id_context
from app.core.response import SuccessResponse
from app.models.media import ResolvedRequest
from app.operations.common import AUDIO_FORMATS, IMAGE_FORMATS, VIDEO_FORMATS
from app.security.context import AuthContext, auth_context, http_auth_applied
from app.security.errors import RateLimitError
from app.services.media_service import Operation

logger = get_logger(__name__)

VIDEO_TOOLS = [
    "compress_video",
    "resize_video",
    "crop_video",
    "trim_video",
    "convert_video",
    "merge_videos",
    "concat_videos",
    "watermark_video",
    "overlay_video",
    "extract_audio",
    "replace_audio",
    "remove_audio",
    "generate_thumbnail",
    "extract_frames",
    "burn_subtitles",
]
AUDIO_TOOLS = [
    "convert_audio",
    "normalize_audio",
    "trim_audio",
    "merge_audio",
    "remove_silence",
]
IMAGE_TOOLS = ["image_to_video", "slideshow", "watermark_image", "resize_image"]
WHISPER_TOOLS = [
    "transcribe",
    "translate",
    "detect_language",
    "generate_srt",
    "generate_vtt",
    "generate_json",
]
YTDLP_TOOLS = [
    "download_video",
    "download_audio",
    "video_metadata",
    "playlist_metadata",
    "list_formats",
]
PROBE_TOOLS = [
    "probe_media",
    "probe_video_metadata",
    "audio_metadata",
    "stream_info",
    "container_info",
]
SYSTEM_TOOLS = [
    "health",
    "cleanup_temp",
    "disk_usage",
    "system_info",
    "supported_operations",
    "supported_formats",
    "ffmpeg_version",
    "whisper_models",
    "yt_dlp_version",
]
TEMPLATE_TOOLS = [
    "list_templates",
    "template_details",
    "run_template",
    "template_categories",
]


class MediaInput(BaseModel):
    """Transport-neutral media input accepted by all MCP media tools."""

    model_config = ConfigDict(extra="forbid")

    url: str | None = Field(default=None, description="HTTP(S) or yt-dlp-supported URL")
    base64: str | None = Field(default=None, description="Raw Base64 or a Base64 data URI")
    binary: dict[str, Any] | None = Field(
        default=None, description="n8n-style binary property object"
    )
    temp_path: str | None = Field(
        default=None,
        description="Existing file below configured TEMP_DIR or OUTPUT_DIR",
    )
    filename: str | None = Field(default=None, description="Original filename")
    mime_type: str | None = Field(default=None, description="Declared media MIME type")

    @model_validator(mode="after")
    def validate_source(self) -> MediaInput:
        sources = [self.url, self.base64, self.binary, self.temp_path]
        if sum(value is not None for value in sources) != 1:
            raise ValueError("Exactly one of url, base64, binary, or temp_path is required")
        return self

    def descriptor(self) -> dict[str, Any]:
        """Return the existing InputResolver descriptor representation."""
        payload = self.model_dump(exclude_none=True)
        if "mime_type" in payload:
            payload["mimeType"] = payload.pop("mime_type")
        return payload


class ToolError(BaseModel):
    code: str
    message: str
    details: Any | None = None


class ToolResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    success: bool
    request_id: str
    processing_time: float = Field(ge=0)
    output_file: str | None = None
    download_url: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    error: ToolError | None = None


Action = Callable[[str], Awaitable[SuccessResponse]]
MetadataAction = Callable[[], Awaitable[dict[str, Any]]]


class MCPRegistry:
    """Shared MCP execution facade over the application's existing container."""

    def __init__(self, container: Container) -> None:
        self.container = container

    async def run_operation(
        self,
        tool_name: str,
        media: Sequence[MediaInput],
        params: dict[str, Any],
        operation: Operation,
    ) -> dict[str, Any]:
        """Resolve input and run an existing FFmpeg operation through MediaProcessor."""

        async def action(request_id: str) -> SuccessResponse:
            resolved = await self._resolve(media, params, request_id)
            return await self.container.processor.run(resolved, tool_name, operation)

        return await self._execute(tool_name, action)

    async def run_whisper(
        self,
        tool_name: str,
        media: MediaInput,
        params: dict[str, Any],
    ) -> dict[str, Any]:
        """Resolve input and invoke the shared faster-whisper service."""

        async def action(request_id: str) -> SuccessResponse:
            resolved = await self._resolve([media], params, request_id)
            return await self.container.processor.run_whisper(resolved)

        return await self._execute(tool_name, action)

    async def run_ytdlp(
        self,
        tool_name: str,
        media: MediaInput,
        params: dict[str, Any],
    ) -> dict[str, Any]:
        """Invoke yt-dlp through InputResolver and the shared MediaProcessor."""

        async def action(request_id: str) -> SuccessResponse:
            resolved = await self._resolve([media], params, request_id, ytdlp_options=params)
            return await self.container.processor.run_ytdlp(resolved)

        return await self._execute(tool_name, action)

    async def run_probe(
        self,
        tool_name: str,
        media: MediaInput,
        view: Literal["all", "video", "audio", "streams", "container"] = "all",
    ) -> dict[str, Any]:
        """Probe media once and return the requested structured metadata view."""

        async def action(request_id: str) -> SuccessResponse:
            resolved = await self._resolve([media], {}, request_id)
            response = await self.container.processor.probe(resolved)
            primary = (response.metadata.get("inputs") or [{}])[0]
            response.metadata = self._probe_view(primary, view)
            return response

        return await self._execute(tool_name, action)

    async def run_template(
        self,
        template: str,
        input_media: MediaInput | None,
        input_collection: Sequence[MediaInput] | None,
        parameters: dict[str, Any] | None,
    ) -> dict[str, Any]:
        """Resolve MCP media through InputResolver and execute a shared template."""

        async def action(request_id: str) -> SuccessResponse:
            if (input_media is None) == (input_collection is None):
                raise InputError("Provide exactly one of input or inputs")
            media = list(input_collection or [])
            if input_media is not None:
                media = [input_media]
            if not media:
                raise InputError("At least one template media input is required")
            resolved = await self._resolve(media, {}, request_id)
            return await self.container.template_executor.execute(resolved, template, parameters)

        return await self._execute("run_template", action)

    async def run_metadata_tool(
        self,
        tool_name: str,
        action: MetadataAction,
        *,
        required_scope: str = "mcp:execute",
    ) -> dict[str, Any]:
        """Run a non-media utility with the same logging and error contract."""

        async def wrapped(request_id: str) -> SuccessResponse:
            started = time.monotonic()
            metadata = await action()
            return SuccessResponse(
                request_id=request_id,
                processing_time=round(time.monotonic() - started, 4),
                metadata=metadata,
            )

        return await self._execute(tool_name, wrapped, required_scope=required_scope)

    async def health_data(self) -> dict[str, Any]:
        """Return dependency health without loading the Whisper model."""
        settings = self.container.settings
        return {
            "status": "healthy",
            "version": settings.app_version,
            "dependencies": {
                "ffmpeg": shutil.which(settings.ffmpeg_binary) is not None,
                "ffprobe": shutil.which(settings.ffprobe_binary) is not None,
                "yt_dlp": importlib.util.find_spec("yt_dlp") is not None,
                "faster_whisper": importlib.util.find_spec("faster_whisper") is not None,
                "mcp": importlib.util.find_spec("mcp") is not None,
            },
        }

    async def disk_usage_data(self) -> dict[str, Any]:
        """Return disk usage for temporary and published output locations."""
        return {
            "temp": self._disk_usage(self.container.settings.temp_dir),
            "outputs": self._disk_usage(self.container.settings.output_dir),
        }

    async def system_info_data(self) -> dict[str, Any]:
        """Return CPU, memory, platform, and process information."""
        data: dict[str, Any] = {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "cpu_count": os.cpu_count(),
            "pid": os.getpid(),
        }
        try:
            import psutil

            process = psutil.Process(os.getpid())
            data.update(
                {
                    "cpu_percent": psutil.cpu_percent(interval=None),
                    "memory_bytes": process.memory_info().rss,
                    "system_memory": psutil.virtual_memory()._asdict(),
                }
            )
        except ImportError:
            data.update({"cpu_percent": None, "memory_bytes": None})
        return data

    async def configuration_data(self) -> dict[str, Any]:
        """Return non-secret runtime configuration."""
        settings = self.container.settings
        return {
            "temp_dir": str(settings.temp_dir),
            "output_dir": str(settings.output_dir),
            "template_dir": str(settings.template_dir),
            "max_upload_size": settings.max_upload_size,
            "max_duration_seconds": settings.max_duration_seconds,
            "max_resolution_pixels": settings.max_resolution_pixels,
            "whisper_model": settings.whisper_model,
            "cleanup_minutes": settings.cleanup_minutes,
            "max_workers": settings.max_workers,
            "allow_private_urls": settings.allow_private_urls,
        }

    async def supported_operations_data(self) -> dict[str, Any]:
        """Return every registered operation grouped by domain."""
        return {
            "video": VIDEO_TOOLS,
            "audio": AUDIO_TOOLS,
            "image": IMAGE_TOOLS,
            "whisper": WHISPER_TOOLS,
            "ytdlp": YTDLP_TOOLS,
            "probe": PROBE_TOOLS,
            "system": SYSTEM_TOOLS,
            "templates": TEMPLATE_TOOLS,
        }

    async def supported_formats_data(self) -> dict[str, Any]:
        """Return supported output containers and transcription formats."""
        return {
            "video": sorted(VIDEO_FORMATS),
            "audio": sorted(AUDIO_FORMATS),
            "image": sorted(IMAGE_FORMATS),
            "whisper": sorted(self.container.whisper.ALLOWED_FORMATS),
            "whisper_models": sorted(self.container.whisper.ALLOWED_MODELS),
            "yt_dlp_audio": ["mp3", "m4a", "wav", "opus", "flac"],
        }

    async def version_data(self) -> dict[str, Any]:
        """Return application and protocol package versions."""
        return {
            "application": self.container.settings.app_version,
            "mcp": self._package_version("mcp"),
            "yt_dlp": self._package_version("yt-dlp"),
            "faster_whisper": self._package_version("faster-whisper"),
        }

    async def codecs_data(self) -> dict[str, Any]:
        """Return FFmpeg codec capabilities."""
        codecs = await self.container.ffmpeg.codecs()
        return {"count": len(codecs), "codecs": codecs}

    async def safe_resource(self, name: str, action: MetadataAction) -> dict[str, Any]:
        """Return resource data without exposing raw exceptions."""
        response = await self.run_metadata_tool(
            f"resource.{name}", action, required_scope="mcp:read"
        )
        if response["success"]:
            return {"success": True, **response["metadata"]}
        return {
            "success": False,
            "error": response["error"],
            "request_id": response["request_id"],
        }

    async def _resolve(
        self,
        media: Sequence[MediaInput],
        params: dict[str, Any],
        request_id: str,
        *,
        ytdlp_options: dict[str, Any] | None = None,
    ) -> ResolvedRequest:
        payload: dict[str, Any] = {
            "inputs": [item.descriptor() for item in media],
            **params,
        }
        return await self.container.resolver.resolve_payload(
            payload,
            request_id,
            ytdlp_options=ytdlp_options,
        )

    async def _execute(
        self,
        tool_name: str,
        action: Action,
        *,
        required_scope: str = "mcp:execute",
    ) -> dict[str, Any]:
        request_id = str(uuid4())
        started = time.monotonic()
        context = auth_context.get()
        via_http = http_auth_applied.get()
        if self.container.settings.auth_enabled and context is None:
            return self._tool_failure(
                request_id,
                started,
                "UNAUTHORIZED",
                "Invalid or expired API key.",
                None,
            )
        lease = None
        if context is not None and not via_http:
            try:
                lease = await self.container.rate_limiter.acquire(
                    context,
                    is_job=required_scope == "mcp:execute",
                    is_upload=False,
                    uploaded_bytes=0,
                )
            except RateLimitError as exc:
                await self._audit_mcp(context, request_id, tool_name, 429, started)
                return self._tool_failure(
                    request_id,
                    started,
                    "RATE_LIMIT_EXCEEDED",
                    "Retry later.",
                    {"retry_after": exc.retry_after},
                )
        if context is not None and not context.allows(required_scope):
            if lease is not None:
                await lease.release()
            result = self._tool_failure(
                request_id,
                started,
                "FORBIDDEN",
                "Missing required scope.",
                None,
            )
            if not via_http:
                await self._audit_mcp(context, request_id, tool_name, 403, started)
            return result
        token = request_id_context.set(request_id)
        cpu_started = time.process_time()
        response_code = 500
        try:
            if context is not None and not via_http:
                await self.container.api_keys.mark_used(context)
            response = await action(request_id)
            response_code = 200
            result = self._tool_success(response)
            logger.info(
                "MCP tool completed",
                extra={
                    "tool": tool_name,
                    "duration": round(time.monotonic() - started, 4),
                    "cpu_time": round(time.process_time() - cpu_started, 6),
                    "memory_bytes": self._memory_bytes(),
                    "output_size": response.metadata.get("output_size", 0),
                },
            )
            return result
        except MediaAPIError as exc:
            response_code = exc.status_code
            logger.warning(
                "MCP tool failed",
                extra={
                    "tool": tool_name,
                    "error_code": exc.code,
                    "duration": round(time.monotonic() - started, 4),
                    "cpu_time": round(time.process_time() - cpu_started, 6),
                    "memory_bytes": self._memory_bytes(),
                },
            )
            return self._tool_failure(request_id, started, exc.code, exc.message, exc.details)
        except Exception:
            logger.exception("unhandled MCP tool error", extra={"tool": tool_name})
            return self._tool_failure(
                request_id,
                started,
                "INTERNAL_ERROR",
                "An unexpected internal error occurred",
                None,
            )
        finally:
            try:
                await self.container.cleanup.complete(request_id)
            except Exception:
                logger.exception(
                    "MCP request cleanup finalization failed",
                    extra={"tool": tool_name},
                )
            finally:
                request_id_context.reset(token)
                if lease is not None:
                    await lease.release()
                if context is not None and not via_http:
                    await self._audit_mcp(
                        context, request_id, tool_name, response_code, started
                    )

    async def _audit_mcp(
        self,
        context: AuthContext,
        request_id: str,
        tool_name: str,
        response_code: int,
        started: float,
    ) -> None:
        data = {
            "request_id": request_id,
            "api_key_id": context.api_key_id,
            "key_name": context.key_name,
            "ip_address": None,
            "user_agent": "mcp-stdio",
            "endpoint": f"mcp://tools/{tool_name}",
            "http_method": "CALL",
            "response_code": response_code,
            "processing_time_ms": max(0, round((time.monotonic() - started) * 1000)),
            "bytes_uploaded": 0,
            "bytes_downloaded": 0,
        }
        try:
            await self.container.audit.record(**data)
        except Exception:
            logger.exception(
                "MCP authentication audit persistence failed",
                extra={"api_key_id": context.api_key_id, "tool": tool_name},
            )
        logger.info("authenticated MCP call", extra=data)

    def _tool_success(self, response: SuccessResponse) -> dict[str, Any]:
        output_file: str | None = None
        if response.download_url:
            filename = Path(unquote(urlparse(response.download_url).path)).name
            candidate = self.container.settings.output_dir / response.request_id / filename
            if candidate.is_file():
                output_file = str(candidate.resolve())
        return ToolResponse(
            success=True,
            request_id=response.request_id,
            processing_time=response.processing_time,
            output_file=output_file,
            download_url=response.download_url,
            metadata=response.metadata,
        ).model_dump(mode="json", exclude_none=True)

    @staticmethod
    def _tool_failure(
        request_id: str,
        started: float,
        code: str,
        message: str,
        details: Any | None,
    ) -> dict[str, Any]:
        return ToolResponse(
            success=False,
            request_id=request_id,
            processing_time=round(time.monotonic() - started, 4),
            error=ToolError(code=code, message=message, details=details),
        ).model_dump(mode="json", exclude_none=True)

    @staticmethod
    def _probe_view(primary: dict[str, Any], view: str) -> dict[str, Any]:
        if view == "video":
            keys = (
                "filename",
                "duration",
                "resolution",
                "fps",
                "codec",
                "rotation",
                "video_streams",
            )
        elif view == "audio":
            keys = ("filename", "duration", "bitrate", "audio_streams")
        elif view == "streams":
            keys = ("filename", "video_streams", "audio_streams", "subtitle_streams")
        elif view == "container":
            keys = ("filename", "duration", "bitrate", "container", "creation_date", "size", "tags")
        else:
            return {"media": primary}
        return {key: primary.get(key) for key in keys}

    @staticmethod
    def _disk_usage(path: Path) -> dict[str, Any]:
        usage = shutil.disk_usage(path)
        return {
            "path": str(path),
            "total": usage.total,
            "used": usage.used,
            "free": usage.free,
        }

    @staticmethod
    def _memory_bytes() -> int | None:
        try:
            import psutil

            return psutil.Process(os.getpid()).memory_info().rss
        except ImportError:
            return None

    @staticmethod
    def _package_version(name: str) -> str | None:
        try:
            return importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            return None
