"""Official TikTok Login Kit and Content Posting Direct Post adapter."""

from __future__ import annotations

import asyncio
import os
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlencode, urlparse

import aiofiles
import httpx

from app.core.config import Settings
from app.social.domain.capabilities import ProviderCapabilities
from app.social.domain.enums import ConnectionStrategy, Provider
from app.social.domain.errors import (
    SocialCapabilityUnsupportedError,
    SocialMediaInvalidError,
    SocialPermissionDeniedError,
    SocialProviderUnavailableError,
    SocialPublishFailedError,
    SocialRateLimitedError,
    SocialReauthRequiredError,
)
from app.social.providers.oauth import OAuthFoundationAdapter
from app.social.security import public_provider_data

_TIKTOK_OPEN_API = "https://open.tiktokapis.com"
_TOKEN_ENDPOINT = f"{_TIKTOK_OPEN_API}/v2/oauth/token/"
_REVOKE_ENDPOINT = f"{_TIKTOK_OPEN_API}/v2/oauth/revoke/"
_USER_INFO_ENDPOINT = f"{_TIKTOK_OPEN_API}/v2/user/info/"
_CREATOR_INFO_ENDPOINT = f"{_TIKTOK_OPEN_API}/v2/post/publish/creator_info/query/"
_DIRECT_POST_INIT_ENDPOINT = f"{_TIKTOK_OPEN_API}/v2/post/publish/video/init/"
_PUBLISH_STATUS_ENDPOINT = f"{_TIKTOK_OPEN_API}/v2/post/publish/status/fetch/"
_VIDEO_QUERY_ENDPOINT = f"{_TIKTOK_OPEN_API}/v2/video/query/"
_USER_FIELDS = "open_id,union_id,avatar_url,display_name"
_VIDEO_ANALYTICS_FIELDS = (
    "id,create_time,share_url,title,video_description,duration,height,width,"
    "like_count,comment_count,share_count,view_count"
)
_RETRYABLE = frozenset({429, 500, 502, 503, 504})
_MIN_CHUNK = 5_000_000
_MAX_CHUNK = 64_000_000
_MAX_FINAL_CHUNK = 128_000_000
_MAX_VIDEO_SIZE = 4_000_000_000
_MAX_VIDEO_DURATION = 600.0
_CONTENT_RANGE = re.compile(r"bytes\s+0-(\d+)/(\d+)", re.IGNORECASE)
_MEDIA_FAILURES = frozenset(
    {
        "file_format_check_failed",
        "duration_check_failed",
        "frame_rate_check_failed",
        "picture_size_check_failed",
    }
)


