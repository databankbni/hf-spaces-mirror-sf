from __future__ import annotations

import asyncio
import re
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlencode, urlparse

import aiofiles
import httpx

from app.core.config import Settings
from app.core.logger import get_logger
from app.social.domain.capabilities import ProviderCapabilities
from app.social.domain.enums import ConnectionStrategy, Provider
from app.social.domain.errors import (
    SocialMediaInvalidError,
    SocialPermissionDeniedError,
    SocialProviderQuotaError,
    SocialProviderUnavailableError,
    SocialPublishFailedError,
    SocialRateLimitedError,
    SocialReauthRequiredError,
)
from app.social.providers.oauth import OAuthFoundationAdapter

logger = get_logger(__name__)

_GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
_GOOGLE_REVOKE_URL = "https://oauth2.googleapis.com/revoke"
_YOUTUBE_API = "https://www.googleapis.com/youtube/v3"
_YOUTUBE_UPLOAD = "https://www.googleapis.com/upload/youtube/v3/videos"
_RETRYABLE = frozenset({429, 500, 502, 503, 504})
_RANGE = re.compile(r"bytes=0-(\d+)")


class YouTubeProvider(OAuthFoundationAdapter):
    """Official YouTube Data API v3 adapter.

    All provider requests use an access token supplied by TokenService through
    the social worker/service boundary; this class never persists or exposes
    credentials. Resumable-session URIs enter and leave only encrypted worker
    state through the callback supplied to ``upload_media``.
    """

    authorization_endpoint = "https://accounts.google.com/o/oauth2/v2/auth"

    def __init__(
        self,
        settings: Settings,
        *,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings
        self.reconciliation_poll_seconds = settings.youtube_processing_poll_seconds
        self.client_id = settings.google_client_id
        self._client_secret = (
            settings.google_client_secret.get_secret_value()
            if settings.google_client_secret
            else ""
        )
        self._client = http_client or httpx.AsyncClient(
            timeout=httpx.Timeout(settings.youtube_request_timeout_seconds),
            follow_redirects=False,
        )
        self._owns_client = http_client is None
        self._uploads = asyncio.Semaphore(settings.youtube_max_concurrent_uploads)
        self.capabilities = ProviderCapabilities(
            provider=Provider.YOUTUBE,
            connection_strategy=ConnectionStrategy.OAUTH,
            video=True,
            video_upload=True,
            video_status=True,
            channel_metadata=True,
            direct_publish=True,
            # Scheduled posts are dispatched by the existing durable
            # MediaRouter scheduler. Native YouTube `publishAt` is also typed
            # and sent when explicitly supplied.
            scheduled_publish=True,
            analytics=True,
            delete_post=True,
            personal_publishing=True,
            implementation_status="implemented",
            account_types=["channel"],
            required_scopes=["https://www.googleapis.com/auth/youtube.upload"],
        )

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def get_authorization_url(
        self,
        *,
        state: str,
        redirect_uri: str,
        code_challenge: str | None = None,
        additional_scopes: list[str] | None = None,
    ) -> str:
        if not self.client_id:
            raise SocialProviderUnavailableError("youtube OAuth credentials are not configured.")
        params = {
            "client_id": self.client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "state": state,
            "scope": " ".join(
                dict.fromkeys(
                    [*self.capabilities.required_scopes, *(additional_scopes or [])]
                )
            ),
            # Offline access is necessary for workers to publish after the
            # browser callback has ended. `prompt=consent` makes reconnecting
            # an account reliably return a new refresh token.
            "access_type": "offline",
            "prompt": "consent",
            "include_granted_scopes": "false",
        }
        if code_challenge:
            params["code_challenge"] = code_challenge
            params["code_challenge_method"] = "S256"
        return f"{self.authorization_endpoint}?{urlencode(params)}"

    async def exchange_code(
        self, *, code: str, redirect_uri: str, code_verifier: str | None = None
    ) -> dict[str, Any]:
        if not self.client_id or not self._client_secret:
            raise SocialProviderUnavailableError("youtube OAuth credentials are not configured.")
        if not code_verifier:
            raise SocialPermissionDeniedError("YouTube OAuth PKCE verification is required.")
        response = await self._request(
            "POST",
            _GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": self.client_id,
                "client_secret": self._client_secret,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
                "code_verifier": code_verifier,
            },
            oauth=True,
        )
        payload = self._json(response)
        if not payload.get("access_token"):
            raise SocialReauthRequiredError("Google did not return an access token.")
        return payload

    async def refresh_token(self, token: dict[str, Any]) -> dict[str, Any]:
        refresh_token = token.get("refresh_token")
        if not isinstance(refresh_token, str) or not refresh_token:
            raise SocialReauthRequiredError("The YouTube account has no refresh token.")
        if not self.client_id or not self._client_secret:
            raise SocialProviderUnavailableError("youtube OAuth credentials are not configured.")
        response = await self._request(
            "POST",
            _GOOGLE_TOKEN_URL,
            data={
                "client_id": self.client_id,
                "client_secret": self._client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
            oauth=True,
        )
        refreshed = self._json(response)
        if not refreshed.get("access_token"):
            raise SocialReauthRequiredError("Google did not return a refreshed access token.")
        # Google normally omits refresh_token on refresh. TokenService merges
        # it with the existing encrypted credential before persistence.
        return refreshed

    async def revoke_token(self, token: dict[str, Any]) -> None:
        value = token.get("refresh_token") or token.get("access_token")
        if not isinstance(value, str) or not value:
            return
        response = await self._client.post(_GOOGLE_REVOKE_URL, data={"token": value})
        if response.status_code not in {200, 204, 400}:
            self._raise_provider_error(response)

    async def get_account(self, token: dict[str, Any]) -> dict[str, Any]:
        response = await self._api_request(
            "GET",
            f"{_YOUTUBE_API}/channels",
            token,
            params={"part": "snippet", "mine": "true", "maxResults": "1"},
        )
        items = self._json(response).get("items")
        if not isinstance(items, list) or not items or not isinstance(items[0], dict):
            raise SocialPermissionDeniedError("The authorized Google account has no accessible YouTube channel.")
        channel = items[0]
        channel_id = channel.get("id")
        snippet = channel.get("snippet") if isinstance(channel.get("snippet"), dict) else {}
        if not isinstance(channel_id, str) or not channel_id:
            raise SocialPublishFailedError("YouTube returned a channel without a stable channel ID.")
        thumbnails = snippet.get("thumbnails") if isinstance(snippet.get("thumbnails"), dict) else {}
        avatar = None
        for size in ("high", "medium", "default"):
            candidate = thumbnails.get(size)
            if isinstance(candidate, dict) and isinstance(candidate.get("url"), str):
                avatar = candidate["url"]
                break
        custom_url = snippet.get("customUrl")
        return {
            "external_account_id": channel_id,
            "account_type": "channel",
            "display_name": snippet.get("title") if isinstance(snippet.get("title"), str) else channel_id,
            "username": custom_url if isinstance(custom_url, str) else None,
            "avatar_url": avatar,
            "metadata": {
                "channel_id": channel_id,
                "published_at": snippet.get("publishedAt"),
                "country": snippet.get("country"),
            },
        }

    async def get_capabilities(self) -> ProviderCapabilities:
        """Return the exact supported YouTube contract; no inferred features."""
        return self.capabilities

    async def validate_media(self, media: dict[str, Any]) -> None:
        path = media.get("path")
        mime_type = str(media.get("mime_type") or "")
        size = media.get("file_size")
        probe = media.get("probe") if isinstance(media.get("probe"), dict) else {}
        if not isinstance(path, Path) or not path.is_file():
            raise SocialMediaInvalidError("YouTube media asset is not readable.")
        if not mime_type.startswith("video/"):
            raise SocialMediaInvalidError("YouTube accepts video media only.")
        if not isinstance(size, int) or size <= 0 or size > self.settings.max_upload_size:
            raise SocialMediaInvalidError("YouTube media file size is invalid or exceeds the configured limit.")
        container = str(probe.get("container") or "").lower()
        if not any(value in container for value in ("mp4", "quicktime", "matroska", "webm", "mpeg")):
            raise SocialMediaInvalidError("YouTube media container is unsupported; create a compatible MediaRouter variant.")
        video_streams = probe.get("video_streams") if isinstance(probe.get("video_streams"), list) else []
        if not video_streams:
            raise SocialMediaInvalidError("YouTube media must contain a video stream.")
        codec = str(video_streams[0].get("codec") or "").lower() if isinstance(video_streams[0], dict) else ""
        if codec not in {"h264", "hevc", "vp8", "vp9", "av1", "mpeg4"}:
            raise SocialMediaInvalidError("YouTube video codec is unsupported; create a compatible MediaRouter variant.")
        duration = probe.get("duration")
        if not isinstance(duration, (int, float)) or duration <= 0:
            raise SocialMediaInvalidError("YouTube media must have a positive duration.")
        resolution = probe.get("resolution") if isinstance(probe.get("resolution"), dict) else {}
        width, height = resolution.get("width"), resolution.get("height")
        if not isinstance(width, int) or not isinstance(height, int) or width < 1 or height < 1:
            raise SocialMediaInvalidError("YouTube media must have valid dimensions.")

    async def upload_media(self, token: dict[str, Any], media: dict[str, Any]) -> dict[str, Any]:
        await self.validate_media(media)
        resource = media.get("youtube_resource")
        if not isinstance(resource, dict):
            raise SocialPublishFailedError("Typed YouTube metadata is required to upload a video.")
        path = media["path"]
        assert isinstance(path, Path)
        total = int(media["file_size"])
        mime_type = str(media["mime_type"])
        persist_session = media.get("persist_upload_session")
        if persist_session is not None and not callable(persist_session):
            raise SocialPublishFailedError("YouTube upload session persistence is invalid.")
        heartbeat = media.get("heartbeat")
        if heartbeat is not None and not callable(heartbeat):
            raise SocialPublishFailedError("YouTube upload heartbeat is invalid.")
        session_url = media.get("upload_session_url")
        if session_url is not None and not self._is_google_upload_url(str(session_url)):
            raise SocialPublishFailedError("Stored YouTube upload session is invalid.")

        async with self._uploads:
            started = time.monotonic()
            if isinstance(session_url, str) and session_url:
                resumed = await self._resume_position(session_url, total, token)
                if isinstance(resumed, dict):
                    self._log("youtube_upload_completed", bytes=total, resumed=True, elapsed=time.monotonic() - started)
                    return self._video_result(resumed)
                if resumed is None:
                    session_url = None
                    if persist_session:
                        await persist_session(None)
                else:
                    position = resumed
            if not session_url:
                session_url = await self._initialize_upload(
                    token,
                    resource,
                    total,
                    mime_type,
                    bool(media.get("notify_subscribers", True)),
                )
                if persist_session:
                    await persist_session(session_url)
                position = 0
            self._log("youtube_upload_started", bytes=total, resumed=position > 0)
            try:
                return await self._upload_chunks(
                    token, session_url, path, total, mime_type, position, heartbeat
                )
            except Exception:
                self._log("youtube_upload_failed", bytes=total, elapsed=time.monotonic() - started)
                raise

    async def publish(self, token: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        # Video insertion is the publish operation in YouTube Data API v3.
        # Returning the durable video identifier is deliberately not a claim
        # that YouTube processing/publication has completed; the worker always
        # calls get_publish_status before marking a target PUBLISHED.
        upload = payload.get("upload")
        if not isinstance(upload, dict) or not isinstance(upload.get("id"), str):
            raise SocialPublishFailedError("YouTube upload did not return a video ID.")
        return dict(upload)

    async def get_publish_status(self, token: dict[str, Any], external_id: str) -> dict[str, Any]:
        response = await self._api_request(
            "GET",
            f"{_YOUTUBE_API}/videos",
            token,
            params={"part": "snippet,status,processingDetails", "id": external_id},
        )
        items = self._json(response).get("items")
        if not isinstance(items, list) or not items:
            return {"id": external_id, "status": "deleted", "metadata": {"reason": "not_found"}}
        video = items[0] if isinstance(items[0], dict) else {}
        status = video.get("status") if isinstance(video.get("status"), dict) else {}
        processing = video.get("processingDetails") if isinstance(video.get("processingDetails"), dict) else {}
        upload_status = str(status.get("uploadStatus") or "")
        processing_status = str(processing.get("processingStatus") or "")
        if upload_status in {"failed", "rejected"} or processing_status in {"failed", "terminated"}:
            normalized = "failed"
        elif upload_status == "deleted":
            normalized = "deleted"
        elif processing_status in {"processing", "uploading"} or upload_status == "uploaded" or upload_status == "processed" and processing_status not in {"succeeded", ""}:
            normalized = "processing"
        elif upload_status in {"processed", "uploaded"} or processing_status == "succeeded":
            normalized = "published"
        else:
            normalized = "unavailable"
        snippet = video.get("snippet") if isinstance(video.get("snippet"), dict) else {}
        return {
            "id": str(video.get("id") or external_id),
            "url": f"https://www.youtube.com/watch?v={video.get('id') or external_id}",
            "status": normalized,
            "published_at": snippet.get("publishedAt"),
            "metadata": {
                "privacy_status": status.get("privacyStatus"),
                "upload_status": upload_status or None,
                "processing_status": processing_status or None,
                "failure_reason": processing.get("processingFailureReason"),
                "rejection_reason": status.get("rejectionReason"),
            },
        }

    async def delete_post(self, token: dict[str, Any], external_id: str) -> None:
        try:
            response = await self._client.request(
                "DELETE",
                f"{_YOUTUBE_API}/videos",
                params={"id": external_id},
                headers={"Authorization": self._bearer(token)},
            )
        except httpx.TimeoutException as exc:
            raise SocialProviderUnavailableError("YouTube provider request timed out.") from exc
        except httpx.RequestError as exc:
            raise SocialProviderUnavailableError("YouTube provider request failed.") from exc
        # Deletion is idempotent from MediaRouter's perspective. A video that
        # was already removed must not keep a tenant unable to remove its local
        # SocialPost record.
        if response.status_code in {200, 204, 404}:
            return
        if response.status_code >= 400:
            self._raise_provider_error(response)

    async def get_metrics(self, token: dict[str, Any], external_id: str) -> dict[str, Any]:
        response = await self._api_request(
            "GET",
            f"{_YOUTUBE_API}/videos",
            token,
            params={"part": "statistics,snippet,status", "id": external_id},
        )
        items = self._json(response).get("items")
        if not isinstance(items, list) or not items:
            return {"id": external_id, "status": "unavailable", "raw_metrics": {}}
        video = items[0] if isinstance(items[0], dict) else {}
        statistics = video.get("statistics") if isinstance(video.get("statistics"), dict) else {}
        snippet = video.get("snippet") if isinstance(video.get("snippet"), dict) else {}
        raw = {
            key: value
            for key, value in statistics.items()
            if key in {"viewCount", "likeCount", "commentCount", "favoriteCount"}
        }
        return {
            "id": str(video.get("id") or external_id),
            "status": "available",
            "views": self._int(statistics.get("viewCount")),
            "likes": self._int(statistics.get("likeCount")),
            "comments": self._int(statistics.get("commentCount")),
            "published_at": snippet.get("publishedAt"),
            "raw_metrics": raw,
        }

    async def _initialize_upload(
        self,
        token: dict[str, Any],
        resource: dict[str, Any],
        total: int,
        mime_type: str,
        notify_subscribers: bool,
    ) -> str:
        response = await self._api_request(
            "POST",
            _YOUTUBE_UPLOAD,
            token,
            params={"uploadType": "resumable", "part": "snippet,status", "notifySubscribers": str(notify_subscribers).lower()},
            json=resource,
            headers={
                "X-Upload-Content-Length": str(total),
                "X-Upload-Content-Type": mime_type,
            },
        )
        location = response.headers.get("Location")
        if not location or not self._is_google_upload_url(location):
            raise SocialPublishFailedError("YouTube did not create a valid resumable upload session.")
        return location

    async def _resume_position(self, session_url: str, total: int, token: dict[str, Any]) -> int | dict[str, Any] | None:
        for retry in range(4):
            try:
                response = await self._client.put(
                    session_url,
                    headers={
                        "Authorization": self._bearer(token),
                        "Content-Length": "0",
                        "Content-Range": f"bytes */{total}",
                    },
                )
            except httpx.TimeoutException as exc:
                if retry == 3:
                    raise SocialProviderUnavailableError("YouTube resumable upload status timed out.") from exc
                await asyncio.sleep(2**retry)
                continue
            except httpx.RequestError as exc:
                if retry == 3:
                    raise SocialProviderUnavailableError("YouTube resumable upload status could not be reached.") from exc
                await asyncio.sleep(2**retry)
                continue
            if response.status_code in {200, 201}:
                return self._json(response)
            if response.status_code == 308:
                match = _RANGE.fullmatch(response.headers.get("Range", ""))
                return int(match.group(1)) + 1 if match else 0
            if response.status_code in {404, 410}:
                return None
            if response.status_code in _RETRYABLE and retry < 3:
                await asyncio.sleep(2**retry)
                continue
            self._raise_provider_error(response)
        raise SocialProviderUnavailableError("YouTube resumable upload status could not be reconciled.")

    async def _upload_chunks(
        self,
        token: dict[str, Any],
        session_url: str,
        path: Path,
        total: int,
        mime_type: str,
        position: int,
        heartbeat: Any,
    ) -> dict[str, Any]:
        async with aiofiles.open(path, "rb") as media:
            await media.seek(position)
            while position < total:
                if heartbeat is not None:
                    await heartbeat()
                chunk = await media.read(min(self.settings.youtube_upload_chunk_bytes, total - position))
                if not chunk:
                    raise SocialPublishFailedError("YouTube upload file ended before its registered size.")
                end = position + len(chunk) - 1
                response = await self._put_chunk_with_resume(
                    token, session_url, chunk, position, end, total, mime_type
                )
                if isinstance(response, dict):
                    self._log("youtube_upload_completed", bytes=total)
                    return self._video_result(response)
                next_position = response
                if next_position < position:
                    raise SocialPublishFailedError("YouTube resumable upload returned an invalid byte range.")
                position = next_position
                await media.seek(position)
        raise SocialPublishFailedError("YouTube upload ended without a video result.")

    async def _put_chunk_with_resume(
        self, token: dict[str, Any], session_url: str, chunk: bytes, start: int, end: int, total: int, mime_type: str
    ) -> int | dict[str, Any]:
        for retry in range(5):
            try:
                response = await self._client.put(
                    session_url,
                    content=chunk,
                    headers={
                        "Authorization": self._bearer(token),
                        "Content-Type": mime_type,
                        "Content-Length": str(len(chunk)),
                        "Content-Range": f"bytes {start}-{end}/{total}",
                    },
                )
            except (httpx.TimeoutException, httpx.RequestError) as exc:
                if retry == 4:
                    raise SocialProviderUnavailableError("YouTube upload chunk could not be delivered.") from exc
                reconciled = await self._resume_position(session_url, total, token)
                if isinstance(reconciled, dict):
                    return reconciled
                if reconciled is None:
                    raise SocialProviderUnavailableError("YouTube resumable upload session expired.") from exc
                if reconciled > start:
                    return reconciled
                await asyncio.sleep(2**retry)
                continue
            if response.status_code in {200, 201}:
                return self._json(response)
            if response.status_code == 308:
                match = _RANGE.fullmatch(response.headers.get("Range", ""))
                return int(match.group(1)) + 1 if match else 0
            if response.status_code in _RETRYABLE and retry < 4:
                reconciled = await self._resume_position(session_url, total, token)
                if isinstance(reconciled, dict):
                    return reconciled
                if reconciled is None:
                    raise SocialProviderUnavailableError("YouTube resumable upload session expired.")
                if reconciled > start:
                    return reconciled
                await asyncio.sleep(2**retry)
                continue
            self._raise_provider_error(response)
        raise SocialProviderUnavailableError("YouTube upload chunk retry budget was exhausted.")

    async def _api_request(self, method: str, url: str, token: dict[str, Any], **kwargs: Any) -> httpx.Response:
        headers = dict(kwargs.pop("headers", {}))
        headers["Authorization"] = self._bearer(token)
        return await self._request(method, url, headers=headers, **kwargs)

    async def _request(self, method: str, url: str, *, oauth: bool = False, **kwargs: Any) -> httpx.Response:
        try:
            response = await self._client.request(method, url, **kwargs)
        except httpx.TimeoutException as exc:
            raise SocialProviderUnavailableError("YouTube provider request timed out.") from exc
        except httpx.RequestError as exc:
            raise SocialProviderUnavailableError("YouTube provider request failed.") from exc
        if response.status_code >= 400:
            self._raise_provider_error(response, oauth=oauth)
        return response

    @staticmethod
    def _json(response: httpx.Response) -> dict[str, Any]:
        try:
            value = response.json()
        except ValueError as exc:
            raise SocialPublishFailedError("YouTube returned an invalid response.") from exc
        if not isinstance(value, dict):
            raise SocialPublishFailedError("YouTube returned an invalid response.")
        return value

    def _raise_provider_error(self, response: httpx.Response, *, oauth: bool = False) -> None:
        try:
            payload = response.json()
        except ValueError:
            payload = {}
        error = payload.get("error") if isinstance(payload, dict) else {}
        detail = error if isinstance(error, dict) else {}
        reasons = {
            item.get("reason")
            for item in detail.get("errors", [])
            if isinstance(item, dict) and isinstance(item.get("reason"), str)
        }
        logger.warning(
            "youtube_provider_error",
            extra={
                "provider": "youtube",
                "provider_status": response.status_code,
                "provider_reasons": sorted(reasons),
                "oauth": oauth,
            },
        )
        # Never pass arbitrary upstream text through. Google messages may
        # contain user-provided metadata; stable messages remain safe to log.
        if response.status_code == 401:
            raise SocialReauthRequiredError("YouTube authorization is no longer valid.")
        if response.status_code == 403:
            if reasons & {"quotaExceeded", "dailyLimitExceeded", "userRateLimitExceeded"}:
                raise SocialProviderQuotaError("YouTube API quota is exhausted.")
            raise SocialPermissionDeniedError("YouTube denied the requested operation.")
        if response.status_code == 429:
            if reasons & {"quotaExceeded", "dailyLimitExceeded"}:
                raise SocialProviderQuotaError("YouTube API quota is exhausted.")
            raise SocialRateLimitedError("YouTube rate limit was reached.")
        if response.status_code in {500, 502, 503, 504}:
            raise SocialProviderUnavailableError("YouTube is temporarily unavailable.")
        if oauth and response.status_code == 400:
            raise SocialReauthRequiredError("Google rejected the OAuth authorization response.")
        if response.status_code == 400:
            raise SocialPublishFailedError("YouTube rejected the supplied video metadata or upload request.")
        raise SocialPublishFailedError("YouTube provider request failed.")

    @staticmethod
    def _video_result(video: dict[str, Any]) -> dict[str, Any]:
        video_id = video.get("id")
        if not isinstance(video_id, str) or not video_id:
            raise SocialPublishFailedError("YouTube upload completed without a video ID.")
        return {"id": video_id, "url": f"https://www.youtube.com/watch?v={video_id}"}

    @staticmethod
    def _bearer(token: dict[str, Any]) -> str:
        access_token = token.get("access_token")
        if not isinstance(access_token, str) or not access_token:
            raise SocialReauthRequiredError("The YouTube account has no access token.")
        return f"Bearer {access_token}"

    @staticmethod
    def _is_google_upload_url(value: str) -> bool:
        parsed = urlparse(value)
        return parsed.scheme == "https" and parsed.hostname in {"www.googleapis.com", "upload.youtube.com"} and parsed.path.startswith("/upload/youtube/")

    @staticmethod
    def _int(value: object) -> int | None:
        try:
            return int(str(value))
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _log(event: str, **fields: Any) -> None:
        logger.info(event, extra={"provider": "youtube", **fields})
