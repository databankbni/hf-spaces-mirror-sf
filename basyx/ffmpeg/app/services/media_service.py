from __future__ import annotations

import os
import time
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path
from typing import Any

from app.core.config import Settings
from app.core.logger import get_logger
from app.core.response import SuccessResponse
from app.models.media import InputMedia, OperationResult, ResolvedRequest
from app.services.cleanup import CleanupService
from app.services.ffmpeg_service import FFmpegService
from app.services.ffprobe_service import FFprobeService
from app.services.input_resolver import InputResolver
from app.services.validator import MediaValidator
from app.services.whisper_service import WhisperService
from app.services.ytdlp_service import YTDLPService

logger = get_logger(__name__)
Operation = Callable[
    [FFmpegService, Sequence[InputMedia], dict[str, Any], Path], Awaitable[OperationResult]
]


class MediaProcessor:
    def __init__(
        self,
        settings: Settings,
        resolver: InputResolver,
        cleanup: CleanupService,
        validator: MediaValidator,
        ffmpeg: FFmpegService,
        ffprobe: FFprobeService,
        ytdlp: YTDLPService,
        whisper: WhisperService,
    ) -> None:
        self.settings = settings
        self.resolver = resolver
        self.cleanup = cleanup
        self.validator = validator
        self.ffmpeg = ffmpeg
        self.ffprobe = ffprobe
        self.ytdlp = ytdlp
        self.whisper = whisper

    async def run(
        self, resolved: ResolvedRequest, operation_name: str, operation: Operation
    ) -> SuccessResponse:
        started = time.monotonic()
        workspace = await self.cleanup.create_workspace(resolved.request_id)
        probe_metadata = await self.probe_inputs(resolved.inputs)
        result = await operation(self.ffmpeg, resolved.inputs, resolved.params, workspace.outputs)
        return await self.finish_result(resolved, operation_name, result, started, probe_metadata)

    async def run_whisper(self, resolved: ResolvedRequest) -> SuccessResponse:
        started = time.monotonic()
        workspace = await self.cleanup.create_workspace(resolved.request_id)
        probe_metadata = await self.probe_inputs(resolved.inputs)
        result = await self.transcribe_result(resolved.inputs, resolved.params, workspace.outputs)
        return await self.finish_result(
            resolved, "whisper.transcribe", result, started, probe_metadata
        )

    async def transcribe_result(
        self,
        inputs: Sequence[InputMedia],
        params: dict[str, Any],
        output_dir: Path,
    ) -> OperationResult:
        """Run shared Whisper validation and return an unpublished result."""
        if not inputs:
            from app.core.exceptions import InputError

            raise InputError("Whisper requires at least one media input")
        try:
            beam_size = int(params.get("beam_size", 5))
        except (TypeError, ValueError) as exc:
            from app.core.exceptions import InputError

            raise InputError("beam_size must be an integer") from exc
        if not 1 <= beam_size <= 20:
            from app.core.exceptions import InputError

            raise InputError("beam_size must be between 1 and 20")
        return await self.whisper.transcribe(
            inputs[0].temp_path,
            output_dir,
            model_name=params.get("model"),
            task=str(params.get("task", "transcribe")),
            language=params.get("language"),
            output_format=str(params.get("output_format", "json")),
            beam_size=beam_size,
            vad_filter=self._bool(params.get("vad_filter"), True),
        )

    async def run_ytdlp(self, resolved: ResolvedRequest) -> SuccessResponse:
        started = time.monotonic()
        params = resolved.params
        mode = str(params.get("mode", "video"))
        if mode == "metadata":
            result = OperationResult(metadata=resolved.primary.metadata)
        else:
            result = OperationResult(
                path=resolved.primary.temp_path,
                filename=resolved.primary.filename,
                mime_type=resolved.primary.mime_type,
                metadata=resolved.primary.metadata,
            )
        return await self.finish_result(resolved, "ytdlp.download", result, started, {})

    async def probe(self, resolved: ResolvedRequest) -> SuccessResponse:
        started = time.monotonic()
        metadata = await self.probe_inputs(resolved.inputs)
        await self.cleanup.complete(resolved.request_id)
        return SuccessResponse(
            request_id=resolved.request_id,
            processing_time=round(time.monotonic() - started, 4),
            metadata={"inputs": metadata},
        )

    async def probe_inputs(self, inputs: Sequence[InputMedia]) -> list[dict[str, Any]]:
        """Probe and validate normalized inputs for all transport layers."""
        metadata: list[dict[str, Any]] = []
        for media in inputs:
            if (
                media.mime_type.startswith("text/")
                or media.mime_type == "application/json"
                or media.filename.lower().endswith((".srt", ".vtt", ".ass", ".ssa", ".json"))
            ):
                item = {
                    "filename": media.filename,
                    "size": media.size,
                    "mime_type": media.mime_type,
                }
            else:
                item = await self.ffprobe.probe(media.temp_path)
                self.validator.validate_probe(item)
                media.duration = item.get("duration")
                media.metadata = {**media.metadata, **item}
            metadata.append(
                {
                    "filename": media.filename,
                    "size": media.size,
                    "mime_type": media.mime_type,
                    **item,
                }
            )
        return metadata

    async def finish_result(
        self,
        resolved: ResolvedRequest,
        operation_name: str,
        result: OperationResult,
        started: float,
        probe_metadata: list[dict[str, Any]],
        extra_metadata: dict[str, Any] | None = None,
    ) -> SuccessResponse:
        """Publish a result and build the shared structured success response."""
        download_url: str | None = None
        output_size = 0
        if result.path is not None:
            published = await self.cleanup.publish(
                resolved.request_id, result.path, result.filename or result.path.name
            )
            output_size = published.stat().st_size
            base_url = self.settings.base_url.rstrip("/")
            download_url = f"{base_url}/v1/media/{resolved.request_id}/{published.name}"
        elapsed = round(time.monotonic() - started, 4)
        metadata = {
            "operation": operation_name,
            **result.metadata,
            "inputs": probe_metadata,
            "output_size": output_size,
            **(extra_metadata or {}),
        }
        logger.info(
            "media operation completed",
            extra={
                "operation": operation_name,
                "input_size": sum(item.size for item in resolved.inputs),
                "output_size": output_size,
                "duration": elapsed,
                "cpu_percent": self._cpu_percent(),
                "memory_bytes": self._memory_bytes(),
            },
        )
        await self.cleanup.complete(resolved.request_id)
        return SuccessResponse(
            request_id=resolved.request_id,
            processing_time=elapsed,
            download_url=download_url,
            metadata=metadata,
        )

    @staticmethod
    def _bool(value: Any, default: bool) -> bool:
        if value is None:
            return default
        if isinstance(value, bool):
            return value
        return str(value).lower() in {"1", "true", "yes", "on"}

    @staticmethod
    def _cpu_percent() -> float | None:
        try:
            import psutil

            return psutil.cpu_percent(interval=None)
        except ImportError:
            return None

    @staticmethod
    def _memory_bytes() -> int | None:
        try:
            import psutil

            return psutil.Process(os.getpid()).memory_info().rss
        except ImportError:
            return None
