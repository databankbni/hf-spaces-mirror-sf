from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import aiofiles

from app.core.config import Settings
from app.core.exceptions import InputError, ProcessingError
from app.core.logger import get_logger
from app.models.media import OperationResult

logger = get_logger(__name__)


class WhisperService:
    """Lazy-loading CPU/int8 faster-whisper transcription service."""

    ALLOWED_MODELS = {"tiny", "base", "small", "medium", "large-v3"}
    ALLOWED_FORMATS = {"txt", "srt", "vtt", "json", "tsv"}

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._models: dict[str, Any] = {}
        self._model_lock = asyncio.Lock()
        self._semaphore = asyncio.Semaphore(settings.max_workers)

    async def transcribe(
        self,
        input_path: Path,
        output_dir: Path,
        *,
        model_name: str | None = None,
        task: str = "transcribe",
        language: str | None = None,
        output_format: str = "json",
        beam_size: int = 5,
        vad_filter: bool = True,
    ) -> OperationResult:
        selected_model = model_name or self.settings.whisper_model
        if selected_model not in self.ALLOWED_MODELS:
            raise InputError("Unsupported Whisper model")
        if output_format not in self.ALLOWED_FORMATS:
            raise InputError("Whisper output format must be txt, srt, vtt, json, or tsv")
        if task not in {"transcribe", "translate"}:
            raise InputError("Whisper task must be transcribe or translate")
        model = await self._get_model(selected_model)
        try:
            async with self._semaphore:
                segments, info = await asyncio.to_thread(
                    self._transcribe_sync,
                    model,
                    input_path,
                    task,
                    language,
                    beam_size,
                    vad_filter,
                )
        except Exception as exc:
            logger.exception("whisper transcription failed")
            raise ProcessingError("Whisper could not transcribe the media") from exc
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / f"transcript.{output_format}"
        await self._write_output(output_path, output_format, segments, info)
        text = " ".join(item["text"].strip() for item in segments).strip()
        metadata = {
            "language": info["language"],
            "language_probability": info["language_probability"],
            "duration": info["duration"],
            "task": task,
            "model": selected_model,
            "text": text,
            "segments": segments if output_format == "json" else len(segments),
        }
        return OperationResult(
            path=output_path,
            filename=output_path.name,
            mime_type=self._mime(output_format),
            metadata=metadata,
        )

    async def _get_model(self, model_name: str) -> Any:
        if model_name in self._models:
            return self._models[model_name]
        async with self._model_lock:
            if model_name not in self._models:
                try:
                    from faster_whisper import WhisperModel

                    self._models[model_name] = await asyncio.to_thread(
                        WhisperModel,
                        model_name,
                        device="cpu",
                        compute_type="int8",
                        cpu_threads=max(1, self.settings.max_workers),
                        num_workers=1,
                    )
                except Exception as exc:
                    raise ProcessingError("Unable to load the Whisper model") from exc
                logger.info(
                    "whisper model loaded", extra={"model": model_name, "compute_type": "int8"}
                )
        return self._models[model_name]

    @staticmethod
    def _transcribe_sync(
        model: Any,
        input_path: Path,
        task: str,
        language: str | None,
        beam_size: int,
        vad_filter: bool,
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        iterator, info = model.transcribe(
            str(input_path),
            task=task,
            language=language,
            beam_size=beam_size,
            vad_filter=vad_filter,
        )
        segments = [
            {
                "id": segment.id,
                "start": round(segment.start, 3),
                "end": round(segment.end, 3),
                "text": segment.text,
            }
            for segment in iterator
        ]
        return segments, {
            "language": info.language,
            "language_probability": round(info.language_probability, 6),
            "duration": round(info.duration, 3),
        }

    async def _write_output(
        self,
        path: Path,
        output_format: str,
        segments: list[dict[str, Any]],
        info: dict[str, Any],
    ) -> None:
        if output_format == "json":
            import json

            content = json.dumps(
                {
                    "text": " ".join(s["text"].strip() for s in segments),
                    "segments": segments,
                    **info,
                },
                ensure_ascii=False,
                separators=(",", ":"),
            ).encode("utf-8")
            async with aiofiles.open(path, "wb") as output:
                await output.write(content)
            return
        if output_format == "txt":
            content = "\n".join(item["text"].strip() for item in segments) + "\n"
        elif output_format == "tsv":
            rows = ["start\tend\ttext"]
            rows.extend(
                f"{int(item['start'] * 1000)}\t{int(item['end'] * 1000)}\t{item['text'].strip()}"
                for item in segments
            )
            content = "\n".join(rows) + "\n"
        elif output_format == "srt":
            blocks = [
                f"{index}\n{self._timestamp(item['start'], ',')} --> {self._timestamp(item['end'], ',')}\n{item['text'].strip()}"
                for index, item in enumerate(segments, 1)
            ]
            content = "\n\n".join(blocks) + "\n"
        else:
            blocks = ["WEBVTT", ""]
            blocks.extend(
                f"{self._timestamp(item['start'], '.')} --> {self._timestamp(item['end'], '.')}\n{item['text'].strip()}\n"
                for item in segments
            )
            content = "\n".join(blocks)
        async with aiofiles.open(path, "w", encoding="utf-8") as output:
            await output.write(content)

    @staticmethod
    def _timestamp(seconds: float, separator: str) -> str:
        milliseconds = round(seconds * 1000)
        hours, remainder = divmod(milliseconds, 3_600_000)
        minutes, remainder = divmod(remainder, 60_000)
        secs, millis = divmod(remainder, 1_000)
        return f"{hours:02d}:{minutes:02d}:{secs:02d}{separator}{millis:03d}"

    @staticmethod
    def _mime(output_format: str) -> str:
        return {
            "json": "application/json",
            "srt": "application/x-subrip",
            "vtt": "text/vtt",
            "tsv": "text/tab-separated-values",
            "txt": "text/plain",
        }[output_format]
