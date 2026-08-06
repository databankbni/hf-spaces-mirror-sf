from __future__ import annotations

from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.social.domain.errors import (
    SocialMediaInvalidError,
    SocialPermissionDeniedError,
    SocialReauthRequiredError,
)
from app.social.providers.youtube import YouTubeProvider
from app.social.schemas.youtube import YouTubePostMetadata


def settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        auth_enabled=False,
        google_client_id="google-client-id",
        google_client_secret="google-client-secret",
        social_oauth_encryption_key="test-only-encryption-material",
        temp_dir=tmp_path / "temp",
        output_dir=tmp_path / "outputs",
        youtube_upload_chunk_bytes=262_144,
        whisper_model="tiny",
    )


def metadata() -> YouTubePostMetadata:
    return YouTubePostMetadata(
        title="MediaRouter test video",
        description="A test upload",
        tags=["mediarouter", "test"],
        privacy_status="private",
        made_for_kids=False,
    )


async def test_youtube_authorization_url_requests_minimum_scope_and_pkce(tmp_path: Path) -> None:
    client = httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(500)))
    provider = YouTubeProvider(settings(tmp_path), http_client=client)
    try:
        url = await provider.get_authorization_url(
            state="s" * 32,
            redirect_uri="https://api.example/v1/social/accounts/youtube/callback",
            code_challenge="challenge",
        )
    finally:
        await client.aclose()
    parsed = parse_qs(urlparse(url).query)
    assert parsed["scope"] == ["https://www.googleapis.com/auth/youtube.upload"]
    assert parsed["code_challenge"] == ["challenge"]
    assert parsed["code_challenge_method"] == ["S256"]
    assert parsed["access_type"] == ["offline"]


async def test_youtube_exchange_refresh_and_channel_discovery(tmp_path: Path) -> None:
    received_verifier = False

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal received_verifier
        if request.url.path == "/token":
            form = request.content.decode()
            if "grant_type=authorization_code" in form:
                received_verifier = "code_verifier=verifier" in form
                return httpx.Response(200, json={"access_token": "access", "refresh_token": "refresh", "expires_in": 3600, "scope": "https://www.googleapis.com/auth/youtube.upload", "token_type": "Bearer"})
            return httpx.Response(200, json={"access_token": "refreshed", "expires_in": 3600, "token_type": "Bearer"})
        if request.url.path.endswith("/channels"):
            return httpx.Response(200, json={"items": [{"id": "UC-stable-channel", "snippet": {"title": "Test Channel", "customUrl": "@test", "thumbnails": {"high": {"url": "https://img.example/avatar.jpg"}}}}]})
        raise AssertionError(f"Unexpected request {request.method} {request.url}")

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = YouTubeProvider(settings(tmp_path), http_client=client)
    try:
        exchanged = await provider.exchange_code(code="code", redirect_uri="https://api.example/callback", code_verifier="verifier")
        refreshed = await provider.refresh_token(exchanged)
        account = await provider.get_account(exchanged)
    finally:
        await client.aclose()
    assert exchanged["access_token"] == "access"
    assert received_verifier
    assert refreshed["access_token"] == "refreshed"
    assert account["external_account_id"] == "UC-stable-channel"
    assert account["username"] == "@test"
    assert "email" not in account


async def test_youtube_resumable_upload_streams_file_and_returns_video_id(tmp_path: Path) -> None:
    media = tmp_path / "video.mp4"
    media.write_bytes(b"video-bytes")
    requests: list[httpx.Request] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.method == "POST" and request.url.path == "/upload/youtube/v3/videos":
            return httpx.Response(200, headers={"Location": "https://www.googleapis.com/upload/youtube/v3/videos?upload_id=session"})
        if request.method == "PUT":
            assert request.headers["Content-Range"] == f"bytes 0-{media.stat().st_size - 1}/{media.stat().st_size}"
            return httpx.Response(200, json={"id": "yt-video-id"})
        raise AssertionError(f"Unexpected request {request.method} {request.url}")

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = YouTubeProvider(settings(tmp_path), http_client=client)
    sessions: list[str | None] = []
    try:
        result = await provider.upload_media(
            {"access_token": "access"},
            {
                "path": media,
                "mime_type": "video/mp4",
                "file_size": media.stat().st_size,
                "probe": {
                    "container": "mov,mp4,m4a,3gp,3g2,mj2",
                    "duration": 1.0,
                    "resolution": {"width": 1280, "height": 720},
                    "video_streams": [{"codec": "h264"}],
                },
                "youtube_resource": metadata().to_youtube_resource(),
                "persist_upload_session": sessions.append,
            },
        )
    finally:
        await client.aclose()
    assert result == {"id": "yt-video-id", "url": "https://www.youtube.com/watch?v=yt-video-id"}
    assert sessions == ["https://www.googleapis.com/upload/youtube/v3/videos?upload_id=session"]
    assert len(requests) == 2


