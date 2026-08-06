"""Phase 5B X publishing coverage using only mocked official API traffic."""

from __future__ import annotations

import base64
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs

import httpx
import pytest
from pydantic import ValidationError

from app.container import build_container
from app.core.config import Settings
from app.social.domain.errors import (
    SocialAccountNotFoundError,
    SocialCapabilityUnsupportedError,
    SocialIdempotencyConflictError,
    SocialMediaInvalidError,
    SocialPermissionDeniedError,
    SocialPostNotFoundError,
    SocialProviderUnavailableError,
    SocialPublishFailedError,
    SocialRateLimitedError,
    SocialReauthRequiredError,
)
from app.social.models import SocialAccount
from app.social.providers.x import XProvider
from app.social.schemas.posts import SocialPostCreate
from app.social.schemas.x import XPostMetadata
from app.social.workers.publisher import SocialPublisher

_REDIRECT_URI = "https://api.example.com/v1/social/accounts/x/callback"


def publishing_settings(tmp_path: Path, **overrides: object) -> Settings:
    values: dict[str, object] = {
        "_env_file": None,
        "auth_enabled": False,
        "database_url": f"sqlite+aiosqlite:///{tmp_path / 'security.db'}",
        "social_database_url": f"sqlite+aiosqlite:///{tmp_path / 'social.db'}",
        "social_auto_migrate": True,
        "social_worker_enabled": False,
        "social_oauth_encryption_key": "phase-5b-test-encryption-material",
        "social_oauth_redirect_base_url": "https://api.example.com",
        "x_client_id": "x-client-id",
        "x_client_secret": "x-client-secret",
        "x_redirect_uri": _REDIRECT_URI,
        "x_publishing_enabled": True,
        "x_upload_chunk_bytes": 1_048_576,
        "x_media_processing_poll_seconds": 1,
        "temp_dir": tmp_path / "temp",
        "output_dir": tmp_path / "outputs",
        "cleanup_interval_seconds": 3600,
        "whisper_model": "tiny",
    }
    values.update(overrides)
    return Settings(**values)


def video_probe(**overrides: object) -> dict[str, object]:
    values: dict[str, object] = {
        "container": "mov,mp4,m4a,3gp,3g2,mj2",
        "duration": 15.0,
        "fps": 30.0,
        "resolution": {"width": 1280, "height": 720},
        "video_streams": [{
            "codec": "h264",
            "profile": "High",
            "pixel_format": "yuv420p",
            "field_order": "progressive",
            "sample_aspect_ratio": "1:1",
        }],
        "audio_streams": [{"codec": "aac", "profile": "LC", "channels": 2}],
    }
    values.update(overrides)
    return values


def image_probe(
    *, codec: str = "png", container: str = "png_pipe"
) -> dict[str, object]:
    return {
        "container": container,
        "duration": None,
        "fps": 25.0,
        "resolution": {"width": 1200, "height": 675},
        "video_streams": [{"codec": codec, "frame_count": 1}],
        "audio_streams": [],
    }


def media(path: Path, mime_type: str, probe: dict[str, object]) -> dict[str, object]:
    return {
        "path": path,
        "mime_type": mime_type,
        "file_size": path.stat().st_size,
        "probe": probe,
    }


def x_post_payload(
    account_id: str,
    *,
    text: str = "A production-safe X update",
    publish_mode: str = "draft",
    scheduled_at: datetime | None = None,
) -> SocialPostCreate:
    value: dict[str, object] = {
        "publish_mode": publish_mode,
        "targets": [{
            "social_account_id": account_id,
            "caption": {"text": text},
            "x": {"text": text},
        }],
    }
    if scheduled_at is not None:
        value.update({"scheduled_at": scheduled_at, "timezone": "Asia/Tokyo"})
    return SocialPostCreate.model_validate(value)


async def connected_x_account(
    container: object,
    workspace_id: str,
    *,
    scopes: list[str] | None = None,
) -> SocialAccount:
    social = container.social  # type: ignore[attr-defined]
    account = await social.accounts.repository.create(
        SocialAccount(
            workspace_id=workspace_id,
            provider="x",
            account_type="user",
            external_account_id="2244994945",
            username="x_user",
            display_name="X User",
            status="connected",
        )
    )
    await social.accounts.tokens.store(
        workspace_id,
        account.id,
        {"access_token": "provider-token", "refresh_token": "refresh-token"},
        expires_at=datetime.now(timezone.utc) + timedelta(hours=2),
        scopes=scopes
        or ["tweet.read", "users.read", "offline.access", "tweet.write", "media.write"],
        token_type="bearer",
    )
    return account


