"""Official X API v2 OAuth, media upload, and post publishing adapter."""

from __future__ import annotations

import asyncio
import base64
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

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
from app.social.schemas.x import XPostMetadata
from app.social.security import public_provider_data

_X_TOKEN_ENDPOINT = "https://api.x.com/2/oauth2/token"
_X_REVOKE_ENDPOINT = "https://api.x.com/2/oauth2/revoke"
_X_ME_ENDPOINT = "https://api.x.com/2/users/me"
_X_POSTS_ENDPOINT = "https://api.x.com/2/tweets"
_X_USER_POSTS_ENDPOINT = "https://api.x.com/2/users/{user_id}/tweets"
_X_POST_ENDPOINT = "https://api.x.com/2/tweets/{tweet_id}"
_X_MEDIA_UPLOAD_ENDPOINT = "https://api.x.com/2/media/upload"
_X_MEDIA_INITIALIZE_ENDPOINT = "https://api.x.com/2/media/upload/initialize"
_X_MEDIA_APPEND_ENDPOINT = "https://api.x.com/2/media/upload/{media_id}/append"
_X_MEDIA_FINALIZE_ENDPOINT = "https://api.x.com/2/media/upload/{media_id}/finalize"
_X_MEDIA_STATUS_ENDPOINT = "https://api.x.com/2/media/upload"
_X_USER_FIELDS = "created_at,description,profile_image_url,protected,verified"
_X_POST_FIELDS = "author_id,created_at,conversation_id,referenced_tweets,attachments"
_X_MEDIA_FIELDS = "media_key"
_X_ANALYTICS_POST_FIELDS = "author_id,created_at,public_metrics"
_X_ANALYTICS_MEDIA_FIELDS = "media_key,type,public_metrics"
_RETRYABLE_STATUS_CODES = frozenset({408, 500, 502, 503, 504})
_X_ID = re.compile(r"^[0-9]{1,19}$")
_IMAGE_MIME = frozenset({"image/jpeg", "image/png", "image/gif", "image/webp"})
_VIDEO_MIME = frozenset({"video/mp4"})
_MAX_IMAGE_BYTES = 5_000_000
_MAX_GIF_BYTES = 15_000_000
_MAX_VIDEO_BYTES = 512_000_000
_MAX_VIDEO_DURATION = 140.0


