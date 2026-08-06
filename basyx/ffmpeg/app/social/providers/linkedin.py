"""Official LinkedIn OAuth, discovery, media, and Posts API adapter."""

from __future__ import annotations

import asyncio
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, urlparse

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
from app.social.schemas.linkedin import LinkedInPostMetadata, LinkedInPostType
from app.social.security import public_provider_data

LINKEDIN_API_VERSION = "202607"

_TOKEN_ENDPOINT = "https://www.linkedin.com/oauth/v2/accessToken"
_USERINFO_ENDPOINT = "https://api.linkedin.com/v2/userinfo"
_ORGANIZATION_ACLS_ENDPOINT = "https://api.linkedin.com/rest/organizationAcls"
_ORGANIZATION_ENDPOINT = "https://api.linkedin.com/rest/organizations/{organization_id}"
_POSTS_ENDPOINT = "https://api.linkedin.com/rest/posts"
_POST_ENDPOINT = "https://api.linkedin.com/rest/posts/{post_urn}"
_ORGANIZATION_SHARE_STATISTICS_ENDPOINT = (
    "https://api.linkedin.com/rest/organizationalEntityShareStatistics"
)
_MEMBER_CREATOR_POST_ANALYTICS_ENDPOINT = (
    "https://api.linkedin.com/rest/memberCreatorPostAnalytics"
)
_IMAGES_INITIALIZE_ENDPOINT = (
    "https://api.linkedin.com/rest/images?action=initializeUpload"
)
_IMAGE_ENDPOINT = "https://api.linkedin.com/rest/images/{image_urn}"
_VIDEOS_INITIALIZE_ENDPOINT = (
    "https://api.linkedin.com/rest/videos?action=initializeUpload"
)
_VIDEOS_FINALIZE_ENDPOINT = (
    "https://api.linkedin.com/rest/videos?action=finalizeUpload"
)
_VIDEO_ENDPOINT = "https://api.linkedin.com/rest/videos/{video_urn}"
_RESTLI_PROTOCOL_VERSION = "2.0.0"
_ORGANIZATION_PAGE_SIZE = 100
_MAX_ORGANIZATION_PAGES = 10
_MAX_ORGANIZATIONS = 500
_MEMBER_ID = re.compile(r"^[\x21-\x7e]{1,255}$")
_ORGANIZATION_ID = re.compile(r"^[1-9][0-9]{0,19}$")
_ORGANIZATION_URN = re.compile(r"^urn:li:organization:([1-9][0-9]{0,19})$")
_DIGITAL_MEDIA_URN = re.compile(r"^urn:li:digitalmediaAsset:[A-Za-z0-9_-]{1,255}$")
_PERSON_ID = re.compile(r"^[A-Za-z0-9_-]{1,255}$")
_POST_URN = re.compile(r"^urn:li:(?:share|ugcPost):[1-9][0-9]{0,24}$")
_IMAGE_URN = re.compile(r"^urn:li:image:[A-Za-z0-9_-]{1,255}$")
_VIDEO_URN = re.compile(r"^urn:li:video:[A-Za-z0-9_-]{1,255}$")
_IMAGE_MIME = frozenset({"image/jpeg", "image/png", "image/gif"})
_MAX_IMAGE_PIXELS = 36_152_320
_MAX_GIF_FRAMES = 250
_MIN_VIDEO_BYTES = 75_000
_MAX_VIDEO_BYTES = 500_000_000
_MIN_VIDEO_DURATION_SECONDS = 3.0
_MAX_VIDEO_DURATION_SECONDS = 1_800.0
_MAX_UPLOAD_INSTRUCTIONS = 2_000
_STREAM_CHUNK_BYTES = 1024 * 1024
_READ_SCOPES = frozenset({"r_member_social", "r_organization_social"})
_MEMBER_ANALYTICS_METRICS = (
    "IMPRESSION",
    "MEMBERS_REACHED",
    "REACTION",
    "COMMENT",
    "RESHARE",
)