def test_x_metadata_is_typed_and_text_only_posts_are_supported() -> None:
    metadata = XPostMetadata.model_validate({
        "text": "A reply",
        "reply": {
            "in_reply_to_tweet_id": "1890123456789012345",
            "auto_populate_reply_metadata": True,
        },
    })
    assert metadata.to_post_payload() == {
        "text": "A reply",
        "reply": {
            "in_reply_to_tweet_id": "1890123456789012345",
            "auto_populate_reply_metadata": True,
        },
    }
    with pytest.raises(ValidationError):
        XPostMetadata.model_validate({"text": "post", "quote_tweet_id": "1"})
    with pytest.raises(ValidationError):
        XPostMetadata.model_validate({
            "text": "post",
            "reply": {"in_reply_to_tweet_id": "١٢٣"},
        })
    with pytest.raises(ValidationError):
        XPostMetadata.model_validate({
            "text": "post",
            "reply": {
                "in_reply_to_tweet_id": "123",
                "exclude_reply_controls": True,
            },
        })

    post = SocialPostCreate.model_validate({
        "targets": [{"social_account_id": "x-account", "x": {"text": "post"}}],
    })
    assert post.media_asset_id is None
    with pytest.raises(ValidationError):
        SocialPostCreate.model_validate({
            "targets": [{"social_account_id": "x-account", "x": {}}],
        })