class XProvider(OAuthFoundationAdapter):
    """X OAuth 2.0 PKCE, media upload, and Create Post adapter.

    Provider credentials are supplied by OAuthService/TokenService. This
    adapter never reads the credential repository and never returns tokens.
    """

    authorization_endpoint = "https://x.com/i/oauth2/authorize"
    pkce_supported = True

    def __init__(
        self,
        settings: Settings,
        *,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings
        self.client_id = settings.x_client_id.strip()
        self._client_secret = (
            settings.x_client_secret.get_secret_value()
            if settings.x_client_secret
            else ""
        )
        self.redirect_uri = settings.x_redirect_uri.strip()
        self.configuration_ready = bool(
            self.client_id and self._client_secret and self.redirect_uri
        )
        self.publishing_ready = (
            settings.x_publishing_enabled and self.configuration_ready
        )
        self.reconciliation_poll_seconds = settings.x_media_processing_poll_seconds
        self._client = http_client or httpx.AsyncClient(
            timeout=httpx.Timeout(settings.x_request_timeout_seconds),
            follow_redirects=False,
        )
        self._owns_client = http_client is None
        self.capabilities = ProviderCapabilities(
            provider=Provider.X,
            connection_strategy=ConnectionStrategy.OAUTH,
            implementation_status="implemented",
            account_types=["user"],
            required_scopes=["tweet.read", "users.read", "offline.access"],
            analytics=self.configuration_ready,
            # Public post metrics use the tweet.read scope already requested by
            # the normal connection flow. Phase 5C never broadens OAuth consent
            # silently to restricted non-public, organic, or promoted metrics.
            analytics_required_scopes=(
                ["tweet.read"] if self.configuration_ready else []
            ),
            publishing_required_scopes=(
                ["tweet.write", "media.write"] if self.publishing_ready else []
            ),
            video=self.publishing_ready,
            video_upload=self.publishing_ready,
            video_status=self.publishing_ready,
            image=self.publishing_ready,
            direct_publish=self.publishing_ready,
            scheduled_publish=self.publishing_ready,
            native_scheduling=False,
            delete_post=self.publishing_ready,
            personal_publishing=self.publishing_ready,
            publish_metadata_schema=(
                {
                    "namespace": "x",
                    "media_types": ["image", "video"],
                    "max_attachments": 1,
                    "fields": [
                        {
                            "name": "text",
                            "label": "Text",
                            "type": "text",
                            "required": False,
                            "max_length": 280,
                        },
                        {
                            "name": "reply.in_reply_to_tweet_id",
                            "label": "Reply to tweet ID",
                            "type": "text",
                            "required": False,
                            "max_length": 19,
                        },
                        {
                            "name": "reply.auto_populate_reply_metadata",
                            "label": "Auto-populate reply metadata",
                            "type": "boolean",
                            "required": False,
                        },
                    ],
                    "quote_posts": False,
                    "native_scheduling": False,
                }
                if self.publishing_ready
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
        self._ensure_configured()
        if not code_challenge:
            raise SocialPermissionDeniedError("X OAuth PKCE verification is required.")
        return await super().get_authorization_url(
            state=state,
            redirect_uri=redirect_uri,
            code_challenge=code_challenge,
            additional_scopes=additional_scopes,
        )

    async def exchange_code(
        self,
        *,
        code: str,
        redirect_uri: str,
        code_verifier: str | None = None,
    ) -> dict[str, Any]:
        self._ensure_configured()
        if not code_verifier:
            raise SocialPermissionDeniedError("X OAuth PKCE verification is required.")
        return await self._token_request(
            {
                "code": code,
                "grant_type": "authorization_code",
                "redirect_uri": redirect_uri,
                "code_verifier": code_verifier,
            },
            operation="authorization code exchange",
        )

    async def refresh_token(self, token: dict[str, Any]) -> dict[str, Any]:
        self._ensure_configured()
        refresh_token = token.get("refresh_token")
        if not isinstance(refresh_token, str) or not refresh_token:
            raise SocialReauthRequiredError("The X account requires reauthorization.")
        return await self._token_request(
            {"refresh_token": refresh_token, "grant_type": "refresh_token"},
            operation="token refresh",
        )

    async def revoke_token(self, token: dict[str, Any]) -> None:
        self._ensure_configured()
        value = token.get("refresh_token") or token.get("access_token")
        if not isinstance(value, str) or not value:
            return
        try:
            response = await self._client.post(
                _X_REVOKE_ENDPOINT,
                data={"token": value},
                auth=httpx.BasicAuth(self.client_id, self._client_secret),
            )
        except httpx.TransportError as exc:
            raise SocialProviderUnavailableError(
                "X token revocation is temporarily unavailable."
            ) from exc
        if response.status_code in {200, 204, 400}:
            return
        self._raise_x_error(response, operation="token revocation")

    async def get_account(self, token: dict[str, Any]) -> dict[str, Any]:
        payload = await self._authorized_json(
            "GET",
            _X_ME_ENDPOINT,
            token,
            params={"user.fields": _X_USER_FIELDS},
            operation="account discovery",
        )
        user = payload.get("data")
        if not isinstance(user, dict):
            raise SocialProviderUnavailableError(
                "X returned an invalid account discovery response."
            )
        user_id = user.get("id")
        if not isinstance(user_id, str) or _X_ID.fullmatch(user_id) is None:
            raise SocialProviderUnavailableError(
                "X returned an account without a stable user ID."
            )
        metadata = public_provider_data(
            {
                "x_user_id": user_id,
                "created_at": user.get("created_at"),
                "verified": user.get("verified"),
                "protected": user.get("protected"),
                "description": user.get("description"),
            }
        )
        assert isinstance(metadata, dict)
        return {
            "external_account_id": user_id,
            "account_type": "user",
            "username": (
                user.get("username")
                if isinstance(user.get("username"), str)
                else None
            ),
            "display_name": (
                user.get("name") if isinstance(user.get("name"), str) else user_id
            ),
            "avatar_url": (
                user.get("profile_image_url")
                if isinstance(user.get("profile_image_url"), str)
                else None
            ),
            "metadata": metadata,
        }

    async def get_publish_options(self, token: dict[str, Any]) -> dict[str, Any]:
        """Expose only server-supported X publishing metadata."""

        del token
        if not self.capabilities.publish_supported:
            raise SocialCapabilityUnsupportedError("X publishing is unavailable.")
        return {
            "media_types": [
                "image/jpeg",
                "image/png",
                "image/gif",
                "image/webp",
                "video/mp4",
            ],
            "max_attachments": 1,
            "max_text_length": 280,
            "image_max_bytes": _MAX_IMAGE_BYTES,
            "animated_gif_max_bytes": _MAX_GIF_BYTES,
            "video_max_bytes": _MAX_VIDEO_BYTES,
            "video_max_duration_seconds": _MAX_VIDEO_DURATION,
            "native_scheduling": False,
            "quote_posts": False,
        }

    async def validate_media(self, media: dict[str, Any]) -> None:
        """Validate X's currently documented media contract before upload."""

        path = media.get("path")
        if path is None:
            return
        if not isinstance(path, Path) or not path.is_file():
            raise SocialMediaInvalidError("X media asset is not readable.")
        try:
            actual_size = path.stat().st_size
        except OSError as exc:
            raise SocialMediaInvalidError("X media asset is not readable.") from exc
        registered_size = media.get("file_size")
        if (
            not isinstance(registered_size, int)
            or isinstance(registered_size, bool)
            or actual_size != registered_size
        ):
            raise SocialMediaInvalidError("X media asset changed after registration.")
        mime_type = str(media.get("mime_type") or "").split(";", 1)[0].lower()
        probe = media.get("probe") if isinstance(media.get("probe"), dict) else {}
        streams = probe.get("video_streams")
        if not isinstance(streams, list) or not streams or not isinstance(streams[0], dict):
            raise SocialMediaInvalidError("X media must contain a decodable image or video stream.")
        resolution = probe.get("resolution") if isinstance(probe.get("resolution"), dict) else {}
        width, height = resolution.get("width"), resolution.get("height")
        if not isinstance(width, int) or not isinstance(height, int) or width <= 0 or height <= 0:
            raise SocialMediaInvalidError("X media dimensions are invalid.")
        container = str(probe.get("container") or "").lower()
        codec = str(streams[0].get("codec") or "").lower()
        if mime_type in _IMAGE_MIME:
            limit = _MAX_GIF_BYTES if mime_type == "image/gif" else _MAX_IMAGE_BYTES
            if actual_size > limit:
                raise SocialMediaInvalidError("X image exceeds the documented size limit.")
            allowed_codecs = {
                "image/jpeg": {"mjpeg", "jpeg"},
                "image/png": {"png"},
                "image/gif": {"gif"},
                "image/webp": {"webp"},
            }[mime_type]
            if codec not in allowed_codecs:
                raise SocialMediaInvalidError("X image codec does not match its MIME type.")
            if not container:
                raise SocialMediaInvalidError("X image container metadata is missing.")
            if mime_type == "image/gif" and (width > 1280 or height > 1080):
                raise SocialMediaInvalidError(
                    "X animated GIF dimensions must not exceed 1280x1080."
                )
            frame_count = streams[0].get("frame_count")
            if mime_type == "image/gif":
                if (
                    not isinstance(frame_count, int)
                    or isinstance(frame_count, bool)
                    or frame_count <= 0
                ):
                    raise SocialMediaInvalidError(
                        "X animated GIF frame count is unavailable."
                    )
                if frame_count > 350:
                    raise SocialMediaInvalidError(
                        "X animated GIFs must not exceed 350 frames."
                    )
                if width * height * frame_count > 300_000_000:
                    raise SocialMediaInvalidError(
                        "X animated GIFs must not exceed 300 million total pixels."
                    )
            return
        if mime_type not in _VIDEO_MIME:
            raise SocialMediaInvalidError("X supports JPG, PNG, GIF, WEBP, and MP4 media only.")
        if actual_size > _MAX_VIDEO_BYTES:
            raise SocialMediaInvalidError("X video exceeds the 512 MB documented limit.")
        if "mp4" not in container or codec not in {"h264", "avc1"}:
            raise SocialMediaInvalidError("X video must use an MP4 container with H.264 video.")
        duration = probe.get("duration")
        if not isinstance(duration, (int, float)) or isinstance(duration, bool):
            raise SocialMediaInvalidError("X video duration is unavailable.")
        if duration < 0.5 or duration > _MAX_VIDEO_DURATION:
            raise SocialMediaInvalidError("X video duration must be between 0.5 and 140 seconds.")
        fps = probe.get("fps")
        if (
            not isinstance(fps, (int, float))
            or isinstance(fps, bool)
            or fps <= 0
        ):
            raise SocialMediaInvalidError("X video frame rate is unavailable.")
        if fps > 60:
            raise SocialMediaInvalidError("X video frame rate must not exceed 60 FPS.")
        if width > 1280 or height > 1024 or width < 32 or height < 32:
            raise SocialMediaInvalidError("X video dimensions are outside the documented limits.")
        aspect_ratio = width / height
        if aspect_ratio < (1 / 3) or aspect_ratio > 3:
            raise SocialMediaInvalidError(
                "X video aspect ratio must be between 1:3 and 3:1."
            )
        pixel_format = str(streams[0].get("pixel_format") or "").lower()
        if "420" not in pixel_format:
            raise SocialMediaInvalidError("X video must use YUV 4:2:0 pixel format.")
        sample_aspect_ratio = str(
            streams[0].get("sample_aspect_ratio") or ""
        ).lower()
        if sample_aspect_ratio != "1:1":
            raise SocialMediaInvalidError("X video pixel aspect ratio must be 1:1.")
        field_order = str(streams[0].get("field_order") or "").lower()
        if field_order != "progressive":
            raise SocialMediaInvalidError("X video must use progressive scan.")
        audio_streams = probe.get("audio_streams")
        if isinstance(audio_streams, list) and audio_streams:
            audio = audio_streams[0] if isinstance(audio_streams[0], dict) else {}
            if str(audio.get("codec") or "").lower() not in {"aac", "mp4a"}:
                raise SocialMediaInvalidError("X video audio must use AAC.")
            audio_profile = str(audio.get("profile") or "").lower()
            if audio_profile not in {
                "lc",
                "aac lc",
                "low complexity",
            }:
                raise SocialMediaInvalidError(
                    "X video audio must use AAC Low Complexity."
                )
            channels = audio.get("channels")
            if (
                not isinstance(channels, int)
                or isinstance(channels, bool)
                or channels not in {1, 2}
            ):
                raise SocialMediaInvalidError("X video audio must be mono or stereo.")

    async def upload_media(self, token: dict[str, Any], media: dict[str, Any]) -> dict[str, Any]:
        await self.validate_media(media)
        path = media.get("path")
        state = dict(media.get("provider_state") or {})
        persist = media.get("persist_provider_state")
        if persist is not None and not callable(persist):
            raise SocialPublishFailedError("X provider-state persistence is invalid.")
        heartbeat = media.get("heartbeat")
        if heartbeat is not None and not callable(heartbeat):
            raise SocialPublishFailedError("X upload heartbeat is invalid.")
        if path is None:
            if persist:
                state.setdefault("x_publish_started_at", datetime.now(timezone.utc).isoformat())
                state.setdefault("x_post_submission_attempted", False)
                await persist(state)
            return {"identity_type": "none", "metadata": {}}
        assert isinstance(path, Path)
        mime_type = str(media.get("mime_type") or "").split(";", 1)[0].lower()
        if mime_type in _IMAGE_MIME and mime_type != "image/gif":
            return await self._upload_image(token, path, mime_type, state, persist)
        media_category = (
            "tweet_gif" if mime_type == "image/gif" else "tweet_video"
        )
        return await self._upload_chunked_media(
            token,
            path,
            mime_type,
            media_category,
            state,
            persist,
            heartbeat,
        )

    async def publish(self, token: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        if not self.capabilities.publish_supported:
            raise SocialCapabilityUnsupportedError("X publishing is unavailable.")
        metadata = payload.get("x_post_metadata")
        if not isinstance(metadata, dict):
            raise SocialPublishFailedError("Typed X post metadata is required.")
        post = XPostMetadata.model_validate(metadata)
        state = (
            payload.get("provider_state")
            if isinstance(payload.get("provider_state"), dict)
            else {}
        )
        upload = payload.get("upload") if isinstance(payload.get("upload"), dict) else {}
        media_ids = self._media_ids(upload, state)
        if media_ids and not self._media_keys(upload, state):
            raise SocialProviderUnavailableError(
                "X media recovery identity is unavailable; post creation was not attempted."
            )
        body = post.to_post_payload(media_ids or None)
        if "text" not in body and "media" not in body:
            raise SocialPublishFailedError("An X post requires text or media.")
        persist = payload.get("persist_provider_state")
        if persist is not None and not callable(persist):
            raise SocialPublishFailedError("X provider-state persistence is invalid.")
        if state.get("x_post_submission_attempted") is True:
            # X Create Post does not accept a caller-controlled idempotency
            # token. Once a request may have reached X, only reconciliation is
            # safe; sending the payload again could create a duplicate.
            raise SocialProviderUnavailableError(
                "X post creation has an uncertain prior outcome; reconciliation is required."
            )
        submission_state = {
            **state,
            "x_post_submission_attempted": True,
            "x_post_submission_started_at": datetime.now(timezone.utc).isoformat(),
        }
        if persist is None:
            raise SocialPublishFailedError(
                "X post creation requires durable provider-state persistence."
            )
        # Persist before the network request. If this database write fails the
        # provider is never called; if X accepts but the response or subsequent
        # database write is lost, the next worker run reconciles without
        # submitting another logical post.
        await persist(submission_state)
        try:
            response = await self._authorized_request(
                "POST",
                _X_POSTS_ENDPOINT,
                token,
                json=body,
                operation="post creation",
            )
        except (
            SocialCapabilityUnsupportedError,
            SocialMediaInvalidError,
            SocialPermissionDeniedError,
            SocialPublishFailedError,
            SocialRateLimitedError,
            SocialReauthRequiredError,
        ):
            # These responses prove that X rejected the request. Clear the
            # uncertainty marker so RetryService may safely retry a rate limit
            # or refreshed-token case. Transport failures and 5xx responses
            # deliberately retain the marker because acceptance is unknown.
            rejected_state = {
                **submission_state,
                "x_post_submission_attempted": False,
            }
            rejected_state.pop("x_post_submission_started_at", None)
            await persist(rejected_state)
            raise
        result = self._response_payload(response, operation="post creation")
        data = result.get("data")
        if (
            not isinstance(data, dict)
            or not isinstance(data.get("id"), str)
            or _X_ID.fullmatch(data["id"]) is None
        ):
            raise SocialProviderUnavailableError(
                "X returned an invalid created post response."
            )
        post_id = data["id"]
        return {
            "id": post_id,
            "url": f"https://x.com/i/web/status/{post_id}",
            "metadata": public_provider_data(
                {"text": data.get("text"), "media_ids": media_ids or []}
            ),
        }

    async def reconcile_pending_publish(
        self, token: dict[str, Any], payload: dict[str, Any]
    ) -> dict[str, Any] | None:
        """Find an X post accepted before the local target ID was persisted."""

        state = (
            payload.get("provider_state")
            if isinstance(payload.get("provider_state"), dict)
            else {}
        )
        submission_attempted = state.get("x_post_submission_attempted")
        if submission_attempted is False:
            # New jobs explicitly record that no Create Post request has been
            # sent yet. Avoid an unnecessary timeline read on the first run.
            return None
        started = state.get("x_post_submission_started_at") or state.get(
            "x_publish_started_at"
        )
        account_id = payload.get("provider_account_id")
        metadata = payload.get("x_post_metadata")
        if (
            not isinstance(started, str)
            or not isinstance(account_id, str)
            or not isinstance(metadata, dict)
        ):
            return None
        if _X_ID.fullmatch(account_id) is None:
            raise SocialPublishFailedError("X account identity is invalid.")
        post = XPostMetadata.model_validate(metadata)
        try:
            started_at = datetime.fromisoformat(started.replace("Z", "+00:00"))
        except ValueError:
            return None
        if started_at.tzinfo is None:
            started_at = started_at.replace(tzinfo=timezone.utc)
        started_at = started_at.astimezone(timezone.utc)
        media_keys = set(self._media_keys(payload.get("upload"), state))
        expected_reply = (
            post.reply.in_reply_to_tweet_id if post.reply is not None else None
        )
        pagination_token: str | None = None
        for page in range(10):
            params = {
                "max_results": "100",
                "start_time": (
                    started_at - timedelta(seconds=5)
                ).isoformat().replace("+00:00", "Z"),
                "tweet.fields": _X_POST_FIELDS,
                "expansions": "attachments.media_keys",
                "media.fields": _X_MEDIA_FIELDS,
            }
            if pagination_token:
                params["pagination_token"] = pagination_token
            payload_json = await self._authorized_json(
                "GET",
                _X_USER_POSTS_ENDPOINT.format(user_id=account_id),
                token,
                params=params,
                operation="pending post reconciliation",
            )
            data = payload_json.get("data")
            if data is not None and not isinstance(data, list):
                raise SocialProviderUnavailableError(
                    "X returned an invalid pending post reconciliation response."
                )
            for item in data or []:
                if not isinstance(item, dict) or not isinstance(item.get("id"), str):
                    continue
                if post.text is not None and item.get("text") != post.text:
                    continue
                created_at = item.get("created_at")
                if not isinstance(created_at, str):
                    continue
                try:
                    created = datetime.fromisoformat(
                        created_at.replace("Z", "+00:00")
                    )
                except ValueError:
                    continue
                if created.tzinfo is None:
                    created = created.replace(tzinfo=timezone.utc)
                if created < started_at - timedelta(seconds=5):
                    continue
                references = (
                    item.get("referenced_tweets")
                    if isinstance(item.get("referenced_tweets"), list)
                    else []
                )
                reply_ids = {
                    str(reference.get("id"))
                    for reference in references
                    if isinstance(reference, dict)
                    and reference.get("type") == "replied_to"
                    and isinstance(reference.get("id"), str)
                }
                if expected_reply is not None and expected_reply not in reply_ids:
                    continue
                if expected_reply is None and reply_ids:
                    continue
                attachments = (
                    item.get("attachments")
                    if isinstance(item.get("attachments"), dict)
                    else {}
                )
                item_keys = {
                    value
                    for value in attachments.get("media_keys", [])
                    if isinstance(value, str)
                }
                if media_keys != item_keys:
                    continue
                post_id = item["id"]
                if _X_ID.fullmatch(post_id) is None:
                    continue
                return {
                    "id": post_id,
                    "url": f"https://x.com/i/web/status/{post_id}",
                    "status": "published",
                    "metadata": {"reconciled": True},
                }
            response_meta = payload_json.get("meta")
            next_token = (
                response_meta.get("next_token")
                if isinstance(response_meta, dict)
                else None
            )
            if not isinstance(next_token, str) or not next_token:
                if submission_attempted is True:
                    # Timeline reads can lag accepted writes. An empty result
                    # after an uncertain submission is not proof that X did
                    # not create the post, so fail closed and let the bounded
                    # RetryService schedule another reconciliation attempt.
                    raise SocialProviderUnavailableError(
                        "X post creation outcome is still being reconciled."
                    )
                return None
            pagination_token = next_token
            if page == 9:
                raise SocialProviderUnavailableError(
                    "X pending post reconciliation exceeded its safe page limit."
                )
        return None

    async def get_publish_status(self, token: dict[str, Any], external_id: str) -> dict[str, Any]:
        if _X_ID.fullmatch(external_id) is None:
            raise SocialPublishFailedError("X post ID is invalid.")
        try:
            response = await self._client.get(
                _X_POST_ENDPOINT.format(tweet_id=external_id),
                params={"tweet.fields": _X_POST_FIELDS},
                headers={"Authorization": self._bearer(token)},
            )
        except httpx.TransportError as exc:
            raise SocialProviderUnavailableError(
                "X post status is temporarily unavailable."
            ) from exc
        if response.status_code == 404:
            return {
                "id": external_id,
                "status": "deleted",
                "metadata": {"reason": "not_found"},
            }
        self._raise_x_error(response, operation="post status")
        payload = self._response_payload(response, operation="post status")
        data = payload.get("data")
        if not isinstance(data, dict):
            return {"id": external_id, "status": "unavailable", "metadata": {}}
        return {
            "id": external_id,
            "status": "published",
            "url": f"https://x.com/i/web/status/{external_id}",
            "metadata": public_provider_data(data),
        }

    async def get_metrics(
        self, token: dict[str, Any], external_id: str
    ) -> dict[str, Any]:
        """Return only public metrics documented by the official X API v2.

        X also defines non-public, organic, and promoted metric fields. They
        have different authorization and access-tier requirements, so this
        implementation deliberately does not request or infer them.
        """

        if not self.configuration_ready:
            raise SocialCapabilityUnsupportedError(
                "X analytics are unavailable until the provider is configured."
            )
        if _X_ID.fullmatch(external_id) is None:
            raise SocialPublishFailedError("X analytics post ID is invalid.")
        try:
            response = await self._client.get(
                _X_POST_ENDPOINT.format(tweet_id=external_id),
                params={
                    "tweet.fields": _X_ANALYTICS_POST_FIELDS,
                    "expansions": "attachments.media_keys",
                    "media.fields": _X_ANALYTICS_MEDIA_FIELDS,
                },
                headers={"Authorization": self._bearer(token)},
            )
        except httpx.TransportError as exc:
            raise SocialProviderUnavailableError(
                "X post analytics are temporarily unavailable."
            ) from exc
        if response.status_code == 404:
            return {
                "status": "unavailable",
                "reason": "X_POST_NOT_AVAILABLE_TO_AUTHORIZED_USER",
            }
        self._raise_x_error(response, operation="post analytics")
        payload = self._response_payload(response, operation="post analytics")
        data = payload.get("data")
        if not isinstance(data, dict) or data.get("id") != external_id:
            raise SocialProviderUnavailableError(
                "X returned an invalid post analytics response."
            )
        public_metrics = data.get("public_metrics")
        if not isinstance(public_metrics, dict):
            return {
                "status": "unavailable",
                "reason": "X_PUBLIC_METRICS_UNAVAILABLE",
            }

        raw_metrics: dict[str, Any] = {
            "post": public_metrics,
        }
        includes = payload.get("includes")
        media = includes.get("media") if isinstance(includes, dict) else None
        if isinstance(media, list):
            raw_metrics["media"] = media

        result: dict[str, Any] = {
            "status": "available",
            "raw_metrics": public_provider_data(raw_metrics),
        }
        for provider_name, normalized_name in (
            ("impression_count", "impressions"),
            ("like_count", "likes"),
            ("reply_count", "comments"),
            ("retweet_count", "shares"),
        ):
            value = public_metrics.get(provider_name)
            if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
                result[normalized_name] = value

        # MediaRouter currently allows one X attachment. Normalize view_count
        # only when X returns one unambiguous media metric; never sum or guess.
        view_counts: list[int] = []
        if isinstance(media, list):
            for item in media:
                metrics = (
                    item.get("public_metrics") if isinstance(item, dict) else None
                )
                value = metrics.get("view_count") if isinstance(metrics, dict) else None
                if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
                    view_counts.append(value)
        if isinstance(media, list) and len(media) == 1 and len(view_counts) == 1:
            result["views"] = view_counts[0]

        created_at = data.get("created_at")
        if isinstance(created_at, str):
            result["published_at"] = created_at
        result["url"] = f"https://x.com/i/web/status/{external_id}"
        return result

    async def delete_post(self, token: dict[str, Any], external_id: str) -> None:
        if _X_ID.fullmatch(external_id) is None:
            raise SocialPublishFailedError("X post ID is invalid.")
        try:
            response = await self._client.delete(
                _X_POST_ENDPOINT.format(tweet_id=external_id),
                headers={"Authorization": self._bearer(token)},
            )
        except httpx.TransportError as exc:
            raise SocialProviderUnavailableError(
                "X post deletion is temporarily unavailable."
            ) from exc
        if response.status_code in {204, 404}:
            return
        self._raise_x_error(response, operation="post deletion")
        payload = self._response_payload(response, operation="post deletion")
        data = payload.get("data")
        if not isinstance(data, dict) or data.get("deleted") is not True:
            raise SocialProviderUnavailableError(
                "X did not confirm that the post was deleted."
            )

    def publish_failure(self, result: dict[str, Any]) -> Exception:
        if result.get("status") == "deleted":
            return SocialPublishFailedError("The X post was deleted.")
        if result.get("status") == "unavailable":
            return SocialProviderUnavailableError("X post status is unavailable.")
        return SocialPublishFailedError("X rejected the publishing request.")

    async def _upload_image(
        self,
        token: dict[str, Any],
        path: Path,
        mime_type: str,
        state: dict[str, Any],
        persist: Any,
    ) -> dict[str, Any]:
        existing = self._state_media_id(state)
        if existing:
            media_key = self._state_media_key(state)
            return {
                "id": existing,
                "identity_type": "media",
                "metadata": {"media_id": existing, "media_key": media_key},
            }
        async with aiofiles.open(path, "rb") as source:
            raw = await source.read()
        response = await self._authorized_request(
            "POST",
            _X_MEDIA_UPLOAD_ENDPOINT,
            token,
            json={
                "media": base64.b64encode(raw).decode("ascii"),
                "media_category": "tweet_image",
                "media_type": mime_type,
                "shared": False,
            },
            operation="image upload",
            invalid_media=True,
        )
        payload = self._response_payload(response, operation="image upload")
        data = self._media_data(payload, operation="image upload")
        media_id = data["id"]
        media_key = self._response_media_key(data, operation="image upload")
        new_state = {
            **state,
            "x_media_id": media_id,
            "x_media_key": media_key,
            "x_media_type": mime_type,
            "x_publish_started_at": datetime.now(timezone.utc).isoformat(),
            "x_post_submission_attempted": False,
        }
        if persist:
            await persist(new_state)
        return {
            "id": media_id,
            "identity_type": "media",
            "metadata": {"media_id": media_id, "media_key": media_key},
        }

    async def _upload_chunked_media(
        self,
        token: dict[str, Any],
        path: Path,
        mime_type: str,
        media_category: str,
        state: dict[str, Any],
        persist: Any,
        heartbeat: Any,
    ) -> dict[str, Any]:
        total = path.stat().st_size
        media_id = self._state_media_id(state)
        if not media_id:
            init_state = {
                **state,
                "x_media_init_started": True,
                "x_media_size": total,
                "x_media_type": mime_type,
                "x_media_category": media_category,
            }
            if persist:
                await persist(init_state)
            response = await self._authorized_request(
                "POST",
                _X_MEDIA_INITIALIZE_ENDPOINT,
                token,
                json={
                    "media_category": media_category,
                    "media_type": mime_type,
                    "shared": False,
                    "total_bytes": total,
                },
                operation="media upload initialization",
                invalid_media=True,
            )
            payload = self._response_payload(
                response, operation="media upload initialization"
            )
            data = self._media_data(payload, operation="media upload initialization")
            media_id = data["id"]
            media_key = self._response_media_key(
                data, operation="media upload initialization"
            )
            state = {
                **init_state,
                "x_media_id": media_id,
                "x_media_key": media_key,
                "x_next_segment": 0,
            }
            if persist:
                await persist(state)
        else:
            self._state_media_key(state)
        if state.get("x_media_size") not in {None, total}:
            raise SocialMediaInvalidError("X retry media does not match the initialized upload.")
        if state.get("x_media_type") not in {None, mime_type} or state.get(
            "x_media_category"
        ) not in {None, media_category}:
            raise SocialMediaInvalidError(
                "X retry media type does not match the initialized upload."
            )
        chunk_size = self.settings.x_upload_chunk_bytes
        total_segments = (total + chunk_size - 1) // chunk_size
        if total_segments > 1000:
            raise SocialMediaInvalidError(
                "X media requires more than the supported 1000 upload segments."
            )
        next_segment = state.get("x_next_segment", 0)
        if (
            not isinstance(next_segment, int)
            or isinstance(next_segment, bool)
            or next_segment < 0
            or next_segment > total_segments
        ):
            raise SocialProviderUnavailableError("X upload state is invalid.")
        segment = next_segment
        async with aiofiles.open(path, "rb") as source:
            await source.seek(segment * chunk_size)
            while segment * chunk_size < total:
                chunk = await source.read(min(chunk_size, total - segment * chunk_size))
                if not chunk:
                    raise SocialMediaInvalidError("X media ended before its registered size.")
                await self._authorized_request(
                    "POST",
                    _X_MEDIA_APPEND_ENDPOINT.format(media_id=media_id),
                    token,
                    json={
                        "media": base64.b64encode(chunk).decode("ascii"),
                        "segment_index": segment,
                    },
                    operation="media upload chunk",
                    invalid_media=True,
                )
                segment += 1
                state["x_next_segment"] = segment
                if persist:
                    await persist(state)
                if heartbeat:
                    await heartbeat()
                await source.seek(segment * chunk_size)
        if state.get("x_media_finalized") is not True:
            await self._authorized_request(
                "POST",
                _X_MEDIA_FINALIZE_ENDPOINT.format(media_id=media_id),
                token,
                operation="media upload finalization",
                invalid_media=True,
            )
            state["x_media_finalized"] = True
            if persist:
                await persist(state)
        await self._wait_for_media_processing(
            token, media_id, heartbeat=heartbeat
        )
        state = {
            **state,
            "x_media_id": media_id,
            "x_publish_started_at": datetime.now(timezone.utc).isoformat(),
        }
        state.setdefault("x_post_submission_attempted", False)
        if persist:
            await persist(state)
        return {
            "id": media_id,
            "identity_type": "media",
            "metadata": {"media_id": media_id, "media_key": state.get("x_media_key")},
        }

    async def _wait_for_media_processing(
        self,
        token: dict[str, Any],
        media_id: str,
        *,
        heartbeat: Any = None,
    ) -> None:
        deadline = datetime.now(timezone.utc) + timedelta(
            seconds=self.settings.x_media_processing_timeout_seconds
        )
        while datetime.now(timezone.utc) < deadline:
            payload = await self._authorized_json(
                "GET",
                _X_MEDIA_STATUS_ENDPOINT,
                token,
                params={"command": "STATUS", "media_id": media_id},
                operation="media upload status",
            )
            data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
            info = data.get("processing_info") if isinstance(data, dict) else None
            if not isinstance(info, dict):
                return
            status = str(info.get("state") or "").lower()
            if status in {"succeeded", "success"}:
                return
            if status in {"failed", "error"}:
                raise SocialMediaInvalidError("X rejected the uploaded media.")
            delay = info.get("check_after_secs")
            seconds = (
                int(delay)
                if isinstance(delay, int) and delay >= 0
                else self.settings.x_media_processing_poll_seconds
            )
            if heartbeat:
                await heartbeat()
            remaining = max(
                0.0, (deadline - datetime.now(timezone.utc)).total_seconds()
            )
            await asyncio.sleep(min(max(seconds, 1), remaining))
        raise SocialProviderUnavailableError("X media processing did not complete in time.")

    async def _token_request(
        self, form: dict[str, str], *, operation: str
    ) -> dict[str, Any]:
        try:
            response = await self._client.post(
                _X_TOKEN_ENDPOINT,
                data=form,
                auth=httpx.BasicAuth(self.client_id, self._client_secret),
            )
        except httpx.TransportError as exc:
            raise SocialProviderUnavailableError(
                f"X {operation} is temporarily unavailable."
            ) from exc
        self._raise_x_error(response, operation=operation)
        payload = self._response_payload(response, operation=operation)
        if not isinstance(payload.get("access_token"), str) or not payload["access_token"]:
            raise SocialReauthRequiredError("X did not return a usable access token.")
        return payload

    async def _authorized_request(
        self,
        method: str,
        url: str,
        token: dict[str, Any],
        *,
        operation: str,
        invalid_media: bool = False,
        **kwargs: Any,
    ) -> httpx.Response:
        try:
            headers = dict(kwargs.pop("headers", {}))
            # Callers may add content negotiation headers, but the credential
            # always comes from TokenService through the worker operation.
            headers["Authorization"] = self._bearer(token)
            response = await self._client.request(
                method,
                url,
                headers=headers,
                **kwargs,
            )
        except httpx.TransportError as exc:
            raise SocialProviderUnavailableError(
                f"X {operation} is temporarily unavailable."
            ) from exc
        self._raise_x_error(response, operation=operation, invalid_media=invalid_media)
        return response

    async def _authorized_json(
        self,
        method: str,
        url: str,
        token: dict[str, Any],
        *,
        operation: str,
        **kwargs: Any,
    ) -> dict[str, Any]:
        response = await self._authorized_request(
            method, url, token, operation=operation, **kwargs
        )
        return self._response_payload(response, operation=operation)

    def _ensure_configured(self) -> None:
        if not self.configuration_ready:
            raise SocialProviderUnavailableError(
                "X OAuth credentials and redirect URI are not configured."
            )

    @staticmethod
    def _access_token(token: dict[str, Any]) -> str:
        access_token = token.get("access_token")
        if not isinstance(access_token, str) or not access_token:
            raise SocialReauthRequiredError("The X account requires reauthorization.")
        return access_token

    @classmethod
    def _bearer(cls, token: dict[str, Any]) -> str:
        return f"Bearer {cls._access_token(token)}"

    @staticmethod
    def _response_payload(response: httpx.Response, *, operation: str) -> dict[str, Any]:
        try:
            payload = response.json()
        except ValueError as exc:
            raise SocialProviderUnavailableError(
                f"X returned an invalid {operation} response."
            ) from exc
        if not isinstance(payload, dict):
            raise SocialProviderUnavailableError(
                f"X returned an invalid {operation} response."
            )
        return payload

    @classmethod
    def _media_data(cls, payload: dict[str, Any], *, operation: str) -> dict[str, Any]:
        data = payload.get("data")
        if not isinstance(data, dict):
            raise SocialProviderUnavailableError(f"X returned an invalid {operation} response.")
        media_id = data.get("id") or data.get("media_id_string")
        if not isinstance(media_id, str) or _X_ID.fullmatch(media_id) is None:
            raise SocialProviderUnavailableError(f"X returned an invalid {operation} response.")
        return {**data, "id": media_id}

    @staticmethod
    def _state_media_id(state: dict[str, Any]) -> str | None:
        value = state.get("x_media_id")
        return value if isinstance(value, str) and _X_ID.fullmatch(value) else None

    @staticmethod
    def _state_media_key(state: dict[str, Any]) -> str:
        value = state.get("x_media_key")
        if not isinstance(value, str) or not value:
            raise SocialProviderUnavailableError(
                "X media upload recovery state is missing its media key."
            )
        return value

    @staticmethod
    def _response_media_key(data: dict[str, Any], *, operation: str) -> str:
        value = data.get("media_key")
        if not isinstance(value, str) or not value:
            raise SocialProviderUnavailableError(
                f"X returned an invalid {operation} recovery identity."
            )
        return value

    @staticmethod
    def _media_ids(upload: dict[str, Any], state: dict[str, Any]) -> list[str]:
        values = upload.get("media_ids")
        if not isinstance(values, list):
            value = upload.get("id")
            values = [value] if isinstance(value, str) else []
        if not values:
            value = state.get("x_media_id")
            values = [value] if isinstance(value, str) else []
        if any(
            not isinstance(value, str) or _X_ID.fullmatch(value) is None
            for value in values
        ):
            raise SocialMediaInvalidError("X returned an invalid media ID.")
        result = list(values)
        if len(result) > 1:
            raise SocialMediaInvalidError(
                "X posts support one MediaRouter attachment in this release."
            )
        return result

    @staticmethod
    def _media_keys(upload: object, state: dict[str, Any]) -> list[str]:
        values: list[object] = []
        if isinstance(upload, dict):
            metadata = upload.get("metadata")
            if isinstance(metadata, dict):
                values.append(metadata.get("media_key"))
        values.append(state.get("x_media_key"))
        return [value for value in values if isinstance(value, str) and value]

    @staticmethod
    def _raise_x_error(
        response: httpx.Response,
        *,
        operation: str,
        invalid_media: bool = False,
    ) -> None:
        if response.is_success:
            return
        error_code = ""
        try:
            payload = response.json()
        except ValueError:
            payload = None
        if isinstance(payload, dict):
            error = payload.get("error")
            if isinstance(error, str):
                error_code = error.lower()
            elif isinstance(error, dict):
                error_code = str(
                    error.get("code") or error.get("type") or ""
                ).lower()
            if not error_code:
                error_code = str(
                    payload.get("type") or payload.get("title") or ""
                ).lower()
            errors = payload.get("errors")
            if (
                not error_code
                and isinstance(errors, list)
                and errors
                and isinstance(errors[0], dict)
            ):
                error_code = str(
                    errors[0].get("type") or errors[0].get("title") or ""
                ).lower()
        if error_code in {"invalid_client", "unauthorized_client"}:
            raise SocialProviderUnavailableError("X OAuth client authentication failed.")
        if response.status_code == 401 or error_code in {
            "invalid_grant",
            "invalid_token",
            "token_expired",
        }:
            raise SocialReauthRequiredError("The X account requires reauthorization.")
        if response.status_code == 403 or error_code in {
            "access_denied",
            "invalid_scope",
            "insufficient_scope",
        }:
            raise SocialPermissionDeniedError(f"X {operation} permission was denied.")
        if response.status_code == 429:
            raise SocialRateLimitedError(f"X {operation} rate limit reached.")
        if response.status_code in _RETRYABLE_STATUS_CODES:
            raise SocialProviderUnavailableError(f"X {operation} is temporarily unavailable.")
        if response.status_code in {400, 409, 413, 415, 422}:
            if operation == "authorization code exchange":
                raise SocialReauthRequiredError("The X authorization code is invalid or expired.")
            if (
                invalid_media
                or "media" in operation
                or response.status_code in {413, 415}
            ):
                raise SocialMediaInvalidError("X rejected the supplied media.")
            raise SocialPublishFailedError(f"X rejected the supplied {operation} request.")
        if response.status_code == 404 and "media" in operation:
            raise SocialCapabilityUnsupportedError(
                "X media upload is unavailable for this application's access tier."
            )
        if response.status_code == 404 and operation == "post creation":
            raise SocialCapabilityUnsupportedError(
                "X post creation is unavailable for this application's access tier."
            )
        raise SocialProviderUnavailableError(f"X {operation} request failed.")