class LinkedInProvider(OAuthFoundationAdapter):
    """LinkedIn member and explicitly authorized organization discovery.

    The official OIDC metadata and authorization-code documentation do not
    advertise PKCE support as of the pinned Marketing API release. Secure,
    expiring, single-use state remains enforced by OAuthService.
    """

    authorization_endpoint = "https://www.linkedin.com/oauth/v2/authorization"
    pkce_supported = False

    def __init__(
        self,
        settings: Settings,
        *,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.client_id = settings.linkedin_client_id.strip()
        self._client_secret = (
            settings.linkedin_client_secret.get_secret_value()
            if settings.linkedin_client_secret
            else ""
        )
        self.redirect_uri = settings.linkedin_redirect_uri.strip()
        self.configuration_ready = bool(
            self.client_id and self._client_secret and self.redirect_uri
        )
        self.publishing_ready = (
            settings.linkedin_publishing_enabled and self.configuration_ready
        )
        self.reconciliation_poll_seconds = (
            settings.linkedin_media_processing_poll_seconds
        )
        self.settings = settings
        self._client = http_client or httpx.AsyncClient(
            timeout=httpx.Timeout(settings.linkedin_request_timeout_seconds),
            follow_redirects=False,
        )
        self._owns_client = http_client is None
        self.capabilities = ProviderCapabilities(
            provider=Provider.LINKEDIN,
            connection_strategy=ConnectionStrategy.OAUTH,
            implementation_status="implemented",
            account_types=["linkedin_member", "linkedin_organization"],
            required_scopes=["openid", "profile"],
            optional_scopes=[
                "rw_organization_admin",
                "r_member_postAnalytics",
                *(
                    ["w_member_social", "w_organization_social"]
                    if self.publishing_ready
                    else []
                ),
            ],
            publishing_required_scopes=[],
            account_type_publishing_scopes=(
                {
                    "linkedin_member": ["w_member_social"],
                    "linkedin_organization": ["w_organization_social"],
                }
                if self.publishing_ready
                else {}
            ),
            # Both analytics APIs use account-specific authorization. The
            # mapping is consumed by OAuthService and AnalyticsService so
            # member reporting is never requested for an organization (or the
            # reverse) as a side effect of a normal connection.
            analytics=self.configuration_ready,
            analytics_required_scopes=[],
            account_type_analytics_scopes=(
                {
                    "linkedin_member": ["r_member_postAnalytics"],
                    "linkedin_organization": ["rw_organization_admin"],
                }
                if self.configuration_ready
                else {}
            ),
            text=self.publishing_ready,
            image=self.publishing_ready,
            link=self.publishing_ready,
            video=self.publishing_ready,
            video_upload=self.publishing_ready,
            video_status=self.publishing_ready,
            direct_publish=self.publishing_ready,
            scheduled_publish=self.publishing_ready,
            native_scheduling=False,
            delete_post=self.publishing_ready,
            personal_publishing=self.publishing_ready,
            organization_publishing=self.publishing_ready,
            publish_metadata_schema=(
                {
                    "namespace": "linkedin",
                    "account_types": [
                        "linkedin_member",
                        "linkedin_organization",
                    ],
                    "content_types": ["text", "image", "video", "link"],
                    "media_types": ["image/jpeg", "image/png", "image/gif", "video/mp4"],
                    "max_attachments": 1,
                    "native_scheduling": False,
                    "fields": [
                        {"name": "post_type", "type": "select", "required": True},
                        {"name": "commentary", "type": "textarea", "required": False, "max_length": 3000},
                        {"name": "image_alt_text", "type": "text", "required": False, "max_length": 4086},
                        {"name": "video_title", "type": "text", "required": False, "max_length": 200},
                        {"name": "link.source", "type": "url", "required": False},
                        {"name": "link.title", "type": "text", "required": False, "max_length": 200},
                        {"name": "link.description", "type": "textarea", "required": False, "max_length": 256},
                        {"name": "is_reshare_disabled_by_author", "type": "boolean", "required": False},
                    ],
                }
                if self.publishing_ready
                else {}
            ),
        )

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    def resolve_account_type(self, requested: str | None) -> str | None:
        return super().resolve_account_type(requested or "linkedin_member")

    def account_type_scopes(self, account_type: str | None) -> list[str]:
        if account_type == "linkedin_organization":
            return ["rw_organization_admin"]
        return []

    def publishing_scopes(self, account_type: str | None) -> list[str]:
        if not self.publishing_ready:
            return []
        if account_type == "linkedin_member":
            return ["w_member_social"]
        if account_type == "linkedin_organization":
            return ["w_organization_social"]
        raise SocialCapabilityUnsupportedError(
            "This LinkedIn account type is not publishable."
        )

    def validate_publish_account(
        self, account_type: str | None, metadata: dict[str, object]
    ) -> None:
        if account_type == "linkedin_member":
            return
        if account_type != "linkedin_organization":
            raise SocialCapabilityUnsupportedError(
                "This LinkedIn account type is not publishable."
            )
        roles = metadata.get("roles")
        authorized_roles = {
            "ADMINISTRATOR",
            "CONTENT_ADMIN",
            "DIRECT_SPONSORED_CONTENT_POSTER",
        }
        granted = {
            role
            for role in roles
            if isinstance(role, str)
        } if isinstance(roles, list) else set()
        if not (granted & authorized_roles):
            raise SocialPermissionDeniedError(
                "The LinkedIn organization account lacks an approved publishing role."
            )

    async def get_authorization_url(
        self,
        *,
        state: str,
        redirect_uri: str,
        code_challenge: str | None = None,
        additional_scopes: list[str] | None = None,
    ) -> str:
        self._ensure_configured()
        if code_challenge:
            raise SocialPermissionDeniedError(
                "LinkedIn OAuth does not advertise PKCE support."
            )
        extra = list(additional_scopes or [])
        if any(scope not in self.capabilities.optional_scopes for scope in extra):
            raise SocialCapabilityUnsupportedError(
                "The requested LinkedIn authorization scope is not supported."
            )
        return await super().get_authorization_url(
            state=state,
            redirect_uri=redirect_uri,
            code_challenge=None,
            additional_scopes=extra,
        )

    async def exchange_code(
        self,
        *,
        code: str,
        redirect_uri: str,
        code_verifier: str | None = None,
    ) -> dict[str, Any]:
        del code_verifier
        self._ensure_configured()
        return await self._token_request(
            {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri,
                "client_id": self.client_id,
                "client_secret": self._client_secret,
            },
            refresh=False,
        )

    async def refresh_token(self, token: dict[str, Any]) -> dict[str, Any]:
        """Refresh only credentials issued to an approved LinkedIn partner."""

        self._ensure_configured()
        refresh_token = token.get("refresh_token")
        if not isinstance(refresh_token, str) or not refresh_token:
            raise SocialReauthRequiredError(
                "The LinkedIn account requires reauthorization."
            )
        refreshed = await self._token_request(
            {
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "client_id": self.client_id,
                "client_secret": self._client_secret,
            },
            refresh=True,
        )
        # LinkedIn may not rotate the partner refresh token on every request.
        # TokenService also preserves it at the credential boundary, but keep
        # the provider contract complete for direct unit coverage.
        refreshed.setdefault("refresh_token", refresh_token)
        return refreshed

    async def get_account(self, token: dict[str, Any]) -> dict[str, Any]:
        payload = await self._authorized_json(
            "GET",
            _USERINFO_ENDPOINT,
            token,
            operation="member discovery",
        )
        member_id = payload.get("sub")
        if not isinstance(member_id, str) or _MEMBER_ID.fullmatch(member_id) is None:
            raise SocialProviderUnavailableError(
                "LinkedIn returned a member without a stable OIDC subject."
            )
        display_name = self._text(payload.get("name"), 255) or member_id
        metadata = public_provider_data(
            {
                "given_name": self._text(payload.get("given_name"), 255),
                "family_name": self._text(payload.get("family_name"), 255),
                "locale": self._locale(payload.get("locale")),
                "email_verified": payload.get("email_verified")
                if isinstance(payload.get("email_verified"), bool)
                else None,
                "oidc_subject": member_id,
            }
        )
        assert isinstance(metadata, dict)
        return {
            "external_account_id": member_id,
            "account_type": "linkedin_member",
            "username": None,
            "display_name": display_name,
            "avatar_url": self._https_url(payload.get("picture")),
            "metadata": metadata,
            "connection_status": "connected",
        }

    async def discover_accounts(
        self, token: dict[str, Any], *, account_type: str | None
    ) -> list[dict[str, Any]]:
        resolved = self.resolve_account_type(account_type)
        member = await self.get_account(token)
        if resolved == "linkedin_member":
            return [member]
        organizations = await self._discover_organizations(
            token, parent_member_id=str(member["external_account_id"])
        )
        if not organizations:
            raise SocialPermissionDeniedError(
                "No approved LinkedIn organization administrator accounts were available."
            )
        return [member, *organizations]

    async def _discover_organizations(
        self, token: dict[str, Any], *, parent_member_id: str
    ) -> list[dict[str, Any]]:
        organization_ids: list[str] = []
        seen: set[str] = set()
        start = 0
        for _ in range(_MAX_ORGANIZATION_PAGES):
            payload = await self._authorized_json(
                "GET",
                _ORGANIZATION_ACLS_ENDPOINT,
                token,
                params={
                    "q": "roleAssignee",
                    "role": "ADMINISTRATOR",
                    "state": "APPROVED",
                    "count": str(_ORGANIZATION_PAGE_SIZE),
                    "start": str(start),
                },
                rest=True,
                operation="organization access discovery",
            )
            elements = payload.get("elements")
            if not isinstance(elements, list):
                raise SocialProviderUnavailableError(
                    "LinkedIn returned an invalid organization access response."
                )
            for element in elements:
                if not isinstance(element, dict):
                    continue
                urn = element.get("organization") or element.get(
                    "organizationTarget"
                )
                if not isinstance(urn, str):
                    continue
                matched = _ORGANIZATION_URN.fullmatch(urn)
                if matched is None:
                    continue
                organization_id = matched.group(1)
                if organization_id not in seen:
                    seen.add(organization_id)
                    organization_ids.append(organization_id)
                    if len(organization_ids) >= _MAX_ORGANIZATIONS:
                        break
            if len(organization_ids) >= _MAX_ORGANIZATIONS:
                break
            paging = payload.get("paging")
            next_start: int | None = None
            if isinstance(paging, dict):
                total = paging.get("total")
                paging_start = paging.get("start")
                count = paging.get("count")
                if (
                    isinstance(total, int)
                    and isinstance(paging_start, int)
                    and isinstance(count, int)
                    and count > 0
                    and paging_start + count < total
                ):
                    next_start = paging_start + count
                links = paging.get("links")
                if isinstance(links, list):
                    for link in links:
                        if not isinstance(link, dict) or link.get("rel") != "next":
                            continue
                        href = link.get("href")
                        if not isinstance(href, str):
                            continue
                        parsed = urlparse(href)
                        if parsed.hostname not in {None, "api.linkedin.com"}:
                            continue
                        values = parse_qs(parsed.query).get("start", [])
                        if values and values[0].isascii() and values[0].isdigit():
                            candidate = int(values[0])
                            if candidate > start:
                                next_start = candidate
                                break
            if next_start is None:
                if not elements or len(elements) < _ORGANIZATION_PAGE_SIZE:
                    break
                next_start = start + len(elements)
            if next_start <= start:
                break
            start = next_start

        organizations: list[dict[str, Any]] = []
        for organization_id in organization_ids:
            payload = await self._authorized_json(
                "GET",
                _ORGANIZATION_ENDPOINT.format(organization_id=organization_id),
                token,
                params={
                    "projection": (
                        "(id,localizedName,vanityName,logoV2(original~:playableStreams),"
                        "primaryOrganizationType,defaultLocale,localizedWebsite)"
                    )
                },
                rest=True,
                operation="organization lookup",
            )
            returned_id = str(payload.get("id") or "")
            if returned_id != organization_id or _ORGANIZATION_ID.fullmatch(
                returned_id
            ) is None:
                raise SocialProviderUnavailableError(
                    "LinkedIn returned an organization with an invalid identity."
                )
            vanity_name = self._text(payload.get("vanityName"), 255)
            logo = payload.get("logoV2")
            metadata = public_provider_data(
                {
                    "organization_urn": f"urn:li:organization:{organization_id}",
                    "roles": ["ADMINISTRATOR"],
                    "role_state": "APPROVED",
                    "vanity_name": vanity_name,
                    "logo_asset": self._digital_media_urn(logo),
                    "primary_organization_type": self._text(
                        payload.get("primaryOrganizationType"), 100
                    ),
                    "default_locale": self._locale(payload.get("defaultLocale")),
                    "website": self._https_url(payload.get("localizedWebsite")),
                    "parent_member_id": parent_member_id,
                    "linkedin_version": LINKEDIN_API_VERSION,
                    "selection_required": True,
                }
            )
            assert isinstance(metadata, dict)
            organizations.append(
                {
                    "external_account_id": organization_id,
                    "account_type": "linkedin_organization",
                    "username": vanity_name,
                    "display_name": self._text(payload.get("localizedName"), 255)
                    or organization_id,
                    "avatar_url": self._logo_url(payload),
                    "metadata": metadata,
                    "connection_status": "pending",
                }
            )
        return organizations

    async def get_publish_options(self, token: dict[str, Any]) -> dict[str, Any]:
        if not self.publishing_ready:
            raise SocialCapabilityUnsupportedError(
                "LinkedIn publishing is unavailable for this application."
            )
        return {
            "content_types": ["text", "image", "video", "link"],
            "account_types": ["linkedin_member", "linkedin_organization"],
            "media_types": [
                "image/jpeg",
                "image/png",
                "image/gif",
                "video/mp4",
            ],
            "max_attachments": 1,
            "commentary_max_length": 3000,
            "image_max_pixels": _MAX_IMAGE_PIXELS,
            "gif_max_frames": _MAX_GIF_FRAMES,
            "video_min_bytes": _MIN_VIDEO_BYTES,
            "video_max_bytes": _MAX_VIDEO_BYTES,
            "video_min_duration_seconds": _MIN_VIDEO_DURATION_SECONDS,
            "video_max_duration_seconds": _MAX_VIDEO_DURATION_SECONDS,
            "native_scheduling": False,
            "link_preview_scraping": False,
            "status_reconciliation": bool(
                self._token_scopes(token) & _READ_SCOPES
            ),
            "status_reconciliation_required_scopes": sorted(_READ_SCOPES),
        }

    async def validate_media(self, media: dict[str, Any]) -> None:
        if not self.publishing_ready:
            raise SocialCapabilityUnsupportedError(
                "LinkedIn publishing is unavailable for this application."
            )
        raw_metadata = media.get("linkedin_post_metadata")
        if not isinstance(raw_metadata, dict):
            raise SocialPublishFailedError(
                "Typed LinkedIn post metadata is required."
            )
        post = LinkedInPostMetadata.model_validate(raw_metadata)
        path = media.get("path")
        if path is None:
            if post.post_type in {LinkedInPostType.IMAGE, LinkedInPostType.VIDEO}:
                raise SocialMediaInvalidError(
                    f"LinkedIn {post.post_type.value} publishing requires media."
                )
            return
        if not isinstance(path, Path) or not path.is_file():
            raise SocialMediaInvalidError("LinkedIn media asset is not readable.")
        try:
            actual_size = path.stat().st_size
        except OSError as exc:
            raise SocialMediaInvalidError(
                "LinkedIn media asset is not readable."
            ) from exc
        registered_size = media.get("file_size")
        if (
            not isinstance(registered_size, int)
            or isinstance(registered_size, bool)
            or registered_size != actual_size
            or actual_size <= 0
        ):
            raise SocialMediaInvalidError(
                "LinkedIn media asset changed after registration."
            )
        mime_type = str(media.get("mime_type") or "").split(";", 1)[0].lower()
        probe = media.get("probe") if isinstance(media.get("probe"), dict) else {}
        streams = probe.get("video_streams")
        if (
            not isinstance(streams, list)
            or not streams
            or not isinstance(streams[0], dict)
        ):
            raise SocialMediaInvalidError(
                "LinkedIn media must contain a decodable image or video stream."
            )
        resolution = (
            probe.get("resolution")
            if isinstance(probe.get("resolution"), dict)
            else {}
        )
        width, height = resolution.get("width"), resolution.get("height")
        if (
            not isinstance(width, int)
            or isinstance(width, bool)
            or not isinstance(height, int)
            or isinstance(height, bool)
            or width <= 0
            or height <= 0
        ):
            raise SocialMediaInvalidError("LinkedIn media dimensions are invalid.")
        codec = str(streams[0].get("codec") or "").lower()
        container = str(probe.get("container") or "").lower()
        if post.post_type in {LinkedInPostType.IMAGE, LinkedInPostType.LINK}:
            if mime_type not in _IMAGE_MIME:
                raise SocialMediaInvalidError(
                    "LinkedIn image content supports JPG, PNG, and GIF only."
                )
            allowed_codecs = {
                "image/jpeg": {"mjpeg", "jpeg"},
                "image/png": {"png"},
                "image/gif": {"gif"},
            }[mime_type]
            if codec not in allowed_codecs or not container:
                raise SocialMediaInvalidError(
                    "LinkedIn image codec does not match its MIME type."
                )
            if width * height >= _MAX_IMAGE_PIXELS:
                raise SocialMediaInvalidError(
                    "LinkedIn images must contain fewer than 36,152,320 pixels."
                )
            if mime_type == "image/gif":
                frames = streams[0].get("frame_count")
                if (
                    not isinstance(frames, int)
                    or isinstance(frames, bool)
                    or frames <= 0
                    or frames > _MAX_GIF_FRAMES
                ):
                    raise SocialMediaInvalidError(
                        "LinkedIn GIFs must contain between 1 and 250 frames."
                    )
            return
        if post.post_type != LinkedInPostType.VIDEO:
            raise SocialMediaInvalidError(
                "LinkedIn text posts must not include unused media."
            )
        if mime_type != "video/mp4" or "mp4" not in container:
            raise SocialMediaInvalidError("LinkedIn video must use an MP4 container.")
        if actual_size < _MIN_VIDEO_BYTES or actual_size > _MAX_VIDEO_BYTES:
            raise SocialMediaInvalidError(
                "LinkedIn video size must be between 75 KB and 500 MB."
            )
        if codec not in {"h264", "avc1", "vp8"}:
            raise SocialMediaInvalidError(
                "LinkedIn video must use H.264 or VP8 video."
            )
        duration = probe.get("duration")
        if (
            not isinstance(duration, (int, float))
            or isinstance(duration, bool)
            or duration < _MIN_VIDEO_DURATION_SECONDS
            or duration > _MAX_VIDEO_DURATION_SECONDS
        ):
            raise SocialMediaInvalidError(
                "LinkedIn video duration must be between 3 seconds and 30 minutes."
            )
        fps = probe.get("fps")
        if (
            not isinstance(fps, (int, float))
            or isinstance(fps, bool)
            or fps <= 0
            or fps >= 30
        ):
            raise SocialMediaInvalidError(
                "LinkedIn video frame rate must be greater than zero and below 30 FPS."
            )
        self._validate_video_dimensions(width, height)
        audio_streams = probe.get("audio_streams")
        if isinstance(audio_streams, list) and audio_streams:
            audio = audio_streams[0] if isinstance(audio_streams[0], dict) else {}
            if str(audio.get("codec") or "").lower() not in {
                "aac",
                "mp4a",
                "mpeg4",
            }:
                raise SocialMediaInvalidError(
                    "LinkedIn video audio must use AAC or MPEG-4 audio."
                )
            sample_rate = audio.get("sample_rate")
            if (
                not isinstance(sample_rate, int)
                or isinstance(sample_rate, bool)
                or sample_rate <= 0
                or sample_rate >= 64_000
            ):
                raise SocialMediaInvalidError(
                    "LinkedIn video audio sample rate must be below 64 kHz."
                )

    async def upload_media(
        self, token: dict[str, Any], media: dict[str, Any]
    ) -> dict[str, Any]:
        await self.validate_media(media)
        raw_metadata = media.get("linkedin_post_metadata")
        assert isinstance(raw_metadata, dict)
        post = LinkedInPostMetadata.model_validate(raw_metadata)
        state = dict(media.get("provider_state") or {})
        persist = media.get("persist_provider_state")
        heartbeat = media.get("heartbeat")
        if persist is None or not callable(persist):
            raise SocialPublishFailedError(
                "LinkedIn publishing requires durable provider-state persistence."
            )
        if heartbeat is not None and not callable(heartbeat):
            raise SocialPublishFailedError(
                "LinkedIn upload heartbeat is invalid."
            )
        account_id = media.get("provider_account_id")
        account_type = media.get("provider_account_type")
        if not isinstance(account_id, str) or not isinstance(account_type, str):
            raise SocialPublishFailedError("LinkedIn account identity is invalid.")
        owner = self._author_urn(account_id, account_type)
        path = media.get("path")
        if path is None:
            state.setdefault(
                "linkedin_publish_started_at",
                datetime.now(timezone.utc).isoformat(),
            )
            state.setdefault("linkedin_post_submission_attempted", False)
            await persist(state)
            return {"identity_type": "none", "metadata": {}}
        assert isinstance(path, Path)
        if post.post_type in {LinkedInPostType.IMAGE, LinkedInPostType.LINK}:
            return await self._upload_image(
                token, path, owner=owner, state=state, persist=persist,
                heartbeat=heartbeat,
            )
        return await self._upload_video(
            token, path, owner=owner, state=state, persist=persist,
            heartbeat=heartbeat,
        )

    async def publish(
        self, token: dict[str, Any], payload: dict[str, Any]
    ) -> dict[str, Any]:
        if not self.publishing_ready:
            raise SocialCapabilityUnsupportedError(
                "LinkedIn publishing is unavailable for this application."
            )
        raw_metadata = payload.get("linkedin_post_metadata")
        if not isinstance(raw_metadata, dict):
            raise SocialPublishFailedError(
                "Typed LinkedIn post metadata is required."
            )
        post = LinkedInPostMetadata.model_validate(raw_metadata)
        account_id = payload.get("provider_account_id")
        account_type = payload.get("provider_account_type")
        if not isinstance(account_id, str) or not isinstance(account_type, str):
            raise SocialPublishFailedError("LinkedIn account identity is invalid.")
        author = self._author_urn(account_id, account_type)
        upload = payload.get("upload") if isinstance(payload.get("upload"), dict) else {}
        media_urn = upload.get("id")
        if media_urn is not None and not isinstance(media_urn, str):
            raise SocialPublishFailedError("LinkedIn media identity is invalid.")
        try:
            body = post.to_post_body(author_urn=author, media_urn=media_urn)
        except ValueError as exc:
            raise SocialPublishFailedError(str(exc)) from exc
        state = (
            dict(payload.get("provider_state"))
            if isinstance(payload.get("provider_state"), dict)
            else {}
        )
        persist = payload.get("persist_provider_state")
        if persist is None or not callable(persist):
            raise SocialPublishFailedError(
                "LinkedIn publishing requires durable provider-state persistence."
            )
        if state.get("linkedin_post_submission_attempted") is True:
            raise SocialProviderUnavailableError(
                "LinkedIn post creation has an uncertain prior outcome; automatic resubmission is blocked."
            )
        submission_state = {
            **state,
            "linkedin_post_submission_attempted": True,
            "linkedin_post_submission_started_at": datetime.now(
                timezone.utc
            ).isoformat(),
        }
        await persist(submission_state)
        response = await self._rest_response(
            "POST",
            _POSTS_ENDPOINT,
            token,
            json=body,
            operation="post creation",
        )
        if response.status_code != 201:
            # A 4xx response proves rejection and is safe to retry after the
            # underlying problem is resolved. A 5xx/408 response is ambiguous:
            # retain the marker so retries reconcile rather than duplicate.
            if response.status_code < 500 and response.status_code != 408:
                rejected = {
                    **submission_state,
                    "linkedin_post_submission_attempted": False,
                }
                rejected.pop("linkedin_post_submission_started_at", None)
                await persist(rejected)
            self._raise_rest_error(response, operation="post creation")
        post_urn = response.headers.get("x-restli-id")
        if not isinstance(post_urn, str) or _POST_URN.fullmatch(post_urn) is None:
            raise SocialProviderUnavailableError(
                "LinkedIn returned an invalid created post identity."
            )
        return {
            "id": post_urn,
            "url": self._post_url(post_urn),
            "status": "published",
            "metadata": {
                "linkedin_version": LINKEDIN_API_VERSION,
                "status_source": "posts_create_201",
                "author_urn": author,
                "content_type": post.post_type.value,
            },
        }

    async def reconcile_pending_publish(
        self, token: dict[str, Any], payload: dict[str, Any]
    ) -> dict[str, Any] | None:
        del token
        state = (
            payload.get("provider_state")
            if isinstance(payload.get("provider_state"), dict)
            else {}
        )
        if state.get("linkedin_post_submission_attempted") is not True:
            return None
        # The Posts API has no caller idempotency key or exact lookup by a
        # client request ID. Guessing from an author feed could attach the
        # wrong post. Fail closed and let the bounded retry policy surface the
        # unknown outcome without issuing another POST.
        raise SocialProviderUnavailableError(
            "LinkedIn post creation outcome is uncertain; duplicate-safe automatic reconciliation is unavailable."
        )

    async def get_publish_status(
        self, token: dict[str, Any], external_id: str
    ) -> dict[str, Any]:
        self._validate_post_urn(external_id)
        if not (self._token_scopes(token) & _READ_SCOPES):
            # MediaRouter persists an external URN only from a confirmed 201.
            # Do not silently add restricted read scopes merely for polling.
            return {
                "id": external_id,
                "status": "published",
                "url": self._post_url(external_id),
                "metadata": {
                    "status_source": "posts_create_201",
                    "provider_reconciliation": "unavailable_without_read_scope",
                },
            }
        response = await self._rest_response(
            "GET",
            _POST_ENDPOINT.format(post_urn=quote(external_id, safe="")),
            token,
            params={"viewContext": "AUTHOR"},
            operation="post status",
        )
        if response.status_code == 404:
            return {
                "id": external_id,
                "status": "deleted",
                "metadata": {"reason": "not_found"},
            }
        self._raise_rest_error(response, operation="post status")
        data = self._response_json(response, operation="post status")
        lifecycle = str(data.get("lifecycleState") or "").upper()
        normalized = {
            "PUBLISHED": "published",
            "PUBLISH_REQUESTED": "processing",
            "PROCESSING": "processing",
            "DRAFT": "processing",
            "PUBLISH_FAILED": "failed",
        }.get(lifecycle, "unavailable")
        return {
            "id": external_id,
            "status": normalized,
            "url": self._post_url(external_id),
            "metadata": public_provider_data(
                {
                    "lifecycle_state": lifecycle or None,
                    "published_at": data.get("publishedAt"),
                    "last_modified_at": data.get("lastModifiedAt"),
                }
            ),
        }

    async def delete_post(self, token: dict[str, Any], external_id: str) -> None:
        self._validate_post_urn(external_id)
        response = await self._rest_response(
            "DELETE",
            _POST_ENDPOINT.format(post_urn=quote(external_id, safe="")),
            token,
            headers={"X-RestLi-Method": "DELETE"},
            operation="post deletion",
        )
        if response.status_code in {204, 404}:
            return
        self._raise_rest_error(response, operation="post deletion")

    async def get_metrics(
        self, token: dict[str, Any], external_id: str
    ) -> dict[str, Any]:
        """Return only documented organic post metrics for the account type.

        LinkedIn exposes distinct APIs and consent for creator/member posts and
        organization posts. The trusted account context is supplied by the
        shared AnalyticsService after TokenService has retrieved the token; no
        provider adapter reads credentials or account records on its own.
        """

        if not self.capabilities.analytics:
            raise SocialCapabilityUnsupportedError(
                "LinkedIn analytics are unavailable until the provider is configured."
            )
        self._validate_post_urn(external_id)
        account_type = token.get("_mediarouter_account_type")
        if account_type == "linkedin_member":
            return await self._member_post_metrics(token, external_id)
        if account_type == "linkedin_organization":
            account_id = token.get("_mediarouter_external_account_id")
            if not isinstance(account_id, str) or _ORGANIZATION_ID.fullmatch(
                account_id
            ) is None:
                raise SocialProviderUnavailableError(
                    "LinkedIn organization analytics account context is invalid."
                )
            return await self._organization_post_metrics(
                token,
                external_id,
                organization_id=account_id,
            )
        raise SocialCapabilityUnsupportedError(
            "This LinkedIn account type does not support post analytics."
        )

    async def _member_post_metrics(
        self, token: dict[str, Any], external_id: str
    ) -> dict[str, Any]:
        entity_type = "share" if external_id.startswith("urn:li:share:") else "ugc"
        entity = f"({entity_type}:{external_id})"
        counts: dict[str, int] = {}
        responses: dict[str, object] = {}
        for query_type in _MEMBER_ANALYTICS_METRICS:
            response = await self._rest_response(
                "GET",
                _MEMBER_CREATOR_POST_ANALYTICS_ENDPOINT,
                token,
                params={
                    "q": "entity",
                    "entity": entity,
                    "queryType": query_type,
                    "aggregation": "TOTAL",
                },
                operation="member post analytics",
            )
            self._raise_rest_error(response, operation="member post analytics")
            payload = self._response_json(
                response, operation="member post analytics"
            )
            counts[query_type] = self._member_metric_count(
                payload,
                external_id=external_id,
                entity_type=entity_type,
            )
            responses[query_type] = payload
        return {
            "status": "available",
            "impressions": counts["IMPRESSION"],
            "likes": counts["REACTION"],
            "comments": counts["COMMENT"],
            "shares": counts["RESHARE"],
            "raw_metrics": public_provider_data(
                {
                    "analytics_api": "memberCreatorPostAnalytics",
                    "post_urn": external_id,
                    "members_reached": counts["MEMBERS_REACHED"],
                    "responses": responses,
                }
            ),
        }

    async def _organization_post_metrics(
        self,
        token: dict[str, Any],
        external_id: str,
        *,
        organization_id: str,
    ) -> dict[str, Any]:
        organization_urn = f"urn:li:organization:{organization_id}"
        params = {
            "q": "organizationalEntity",
            "organizationalEntity": organization_urn,
        }
        if external_id.startswith("urn:li:share:"):
            params["shares"] = f"List({external_id})"
        else:
            params["ugcPosts[0]"] = external_id
        response = await self._rest_response(
            "GET",
            _ORGANIZATION_SHARE_STATISTICS_ENDPOINT,
            token,
            params=params,
            operation="organization post analytics",
        )
        self._raise_rest_error(response, operation="organization post analytics")
        payload = self._response_json(response, operation="organization post analytics")
        statistics = self._organization_statistics(
            payload,
            external_id=external_id,
            organization_urn=organization_urn,
        )
        return {
            "status": "available",
            "impressions": self._metric_count(
                statistics.get("impressionCount"), "impression count"
            ),
            "likes": self._metric_count(statistics.get("likeCount"), "like count"),
            "comments": self._metric_count(
                statistics.get("commentCount"), "comment count"
            ),
            "shares": self._metric_count(
                statistics.get("shareCount"), "share count"
            ),
            "engagement_rate": self._metric_rate(statistics.get("engagement")),
            "raw_metrics": public_provider_data(
                {
                    "analytics_api": "organizationalEntityShareStatistics",
                    "organization_urn": organization_urn,
                    "post_urn": external_id,
                    "click_count": self._metric_count(
                        statistics.get("clickCount"), "click count"
                    ),
                    "total_share_statistics": statistics,
                    "response": payload,
                }
            ),
        }

    @staticmethod
    def _member_metric_count(
        payload: dict[str, Any],
        *,
        external_id: str,
        entity_type: str,
    ) -> int:
        elements = payload.get("elements")
        if not isinstance(elements, list):
            raise SocialProviderUnavailableError(
                "LinkedIn returned an invalid member analytics response."
            )
        matched: list[int] = []
        for element in elements:
            if not isinstance(element, dict):
                raise SocialProviderUnavailableError(
                    "LinkedIn returned an invalid member analytics response."
                )
            target = element.get("targetEntity")
            if not isinstance(target, dict) or target.get(entity_type) != external_id:
                continue
            matched.append(
                LinkedInProvider._metric_count(
                    element.get("count"), "member analytics count"
                )
            )
        if len(matched) > 1:
            raise SocialProviderUnavailableError(
                "LinkedIn returned duplicate member analytics totals."
            )
        if not matched:
            # Unlike organization share statistics, the member analytics
            # contract does not document an omitted entity as a zero. Treat
            # it as unavailable so MediaRouter never manufactures a metric.
            raise SocialProviderUnavailableError(
                "LinkedIn did not return the requested member analytics total."
            )
        return matched[0]

    @staticmethod
    def _organization_statistics(
        payload: dict[str, Any],
        *,
        external_id: str,
        organization_urn: str,
    ) -> dict[str, Any]:
        elements = payload.get("elements")
        if not isinstance(elements, list):
            raise SocialProviderUnavailableError(
                "LinkedIn returned an invalid organization analytics response."
            )
        matching: list[dict[str, Any]] = []
        for element in elements:
            if not isinstance(element, dict):
                raise SocialProviderUnavailableError(
                    "LinkedIn returned an invalid organization analytics response."
                )
            entity = element.get("share") or element.get("ugcPost")
            if entity != external_id:
                continue
            if element.get("organizationalEntity") != organization_urn:
                raise SocialProviderUnavailableError(
                    "LinkedIn organization analytics identity did not match the account."
                )
            statistics = element.get("totalShareStatistics")
            if not isinstance(statistics, dict):
                raise SocialProviderUnavailableError(
                    "LinkedIn returned invalid organization post statistics."
                )
            matching.append(statistics)
        if len(matching) > 1:
            raise SocialProviderUnavailableError(
                "LinkedIn returned duplicate organization post statistics."
            )
        # LinkedIn documents that an omitted requested share/UGC-post element
        # has zero counts. This is an official provider semantic, not a local
        # estimate, and is retained alongside the raw response.
        return matching[0] if matching else {
            "clickCount": 0,
            "commentCount": 0,
            "engagement": 0,
            "impressionCount": 0,
            "likeCount": 0,
            "shareCount": 0,
        }

    @staticmethod
    def _metric_count(value: object, name: str) -> int:
        if (
            not isinstance(value, int)
            or isinstance(value, bool)
            or value < 0
        ):
            raise SocialProviderUnavailableError(
                f"LinkedIn returned an invalid {name}."
            )
        return value

    @staticmethod
    def _metric_rate(value: object) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
            raise SocialProviderUnavailableError(
                "LinkedIn returned an invalid engagement rate."
            )
        return float(value)

    def publish_failure(self, result: dict[str, Any]) -> Exception:
        status = result.get("status")
        if status == "deleted":
            return SocialPublishFailedError("The LinkedIn post was deleted.")
        if status == "unavailable":
            return SocialProviderUnavailableError(
                "LinkedIn post status is unavailable."
            )
        return SocialPublishFailedError("LinkedIn rejected the publishing request.")

    async def _upload_image(
        self,
        token: dict[str, Any],
        path: Path,
        *,
        owner: str,
        state: dict[str, Any],
        persist: Any,
        heartbeat: Any,
    ) -> dict[str, Any]:
        image_urn = state.get("linkedin_image_urn")
        upload_url = state.get("linkedin_image_upload_url")
        uploaded = state.get("linkedin_image_uploaded") is True
        if image_urn is not None and (
            not isinstance(image_urn, str)
            or _IMAGE_URN.fullmatch(image_urn) is None
        ):
            raise SocialProviderUnavailableError(
                "LinkedIn image recovery state is invalid."
            )
        if not isinstance(image_urn, str):
            response = await self._rest_response(
                "POST",
                _IMAGES_INITIALIZE_ENDPOINT,
                token,
                json={"initializeUploadRequest": {"owner": owner}},
                operation="image upload initialization",
            )
            self._raise_rest_error(
                response, operation="image upload initialization", invalid_media=True
            )
            payload = self._response_json(
                response, operation="image upload initialization"
            )
            value = payload.get("value")
            if not isinstance(value, dict):
                raise SocialProviderUnavailableError(
                    "LinkedIn returned invalid image upload instructions."
                )
            candidate_urn = value.get("image")
            candidate_url = value.get("uploadUrl")
            expires_at = value.get("uploadUrlExpiresAt")
            if (
                not isinstance(candidate_urn, str)
                or _IMAGE_URN.fullmatch(candidate_urn) is None
                or not isinstance(candidate_url, str)
            ):
                raise SocialProviderUnavailableError(
                    "LinkedIn returned invalid image upload instructions."
                )
            self._validate_upload_url(candidate_url)
            self._validate_upload_expiry(expires_at)
            image_urn = candidate_urn
            upload_url = candidate_url
            state = {
                **state,
                "linkedin_media_kind": "image",
                "linkedin_image_urn": image_urn,
                "linkedin_image_upload_url": upload_url,
                "linkedin_image_upload_expires_at": expires_at,
                "linkedin_image_uploaded": False,
                "linkedin_publish_started_at": datetime.now(
                    timezone.utc
                ).isoformat(),
                "linkedin_post_submission_attempted": False,
            }
            await persist(state)
        if state.get("linkedin_media_kind") != "image":
            raise SocialProviderUnavailableError(
                "LinkedIn media recovery state does not match this post."
            )
        if not uploaded:
            if not isinstance(upload_url, str):
                raise SocialProviderUnavailableError(
                    "LinkedIn image upload URL is unavailable."
                )
            self._validate_upload_url(upload_url)
            self._validate_upload_expiry(
                state.get("linkedin_image_upload_expires_at")
            )
            # The current Images API delegates binary transfer to the official
            # Assets upload contract, which explicitly requires OAuth for an
            # image PUT. The token is never persisted in provider state.
            await self._put_file_range(
                upload_url,
                path,
                first_byte=0,
                last_byte=path.stat().st_size - 1,
                authorization=self._bearer(token),
                operation="image upload",
            )
            if heartbeat:
                await heartbeat()
            state = {**state, "linkedin_image_uploaded": True}
            await persist(state)
        return {
            "id": image_urn,
            "identity_type": "media",
            "metadata": {
                "media_urn": image_urn,
                "media_kind": "image",
            },
        }

    async def _upload_video(
        self,
        token: dict[str, Any],
        path: Path,
        *,
        owner: str,
        state: dict[str, Any],
        persist: Any,
        heartbeat: Any,
    ) -> dict[str, Any]:
        video_urn = state.get("linkedin_video_urn")
        if video_urn is not None and (
            not isinstance(video_urn, str)
            or _VIDEO_URN.fullmatch(video_urn) is None
        ):
            raise SocialProviderUnavailableError(
                "LinkedIn video recovery state is invalid."
            )
        if not isinstance(video_urn, str):
            response = await self._rest_response(
                "POST",
                _VIDEOS_INITIALIZE_ENDPOINT,
                token,
                json={
                    "initializeUploadRequest": {
                        "owner": owner,
                        "fileSizeBytes": path.stat().st_size,
                        "uploadCaptions": False,
                        "uploadThumbnail": False,
                    }
                },
                operation="video upload initialization",
            )
            self._raise_rest_error(
                response, operation="video upload initialization", invalid_media=True
            )
            payload = self._response_json(
                response, operation="video upload initialization"
            )
            value = payload.get("value")
            if not isinstance(value, dict):
                raise SocialProviderUnavailableError(
                    "LinkedIn returned invalid video upload instructions."
                )
            candidate_urn = value.get("video")
            instructions = value.get("uploadInstructions")
            upload_token = value.get("uploadToken")
            expires_at = value.get("uploadUrlsExpireAt")
            if (
                not isinstance(candidate_urn, str)
                or _VIDEO_URN.fullmatch(candidate_urn) is None
                or not isinstance(upload_token, str)
            ):
                raise SocialProviderUnavailableError(
                    "LinkedIn returned invalid video upload instructions."
                )
            normalized = self._validate_video_instructions(
                instructions, file_size=path.stat().st_size
            )
            self._validate_upload_expiry(expires_at)
            video_urn = candidate_urn
            state = {
                **state,
                "linkedin_media_kind": "video",
                "linkedin_video_urn": video_urn,
                "linkedin_video_upload_token": upload_token,
                "linkedin_video_upload_instructions": normalized,
                "linkedin_video_upload_expires_at": expires_at,
                "linkedin_video_uploaded_parts": {},
                "linkedin_video_finalized": False,
                "linkedin_publish_started_at": datetime.now(
                    timezone.utc
                ).isoformat(),
                "linkedin_post_submission_attempted": False,
            }
            await persist(state)
        if state.get("linkedin_media_kind") != "video":
            raise SocialProviderUnavailableError(
                "LinkedIn media recovery state does not match this post."
            )
        instructions = self._validate_video_instructions(
            state.get("linkedin_video_upload_instructions"),
            file_size=path.stat().st_size,
        )
        if state.get("linkedin_video_finalized") is not True:
            self._validate_upload_expiry(
                state.get("linkedin_video_upload_expires_at")
            )
        part_ids = state.get("linkedin_video_uploaded_parts")
        if not isinstance(part_ids, dict):
            raise SocialProviderUnavailableError(
                "LinkedIn video recovery part state is invalid."
            )
        uploaded_parts: dict[str, str] = {}
        for key, value in part_ids.items():
            if (
                isinstance(key, str)
                and key.isascii()
                and key.isdigit()
                and isinstance(value, str)
                and 0 < len(value) <= 2048
            ):
                uploaded_parts[key] = value
            else:
                raise SocialProviderUnavailableError(
                    "LinkedIn video recovery part state is invalid."
                )
        for index, instruction in enumerate(instructions):
            key = str(index)
            if key in uploaded_parts:
                continue
            response = await self._put_file_range(
                instruction["uploadUrl"],
                path,
                first_byte=instruction["firstByte"],
                last_byte=instruction["lastByte"],
                authorization=None,
                operation="video part upload",
            )
            etag = response.headers.get("etag")
            if not isinstance(etag, str):
                raise SocialProviderUnavailableError(
                    "LinkedIn did not return a video part ETag."
                )
            part_id = etag.strip().strip('"')
            if not part_id or len(part_id) > 2048:
                raise SocialProviderUnavailableError(
                    "LinkedIn returned an invalid video part ETag."
                )
            uploaded_parts[key] = part_id
            state = {
                **state,
                "linkedin_video_uploaded_parts": dict(uploaded_parts),
            }
            await persist(state)
            if heartbeat:
                await heartbeat()
        if state.get("linkedin_video_finalized") is not True:
            upload_token = state.get("linkedin_video_upload_token")
            if not isinstance(upload_token, str):
                raise SocialProviderUnavailableError(
                    "LinkedIn video upload token is unavailable."
                )
            ordered_parts = [uploaded_parts[str(i)] for i in range(len(instructions))]
            response = await self._rest_response(
                "POST",
                _VIDEOS_FINALIZE_ENDPOINT,
                token,
                json={
                    "finalizeUploadRequest": {
                        "video": video_urn,
                        "uploadToken": upload_token,
                        "uploadedPartIds": ordered_parts,
                    }
                },
                operation="video upload finalization",
            )
            self._raise_rest_error(
                response, operation="video upload finalization", invalid_media=True
            )
            state = {**state, "linkedin_video_finalized": True}
            await persist(state)
        processing_status = "not_polled_without_read_scope"
        if self._token_scopes(token) & _READ_SCOPES:
            await self._wait_for_video(token, video_urn, heartbeat=heartbeat)
            processing_status = "available"
        return {
            "id": video_urn,
            "identity_type": "media",
            "metadata": {
                "media_urn": video_urn,
                "media_kind": "video",
                "processing_status": processing_status,
            },
        }

    async def _wait_for_video(
        self, token: dict[str, Any], video_urn: str, *, heartbeat: Any
    ) -> None:
        deadline = datetime.now(timezone.utc) + timedelta(
            seconds=self.settings.linkedin_media_processing_timeout_seconds
        )
        while datetime.now(timezone.utc) < deadline:
            response = await self._rest_response(
                "GET",
                _VIDEO_ENDPOINT.format(video_urn=quote(video_urn, safe="")),
                token,
                operation="video processing status",
            )
            self._raise_rest_error(response, operation="video processing status")
            payload = self._response_json(
                response, operation="video processing status"
            )
            status = str(payload.get("status") or "").upper()
            if status == "AVAILABLE":
                return
            if status == "PROCESSING_FAILED":
                raise SocialMediaInvalidError(
                    "LinkedIn rejected the uploaded video during processing."
                )
            if status not in {"PROCESSING", "WAITING_UPLOAD"}:
                raise SocialProviderUnavailableError(
                    "LinkedIn returned an unknown video processing status."
                )
            if heartbeat:
                await heartbeat()
            remaining = max(
                0.0, (deadline - datetime.now(timezone.utc)).total_seconds()
            )
            await asyncio.sleep(
                min(
                    self.settings.linkedin_media_processing_poll_seconds,
                    remaining,
                )
            )
        raise SocialProviderUnavailableError(
            "LinkedIn video processing did not complete in time."
        )

    async def _put_file_range(
        self,
        upload_url: str,
        path: Path,
        *,
        first_byte: int,
        last_byte: int,
        authorization: str | None,
        operation: str,
    ) -> httpx.Response:
        self._validate_upload_url(upload_url)
        length = last_byte - first_byte + 1
        if first_byte < 0 or last_byte < first_byte or length > path.stat().st_size:
            raise SocialProviderUnavailableError(
                "LinkedIn returned an invalid upload byte range."
            )

        async def stream() -> Any:
            remaining = length
            async with aiofiles.open(path, "rb") as source:
                await source.seek(first_byte)
                while remaining:
                    chunk = await source.read(min(_STREAM_CHUNK_BYTES, remaining))
                    if not chunk:
                        raise SocialMediaInvalidError(
                            "LinkedIn media became unreadable during upload."
                        )
                    remaining -= len(chunk)
                    yield chunk

        headers = {
            "Content-Type": "application/octet-stream",
            "Content-Length": str(length),
        }
        if authorization:
            headers["Authorization"] = authorization
        try:
            response = await self._client.put(
                upload_url, headers=headers, content=stream()
            )
        except (httpx.TransportError, OSError) as exc:
            raise SocialProviderUnavailableError(
                f"LinkedIn {operation} is temporarily unavailable."
            ) from exc
        if response.status_code == 429:
            raise SocialRateLimitedError(
                f"LinkedIn {operation} rate limit reached."
            )
        if response.status_code >= 500:
            raise SocialProviderUnavailableError(
                f"LinkedIn {operation} is temporarily unavailable."
            )
        if response.status_code not in {200, 201, 202, 204}:
            raise SocialMediaInvalidError(f"LinkedIn {operation} was rejected.")
        return response

    async def _rest_response(
        self,
        method: str,
        url: str,
        token: dict[str, Any],
        *,
        operation: str,
        params: dict[str, str] | None = None,
        json: dict[str, object] | None = None,
        headers: dict[str, str] | None = None,
    ) -> httpx.Response:
        request_headers = {
            "Authorization": self._bearer(token),
            "Accept": "application/json",
            "Linkedin-Version": LINKEDIN_API_VERSION,
            "X-Restli-Protocol-Version": _RESTLI_PROTOCOL_VERSION,
            **(headers or {}),
        }
        try:
            return await self._client.request(
                method,
                url,
                params=params,
                json=json,
                headers=request_headers,
            )
        except httpx.TransportError as exc:
            raise SocialProviderUnavailableError(
                f"LinkedIn {operation} is temporarily unavailable."
            ) from exc

    @staticmethod
    def _response_json(
        response: httpx.Response, *, operation: str
    ) -> dict[str, Any]:
        try:
            payload = response.json()
        except ValueError as exc:
            raise SocialProviderUnavailableError(
                f"LinkedIn returned an invalid {operation} response."
            ) from exc
        if not isinstance(payload, dict):
            raise SocialProviderUnavailableError(
                f"LinkedIn returned an invalid {operation} response."
            )
        return payload

    @staticmethod
    def _raise_rest_error(
        response: httpx.Response,
        *,
        operation: str,
        invalid_media: bool = False,
    ) -> None:
        if response.is_success:
            return
        status = response.status_code
        if status == 401:
            raise SocialReauthRequiredError(
                "The LinkedIn account requires reauthorization."
            )
        if status == 403:
            raise SocialPermissionDeniedError(
                f"LinkedIn {operation} permission was denied."
            )
        if status == 429:
            raise SocialRateLimitedError(
                f"LinkedIn {operation} rate limit reached."
            )
        if status in {408, 409} or status >= 500:
            raise SocialProviderUnavailableError(
                f"LinkedIn {operation} is temporarily unavailable."
            )
        if invalid_media and status in {400, 413, 415, 422}:
            raise SocialMediaInvalidError(f"LinkedIn {operation} was rejected.")
        if status in {400, 404, 413, 415, 422}:
            raise SocialPublishFailedError(f"LinkedIn {operation} was rejected.")
        raise SocialProviderUnavailableError(
            f"LinkedIn {operation} request was rejected."
        )

    async def _token_request(
        self, form: dict[str, str], *, refresh: bool
    ) -> dict[str, Any]:
        try:
            response = await self._client.post(
                _TOKEN_ENDPOINT,
                data=form,
                headers={"Accept": "application/json"},
            )
        except httpx.TransportError as exc:
            raise SocialProviderUnavailableError(
                "LinkedIn OAuth is temporarily unavailable."
            ) from exc
        if not response.is_success:
            if response.status_code == 429:
                raise SocialRateLimitedError("LinkedIn OAuth rate limit reached.")
            if response.status_code >= 500:
                raise SocialProviderUnavailableError(
                    "LinkedIn OAuth is temporarily unavailable."
                )
            if refresh:
                raise SocialReauthRequiredError(
                    "The LinkedIn account requires reauthorization."
                )
            if response.status_code == 401:
                raise SocialProviderUnavailableError(
                    "LinkedIn OAuth client configuration was rejected."
                )
            raise SocialPermissionDeniedError(
                "LinkedIn rejected the authorization code."
            )
        try:
            payload = response.json()
        except ValueError as exc:
            raise SocialProviderUnavailableError(
                "LinkedIn returned an invalid OAuth response."
            ) from exc
        if not isinstance(payload, dict) or not isinstance(
            payload.get("access_token"), str
        ):
            raise SocialProviderUnavailableError(
                "LinkedIn returned an invalid OAuth response."
            )
        expires_in = payload.get("expires_in")
        if (
            not isinstance(expires_in, int)
            or isinstance(expires_in, bool)
            or expires_in <= 0
            or expires_in > 315_360_000
        ):
            raise SocialProviderUnavailableError(
                "LinkedIn returned an invalid OAuth expiry."
            )
        return payload

    async def _authorized_json(
        self,
        method: str,
        url: str,
        token: dict[str, Any],
        *,
        params: dict[str, str] | None = None,
        rest: bool = False,
        operation: str,
    ) -> dict[str, Any]:
        access_token = token.get("access_token")
        if not isinstance(access_token, str) or not access_token:
            raise SocialReauthRequiredError(
                "The LinkedIn account requires reauthorization."
            )
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/json",
        }
        if rest:
            headers.update(
                {
                    "Linkedin-Version": LINKEDIN_API_VERSION,
                    "X-Restli-Protocol-Version": _RESTLI_PROTOCOL_VERSION,
                }
            )
        try:
            response = await self._client.request(
                method, url, params=params, headers=headers
            )
        except httpx.TransportError as exc:
            raise SocialProviderUnavailableError(
                f"LinkedIn {operation} is temporarily unavailable."
            ) from exc
        if not response.is_success:
            if response.status_code == 401:
                raise SocialReauthRequiredError(
                    "The LinkedIn account requires reauthorization."
                )
            if response.status_code in {403, 404}:
                raise SocialPermissionDeniedError(
                    f"LinkedIn {operation} permission was denied."
                )
            if response.status_code == 429:
                raise SocialRateLimitedError(
                    f"LinkedIn {operation} rate limit reached."
                )
            if response.status_code >= 500:
                raise SocialProviderUnavailableError(
                    f"LinkedIn {operation} is temporarily unavailable."
                )
            raise SocialProviderUnavailableError(
                f"LinkedIn {operation} request was rejected."
            )
        try:
            payload = response.json()
        except ValueError as exc:
            raise SocialProviderUnavailableError(
                f"LinkedIn returned an invalid {operation} response."
            ) from exc
        if not isinstance(payload, dict):
            raise SocialProviderUnavailableError(
                f"LinkedIn returned an invalid {operation} response."
            )
        return payload

    def _ensure_configured(self) -> None:
        if not self.configuration_ready:
            raise SocialProviderUnavailableError(
                "LinkedIn OAuth credentials and redirect URI are not configured."
            )

    @staticmethod
    def _author_urn(account_id: str, account_type: str) -> str:
        if account_type == "linkedin_organization":
            if _ORGANIZATION_ID.fullmatch(account_id) is None:
                raise SocialPublishFailedError(
                    "LinkedIn organization identity is invalid."
                )
            return f"urn:li:organization:{account_id}"
        if account_type == "linkedin_member":
            if _PERSON_ID.fullmatch(account_id) is None:
                raise SocialPublishFailedError(
                    "LinkedIn member identity is invalid for publishing."
                )
            return f"urn:li:person:{account_id}"
        raise SocialCapabilityUnsupportedError(
            "This LinkedIn account type is not publishable."
        )

    @staticmethod
    def _validate_post_urn(value: str) -> None:
        if _POST_URN.fullmatch(value) is None:
            raise SocialPublishFailedError("LinkedIn post identity is invalid.")

    @staticmethod
    def _post_url(post_urn: str) -> str:
        return f"https://www.linkedin.com/feed/update/{post_urn}/"

    @staticmethod
    def _validate_upload_url(value: str) -> None:
        if len(value) > 8192:
            raise SocialProviderUnavailableError(
                "LinkedIn returned an invalid upload URL."
            )
        parsed = urlparse(value)
        hostname = (parsed.hostname or "").lower()
        allowed = (
            hostname == "linkedin.com"
            or hostname.endswith(".linkedin.com")
            or hostname == "licdn.com"
            or hostname.endswith(".licdn.com")
        )
        if (
            parsed.scheme != "https"
            or not allowed
            or parsed.username
            or parsed.password
            or parsed.fragment
        ):
            raise SocialProviderUnavailableError(
                "LinkedIn returned an invalid upload URL."
            )

    @staticmethod
    def _validate_upload_expiry(value: object) -> None:
        if (
            not isinstance(value, int)
            or isinstance(value, bool)
            or value <= int(datetime.now(timezone.utc).timestamp() * 1000)
        ):
            raise SocialProviderUnavailableError(
                "LinkedIn upload instructions are expired or invalid."
            )

    @classmethod
    def _validate_video_instructions(
        cls, value: object, *, file_size: int
    ) -> list[dict[str, Any]]:
        if (
            not isinstance(value, list)
            or not value
            or len(value) > _MAX_UPLOAD_INSTRUCTIONS
        ):
            raise SocialProviderUnavailableError(
                "LinkedIn returned invalid video upload instructions."
            )
        normalized: list[dict[str, Any]] = []
        expected_first = 0
        for item in value:
            if not isinstance(item, dict):
                raise SocialProviderUnavailableError(
                    "LinkedIn returned invalid video upload instructions."
                )
            first = item.get("firstByte")
            last = item.get("lastByte")
            url = item.get("uploadUrl")
            if (
                not isinstance(first, int)
                or isinstance(first, bool)
                or not isinstance(last, int)
                or isinstance(last, bool)
                or not isinstance(url, str)
                or first != expected_first
                or last < first
                or last >= file_size
            ):
                raise SocialProviderUnavailableError(
                    "LinkedIn returned invalid video upload byte ranges."
                )
            cls._validate_upload_url(url)
            normalized.append(
                {"firstByte": first, "lastByte": last, "uploadUrl": url}
            )
            expected_first = last + 1
        if expected_first != file_size:
            raise SocialProviderUnavailableError(
                "LinkedIn video upload ranges do not cover the complete file."
            )
        return normalized

    @staticmethod
    def _validate_video_dimensions(width: int, height: int) -> None:
        ratio = width / height
        valid = False
        if 1.70 <= ratio <= 1.80:
            valid = 640 <= width <= 1920 and 360 <= height <= 1080
        elif 0.95 <= ratio <= 1.05:
            valid = 360 <= width <= 1920 and 360 <= height <= 1920
        elif 0.75 <= ratio <= 0.85:
            valid = 360 <= width <= 1080 and 450 <= height <= 1350
        elif 0.54 <= ratio <= 0.58:
            valid = 360 <= width <= 1080 and 640 <= height <= 1920
        if not valid:
            raise SocialMediaInvalidError(
                "LinkedIn video dimensions or aspect ratio are unsupported."
            )

    @staticmethod
    def _token_scopes(token: dict[str, Any]) -> set[str]:
        values = token.get("_mediarouter_granted_scopes")
        if isinstance(values, list):
            return {
                value
                for value in values
                if isinstance(value, str) and value
            }
        raw = token.get("scope")
        if isinstance(raw, str):
            return {part for part in raw.replace(",", " ").split() if part}
        if isinstance(raw, list):
            return {part for part in raw if isinstance(part, str) and part}
        return set()

    @staticmethod
    def _access_token(token: dict[str, Any]) -> str:
        value = token.get("access_token")
        if not isinstance(value, str) or not value:
            raise SocialReauthRequiredError(
                "The LinkedIn account requires reauthorization."
            )
        return value

    @classmethod
    def _bearer(cls, token: dict[str, Any]) -> str:
        return f"Bearer {cls._access_token(token)}"

    @staticmethod
    def _text(value: object, maximum: int) -> str | None:
        if not isinstance(value, str):
            return None
        normalized = " ".join(value.split()).strip()
        return normalized[:maximum] or None

    @staticmethod
    def _https_url(value: object) -> str | None:
        if not isinstance(value, str) or len(value) > 2048:
            return None
        parsed = urlparse(value)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
        ):
            return None
        return value

    @classmethod
    def _locale(cls, value: object) -> str | dict[str, str] | None:
        if isinstance(value, str):
            return cls._text(value, 32)
        if not isinstance(value, dict):
            return None
        result: dict[str, str] = {}
        country = cls._text(value.get("country"), 8)
        language = cls._text(value.get("language"), 16)
        if country:
            result["country"] = country
        if language:
            result["language"] = language
        return result or None

    @classmethod
    def _logo_url(cls, payload: dict[str, Any]) -> str | None:
        """Return only a real HTTPS playable-stream URL, never an asset URN."""

        stack: list[object] = [payload.get("logoV2"), payload.get("logoV2.original~")]
        visited = 0
        while stack and visited < 250:
            value = stack.pop()
            visited += 1
            if isinstance(value, dict):
                for key, item in value.items():
                    if key in {"identifier", "url"}:
                        url = cls._https_url(item)
                        if url:
                            return url
                    if isinstance(item, (dict, list)):
                        stack.append(item)
            elif isinstance(value, list):
                stack.extend(value[:100])
        return None

    @staticmethod
    def _digital_media_urn(value: object) -> str | None:
        stack: list[object] = [value]
        visited = 0
        while stack and visited < 100:
            item = stack.pop()
            visited += 1
            if isinstance(item, str) and _DIGITAL_MEDIA_URN.fullmatch(item):
                return item
            if isinstance(item, dict):
                stack.extend(item.values())
            elif isinstance(item, list):
                stack.extend(item[:100])
        return None