class TikTokProvider(OAuthFoundationAdapter):
    """TikTok Web Login Kit plus audited Direct Post video publishing."""

    authorization_endpoint = "https://www.tiktok.com/v2/auth/authorize/"
    pkce_supported = False

    def __init__(
        self, settings: Settings, *, http_client: httpx.AsyncClient | None = None
    ) -> None:
        self.settings = settings
        self.reconciliation_poll_seconds = settings.tiktok_processing_poll_seconds
        self.client_id = settings.tiktok_client_key
        self._client_secret = (
            settings.tiktok_client_secret.get_secret_value()
            if settings.tiktok_client_secret
            else ""
        )
        self.redirect_uri = settings.tiktok_redirect_uri.strip()
        self.configuration_ready = bool(
            self.client_id and self._client_secret and self.redirect_uri
        )
        self._client = http_client or httpx.AsyncClient(
            timeout=httpx.Timeout(settings.tiktok_request_timeout_seconds),
            follow_redirects=False,
        )
        self._owns_client = http_client is None
        # Capability advertisement is fail-closed until both the operator gate
        # and complete backend credentials/callback configuration are present.
        direct_post = settings.tiktok_direct_post_enabled and self.configuration_ready
        self.capabilities = ProviderCapabilities(
            provider=Provider.TIKTOK,
            connection_strategy=ConnectionStrategy.OAUTH,
            implementation_status="implemented",
            account_types=["creator"],
            required_scopes=["user.info.basic"],
            optional_scopes=["video.publish", "video.list"],
            publishing_required_scopes=["video.publish"] if direct_post else [],
            # TikTok Display API video/query is independently authorized. The
            # normal connection and publishing flows never request video.list.
            analytics=self.configuration_ready,
            analytics_required_scopes=["video.list"] if self.configuration_ready else [],
            video=direct_post,
            video_upload=direct_post,
            video_status=direct_post,
            direct_publish=direct_post,
            # MediaRouter dispatches scheduled jobs at the canonical UTC time.
            # TikTok currently exposes no native scheduling parameter.
            scheduled_publish=direct_post,
            native_scheduling=False,
            delete_post=False,
            publish_metadata_schema=(
                {
                    "namespace": "tiktok",
                    "media_types": ["video"],
                    "fields": [
                        {"name": "title", "label": "Caption", "type": "text", "required": False, "max_length": 2200},
                        {"name": "privacy_level", "label": "Privacy", "type": "select", "required": True, "options_source": "privacy_level_options"},
                        {"name": "disable_comment", "label": "Disable comments", "type": "boolean", "required": False},
                        {"name": "disable_duet", "label": "Disable Duet", "type": "boolean", "required": False},
                        {"name": "disable_stitch", "label": "Disable Stitch", "type": "boolean", "required": False},
                        {"name": "brand_content_toggle", "label": "Paid partnership", "type": "boolean", "required": True},
                        {"name": "brand_organic_toggle", "label": "Promotes own brand", "type": "boolean", "required": True},
                        {"name": "is_aigc", "label": "AI-generated content", "type": "boolean", "required": True},
                        {"name": "music_usage_confirmed", "label": "I agree to TikTok's Music Usage Confirmation", "type": "confirmation", "required": True},
                    ],
                }
                if direct_post
                else {}
            ),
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
            raise SocialProviderUnavailableError(
                "TikTok OAuth credentials are not configured."
            )
        scopes = list(
            dict.fromkeys(
                [*self.capabilities.required_scopes, *(additional_scopes or [])]
            )
        )
        params = {
            "client_key": self.client_id,
            "response_type": "code",
            "redirect_uri": redirect_uri,
            "scope": ",".join(scopes),
            "state": state,
        }
        # Login Kit Web is a confidential-client flow and its current official
        # contract does not define the mobile/desktop code_verifier fields.
        del code_challenge
        return f"{self.authorization_endpoint}?{urlencode(params)}"

    async def exchange_code(
        self, *, code: str, redirect_uri: str, code_verifier: str | None = None
    ) -> dict[str, Any]:
        if not self.client_id or not self._client_secret:
            raise SocialProviderUnavailableError(
                "TikTok OAuth credentials are not configured."
            )
        del code_verifier
        return await self._token_request(
            {
                "client_key": self.client_id,
                "client_secret": self._client_secret,
                "code": code,
                "grant_type": "authorization_code",
                "redirect_uri": redirect_uri,
            }
        )

    async def refresh_token(self, token: dict[str, Any]) -> dict[str, Any]:
        refresh_token = token.get("refresh_token")
        if not isinstance(refresh_token, str) or not refresh_token:
            raise SocialReauthRequiredError(
                "The TikTok account requires reauthorization."
            )
        if not self.client_id or not self._client_secret:
            raise SocialProviderUnavailableError(
                "TikTok OAuth credentials are not configured."
            )
        return await self._token_request(
            {
                "client_key": self.client_id,
                "client_secret": self._client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            }
        )

    async def revoke_token(self, token: dict[str, Any]) -> None:
        access_token = token.get("access_token")
        if not isinstance(access_token, str) or not access_token:
            return
        if not self.client_id or not self._client_secret:
            raise SocialProviderUnavailableError(
                "TikTok OAuth credentials are not configured."
            )
        try:
            response = await self._client.post(
                _REVOKE_ENDPOINT,
                data={
                    "client_key": self.client_id,
                    "client_secret": self._client_secret,
                    "token": access_token,
                },
            )
        except httpx.TransportError as exc:
            raise SocialProviderUnavailableError(
                "TikTok token revocation is temporarily unavailable."
            ) from exc
        if response.is_success:
            return
        payload = self._response_payload(response, operation="token revocation")
        self._raise_tiktok_error(response, payload, operation="token revocation")

    async def get_account(self, token: dict[str, Any]) -> dict[str, Any]:
        payload = await self._authorized_get(
            _USER_INFO_ENDPOINT,
            token,
            params={"fields": _USER_FIELDS},
            operation="profile discovery",
        )
        data = payload.get("data")
        user = data.get("user") if isinstance(data, dict) else None
        if (
            not isinstance(user, dict)
            or not isinstance(user.get("open_id"), str)
            or not user["open_id"]
        ):
            raise SocialReauthRequiredError(
                "TikTok did not return an authenticated account identity."
            )
        open_id = user["open_id"]
        metadata = {
            "tiktok_open_id": open_id,
            "tiktok_union_id": (
                user.get("union_id")
                if isinstance(user.get("union_id"), str)
                else None
            ),
        }
        return {
            "external_account_id": open_id,
            "account_type": "creator",
            "username": None,
            "display_name": (
                user.get("display_name")
                if isinstance(user.get("display_name"), str)
                else None
            ),
            "avatar_url": (
                user.get("avatar_url")
                if isinstance(user.get("avatar_url"), str)
                else None
            ),
            "metadata": {
                key: value for key, value in metadata.items() if value is not None
            },
        }

    async def get_publish_options(self, token: dict[str, Any]) -> dict[str, Any]:
        self._ensure_direct_post_enabled()
        payload = await self._authorized_post(
            _CREATOR_INFO_ENDPOINT,
            token,
            json={},
            operation="creator information",
        )
        data = payload.get("data")
        if not isinstance(data, dict):
            raise SocialProviderUnavailableError(
                "TikTok returned invalid creator publishing options."
            )
        privacy = data.get("privacy_level_options")
        duration = data.get("max_video_post_duration_sec")
        if not isinstance(privacy, list) or not all(
            isinstance(item, str) and item for item in privacy
        ):
            raise SocialProviderUnavailableError(
                "TikTok returned invalid creator privacy options."
            )
        if (
            not isinstance(duration, (int, float))
            or isinstance(duration, bool)
            or duration <= 0
        ):
            raise SocialProviderUnavailableError(
                "TikTok returned an invalid creator duration limit."
            )
        disabled_options: dict[str, bool] = {}
        for name in ("comment_disabled", "duet_disabled", "stitch_disabled"):
            value = data.get(name)
            if not isinstance(value, bool):
                raise SocialProviderUnavailableError(
                    "TikTok returned invalid creator interaction options."
                )
            disabled_options[name] = value
        return {
            "privacy_level_options": privacy,
            **disabled_options,
            "max_video_post_duration_sec": min(float(duration), _MAX_VIDEO_DURATION),
            "creator_username": (
                data.get("creator_username")
                if isinstance(data.get("creator_username"), str)
                else None
            ),
            "creator_nickname": (
                data.get("creator_nickname")
                if isinstance(data.get("creator_nickname"), str)
                else None
            ),
        }

    async def validate_media(self, media: dict[str, Any]) -> None:
        self._ensure_direct_post_enabled()
        path = media.get("path")
        size = media.get("file_size")
        mime_type = str(media.get("mime_type") or "").lower()
        probe = media.get("probe") if isinstance(media.get("probe"), dict) else {}
        if (
            not isinstance(path, Path)
            or not path.is_file()
            or not os.access(path, os.R_OK)
        ):
            raise SocialMediaInvalidError("TikTok media asset is not readable.")
        try:
            actual_size = path.stat().st_size
        except OSError as exc:
            raise SocialMediaInvalidError(
                "TikTok media asset is not readable."
            ) from exc
        if actual_size != size:
            raise SocialMediaInvalidError(
                "TikTok media asset size changed after validation."
            )
        maximum = min(self.settings.max_upload_size, _MAX_VIDEO_SIZE)
        if not isinstance(size, int) or size <= 0 or size > maximum:
            raise SocialMediaInvalidError(
                "TikTok video size exceeds the configured or official limit."
            )
        if mime_type not in {"video/mp4", "video/quicktime", "video/webm"}:
            raise SocialMediaInvalidError(
                "TikTok supports registered MP4, MOV, or WebM video variants."
            )
        container = str(probe.get("container") or "").lower()
        if not any(value in container for value in ("mp4", "quicktime", "webm")):
            raise SocialMediaInvalidError(
                "TikTok video container is unsupported; create a compatible MediaRouter variant."
            )
        streams = probe.get("video_streams")
        if (
            not isinstance(streams, list)
            or not streams
            or not isinstance(streams[0], dict)
        ):
            raise SocialMediaInvalidError("TikTok media must contain a video stream.")
        codec = str(streams[0].get("codec") or "").lower()
        if codec not in {"h264", "hevc", "h265", "vp8", "vp9"}:
            raise SocialMediaInvalidError(
                "TikTok video codec is unsupported; create a compatible MediaRouter variant."
            )
        duration = probe.get("duration")
        if (
            not isinstance(duration, (int, float))
            or isinstance(duration, bool)
            or duration <= 0
            or duration > _MAX_VIDEO_DURATION
        ):
            raise SocialMediaInvalidError(
                "TikTok video duration must be positive and no longer than 10 minutes."
            )
        fps = probe.get("fps")
        if (
            not isinstance(fps, (int, float))
            or isinstance(fps, bool)
            or fps < 23
            or fps > 60
        ):
            raise SocialMediaInvalidError(
                "TikTok video frame rate must be between 23 and 60 FPS."
            )
        resolution = (
            probe.get("resolution")
            if isinstance(probe.get("resolution"), dict)
            else {}
        )
        width, height = resolution.get("width"), resolution.get("height")
        if (
            not isinstance(width, int)
            or not isinstance(height, int)
            or not 360 <= width <= 4096
            or not 360 <= height <= 4096
        ):
            raise SocialMediaInvalidError(
                "TikTok video width and height must each be between 360 and 4096 pixels."
            )
        aspect_ratio = width / height
        if not 0 < aspect_ratio < float("inf"):
            raise SocialMediaInvalidError("TikTok video aspect ratio is invalid.")
        audio_streams = probe.get("audio_streams")
        if audio_streams is not None and not isinstance(audio_streams, list):
            raise SocialMediaInvalidError("TikTok audio stream metadata is invalid.")
        # TikTok does not require an audio track. For present audio, accept the
        # codecs produced by MediaRouter's compatible MP4/WebM templates.
        for stream in audio_streams or []:
            if (
                not isinstance(stream, dict)
                or str(stream.get("codec") or "").lower()
                not in {"aac", "mp3", "opus", "vorbis"}
            ):
                raise SocialMediaInvalidError(
                    "TikTok audio codec is unsupported; create a compatible MediaRouter variant."
                )

    async def upload_media(
        self, token: dict[str, Any], media: dict[str, Any]
    ) -> dict[str, Any]:
        await self.validate_media(media)
        path = media["path"]
        assert isinstance(path, Path)
        total = int(media["file_size"])
        post_info = media.get("tiktok_post_info")
        if not isinstance(post_info, dict):
            raise SocialPublishFailedError(
                "Typed TikTok Direct Post metadata is required."
            )
        creator = await self.get_publish_options(token)
        self._validate_post_info(post_info, creator, media)
        persist = media.get("persist_provider_state")
        if persist is not None and not callable(persist):
            raise SocialPublishFailedError(
                "TikTok provider-state persistence is invalid."
            )
        heartbeat = media.get("heartbeat")
        if heartbeat is not None and not callable(heartbeat):
            raise SocialPublishFailedError("TikTok upload heartbeat is invalid.")
        state = (
            dict(media.get("provider_state"))
            if isinstance(media.get("provider_state"), dict)
            else {}
        )
        publish_id = state.get("tiktok_publish_id")
        upload_url = state.get("tiktok_upload_url")
        chunk_size = state.get("tiktok_chunk_size")
        chunk_count = state.get("tiktok_chunk_count")
        if not isinstance(publish_id, str) or not publish_id:
            if state.get("tiktok_init_started"):
                # TikTok has no client idempotency key or lookup-by-client-key
                # endpoint. Never repeat an init whose accepted outcome could
                # not be durably identified.
                raise SocialPublishFailedError(
                    "TikTok initialization outcome is unavailable; duplicate publishing was prevented."
                )
            if persist:
                await persist(
                    {
                        "tiktok_init_started": True,
                        "tiktok_video_size": total,
                    }
                )
            chunk_size, chunk_count = self._chunk_plan(total)
            payload = await self._authorized_post(
                _DIRECT_POST_INIT_ENDPOINT,
                token,
                json={
                    "post_info": post_info,
                    "source_info": {
                        "source": "FILE_UPLOAD",
                        "video_size": total,
                        "chunk_size": chunk_size,
                        "total_chunk_count": chunk_count,
                    },
                },
                operation="Direct Post initialization",
            )
            data = payload.get("data")
            if not isinstance(data, dict):
                raise SocialProviderUnavailableError(
                    "TikTok did not return a Direct Post upload session."
                )
            publish_id = data.get("publish_id")
            upload_url = data.get("upload_url")
            if not isinstance(publish_id, str) or not publish_id:
                raise SocialProviderUnavailableError(
                    "TikTok did not return a Direct Post publish ID."
                )
            if not isinstance(upload_url, str) or not self._is_upload_url(upload_url):
                raise SocialProviderUnavailableError(
                    "TikTok did not return a trusted upload URL."
                )
            state = {
                "tiktok_init_started": True,
                "tiktok_publish_id": publish_id,
                "tiktok_upload_url": upload_url,
                "tiktok_video_size": total,
                "tiktok_chunk_size": chunk_size,
                "tiktok_chunk_count": chunk_count,
                "tiktok_uploaded_bytes": 0,
            }
            if persist:
                await persist(state)
        else:
            if state.get("tiktok_video_size") != total:
                raise SocialMediaInvalidError(
                    "TikTok retry media does not match the initialized upload."
                )
            status = await self.get_publish_status(token, publish_id)
            if status["status"] == "published":
                return {"id": publish_id, "metadata": status.get("metadata", {})}
            if status["status"] == "failed":
                raise self.publish_failure(status)
            uploaded = status.get("metadata", {}).get("uploaded_bytes")
            if isinstance(uploaded, int) and uploaded >= total:
                return {"id": publish_id}
            if isinstance(uploaded, int) and uploaded >= 0:
                state["tiktok_uploaded_bytes"] = uploaded

        if not isinstance(upload_url, str) or not self._is_upload_url(upload_url):
            raise SocialProviderUnavailableError(
                "TikTok upload session cannot be safely resumed."
            )
        if not isinstance(chunk_size, int) or not isinstance(chunk_count, int):
            raise SocialProviderUnavailableError(
                "TikTok upload session has invalid chunk metadata."
            )
        position = state.get("tiktok_uploaded_bytes", 0)
        if not isinstance(position, int) or position < 0 or position > total:
            raise SocialProviderUnavailableError(
                "TikTok returned an invalid upload position."
            )
        if position < total and position % chunk_size != 0:
            raise SocialProviderUnavailableError(
                "TikTok upload position cannot be safely resumed."
            )
        try:
            await self._upload_chunks(
                token=token,
                publish_id=publish_id,
                upload_url=upload_url,
                path=path,
                mime_type=str(media["mime_type"]),
                total=total,
                chunk_size=chunk_size,
                chunk_count=chunk_count,
                position=position,
                persist=persist,
                state=state,
                heartbeat=heartbeat,
            )
        except OSError as exc:
            raise SocialMediaInvalidError(
                "TikTok media asset could not be read during upload."
            ) from exc
        return {"id": publish_id}

    async def publish(
        self, token: dict[str, Any], payload: dict[str, Any]
    ) -> dict[str, Any]:
        del token
        upload = payload.get("upload")
        if not isinstance(upload, dict) or not isinstance(upload.get("id"), str):
            raise SocialPublishFailedError(
                "TikTok upload did not return a publish ID."
            )
        # Direct Post is initiated by /video/init and starts processing after
        # the final upload chunk. There is no second publish endpoint.
        return dict(upload)

    async def get_publish_status(
        self, token: dict[str, Any], external_id: str
    ) -> dict[str, Any]:
        self._ensure_direct_post_enabled()
        response = await self._authorized_request(
            "POST",
            _PUBLISH_STATUS_ENDPOINT,
            token,
            json={"publish_id": external_id},
        )
        payload = self._response_payload(response, operation="publish status")
        error = payload.get("error")
        code = str(error.get("code", "")).lower() if isinstance(error, dict) else ""
        if response.status_code == 400 and code == "invalid_publish_id":
            return {
                "id": external_id,
                "status": "unavailable",
                "metadata": {"provider_status": "INVALID_PUBLISH_ID"},
            }
        self._raise_tiktok_error(response, payload, operation="publish status")
        data = payload.get("data")
        if not isinstance(data, dict):
            raise SocialProviderUnavailableError(
                "TikTok returned an invalid publish status."
            )
        provider_status = str(data.get("status") or "").upper()
        if provider_status == "PUBLISH_COMPLETE":
            normalized = "published"
        elif provider_status in {
            "PROCESSING_UPLOAD",
            "PROCESSING_DOWNLOAD",
            "SEND_TO_USER_INBOX",
        }:
            normalized = "processing"
        elif provider_status == "FAILED":
            normalized = "failed"
        else:
            normalized = "unavailable"
        public_ids = data.get("publicaly_available_post_id")
        if not isinstance(public_ids, list):
            # Accept the corrected spelling defensively if TikTok fixes the
            # long-standing response-field typo without a version bump.
            public_ids = data.get("publicly_available_post_id")
        metadata: dict[str, object] = {
            "provider_status": provider_status or None,
            "fail_reason": (
                data.get("fail_reason")
                if isinstance(data.get("fail_reason"), str)
                else None
            ),
            "uploaded_bytes": (
                data.get("uploaded_bytes")
                if isinstance(data.get("uploaded_bytes"), int)
                else None
            ),
            "public_post_ids": (
                [str(item) for item in public_ids]
                if isinstance(public_ids, list)
                else []
            ),
        }
        return {
            "id": external_id,
            "status": normalized,
            "metadata": {
                key: value for key, value in metadata.items() if value is not None
            },
        }

    async def get_metrics(
        self, token: dict[str, Any], external_id: str
    ) -> dict[str, Any]:
        """Return only TikTok video metrics documented by Display API v2.

        `external_id` must be the publicly available video ID returned by the
        Content Posting status endpoint, not the private Direct Post
        `publish_id`. AnalyticsService resolves that identity from safe target
        metadata before calling this adapter.
        """

        if not self.configuration_ready:
            raise SocialCapabilityUnsupportedError(
                "TikTok analytics are unavailable until the provider is configured."
            )
        if not external_id or len(external_id) > 255:
            raise SocialPublishFailedError("TikTok analytics video ID is invalid.")
        response = await self._authorized_request(
            "POST",
            _VIDEO_QUERY_ENDPOINT,
            token,
            params={"fields": _VIDEO_ANALYTICS_FIELDS},
            json={"filters": {"video_ids": [external_id]}},
        )
        payload = self._response_payload(response, operation="video analytics")
        self._raise_tiktok_error(response, payload, operation="video analytics")
        data = payload.get("data")
        videos = data.get("videos") if isinstance(data, dict) else None
        if not isinstance(videos, list):
            raise SocialProviderUnavailableError(
                "TikTok returned an invalid video analytics response."
            )
        video = next(
            (
                item
                for item in videos
                if isinstance(item, dict) and str(item.get("id") or "") == external_id
            ),
            None,
        )
        if video is None:
            return {
                "status": "unavailable",
                "reason": "TIKTOK_VIDEO_NOT_AVAILABLE_TO_AUTHORIZED_USER",
            }

        result: dict[str, Any] = {
            "status": "available",
            "raw_metrics": public_provider_data(dict(video)),
        }
        for provider_name, normalized_name in (
            ("view_count", "views"),
            ("like_count", "likes"),
            ("comment_count", "comments"),
            ("share_count", "shares"),
        ):
            value = video.get(provider_name)
            if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
                result[normalized_name] = value
        created = video.get("create_time")
        if isinstance(created, int) and not isinstance(created, bool) and created >= 0:
            result["published_at"] = created
        if isinstance(video.get("share_url"), str):
            result["url"] = video["share_url"]
        return result

    def publish_failure(self, result: dict[str, Any]) -> Exception:
        metadata = result.get("metadata") if isinstance(result.get("metadata"), dict) else {}
        reason = str(metadata.get("fail_reason") or "").lower()
        if reason in _MEDIA_FAILURES:
            return SocialMediaInvalidError(
                "TikTok rejected media that does not meet its current restrictions."
            )
        if reason == "auth_removed":
            return SocialReauthRequiredError(
                "The TikTok account requires reauthorization."
            )
        if reason in {"internal", "video_pull_failed", "photo_pull_failed"}:
            return SocialProviderUnavailableError(
                "TikTok publishing is temporarily unavailable."
            )
        if result.get("status") == "unavailable":
            return SocialProviderUnavailableError(
                "TikTok publish status is unavailable."
            )
        return SocialPublishFailedError(
            "TikTok rejected the publishing request."
        )

    async def _upload_chunks(
        self,
        *,
        token: dict[str, Any],
        publish_id: str,
        upload_url: str,
        path: Path,
        mime_type: str,
        total: int,
        chunk_size: int,
        chunk_count: int,
        position: int,
        persist: Any,
        state: dict[str, object],
        heartbeat: Any,
    ) -> None:
        async with aiofiles.open(path, "rb") as source:
            await source.seek(position)
            while position < total:
                if heartbeat:
                    await heartbeat()
                index = position // chunk_size
                if index >= chunk_count:
                    raise SocialProviderUnavailableError(
                        "TikTok upload exceeded its initialized chunk count."
                    )
                length = total - position if index == chunk_count - 1 else chunk_size
                if length <= 0 or length > _MAX_FINAL_CHUNK:
                    raise SocialProviderUnavailableError(
                        "TikTok upload chunk plan is invalid."
                    )
                chunk = await source.read(length)
                if len(chunk) != length:
                    raise SocialMediaInvalidError(
                        "TikTok upload file ended before its registered size."
                    )
                position = await self._put_chunk(
                    token=token,
                    publish_id=publish_id,
                    upload_url=upload_url,
                    chunk=chunk,
                    start=position,
                    total=total,
                    mime_type=mime_type,
                )
                await source.seek(position)
                state["tiktok_uploaded_bytes"] = position
                if persist:
                    await persist(state)

    async def _put_chunk(
        self,
        *,
        token: dict[str, Any],
        publish_id: str,
        upload_url: str,
        chunk: bytes,
        start: int,
        total: int,
        mime_type: str,
    ) -> int:
        end = start + len(chunk) - 1
        for attempt in range(4):
            try:
                response = await self._client.put(
                    upload_url,
                    content=chunk,
                    headers={
                        "Content-Type": mime_type,
                        "Content-Length": str(len(chunk)),
                        "Content-Range": f"bytes {start}-{end}/{total}",
                    },
                )
            except (httpx.TimeoutException, httpx.RequestError) as exc:
                reconciled = await self._reconcile_uploaded_bytes(
                    token, publish_id, start
                )
                if reconciled > start:
                    return reconciled
                if attempt == 3:
                    raise SocialProviderUnavailableError(
                        "TikTok upload chunk could not be delivered."
                    ) from exc
                await asyncio.sleep(2**attempt)
                continue
            if response.status_code == 201:
                return total
            if response.status_code == 206:
                received = self._range_position(response.headers.get("Content-Range"))
                next_position = received if received is not None else end + 1
                if next_position != end + 1:
                    raise SocialProviderUnavailableError(
                        "TikTok returned an inconsistent upload byte range."
                    )
                return next_position
            if response.status_code in _RETRYABLE:
                reconciled = await self._reconcile_uploaded_bytes(
                    token, publish_id, start
                )
                if reconciled > start:
                    return reconciled
                if attempt < 3:
                    await asyncio.sleep(2**attempt)
                    continue
                raise SocialProviderUnavailableError(
                    "TikTok upload is temporarily unavailable."
                )
            if response.status_code == 401:
                raise SocialReauthRequiredError(
                    "The TikTok upload session requires reauthorization."
                )
            if response.status_code in {403, 404}:
                if response.status_code == 403:
                    raise SocialPermissionDeniedError(
                        "TikTok denied permission to upload this post."
                    )
                raise SocialPublishFailedError(
                    "TikTok upload session expired before completion."
                )
            if response.status_code in {400, 416}:
                raise SocialMediaInvalidError(
                    "TikTok rejected the upload byte range or media chunk."
                )
            raise SocialPublishFailedError("TikTok upload request failed.")
        raise SocialProviderUnavailableError(
            "TikTok upload retry budget was exhausted."
        )

    async def _reconcile_uploaded_bytes(
        self, token: dict[str, Any], publish_id: str, fallback: int
    ) -> int:
        status = await self.get_publish_status(token, publish_id)
        metadata = (
            status.get("metadata")
            if isinstance(status.get("metadata"), dict)
            else {}
        )
        uploaded = metadata.get("uploaded_bytes")
        return uploaded if isinstance(uploaded, int) and uploaded >= 0 else fallback

    async def _token_request(self, form: dict[str, str]) -> dict[str, Any]:
        try:
            response = await self._client.post(_TOKEN_ENDPOINT, data=form)
        except httpx.TransportError as exc:
            raise SocialProviderUnavailableError(
                "TikTok OAuth is temporarily unavailable."
            ) from exc
        payload = self._response_payload(response, operation="OAuth")
        self._raise_tiktok_error(response, payload, operation="OAuth")
        if not isinstance(payload.get("access_token"), str) or not payload["access_token"]:
            raise SocialReauthRequiredError("TikTok did not return an access token.")
        return payload

    async def _authorized_get(
        self,
        url: str,
        token: dict[str, Any],
        *,
        params: dict[str, str],
        operation: str,
    ) -> dict[str, Any]:
        response = await self._authorized_request(
            "GET", url, token, params=params
        )
        payload = self._response_payload(response, operation=operation)
        self._raise_tiktok_error(response, payload, operation=operation)
        return payload

    async def _authorized_post(
        self,
        url: str,
        token: dict[str, Any],
        *,
        json: dict[str, object],
        operation: str,
    ) -> dict[str, Any]:
        response = await self._authorized_request(
            "POST", url, token, json=json
        )
        payload = self._response_payload(response, operation=operation)
        self._raise_tiktok_error(response, payload, operation=operation)
        return payload

    async def _authorized_request(
        self,
        method: str,
        url: str,
        token: dict[str, Any],
        **kwargs: Any,
    ) -> httpx.Response:
        access_token = self._access_token(token)
        headers = dict(kwargs.pop("headers", {}))
        headers["Authorization"] = f"Bearer {access_token}"
        headers.setdefault("Content-Type", "application/json; charset=UTF-8")
        try:
            return await self._client.request(
                method, url, headers=headers, **kwargs
            )
        except httpx.TransportError as exc:
            raise SocialProviderUnavailableError(
                "TikTok provider request is temporarily unavailable."
            ) from exc

    def _validate_post_info(
        self,
        post_info: dict[str, object],
        creator: dict[str, Any],
        media: dict[str, Any],
    ) -> None:
        privacy = post_info.get("privacy_level")
        options = creator.get("privacy_level_options")
        if not isinstance(options, list) or privacy not in options:
            raise SocialPermissionDeniedError(
                "The selected TikTok privacy level is unavailable for this creator."
            )
        for field in ("comment", "duet", "stitch"):
            if creator.get(f"{field}_disabled") and not post_info.get(
                f"disable_{field}"
            ):
                raise SocialPermissionDeniedError(
                    f"TikTok requires {field} to remain disabled for this creator."
                )
        probe = media.get("probe") if isinstance(media.get("probe"), dict) else {}
        duration = probe.get("duration")
        maximum = creator.get("max_video_post_duration_sec")
        if (
            isinstance(duration, (int, float))
            and isinstance(maximum, (int, float))
            and duration > maximum
        ):
            raise SocialMediaInvalidError(
                "TikTok video exceeds this creator's current duration limit."
            )
        cover = post_info.get("video_cover_timestamp_ms")
        if (
            isinstance(cover, int)
            and isinstance(duration, (int, float))
            and cover >= duration * 1000
        ):
            raise SocialMediaInvalidError(
                "TikTok cover timestamp must fall within the video duration."
            )

        if (
            post_info.get("brand_content_toggle")
            and privacy != "PUBLIC_TO_EVERYONE"
        ):
            raise SocialPermissionDeniedError(
                "TikTok branded content requires public visibility."
            )

    def _ensure_direct_post_enabled(self) -> None:
        if (
            not self.settings.tiktok_direct_post_enabled
            or not self.configuration_ready
        ):
            raise SocialCapabilityUnsupportedError(
                "TikTok Direct Post is not enabled for this approved application."
            )

    def _chunk_plan(self, total: int) -> tuple[int, int]:
        if total <= _MAX_CHUNK:
            return total, 1
        chunk_size = min(
            max(_MIN_CHUNK, self.settings.tiktok_upload_chunk_bytes), _MAX_CHUNK
        )
        count = total // chunk_size
        final_size = total - (count - 1) * chunk_size
        if count < 1 or count > 1000 or final_size > _MAX_FINAL_CHUNK:
            raise SocialMediaInvalidError(
                "TikTok video cannot be represented by a supported upload chunk plan."
            )
        return chunk_size, count

    @staticmethod
    def _range_position(value: str | None) -> int | None:
        if not value:
            return None
        match = _CONTENT_RANGE.search(value)
        return int(match.group(1)) + 1 if match else None

    @staticmethod
    def _is_upload_url(value: str) -> bool:
        parsed = urlparse(value)
        return (
            parsed.scheme == "https"
            and parsed.username is None
            and parsed.password is None
            and parsed.hostname is not None
            and parsed.hostname == "open-upload.tiktokapis.com"
            and parsed.path.startswith("/video/")
        )

    @staticmethod
    def _access_token(token: dict[str, Any]) -> str:
        access_token = token.get("access_token")
        if not isinstance(access_token, str) or not access_token:
            raise SocialReauthRequiredError(
                "The TikTok account requires reauthorization."
            )
        return access_token

    @staticmethod
    def _response_payload(
        response: httpx.Response, *, operation: str
    ) -> dict[str, Any]:
        try:
            payload = response.json()
        except ValueError as exc:
            raise SocialProviderUnavailableError(
                f"TikTok returned an invalid {operation} response."
            ) from exc
        if not isinstance(payload, dict):
            raise SocialProviderUnavailableError(
                f"TikTok returned an invalid {operation} response."
            )
        return payload

    @staticmethod
    def _raise_tiktok_error(
        response: httpx.Response, payload: dict[str, Any], *, operation: str
    ) -> None:
        error = payload.get("error")
        if isinstance(error, dict):
            code = str(error.get("code", "")).lower()
        elif isinstance(error, str):
            code = error.lower()
        else:
            code = ""
        if response.is_success and code in {"", "ok"}:
            return
        if response.status_code == 401 or code in {
            "access_token_invalid",
            "access_token_expired",
            "authorization_revoked",
            "auth_removed",
            "invalid_grant",
            "invalid_code",
            "invalid_token",
        }:
            raise SocialReauthRequiredError(
                "The TikTok account requires reauthorization."
            )
        if operation == "OAuth" and response.status_code == 400:
            if code in {"access_denied", "invalid_scope"}:
                raise SocialPermissionDeniedError(
                    "TikTok OAuth authorization was denied."
                )
            if code in {"invalid_request", "invalid_authorization_code"}:
                raise SocialReauthRequiredError(
                    "The TikTok authorization code is invalid or expired."
                )
        if response.status_code == 403 or code in {
            "scope_not_authorized",
            "permission_denied",
            "access_not_allowed",
            "token_not_authorized_for_specified_publish_id",
        }:
            raise SocialPermissionDeniedError(
                f"TikTok {operation} permission was denied."
            )
        if response.status_code == 429 or "rate" in code or "quota" in code:
            raise SocialRateLimitedError(
                f"TikTok {operation} rate limit reached."
            )
        if response.status_code >= 500 or code in {
            "internal",
            "internal_error",
            "server_error",
        }:
            raise SocialProviderUnavailableError(
                f"TikTok {operation} is temporarily unavailable."
            )
        if code in _MEDIA_FAILURES or code in {
            "invalid_file_upload",
            "video_size_check_failed",
        }:
            raise SocialMediaInvalidError(
                "TikTok rejected media that does not meet its restrictions."
            )
        if response.status_code == 400 or code in {
            "invalid_param",
            "invalid_request",
            "spam_risk",
            "spam_risk_text",
            "spam_risk_too_many_posts",
            "spam_risk_user_banned_from_posting",
        }:
            raise SocialPublishFailedError(
                f"TikTok rejected the {operation} request."
            )
        raise SocialProviderUnavailableError(
            f"TikTok {operation} request was rejected."
        )
