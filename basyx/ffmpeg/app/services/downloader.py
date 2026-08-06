from __future__ import annotations

import asyncio
import ipaddress
import re
import socket
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse
from uuid import uuid4

import aiofiles
import httpx

from app.core.config import Settings
from app.core.exceptions import DownloadError, InputError
from app.services.validator import MediaValidator


class Downloader:
    """Size-limited streaming HTTP(S) downloader with SSRF protection."""

    def __init__(self, settings: Settings, validator: MediaValidator) -> None:
        self.settings = settings
        self.validator = validator

    async def download(
        self, url: str, destination_dir: Path, filename: str | None = None
    ) -> tuple[Path, str]:
        current_url = url
        timeout = httpx.Timeout(self.settings.download_timeout_seconds, connect=30.0)
        headers = {"User-Agent": "MediaAPI/1.0"}
        async with httpx.AsyncClient(timeout=timeout, headers=headers) as client:
            for _ in range(6):
                await self.validate_url(current_url)
                destination: Path | None = None
                try:
                    async with client.stream(
                        "GET", current_url, follow_redirects=False
                    ) as response:
                        if response.status_code in {301, 302, 303, 307, 308}:
                            location = response.headers.get("location")
                            if not location:
                                raise DownloadError("Remote server returned an invalid redirect")
                            current_url = urljoin(current_url, location)
                            continue
                        response.raise_for_status()
                        declared = self._content_length(response.headers.get("content-length"))
                        if declared and declared > self.settings.max_upload_size:
                            raise InputError("Remote media exceeds MAX_UPLOAD_SIZE")
                        name = self.validator.safe_filename(
                            filename or self._response_filename(response, current_url),
                            "download.bin",
                        )
                        unique_name = f"{uuid4().hex}_{name}"
                        destination = destination_dir / unique_name
                        size = 0
                        async with aiofiles.open(destination, "wb") as output:
                            async for chunk in response.aiter_bytes(1024 * 1024):
                                size += len(chunk)
                                if size > self.settings.max_upload_size:
                                    await output.close()
                                    destination.unlink(missing_ok=True)
                                    raise InputError("Remote media exceeds MAX_UPLOAD_SIZE")
                                await output.write(chunk)
                        mime_type = response.headers.get("content-type", "").split(";", 1)[0]
                        mime_type = mime_type or self.validator.infer_mime(destination)
                        self.validator.validate_declared(name, mime_type, size)
                        return destination, mime_type
                except httpx.HTTPStatusError as exc:
                    if destination is not None:
                        destination.unlink(missing_ok=True)
                    raise DownloadError(
                        "Remote server rejected the download",
                        details={"status_code": exc.response.status_code},
                    ) from exc
                except httpx.HTTPError as exc:
                    if destination is not None:
                        destination.unlink(missing_ok=True)
                    raise DownloadError("Unable to download remote media") from exc
                except InputError:
                    if destination is not None:
                        destination.unlink(missing_ok=True)
                    raise
                except OSError as exc:
                    if destination is not None:
                        destination.unlink(missing_ok=True)
                    raise DownloadError("Unable to store downloaded media") from exc
            raise DownloadError("Too many redirects while downloading media")

    async def validate_url(self, value: str) -> None:
        parsed = urlparse(value)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise InputError("Only HTTP and HTTPS media URLs are supported")
        if parsed.username or parsed.password:
            raise InputError("URLs containing credentials are not allowed")
        if self.settings.allow_private_urls:
            return
        try:
            records = await asyncio.to_thread(
                socket.getaddrinfo, parsed.hostname, parsed.port or 443, type=socket.SOCK_STREAM
            )
        except socket.gaierror as exc:
            raise DownloadError("The remote hostname could not be resolved") from exc
        for record in records:
            address = ipaddress.ip_address(record[4][0])
            if not address.is_global:
                raise InputError("Private, loopback, and link-local URLs are not allowed")

    @staticmethod
    def _response_filename(response: httpx.Response, url: str) -> str:
        disposition = response.headers.get("content-disposition", "")
        match = re.search(r"filename\*?=(?:UTF-8''|\")?([^\";]+)", disposition, re.I)
        if match:
            return unquote(match.group(1).strip())
        path_name = Path(unquote(urlparse(url).path)).name
        return path_name or "download.bin"

    @staticmethod
    def _content_length(value: str | None) -> int | None:
        try:
            return int(value) if value else None
        except ValueError:
            return None