async def test_x_text_and_reply_creation_uses_official_create_post_endpoint(
    tmp_path: Path,
) -> None:
    requests: list[httpx.Request] = []
    persisted: list[dict[str, object]] = []

    async def persist(value: dict[str, object]) -> None:
        persisted.append(dict(value))

    async def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        assert request.url == httpx.URL("https://api.x.com/2/tweets")
        assert request.headers["authorization"] == "Bearer provider-token"
        assert json.loads(request.content) == {
            "text": "A production update",
            "reply": {
                "in_reply_to_tweet_id": "1890123456789012345",
                "auto_populate_reply_metadata": True,
            },
        }
        return httpx.Response(
            201,
            json={"data": {"id": "1901234567890123456", "text": "A production update"}},
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = XProvider(publishing_settings(tmp_path), http_client=client)
    try:
        result = await provider.publish(
            {"access_token": "provider-token"},
            {
                "x_post_metadata": {
                    "text": "A production update",
                    "reply": {
                        "in_reply_to_tweet_id": "1890123456789012345",
                        "auto_populate_reply_metadata": True,
                    },
                },
                "upload": {"identity_type": "none"},
                "provider_state": {"x_post_submission_attempted": False},
                "persist_provider_state": persist,
            },
        )
    finally:
        await client.aclose()

    assert result["id"] == "1901234567890123456"
    assert len(requests) == 1
    assert persisted[-1]["x_post_submission_attempted"] is True


async def test_x_image_upload_and_media_post_use_server_generated_media_id(
    tmp_path: Path,
) -> None:
    image = tmp_path / "post.png"
    image.write_bytes(b"production-image")
    persisted: list[dict[str, object]] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/2/media/upload":
            body = json.loads(request.content)
            assert body == {
                "media": base64.b64encode(image.read_bytes()).decode("ascii"),
                "media_category": "tweet_image",
                "media_type": "image/png",
                "shared": False,
            }
            return httpx.Response(
                200,
                json={"data": {"id": "1890000000000000001", "media_key": "3_1890000000000000001"}},
            )
        assert request.url.path == "/2/tweets"
        assert json.loads(request.content) == {
            "media": {"media_ids": ["1890000000000000001"]},
        }
        return httpx.Response(
            201,
            json={"data": {"id": "1900000000000000001", "text": ""}},
        )

    async def persist(value: dict[str, object]) -> None:
        persisted.append(dict(value))

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = XProvider(publishing_settings(tmp_path), http_client=client)
    try:
        uploaded = await provider.upload_media(
            {"access_token": "provider-token"},
            {
                **media(image, "image/png", image_probe()),
                "persist_provider_state": persist,
            },
        )
        published = await provider.publish(
            {"access_token": "provider-token"},
            {
                "upload": uploaded,
                "x_post_metadata": {},
                "provider_state": persisted[-1],
                "persist_provider_state": persist,
            },
        )
    finally:
        await client.aclose()

    assert uploaded["identity_type"] == "media"
    assert published["id"] == "1900000000000000001"
    assert persisted[-1]["x_media_id"] == "1890000000000000001"
    assert persisted[-1]["x_post_submission_attempted"] is True


async def test_x_video_upload_streams_chunks_finalizes_and_checks_status(
    tmp_path: Path,
) -> None:
    chunk_size = 1_048_576
    video = tmp_path / "post.mp4"
    video.write_bytes(b"a" * chunk_size + b"tail")
    appended: list[tuple[int, bytes]] = []
    heartbeats = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/initialize"):
            assert json.loads(request.content) == {
                "media_category": "tweet_video",
                "media_type": "video/mp4",
                "shared": False,
                "total_bytes": video.stat().st_size,
            }
            return httpx.Response(
                200,
                json={"data": {"id": "1890000000000000002", "media_key": "7_1890000000000000002"}},
            )
        if request.url.path.endswith("/append"):
            body = json.loads(request.content)
            appended.append((body["segment_index"], base64.b64decode(body["media"])))
            return httpx.Response(200, json={"data": {}})
        if request.url.path.endswith("/finalize"):
            return httpx.Response(200, json={"data": {"id": "1890000000000000002"}})
        assert request.method == "GET"
        assert request.url.path == "/2/media/upload"
        assert parse_qs(request.url.query.decode()) == {
            "command": ["STATUS"],
            "media_id": ["1890000000000000002"],
        }
        return httpx.Response(
            200,
            json={"data": {"processing_info": {"state": "succeeded"}}},
        )

    async def heartbeat() -> None:
        nonlocal heartbeats
        heartbeats += 1

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = XProvider(publishing_settings(tmp_path), http_client=client)
    try:
        result = await provider.upload_media(
            {"access_token": "provider-token"},
            {
                **media(video, "video/mp4", video_probe()),
                "persist_provider_state": lambda _value: _async_none(),
                "heartbeat": heartbeat,
            },
        )
    finally:
        await client.aclose()

    assert result["id"] == "1890000000000000002"
    assert appended == [(0, b"a" * chunk_size), (1, b"tail")]
    assert heartbeats == 2


async def _async_none() -> None:
    return None


async def test_x_animated_gif_uses_chunked_tweet_gif_workflow(
    tmp_path: Path,
) -> None:
    gif = tmp_path / "post.gif"
    gif.write_bytes(b"gif-data")
    paths: list[str] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        if request.url.path.endswith("/initialize"):
            assert json.loads(request.content)["media_category"] == "tweet_gif"
            return httpx.Response(
                200,
                json={
                    "data": {
                        "id": "1890000000000000003",
                        "media_key": "16_1890000000000000003",
                    }
                },
            )
        if request.url.path.endswith("/append"):
            return httpx.Response(200, json={"data": {}})
        if request.url.path.endswith("/finalize"):
            return httpx.Response(200, json={"data": {}})
        return httpx.Response(200, json={"data": {}})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = XProvider(publishing_settings(tmp_path), http_client=client)
    try:
        result = await provider.upload_media(
            {"access_token": "provider-token"},
            media(gif, "image/gif", image_probe(codec="gif", container="gif")),
        )
    finally:
        await client.aclose()

    assert result["id"] == "1890000000000000003"
    assert "/2/media/upload/initialize" in paths
    assert paths.count("/2/media/upload") == 1


@pytest.mark.parametrize(
    ("probe", "message"),
    [
        (video_probe(duration=141), "duration"),
        (video_probe(fps=None), "frame rate"),
        (video_probe(fps=61), "frame rate"),
        (video_probe(resolution={"width": 1280, "height": 300}), "aspect ratio"),
        (video_probe(video_streams=[{"codec": "hevc"}]), "H.264"),
        (
            video_probe(
                video_streams=[{
                    "codec": "h264",
                    "pixel_format": None,
                    "field_order": "progressive",
                    "sample_aspect_ratio": "1:1",
                }]
            ),
            "4:2:0",
        ),
        (video_probe(audio_streams=[{"codec": "opus"}]), "AAC"),
    ],
)
async def test_x_media_validation_rejects_incompatible_video(
    tmp_path: Path,
    probe: dict[str, object],
    message: str,
) -> None:
    video = tmp_path / "invalid.mp4"
    video.write_bytes(b"invalid")
    provider = XProvider(publishing_settings(tmp_path))
    try:
        with pytest.raises(SocialMediaInvalidError, match=message):
            await provider.validate_media(media(video, "video/mp4", probe))
    finally:
        await provider.close()


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (401, SocialReauthRequiredError),
        (403, SocialPermissionDeniedError),
        (404, SocialCapabilityUnsupportedError),
        (429, SocialRateLimitedError),
        (500, SocialProviderUnavailableError),
        (502, SocialProviderUnavailableError),
        (503, SocialProviderUnavailableError),
        (504, SocialProviderUnavailableError),
        (400, SocialPublishFailedError),
        (422, SocialPublishFailedError),
    ],
)
async def test_x_post_error_normalization(
    tmp_path: Path,
    status: int,
    expected: type[Exception],
) -> None:
    async def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json={"title": "provider detail must stay private"})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = XProvider(publishing_settings(tmp_path), http_client=client)
    persisted: list[dict[str, object]] = []

    async def persist(value: dict[str, object]) -> None:
        persisted.append(dict(value))

    try:
        with pytest.raises(expected) as raised:
            await provider.publish(
                {"access_token": "provider-token"},
                {
                    "x_post_metadata": {"text": "post"},
                    "upload": {},
                    "provider_state": {"x_post_submission_attempted": False},
                    "persist_provider_state": persist,
                },
            )
    finally:
        await client.aclose()
    assert "provider-token" not in str(raised.value)
    assert "provider detail" not in str(raised.value)
    assert persisted
    if status in {400, 401, 403, 404, 422, 429}:
        assert persisted[-1]["x_post_submission_attempted"] is False
        assert "x_post_submission_started_at" not in persisted[-1]
    else:
        assert persisted[-1]["x_post_submission_attempted"] is True


