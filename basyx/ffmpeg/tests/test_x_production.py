"""Phase 5C X analytics, security, tenancy, and certification coverage.

Normal CI uses SQLite and mocked official X API v2 traffic. Destructive live
provider traffic is isolated in test_x_live.py and requires explicit opt-in.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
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
from app.social.providers.x import XProvider
from app.social.schemas.accounts import SocialAccountConnectRequest, SocialAccountView
from app.social.schemas.jobs import SocialJobView
from app.social.workers.publisher import SocialPublisher


def phase5c_settings(tmp_path: Path, **overrides: object) -> Settings:
    values: dict[str, object] = {
        "_env_file": None,
        "auth_enabled": False,
        "database_url": f"sqlite+aiosqlite:///{tmp_path / 'security.db'}",
        "social_database_url": f"sqlite+aiosqlite:///{tmp_path / 'social.db'}",
        "social_auto_migrate": True,
        "social_worker_enabled": False,
        "social_oauth_encryption_key": "phase-5c-test-encryption-material",
        "social_oauth_redirect_base_url": "https://api.example.com",
        "x_client_id": "x-client-id",
        "x_client_secret": "x-client-secret",
        "x_redirect_uri": "https://api.example.com/v1/social/accounts/x/callback",
        "x_publishing_enabled": True,
        "temp_dir": tmp_path / "temp",
        "output_dir": tmp_path / "outputs",
        "cleanup_interval_seconds": 3600,
        "whisper_model": "tiny",
    }
    values.update(overrides)
    return Settings(**values)


@pytest.fixture
async def phase5c_container(tmp_path: Path):
    container = build_container(phase5c_settings(tmp_path))
    await container.social.initialize()
    try:
        yield container
    finally:
        await container.social.close()
        await container.security_database.close()


async def _connected_account(container: object, workspace_id: str) -> SocialAccount:
    social = container.social  # type: ignore[attr-defined]
    account = await social.accounts.repository.create(
        SocialAccount(
            workspace_id=workspace_id,
            provider="x",
            account_type="user",
            external_account_id="2244994945",
            username="production_user",
            display_name="Production User",
            status="connected",
        )
    )
    await social.accounts.tokens.store(
        workspace_id,
        account.id,
        {"access_token": "encrypted-x-token", "refresh_token": "encrypted-refresh"},
        expires_at=datetime.now(timezone.utc) + timedelta(hours=2),
        scopes=[
            "tweet.read",
            "users.read",
            "offline.access",
            "tweet.write",
            "media.write",
        ],
        token_type="bearer",
    )
    return account


async def test_x_public_metrics_use_official_post_lookup_and_normalize_without_guessing(
    tmp_path: Path,
) -> None:
    secret = "x-analytics-token-that-must-not-leak"

    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path == "/2/tweets/1900000000000000001"
        assert request.headers["authorization"] == f"Bearer {secret}"
        assert secret not in str(request.url)
        query = parse_qs(request.url.query.decode())
        assert query == {
            "tweet.fields": ["author_id,created_at,public_metrics"],
            "expansions": ["attachments.media_keys"],
            "media.fields": ["media_key,type,public_metrics"],
        }
        return httpx.Response(
            200,
            json={
                "data": {
                    "id": "1900000000000000001",
                    "author_id": "2244994945",
                    "created_at": "2026-08-01T01:02:03.000Z",
                    "public_metrics": {
                        "bookmark_count": 7,
                        "impression_count": 101,
                        "like_count": 22,
                        "quote_count": 5,
                        "reply_count": 3,
                        "retweet_count": 4,
                    },
                },
                "includes": {
                    "media": [{
                        "media_key": "7_1900000000000000000",
                        "type": "video",
                        "public_metrics": {"view_count": 88},
                        "access_token": secret,
                    }]
                },
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = XProvider(phase5c_settings(tmp_path), http_client=client)
    try:
        result = await provider.get_metrics(
            {"access_token": secret}, "1900000000000000001"
        )
    finally:
        await client.aclose()

    assert result["status"] == "available"
    assert result["views"] == 88
    assert result["impressions"] == 101
    assert result["likes"] == 22
    assert result["comments"] == 3
    assert result["shares"] == 4
    assert result["published_at"] == "2026-08-01T01:02:03.000Z"
    assert result["raw_metrics"]["post"]["quote_count"] == 5
    assert result["raw_metrics"]["post"]["bookmark_count"] == 7
    assert secret not in json.dumps(result)


@pytest.mark.parametrize(
    ("response", "reason"),
    [
        (httpx.Response(404, json={"title": "Not Found"}), "X_POST_NOT_AVAILABLE_TO_AUTHORIZED_USER"),
        (
            httpx.Response(200, json={"data": {"id": "1900000000000000002"}}),
            "X_PUBLIC_METRICS_UNAVAILABLE",
        ),
    ],
)
async def test_x_missing_analytics_are_unavailable_not_fabricated(
    tmp_path: Path, response: httpx.Response, reason: str
) -> None:
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _: response)
    )
    provider = XProvider(phase5c_settings(tmp_path), http_client=client)
    try:
        result = await provider.get_metrics(
            {"access_token": "provider-token"}, "1900000000000000002"
        )
        with pytest.raises(SocialPublishFailedError):
            await provider.get_metrics({"access_token": "provider-token"}, "invalid")
    finally:
        await client.aclose()
    assert result == {"status": "unavailable", "reason": reason}
    assert not any(name in result for name in ("views", "impressions", "likes"))


async def test_x_analytics_capability_scope_and_snapshot_persistence(
    phase5c_container,
) -> None:
    social = phase5c_container.social
    provider = social.accounts.providers.get("x")
    assert provider.capabilities.analytics
    assert provider.capabilities.analytics_required_scopes == ["tweet.read"]

    normal = await social.oauth.connect(
        provider="x",
        workspace_id="workspace-x",
        user_id="user-x",
        payload=SocialAccountConnectRequest(),
    )
    analytics = await social.oauth.connect(
        provider="x",
        workspace_id="workspace-x",
        user_id="user-x",
        payload=SocialAccountConnectRequest(authorization_purpose="analytics"),
    )
    normal_scopes = set(
        parse_qs(urlparse(normal.authorization_url or "").query)["scope"][0].split()
    )
    analytics_scopes = set(
        parse_qs(urlparse(analytics.authorization_url or "").query)["scope"][0].split()
    )
    assert normal_scopes == analytics_scopes
    assert "tweet.read" in normal_scopes

    account = await _connected_account(phase5c_container, "workspace-x")
    post, targets = await social.publishing.posts.create(
        SocialPost(workspace_id="workspace-x", media_asset_id=None),
        [
            SocialPostTarget(
                social_post_id="",
                social_account_id=account.id,
                provider="x",
                status="published",
                external_post_id="1900000000000000003",
            )
        ],
    )

    async def metrics(_: dict[str, object], post_id: str) -> dict[str, object]:
        assert post_id == "1900000000000000003"
        return {
            "status": "available",
            "impressions": 40,
            "likes": 8,
            "comments": 2,
            "shares": 3,
            "raw_metrics": {
                "post": {"quote_count": 1},
                "authorization": "Bearer secret-that-must-not-persist",
            },
        }

    provider.get_metrics = metrics  # type: ignore[method-assign]
    result = await social.analytics.post("workspace-x", post.id)
    assert result["metrics"][0]["impressions"] == 40
    assert result["metrics"][0]["raw_metrics"] == {"post": {"quote_count": 1}}
    assert "secret-that-must-not-persist" not in str(result)

    async with social.database.session("workspace-x") as session:
        record = await session.scalar(
            select(SocialPostMetric).where(
                SocialPostMetric.social_post_target_id == targets[0].id
            )
        )
    assert record is not None
    assert record.provider == "x"
    assert record.raw_metrics == {"post": {"quote_count": 1}}


async def test_x_analytics_capability_is_fail_closed_without_oauth_configuration(
    tmp_path: Path,
) -> None:
    provider = XProvider(
        phase5c_settings(tmp_path, x_client_id="", x_client_secret=None)
    )
    try:
        assert not provider.configuration_ready
        assert not provider.capabilities.analytics
        assert provider.capabilities.analytics_required_scopes == []
    finally:
        await provider.close()


async def test_x_cross_workspace_accounts_posts_targets_jobs_assets_and_analytics_fail(
    phase5c_container,
) -> None:
    social = phase5c_container.social
    account_b = await _connected_account(phase5c_container, "workspace-b")
    asset_b = await social.media_assets.repository.create(
        SocialMediaAsset(
            workspace_id="workspace-b",
            request_id="00000000-0000-0000-0000-00000000000b",
            filename="post.mp4",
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
                provider="x",
                status="published",
                external_post_id="1900000000000000004",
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
                    provider="x",
                    status="queued",
                    idempotency_key="workspace-b-x-job",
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

    migrations = Path("app/social/migrations")
    assets_sql = (migrations / "0004_youtube_media_assets.sql").read_text()
    metrics_sql = (migrations / "0002_social_rls.sql").read_text()
    assert "alter table social_media_assets enable row level security" in assets_sql
    assert "create policy social_workspace_isolation on social_media_assets" in assets_sql
    assert "'social_post_metrics'" in metrics_sql


async def test_x_tokens_are_redacted_and_revoked_credentials_require_reauthorization(
    phase5c_container,
) -> None:
    secret = "phase-5c-secret-token"
    social = phase5c_container.social
    account = await social.accounts.repository.create(
        SocialAccount(
            workspace_id="workspace-security",
            provider="x",
            account_type="user",
            external_account_id="2244994946",
            status="connected",
            metadata_json={
                "display": "X user",
                "access_token": secret,
                "message": f"Authorization: Bearer {secret}",
            },
        )
    )
    await social.accounts.tokens.store(
        "workspace-security",
        account.id,
        {"access_token": secret, "refresh_token": secret},
        scopes=["tweet.read"],
    )
    post, targets = await social.publishing.posts.create(
        SocialPost(workspace_id="workspace-security", media_asset_id=None),
        [
            SocialPostTarget(
                social_post_id="",
                social_account_id=account.id,
                provider="x",
                status="published",
                external_post_id="1900000000000000005",
            )
        ],
    )
    job = (
        await social.jobs.repository.create_many(
            [
                SocialJob(
                    workspace_id="workspace-security",
                    social_post_id=post.id,
                    social_post_target_id=targets[0].id,
                    provider="x",
                    status="queued",
                    payload_json={"access_token": secret, "message": f"Bearer {secret}"},
                    provider_state_encrypted=f"encrypted:{secret}",
                )
            ]
        )
    )[0]
    assert secret not in SocialAccountView.from_record(account).model_dump_json()
    assert secret not in SocialJobView.from_record(job).model_dump_json()

    record = logging.LogRecord(
        "x-security-test",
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

    await social.audit.record(
        workspace_id="workspace-security",
        event_type="SOCIAL_X_SECURITY_TEST",
        provider="x",
        metadata={
            "client_secret": secret,
            "message": f"Authorization: Bearer {secret}",
        },
    )
    async with social.database.session("workspace-security") as session:
        audit = await session.scalar(
            select(SocialAuditEvent).where(
                SocialAuditEvent.event_type == "SOCIAL_X_SECURITY_TEST"
            )
        )
    assert audit is not None
    assert secret not in json.dumps(audit.metadata_json)

    await social.accounts.tokens.revoke("workspace-security", account.id)
    with pytest.raises(SocialReauthRequiredError):
        await social.accounts.tokens.retrieve("workspace-security", account.id)
    with pytest.raises(SocialReauthRequiredError):
        await social.analytics.post("workspace-security", post.id)


@pytest.mark.parametrize(
    ("status_code", "error_type", "retryable"),
    [
        (429, SocialRateLimitedError, True),
        (500, SocialProviderUnavailableError, True),
        (502, SocialProviderUnavailableError, True),
        (503, SocialProviderUnavailableError, True),
        (504, SocialProviderUnavailableError, True),
        (401, SocialReauthRequiredError, True),
        (403, SocialPermissionDeniedError, False),
        (400, SocialPublishFailedError, False),
    ],
)
def test_x_retry_matrix_is_bounded_and_permanent_errors_fail(
    status_code: int,
    error_type: type[Exception],
    retryable: bool,
) -> None:
    response = httpx.Response(status_code, json={"title": "provider detail"})
    with pytest.raises(error_type) as raised:
        XProvider._raise_x_error(response, operation="production audit")
    decision = classify_retry(
        status_code=getattr(raised.value, "status_code", status_code), attempt=1
    )
    assert decision.retryable is retryable
    if status_code == 401:
        assert decision.refresh_token_first
        assert not classify_retry(status_code=401, attempt=2).retryable
    if retryable:
        assert not classify_retry(status_code=status_code, attempt=10).refresh_token_first


async def test_x_transient_retry_stops_at_the_job_attempt_ceiling() -> None:
    transitions: list[str] = []

    class Jobs:
        async def complete_attempt(self, *_: object, **__: object) -> None:
            return None

        async def transition(
            self, _: str, __: str, status: str, **___: object
        ) -> SocialJob:
            transitions.append(status)
            return job

    class Audit:
        async def record(self, **_: object) -> None:
            return None

    job = SocialJob(
        id="job-at-limit",
        workspace_id="workspace-x",
        social_post_id="post-at-limit",
        social_post_target_id=None,
        provider="x",
        status="publishing",
        attempt_count=5,
        max_attempts=5,
    )
    social = SimpleNamespace(
        jobs=SimpleNamespace(repository=Jobs()),
        audit=Audit(),
    )
    publisher = SocialPublisher(social)  # type: ignore[arg-type]

    await publisher._handle_failure(
        "workspace-x",
        job,
        "attempt-at-limit",
        SocialProviderUnavailableError("temporary X failure"),
    )

    assert transitions == ["failed"]


async def test_x_timeout_is_secret_safe_and_retryable(tmp_path: Path) -> None:
    secret = "x-timeout-token-that-must-not-leak"

    async def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout(f"Authorization: Bearer {secret}", request=request)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = XProvider(phase5c_settings(tmp_path), http_client=client)
    try:
        with pytest.raises(SocialProviderUnavailableError) as raised:
            await provider.get_metrics(
                {"access_token": secret}, "1900000000000000006"
            )
    finally:
        await client.aclose()
    assert secret not in str(raised.value)
    assert classify_retry(status_code=raised.value.status_code, attempt=1).retryable


async def test_x_status_reconciliation_normalizes_published_deleted_and_unavailable(
    tmp_path: Path,
) -> None:
    secret = "status-token-that-must-not-leak"

    async def handler(request: httpx.Request) -> httpx.Response:
        external_id = request.url.path.rsplit("/", 1)[-1]
        if external_id.endswith("1"):
            return httpx.Response(
                200,
                json={"data": {"id": external_id, "text": "published", "token": secret}},
            )
        if external_id.endswith("2"):
            return httpx.Response(404, json={"title": "Not Found"})
        return httpx.Response(200, json={"meta": {"result_count": 0}})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = XProvider(phase5c_settings(tmp_path), http_client=client)
    try:
        published = await provider.get_publish_status(
            {"access_token": secret}, "1900000000000000011"
        )
        deleted = await provider.get_publish_status(
            {"access_token": secret}, "1900000000000000012"
        )
        unavailable = await provider.get_publish_status(
            {"access_token": secret}, "1900000000000000013"
        )
    finally:
        await client.aclose()
    assert published["status"] == "published"
    assert deleted == {
        "id": "1900000000000000012",
        "status": "deleted",
        "metadata": {"reason": "not_found"},
    }
    assert unavailable["status"] == "unavailable"
    assert secret not in json.dumps(published)


async def test_x_provider_success_then_backend_loss_reconciles_without_second_post(
    tmp_path: Path,
) -> None:
    create_calls = 0
    state: dict[str, object] = {"x_post_submission_attempted": False}

    async def persist(value: dict[str, object]) -> None:
        state.clear()
        state.update(value)

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal create_calls
        if request.method == "POST":
            create_calls += 1
            return httpx.Response(
                201,
                json={
                    "data": {
                        "id": "1900000000000000014",
                        "text": "Recovered after local persistence loss",
                    }
                },
            )
        assert request.method == "GET"
        assert request.url.path == "/2/users/2244994945/tweets"
        return httpx.Response(
            200,
            json={
                "data": [{
                    "id": "1900000000000000014",
                    "text": "Recovered after local persistence loss",
                    "created_at": datetime.now(timezone.utc).isoformat(),
                }],
                "meta": {"result_count": 1},
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = XProvider(phase5c_settings(tmp_path), http_client=client)
    payload = {
        "provider_account_id": "2244994945",
        "provider_state": state,
        "persist_provider_state": persist,
        "x_post_metadata": {"text": "Recovered after local persistence loss"},
        "upload": {"identity_type": "none"},
    }
    try:
        accepted = await provider.publish(
            {"access_token": "provider-token"}, payload
        )
        assert accepted["id"] == "1900000000000000014"
        # Simulate loss of the accepted result before target persistence. The
        # encrypted provider marker survives and is the restart boundary.
        recovered = await provider.reconcile_pending_publish(
            {"access_token": "provider-token"},
            {**payload, "provider_state": state},
        )
    finally:
        await client.aclose()

    assert recovered is not None
    assert recovered["id"] == "1900000000000000014"
    assert recovered["metadata"] == {"reconciled": True}
    assert create_calls == 1


async def test_mcp_registers_phase5_contract_and_enforces_analytics_scope(
    phase5c_container,
) -> None:
    server = create_mcp_server(phase5c_container)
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
        api_key_id="workspace-x",
        key_name="phase-5c",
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
        return {"metrics": [], "access_token": "must-not-appear"}

    try:
        result = await MCPRegistry(phase5c_container).run_metadata_tool(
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
    assert "must-not-appear" not in json.dumps(result)