async def test_youtube_resumable_upload_reconciles_a_retry_without_restarting(tmp_path: Path) -> None:
    media = tmp_path / "video.mp4"
    media.write_bytes(b"video-bytes")
    chunk_attempts = 0
    session_queries = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal chunk_attempts, session_queries
        if request.method == "POST":
            return httpx.Response(200, headers={"Location": "https://www.googleapis.com/upload/youtube/v3/videos?upload_id=session"})
        content_range = request.headers.get("Content-Range")
        if content_range == f"bytes */{media.stat().st_size}":
            session_queries += 1
            return httpx.Response(200, json={"id": "yt-reconciled-video"})
        chunk_attempts += 1
        return httpx.Response(503, json={"error": {"errors": [{"reason": "backendError"}]}})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = YouTubeProvider(settings(tmp_path), http_client=client)
    try:
        result = await provider.upload_media(
            {"access_token": "access"},
            {
                "path": media,
                "mime_type": "video/mp4",
                "file_size": media.stat().st_size,
                "probe": {
                    "container": "mov,mp4,m4a,3gp,3g2,mj2",
                    "duration": 1.0,
                    "resolution": {"width": 1280, "height": 720},
                    "video_streams": [{"codec": "h264"}],
                },
                "youtube_resource": metadata().to_youtube_resource(),
            },
        )
    finally:
        await client.aclose()
    assert result["id"] == "yt-reconciled-video"
    assert chunk_attempts == 1
    assert session_queries == 1


async def test_youtube_rejects_invalid_media_before_creating_an_upload_session(tmp_path: Path) -> None:
    media = tmp_path / "audio.mp3"
    media.write_bytes(b"not-a-video")
    client = httpx.AsyncClient(transport=httpx.MockTransport(lambda _: httpx.Response(500)))
    provider = YouTubeProvider(settings(tmp_path), http_client=client)
    try:
        with pytest.raises(SocialMediaInvalidError):
            await provider.validate_media(
                {
                    "path": media,
                    "mime_type": "audio/mpeg",
                    "file_size": media.stat().st_size,
                    "probe": {},
                }
            )
    finally:
        await client.aclose()


async def test_youtube_status_deletion_and_public_video_metrics(tmp_path: Path) -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "DELETE":
            return httpx.Response(204)
        if request.url.params.get("part") == "snippet,status,processingDetails":
            return httpx.Response(200, json={"items": [{"id": "video", "snippet": {"publishedAt": "2030-01-01T00:00:00Z"}, "status": {"uploadStatus": "processed", "privacyStatus": "unlisted"}, "processingDetails": {"processingStatus": "succeeded"}}]})
        if request.url.params.get("part") == "statistics,snippet,status":
            return httpx.Response(200, json={"items": [{"id": "video", "snippet": {"publishedAt": "2030-01-01T00:00:00Z"}, "statistics": {"viewCount": "7", "likeCount": "2", "commentCount": "1"}}]})
        raise AssertionError(f"Unexpected request {request.method} {request.url}")

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = YouTubeProvider(settings(tmp_path), http_client=client)
    try:
        status = await provider.get_publish_status({"access_token": "access"}, "video")
        metrics = await provider.get_metrics({"access_token": "access"}, "video")
        await provider.delete_post({"access_token": "access"}, "video")
    finally:
        await client.aclose()
    assert status["status"] == "published"
    assert metrics["views"] == 7
    assert metrics["comments"] == 1


async def test_youtube_provider_normalizes_auth_and_permission_errors(tmp_path: Path) -> None:
    async def unauthorized(_: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": "do not leak"}})

    client = httpx.AsyncClient(transport=httpx.MockTransport(unauthorized))
    provider = YouTubeProvider(settings(tmp_path), http_client=client)
    try:
        with pytest.raises(SocialReauthRequiredError):
            await provider.get_publish_status({"access_token": "access"}, "video")
    finally:
        await client.aclose()

    async def forbidden(_: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"error": {"errors": [{"reason": "forbidden"}]}})

    client = httpx.AsyncClient(transport=httpx.MockTransport(forbidden))
    provider = YouTubeProvider(settings(tmp_path), http_client=client)
    try:
        with pytest.raises(SocialPermissionDeniedError):
            await provider.delete_post({"access_token": "access"}, "video")
    finally:
        await client.aclose()


async def test_youtube_rejects_a_pkce_mismatch_without_exposing_google_details(tmp_path: Path) -> None:
    async def rejected(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400,
            json={"error": {"message": "PKCE verifier did not match", "errors": []}},
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(rejected))
    provider = YouTubeProvider(settings(tmp_path), http_client=client)
    try:
        with pytest.raises(SocialReauthRequiredError) as raised:
            await provider.exchange_code(
                code="code",
                redirect_uri="https://api.example/callback",
                code_verifier="wrong-verifier",
            )
    finally:
        await client.aclose()
    assert "PKCE verifier" not in str(raised.value)


async def test_youtube_status_reconciliation_reports_processing_and_failed(tmp_path: Path) -> None:
    responses = iter(
        [
            {"items": [{"id": "video", "status": {"uploadStatus": "uploaded"}, "processingDetails": {"processingStatus": "processing"}}]},
            {"items": [{"id": "video", "status": {"uploadStatus": "failed"}, "processingDetails": {"processingStatus": "failed", "processingFailureReason": "transcodeFailed"}}]},
        ]
    )

    async def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=next(responses))

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = YouTubeProvider(settings(tmp_path), http_client=client)
    try:
        processing = await provider.get_publish_status({"access_token": "access"}, "video")
        failed = await provider.get_publish_status({"access_token": "access"}, "video")
    finally:
        await client.aclose()
    assert processing["status"] == "processing"
    assert failed["status"] == "failed"
    assert failed["metadata"]["failure_reason"] == "transcodeFailed"


def test_youtube_metadata_requires_explicit_policy_declaration() -> None:
    with pytest.raises(ValidationError):
        YouTubePostMetadata.model_validate({"title": "No audience declaration"})
    with pytest.raises(ValidationError):
        YouTubePostMetadata.model_validate(
            {"title": "Invalid scheduled status", "made_for_kids": False, "privacy_status": "public", "scheduled_publish_at": "2030-01-01T00:00:00Z"}
        )