async def test_x_media_access_tier_404_is_a_capability_error(tmp_path: Path) -> None:
    image = tmp_path / "post.png"
    image.write_bytes(b"image")

    async def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"title": "Not Found"})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = XProvider(publishing_settings(tmp_path), http_client=client)
    try:
        with pytest.raises(SocialCapabilityUnsupportedError):
            await provider.upload_media(
                {"access_token": "provider-token"},
                media(image, "image/png", image_probe()),
            )
    finally:
        await client.aclose()


async def test_x_status_delete_and_pending_publish_reconciliation(
    tmp_path: Path,
) -> None:
    started = datetime.now(timezone.utc) - timedelta(seconds=1)
    calls: list[str] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        calls.append(f"{request.method} {request.url.path}")
        if request.method == "GET" and request.url.path.endswith("/tweets"):
            query = parse_qs(request.url.query.decode())
            assert query["max_results"] == ["100"]
            assert "start_time" in query
            return httpx.Response(200, json={
                "data": [{
                    "id": "1900000000000000004",
                    "text": "Recovered post",
                    "created_at": datetime.now(timezone.utc).isoformat(),
                }],
                "meta": {"result_count": 1},
            })
        if request.method == "GET":
            return httpx.Response(200, json={
                "data": {"id": "1900000000000000004", "text": "Recovered post"},
            })
        assert request.method == "DELETE"
        return httpx.Response(200, json={"data": {"deleted": True}})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = XProvider(publishing_settings(tmp_path), http_client=client)
    try:
        recovered = await provider.reconcile_pending_publish(
            {"access_token": "provider-token"},
            {
                "provider_account_id": "2244994945",
                "provider_state": {
                    "x_post_submission_attempted": True,
                    "x_post_submission_started_at": started.isoformat(),
                },
                "x_post_metadata": {"text": "Recovered post"},
                "upload": {"identity_type": "none"},
            },
        )
        status = await provider.get_publish_status(
            {"access_token": "provider-token"}, "1900000000000000004"
        )
        await provider.delete_post(
            {"access_token": "provider-token"}, "1900000000000000004"
        )
    finally:
        await client.aclose()

    assert recovered and recovered["id"] == "1900000000000000004"
    assert status["status"] == "published"
    assert calls[-1] == "DELETE /2/tweets/1900000000000000004"


async def test_x_uncertain_create_post_outcome_never_resubmits(
    tmp_path: Path,
) -> None:
    create_calls = 0
    provider_state: dict[str, object] = {
        "x_post_submission_attempted": False,
        "x_publish_started_at": datetime.now(timezone.utc).isoformat(),
    }

    async def persist(value: dict[str, object]) -> None:
        provider_state.clear()
        provider_state.update(value)

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal create_calls
        if request.method == "POST":
            create_calls += 1
            raise httpx.ReadTimeout("response lost after X accepted the post", request=request)
        assert request.method == "GET"
        return httpx.Response(200, json={"meta": {"result_count": 0}})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = XProvider(publishing_settings(tmp_path), http_client=client)
    payload = {
        "provider_account_id": "2244994945",
        "provider_state": provider_state,
        "persist_provider_state": persist,
        "x_post_metadata": {"text": "Uncertain post"},
        "upload": {"identity_type": "none"},
    }
    try:
        with pytest.raises(SocialProviderUnavailableError):
            await provider.publish(
                {"access_token": "provider-token"},
                payload,
            )
        assert provider_state["x_post_submission_attempted"] is True

        with pytest.raises(SocialProviderUnavailableError, match="reconciled"):
            await provider.reconcile_pending_publish(
                {"access_token": "provider-token"},
                {**payload, "provider_state": provider_state},
            )

        with pytest.raises(SocialProviderUnavailableError, match="uncertain"):
            await provider.publish(
                {"access_token": "provider-token"},
                {**payload, "provider_state": provider_state},
            )
    finally:
        await client.aclose()

    assert create_calls == 1


