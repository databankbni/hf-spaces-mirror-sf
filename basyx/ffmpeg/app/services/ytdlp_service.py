from __future__ import annotations

import asyncio
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.core.config import Settings
from app.core.exceptions import DownloadError, InputError
from app.core.logger import get_logger
from app.models.media import OperationResult
from app.services.validator import MediaValidator

logger = get_logger(__name__)


class YTDLPService:
    def __init__(self, settings: Settings, validator: MediaValidator) -> None:
        self.settings = settings
        self.validator = validator
        self._semaphore = asyncio.Semaphore(settings.max_workers)

    @staticmethod
    @lru_cache(maxsize=512)
    def supports_url(url: str) -> bool:
        try:
            from yt_dlp.extractor import gen_extractors

            return any(
                extractor.IE_NAME != "generic" and extractor.suitable(url)
                for extractor in gen_extractors()
            )
        except Exception:
            return False

    async def download(
        self,
        url: str,
        destination_dir: Path,
        *,
        mode: str = "video",
        format_selector: str | None = None,
        audio_format: str = "mp3",
    ) -> OperationResult:
        if mode not in {"video", "audio", "thumbnail", "metadata"}:
            raise InputError("yt-dlp mode must be video, audio, thumbnail, or metadata")
        if audio_format not in {"mp3", "m4a", "wav", "opus", "flac"}:
            raise InputError("Unsupported yt-dlp audio format")
        destination_dir.mkdir(parents=True, exist_ok=True)
        try:
            async with self._semaphore:
                return await asyncio.to_thread(
                    self._download_sync,
                    url,
                    destination_dir,
                    mode,
                    format_selector,
                    audio_format,
                )
        except InputError:
            raise
        except Exception as exc:
            logger.error("yt-dlp failed", extra={"url": url, "mode": mode, "error": str(exc)})
            raise DownloadError("yt-dlp could not retrieve the media") from exc

    async def extract_metadata(
        self,
        url: str,
        *,
        playlist: bool = False,
        include_formats: bool = False,
        max_entries: int = 100,
    ) -> dict[str, Any]:
        """Extract bounded yt-dlp metadata without downloading media bytes."""
        if not 1 <= max_entries <= 1_000:
            raise InputError("max_entries must be between 1 and 1000")
        try:
            async with self._semaphore:
                return await asyncio.to_thread(
                    self._extract_metadata_sync,
                    url,
                    playlist,
                    include_formats,
                    max_entries,
                )
        except InputError:
            raise
        except Exception as exc:
            logger.error(
                "yt-dlp metadata extraction failed",
                extra={"url": url, "playlist": playlist, "error": str(exc)},
            )
            raise DownloadError("yt-dlp could not retrieve metadata") from exc

    def _download_sync(
        self,
        url: str,
        destination_dir: Path,
        mode: str,
        format_selector: str | None,
        audio_format: str,
    ) -> OperationResult:
        import yt_dlp

        before = {path.resolve() for path in destination_dir.iterdir() if path.is_file()}

        def progress(data: dict[str, Any]) -> None:
            downloaded = data.get("downloaded_bytes") or 0
            if downloaded > self.settings.max_upload_size:
                raise InputError("Downloaded media exceeds MAX_UPLOAD_SIZE")

        options: dict[str, Any] = {
            "outtmpl": str(destination_dir / "%(title).120B-%(id)s.%(ext)s"),
            "restrictfilenames": True,
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "max_filesize": self.settings.max_upload_size,
            "progress_hooks": [progress],
        }
        if mode == "video":
            options.update(
                {
                    "format": format_selector or "bv*+ba/b",
                    "merge_output_format": "mp4",
                }
            )
        elif mode == "audio":
            options.update(
                {
                    "format": format_selector or "bestaudio/best",
                    "postprocessors": [
                        {
                            "key": "FFmpegExtractAudio",
                            "preferredcodec": audio_format,
                            "preferredquality": "192",
                        }
                    ],
                }
            )
        elif mode == "thumbnail":
            options.update({"skip_download": True, "writethumbnail": True})
        else:
            options.update({"skip_download": True})
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=mode != "metadata")
        metadata = self._metadata(info)
        if mode == "metadata":
            return OperationResult(metadata=metadata)
        candidates = [
            path
            for path in destination_dir.iterdir()
            if path.is_file() and path.resolve() not in before and not path.name.endswith(".part")
        ]
        if not candidates:
            raise DownloadError("yt-dlp completed without creating an output file")
        path = max(candidates, key=lambda item: item.stat().st_mtime)
        if path.stat().st_size > self.settings.max_upload_size:
            path.unlink(missing_ok=True)
            raise InputError("Downloaded media exceeds MAX_UPLOAD_SIZE")
        return OperationResult(
            path=path,
            filename=path.name,
            mime_type=self.validator.infer_mime(path),
            metadata=metadata,
        )

    def _extract_metadata_sync(
        self,
        url: str,
        playlist: bool,
        include_formats: bool,
        max_entries: int,
    ) -> dict[str, Any]:
        import yt_dlp

        options: dict[str, Any] = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "noplaylist": not playlist,
        }
        if playlist:
            options.update({"extract_flat": "in_playlist", "playlistend": max_entries})
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=False)
        metadata = self._metadata(info)
        if playlist:
            entries = info.get("entries") or []
            metadata["entries"] = [self._metadata(entry) for entry in entries if entry]
            metadata["entry_count"] = len(metadata["entries"])
        if include_formats:
            metadata["formats"] = [
                self._format_summary(item) for item in (info.get("formats") or [])
            ]
        return metadata

    @staticmethod
    def _metadata(info: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": info.get("id"),
            "title": info.get("title"),
            "description": info.get("description"),
            "uploader": info.get("uploader"),
            "channel": info.get("channel"),
            "duration": info.get("duration"),
            "timestamp": info.get("timestamp"),
            "webpage_url": info.get("webpage_url"),
            "extractor": info.get("extractor"),
            "thumbnail": info.get("thumbnail"),
            "view_count": info.get("view_count"),
            "like_count": info.get("like_count"),
            "format": info.get("format"),
            "ext": info.get("ext"),
        }

    @staticmethod
    def _format_summary(info: dict[str, Any]) -> dict[str, Any]:
        return {
            "format_id": info.get("format_id"),
            "format": info.get("format"),
            "ext": info.get("ext"),
            "width": info.get("width"),
            "height": info.get("height"),
            "resolution": info.get("resolution"),
            "fps": info.get("fps"),
            "vcodec": info.get("vcodec"),
            "acodec": info.get("acodec"),
            "audio_channels": info.get("audio_channels"),
            "tbr": info.get("tbr"),
            "filesize": info.get("filesize") or info.get("filesize_approx"),
            "protocol": info.get("protocol"),
        }
