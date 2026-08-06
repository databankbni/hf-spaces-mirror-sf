"""Phase 4C TikTok analytics, security, tenancy, and certification coverage.

Normal CI uses only SQLite and mocked official TikTok endpoints. Live provider
traffic is opt-in and requires a dedicated test creator plus explicit consent
to create a SELF_ONLY post.
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from sqlalchemy import select

from app.container import build_container
from app.core.config import Settings
from app.core.logger import JsonFormatter
from app.mcp.registry import MCPRegistry
from app.mcp.server import create_mcp_server
from app.security.context import AuthContext, auth_context, http_auth_applied
from app.services.ffprobe_service import FFprobeService
from app.social.domain.errors import (
    SocialAccountNotFoundError,
    SocialJobNotFoundError,
    SocialMediaInvalidError,
    SocialPermissionDeniedError,
    SocialPostNotFoundError,
    SocialProviderUnavailableError,
    SocialPublishFailedError,
    SocialRateLimitedError,
    SocialReauthRequiredError,
)
from app.social.domain.retry import classify_retry
from app.social.models import (
    SocialAccount,
    SocialAuditEvent,
    SocialJob,
    SocialMediaAsset,
    SocialPost,
    SocialPostMetric,
    SocialPostTarget,
)
from app.social.providers.tiktok import TikTokProvider
from app.social.schemas.accounts import SocialAccountConnectRequest, SocialAccountView
from app.social.schemas.jobs import SocialJobView
from app.social.schemas.tiktok import TikTokPostMetadata


def phase4c_settings(tmp_path: Path, **overrides: object) -> Settings:
    values: dict[str, object] = {
        "_env_file": None,
        "auth_enabled": False,
        "database_url": f"sqlite+aiosqlite:///{tmp_path / 'security.db'}",
        "social_database_url": f"sqlite+aiosqlite:///{tmp_path / 'social.db'}",
        "social_auto_migrate": True,
        "social_worker_enabled": False,
        "social_oauth_encryption_key": "phase-4c-test-encryption-material",
        "tiktok_client_key": "tiktok-client-key",
        "tiktok_client_secret": "tiktok-client-secret",
        "tiktok_redirect_uri": (
            "https://api.example.com/v1/social/accounts/tiktok/callback"
        ),
        "tiktok_direct_post_enabled": True,
        "temp_dir": tmp_path / "temp",
        "output_dir": tmp_path / "outputs",
        "cleanup_interval_seconds": 3600,
        "whisper_model": "tiny",
    }
    values.update(overrides)
    return Settings(**values)


@pytest.fixture
async def phase4c_container(tmp_path: Path):
    container = build_container(phase4c_settings(tmp_path))
    await container.social.initialize()
    try:
        yield container
    finally:
        await container.social.close()
        await container.security_database.close()


async def test_tiktok_video_query_analytics_normalizes_only_official_metrics(
    tmp_path: Path,
) -> None:
    secret = "analytics-access-token-that-must-not-leak"

    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v2/video/query/"
        assert request.headers["authorization"] == f"Bearer {secret}"
        assert secret not in str(request.url)
        fields = parse_qs(request.url.query.decode())["fields"][0].split(",")
        assert {"view_count", "like_count", "comment_count", "share_count"} <= set(
            fields
        )
        assert json.loads(request.content) == {
            "filters": {"video_ids": ["public-video-id"]}
        }
        return httpx.Response(
            200,
            json={
                "data": {
                    "videos": [
                        {
                            "id": "public-video-id",
                            "create_time": 1_785_456_000,
                            "share_url": "https://www.tiktok.com/@creator/video/public-video-id",
                            "view_count": 101,
                            "like_count": 22,
                            "comment_count": 3,
                            "share_count": 4,
                            "title": "Provider-returned title",
                            "access_token": secret,
                        }
                    ]
                },
                "error": {"code": "ok", "message": "", "log_id": "safe-log-id"},
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = TikTokProvider(phase4c_settings(tmp_path), http_client=client)
    try:
        result = await provider.get_metrics(
            {"access_token": secret}, "public-video-id"
        )
    finally:
        await client.aclose()

    assert result["status"] == "available"
    assert result["views"] == 101
    assert result["likes"] == 22
    assert result["comments"] == 3
    assert result["shares"] == 4
    assert result["published_at"] == 1_785_456_000
    assert result["raw_metrics"]["title"] == "Provider-returned title"
    assert secret not in json.dumps(result)


async def test_tiktok_analytics_scope_is_explicit_and_persists_public_video_metrics(
    phase4c_container,
) -> None:
    social = phase4c_container.social
    provider = social.accounts.providers.get("tiktok")
    assert provider.capabilities.analytics
    assert provider.capabilities.analytics_required_scopes == ["video.list"]

    normal = await social.oauth.connect(
        provider="tiktok",
        workspace_id="workspace-tiktok",
        user_id="user-tiktok",
        payload=SocialAccountConnectRequest(),
    )
    elevated = await social.oauth.connect(
        provider="tiktok",
        workspace_id="workspace-tiktok",
        user_id="user-tiktok",
        payload=SocialAccountConnectRequest(authorization_purpose="analytics"),
    )
    assert "video.list" not in parse_qs(
        urlparse(normal.authorization_url or "").query
    )["scope"][0].split(",")
    assert "video.list" in parse_qs(
        urlparse(elevated.authorization_url or "").query
    )["scope"][0].split(",")

    account = await social.accounts.repository.create(
        SocialAccount(
            workspace_id="workspace-tiktok",
            provider="tiktok",
            account_type="creator",
            external_account_id="open-id",
            status="connected",
        )
    )
    await social.accounts.tokens.store(
        "workspace-tiktok",
        account.id,
        {"access_token": "encrypted-analytics-token"},
        scopes=["user.info.basic", "video.publish"],
    )
    readiness = await social.analytics.account("workspace-tiktok", account.id)
    assert readiness == {
        "account_id": account.id,
        "metrics": [],
        "status": "unavailable",
        "reason": "TIKTOK_ANALYTICS_ADDITIONAL_AUTHORIZATION_REQUIRED",
        "required_scopes": ["video.list"],
    }

    await social.accounts.tokens.store(
        "workspace-tiktok",
        account.id,
        {"access_token": "encrypted-analytics-token"},
        scopes=["user.info.basic", "video.publish", "video.list"],
    )
    post, targets = await social.publishing.posts.create(
        SocialPost(
            workspace_id="workspace-tiktok",
            media_asset_id="workspace-owned-asset",
        ),
        [
            SocialPostTarget(
                social_post_id="",
                social_account_id=account.id,
                provider="tiktok",
                status="published",
                external_post_id="private-publish-id",
                platform_metadata={
                    "provider": {"public_post_ids": ["public-video-id"]}
                },
            )
        ],
    )
    requested_ids: list[str] = []

    async def metrics(_: dict[str, object], video_id: str) -> dict[str, object]:
        requested_ids.append(video_id)
        return {
            "status": "available",
            "views": 12,
            "likes": 3,
            "comments": 2,
            "shares": 1,
            "raw_metrics": {
                "view_count": 12,
                "authorization": "Bearer secret-that-must-not-persist",
            },
        }

    provider.get_metrics = metrics  # type: ignore[method-assign]
    result = await social.analytics.post("workspace-tiktok", post.id)
    assert requested_ids == ["public-video-id"]
    assert result["metrics"][0]["views"] == 12
    assert result["metrics"][0]["raw_metrics"] == {"view_count": 12}
    assert "secret-that-must-not-persist" not in str(result)

    async with social.database.session("workspace-tiktok") as session:
        record = await session.scalar(
            select(SocialPostMetric).where(
                SocialPostMetric.social_post_target_id == targets[0].id
            )
        )
    assert record is not None
    assert record.raw_metrics == {"view_count": 12}


async def test_tiktok_cross_workspace_accounts_targets_jobs_assets_and_analytics_fail(
    phase4c_container,
) -> None:
    social = phase4c_container.social
    account_b = await social.accounts.repository.create(
        SocialAccount(
            workspace_id="workspace-b",
            provider="tiktok",
            account_type="creator",
            external_account_id="workspace-b-open-id",
            status="connected",
        )
    )
    await social.accounts.tokens.store(
        "workspace-b",
        account_b.id,
        {"access_token": "workspace-b-token"},
        scopes=["user.info.basic", "video.list"],
    )
    asset_b = await social.media_assets.repository.create(
        SocialMediaAsset(
            workspace_id="workspace-b",
            request_id="00000000-0000-0000-0000-00000000000b",
            filename="video.mp4",
            mime_type="video/mp4",
            file_size=10,
        )
    )
    post_b, targets_b = await social.publishing.posts.create(
        SocialPost(workspace_id="workspace-b", media_asset_id=asset_b.id),
        [
            SocialPostTarget(
                social_post_id="",
                social_account_id=account_b.id,
                provider="tiktok",
                status="published",
                external_post_id="workspace-b-publish-id",
                platform_metadata={
                    "provider": {"public_post_ids": ["workspace-b-video-id"]}
                },
            )
        ],
    )
    job_b = (
        await social.jobs.repository.create_many(
            [
                SocialJob(
                    workspace_id="workspace-b",
                    social_post_id=post_b.id,
                    social_post_target_id=targets_b[0].id,
                    provider="tiktok",
                    status="queued",
                    idempotency_key="workspace-b-job-key",
                )
            ]
        )
    )[0]

    with pytest.raises(SocialAccountNotFoundError):
        await social.accounts.get("workspace-a", account_b.id)
    with pytest.raises(SocialPostNotFoundError):
        await social.publishing.get("workspace-a", post_b.id)
    with pytest.raises(SocialPostNotFoundError):
        await social.publishing.posts.set_target_status(
            "workspace-a", targets_b[0].id, "failed"
        )
    with pytest.raises(SocialJobNotFoundError):
        await social.jobs.get("workspace-a", job_b.id)
    with pytest.raises(SocialMediaInvalidError):
        await social.media_assets.repository.get("workspace-a", asset_b.id)
    with pytest.raises(SocialAccountNotFoundError):
        await social.analytics.account("workspace-a", account_b.id)
    with pytest.raises(SocialPostNotFoundError):
        await social.analytics.post("workspace-a", post_b.id)


async def test_tiktok_tokens_are_redacted_from_views_logs_and_audit_records(
    phase4c_container,
) -> None:
    secret = "phase-4c-secret-token"
    account = SocialAccount(
        workspace_id="workspace-a",
        provider="tiktok",
        account_type="creator",
        external_account_id="open-id",
        status="connected",
        metadata_json={
            "display": "Creator",
            "access_token": secret,
            "provider_message": f"Authorization: Bearer {secret}",
        },
    )
    job = SocialJob(
        workspace_id="workspace-a",
        social_post_id="post-a",
        provider="tiktok",
        status="queued",
        payload_json={"access_token": secret, "message": f"Bearer {secret}"},
        provider_state_encrypted=f"encrypted:{secret}",
    )
    assert secret not in SocialAccountView.from_record(account).model_dump_json()
    assert secret not in SocialJobView.from_record(job).model_dump_json()

    record = logging.LogRecord(
        "security-test",
        logging.ERROR,
        __file__,
        1,
        f"provider failed Authorization: Bearer {secret}",
        (),
        None,
    )
    record.provider_payload = {
        "refresh_token": secret,
        "message": f"access_token={secret}",
    }
    rendered = JsonFormatter().format(record)
    assert secret not in rendered
    assert "[REDACTED]" in rendered

    await phase4c_container.social.audit.record(
        workspace_id="workspace-a",
        event_type="SOCIAL_TIKTOK_SECURITY_TEST",
        provider="tiktok",
        metadata={
            "client_secret": secret,
            "message": f"Authorization: Bearer {secret}",
        },
    )
    async with phase4c_container.social.database.session("workspace-a") as session:
        audit = await session.scalar(
            select(SocialAuditEvent).where(
                SocialAuditEvent.event_type == "SOCIAL_TIKTOK_SECURITY_TEST"
            )
        )
    assert audit is not None
    assert secret not in json.dumps(audit.metadata_json)


@pytest.mark.parametrize(
    ("status_code", "code", "error_type", "retryable"),
    [
        (429, "rate_limit_exceeded", SocialRateLimitedError, True),
        (500, "internal_error", SocialProviderUnavailableError, True),
        (502, "server_error", SocialProviderUnavailableError, True),
        (503, "server_error", SocialProviderUnavailableError, True),
        (504, "server_error", SocialProviderUnavailableError, True),
        (401, "access_token_expired", SocialReauthRequiredError, True),
        (403, "scope_not_authorized", SocialPermissionDeniedError, False),
        (400, "invalid_param", SocialPublishFailedError, False),
    ],
)
def test_tiktok_retry_matrix_is_bounded_and_permanent_errors_fail(
    status_code: int,
    code: str,
    error_type: type[Exception],
    retryable: bool,
) -> None:
    response = httpx.Response(status_code, json={"error": {"code": code}})
    with pytest.raises(error_type) as raised:
        TikTokProvider._raise_tiktok_error(
            response, response.json(), operation="production audit"
        )
    decision = classify_retry(
        status_code=getattr(raised.value, "status_code", status_code), attempt=1
    )
    assert decision.retryable is retryable
    if status_code == 401:
        assert decision.refresh_token_first
        assert not classify_retry(status_code=401, attempt=2).retryable


async def test_tiktok_network_timeout_is_safe_and_retryable(tmp_path: Path) -> None:
    secret = "timeout-token-that-must-not-leak"

    async def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Authorization: Bearer " + secret, request=request)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = TikTokProvider(phase4c_settings(tmp_path), http_client=client)
    try:
        with pytest.raises(SocialProviderUnavailableError) as raised:
            await provider.get_metrics({"access_token": secret}, "video-id")
    finally:
        await client.aclose()
    assert secret not in str(raised.value)
    assert classify_retry(status_code=raised.value.status_code, attempt=1).retryable


async def test_mcp_registers_social_contract_and_enforces_analytics_scope(
    phase4c_container,
) -> None:
    server = create_mcp_server(phase4c_container)
    tools = {tool.name for tool in await server.list_tools()}
    assert {
        "social.list_providers",
        "social.get_capabilities",
        "social.list_accounts",
        "social.create_post",
        "social.publish_post",
        "social.schedule_post",
        "social.get_job",
        "social.get_analytics",
    } <= tools

    context = AuthContext(
        api_key_id="workspace-a",
        key_name="phase-4c",
        key_prefix="mp_test",
        environment="test",
        role="viewer",
        scopes=frozenset({"social:accounts:read"}),
        requests_per_minute=100,
        concurrent_jobs=2,
        uploads_per_hour=10,
        processing_bytes_per_day=1_000_000,
        expires_at=None,
    )
    auth_token = auth_context.set(context)
    http_token = http_auth_applied.set(True)
    called = False

    async def forbidden_action() -> dict[str, object]:
        nonlocal called
        called = True
        return {"metrics": []}

    try:
        result = await MCPRegistry(phase4c_container).run_metadata_tool(
            "social.get_analytics",
            forbidden_action,
            required_scope="social:analytics:read",
        )
    finally:
        http_auth_applied.reset(http_token)
        auth_context.reset(auth_token)
    assert result["success"] is False
    assert result["error"]["code"] == "FORBIDDEN"
    assert not called
    assert "token" not in json.dumps(result).lower()


@pytest.mark.skipif(
    os.getenv("RUN_TIKTOK_INTEGRATION_TESTS", "").lower() != "true",
    reason="Set RUN_TIKTOK_INTEGRATION_TESTS=true for a dedicated TikTok test creator.",
)
async def test_live_tiktok_self_only_publish_status_and_analytics() -> None:
    """Optional destructive live smoke test guarded by two explicit opt-ins.

    Required secrets are read only from the test process environment. TikTok
    currently provides no official delete endpoint, so the test insists on
    SELF_ONLY privacy and documents that the created post remains in the
    dedicated test account.
    """

    if os.getenv("TIKTOK_TEST_ALLOW_PUBLISH", "").lower() != "true":
        pytest.skip("Set TIKTOK_TEST_ALLOW_PUBLISH=true to create a SELF_ONLY post.")
    token = os.getenv("TIKTOK_TEST_ACCESS_TOKEN")
    media_value = os.getenv("TIKTOK_TEST_VIDEO_PATH")
    client_key = os.getenv("TIKTOK_CLIENT_KEY")
    client_secret = os.getenv("TIKTOK_CLIENT_SECRET")
    redirect_uri = os.getenv("TIKTOK_REDIRECT_URI")
    if not all((token, media_value, client_key, client_secret, redirect_uri)):
        pytest.skip("Dedicated TikTok credentials, token, and test video are not configured.")
    media_path = Path(str(media_value)).resolve()
    if not media_path.is_file():
        pytest.skip("TIKTOK_TEST_VIDEO_PATH is not a readable file.")

    settings = Settings(
        _env_file=None,
        tiktok_client_key=str(client_key),
        tiktok_client_secret=str(client_secret),
        tiktok_redirect_uri=str(redirect_uri),
        tiktok_direct_post_enabled=True,
        max_upload_size=max(media_path.stat().st_size, 1_048_576),
        whisper_model="tiny",
    )
    provider = TikTokProvider(settings)
    try:
        account = await provider.get_account({"access_token": str(token)})
        assert account["external_account_id"]
        creator = await provider.get_publish_options({"access_token": str(token)})
        if "SELF_ONLY" not in creator["privacy_level_options"]:
            pytest.skip("Dedicated TikTok creator does not currently allow SELF_ONLY posts.")
        probe = await FFprobeService(settings).probe(media_path)
        metadata = TikTokPostMetadata.model_validate(
            {
                "title": "MediaRouter Phase 4C integration verification",
                "privacy_level": "SELF_ONLY",
                "disable_comment": True,
                "disable_duet": True,
                "disable_stitch": True,
                "brand_content_toggle": False,
                "brand_organic_toggle": False,
                "is_aigc": False,
                "music_usage_confirmed": True,
            }
        )
        state: dict[str, object] = {}

        async def persist(value: dict[str, object]) -> None:
            state.clear()
            state.update(value)

        uploaded = await provider.upload_media(
            {"access_token": str(token)},
            {
                "path": media_path,
                "mime_type": "video/mp4",
                "file_size": media_path.stat().st_size,
                "probe": probe,
                "tiktok_post_info": metadata.to_post_info(),
                "provider_state": state,
                "persist_provider_state": persist,
            },
        )
        publish_id = str(uploaded["id"])
        terminal: dict[str, object] | None = None
        for _ in range(60):
            status = await provider.get_publish_status(
                {"access_token": str(token)}, publish_id
            )
            if status["status"] in {"published", "failed", "unavailable"}:
                terminal = status
                break
            import asyncio

            await asyncio.sleep(10)
        assert terminal is not None
        assert terminal["status"] == "published"
        public_ids = terminal.get("metadata", {}).get("public_post_ids", [])
        granted = {
            value
            for value in os.getenv("TIKTOK_TEST_GRANTED_SCOPES", "").replace(",", " ").split()
            if value
        }
        if "video.list" in granted and public_ids:
            metrics = await provider.get_metrics(
                {"access_token": str(token)}, str(public_ids[0])
            )
            assert metrics["status"] in {"available", "unavailable"}
        assert not provider.capabilities.delete_post
    finally:
        await provider.close()