async def test_x_idempotency_scheduling_authorization_and_workspace_isolation(
    tmp_path: Path,
) -> None:
    container = build_container(publishing_settings(tmp_path))
    await container.social.initialize()
    try:
        account = await connected_x_account(container, "workspace-a")
        payload = x_post_payload(account.id)
        first = await container.social.publishing.create(
            workspace_id="workspace-a",
            user_id="user-a",
            payload=payload,
            idempotency_key="x-create-key",
        )
        duplicate = await container.social.publishing.create(
            workspace_id="workspace-a",
            user_id="user-a",
            payload=payload,
            idempotency_key="x-create-key",
        )
        assert duplicate.id == first.id
        with pytest.raises(SocialIdempotencyConflictError):
            await container.social.publishing.create(
                workspace_id="workspace-a",
                user_id="user-a",
                payload=x_post_payload(account.id, text="Different payload"),
                idempotency_key="x-create-key",
            )
        scheduled = await container.social.publishing.create(
            workspace_id="workspace-a",
            user_id="user-a",
            payload=x_post_payload(
                account.id,
                publish_mode="schedule",
                scheduled_at=datetime.now(timezone.utc) + timedelta(hours=1),
            ),
            idempotency_key="x-schedule-key",
        )
        assert scheduled.status.value == "scheduled"
        with pytest.raises(SocialAccountNotFoundError):
            await container.social.publishing.create(
                workspace_id="workspace-b",
                user_id="user-b",
                payload=x_post_payload(account.id),
                idempotency_key="workspace-b-key",
            )
        with pytest.raises(SocialPostNotFoundError):
            await container.social.publishing.delete("workspace-b", first.id)

        read_only = await connected_x_account(
            container,
            "workspace-read-only",
            scopes=["tweet.read", "users.read", "offline.access"],
        )
        with pytest.raises(SocialPermissionDeniedError):
            await container.social.publishing.create(
                workspace_id="workspace-read-only",
                user_id="user-read-only",
                payload=x_post_payload(read_only.id, publish_mode="now"),
                idempotency_key="missing-write-scopes",
            )
    finally:
        await container.social.close()
        await container.security_database.close()


async def test_x_worker_publishes_text_once_and_persists_final_post_identity(
    tmp_path: Path,
) -> None:
    container = build_container(publishing_settings(tmp_path))
    await container.social.initialize()
    adapter = container.social.accounts.providers.get("x")
    assert isinstance(adapter, XProvider)
    await adapter._client.aclose()
    create_calls = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal create_calls
        if request.method == "GET" and request.url.path.endswith("/users/2244994945/tweets"):
            return httpx.Response(200, json={"meta": {"result_count": 0}})
        if request.method == "POST" and request.url.path == "/2/tweets":
            create_calls += 1
            return httpx.Response(201, json={
                "data": {"id": "1900000000000000005", "text": "Worker post"},
            })
        if request.method == "GET" and request.url.path.endswith("1900000000000000005"):
            return httpx.Response(200, json={
                "data": {"id": "1900000000000000005", "text": "Worker post"},
            })
        raise AssertionError(f"Unexpected request: {request.method} {request.url}")

    adapter._client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    adapter._owns_client = True
    try:
        account = await connected_x_account(container, "workspace-worker")
        post = await container.social.publishing.create(
            workspace_id="workspace-worker",
            user_id="worker-user",
            payload=x_post_payload(
                account.id, text="Worker post", publish_mode="now"
            ),
            idempotency_key="worker-create-key",
        )
        jobs = await container.social.jobs.list("workspace-worker")
        assert len(jobs) == 1
        await SocialPublisher(container.social).process("workspace-worker", jobs[0].id)

        stored = await container.social.publishing.get("workspace-worker", post.id)
        stored_job = await container.social.jobs.get("workspace-worker", jobs[0].id)
        assert stored.status.value == "published"
        assert stored.targets[0].external_post_id == "1900000000000000005"
        assert stored_job.status.value == "published"
        assert create_calls == 1
        assert "provider-token" not in stored.model_dump_json()
        assert "provider-token" not in stored_job.model_dump_json()
    finally:
        await container.social.close()
        await container.security_database.close()
