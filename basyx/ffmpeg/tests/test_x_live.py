"""Opt-in, destructive X API v2 integration verification.

Normal CI always skips this module. Run only against a dedicated X account;
the test requires explicit permission to publish and delete its own posts.
Provider credentials are read from the process environment and never logged.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import os
import secrets
from pathlib import Path

import pytest


pytestmark = pytest.mark.skipif(
    os.getenv("RUN_X_INTEGRATION_TESTS", "").lower() != "true",
    reason=(
        "X live integration is NOT VERIFIED; set RUN_X_INTEGRATION_TESTS=true "
        "with dedicated test-account credentials."
    ),
)


def _require_live_configuration() -> None:
    required = (
        "X_CLIENT_ID",
        "X_CLIENT_SECRET",
        "X_REDIRECT_URI",
        "X_LIVE_TEST_ACCESS_TOKEN",
    )
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        pytest.skip(f"X live integration is NOT VERIFIED; missing {', '.join(missing)}")
    if os.getenv("X_LIVE_TEST_ALLOW_PUBLISH", "").lower() != "true":
        pytest.skip("Set X_LIVE_TEST_ALLOW_PUBLISH=true to create dedicated test posts.")
    if os.getenv("X_LIVE_TEST_DELETE", "").lower() != "true":
        pytest.skip("Set X_LIVE_TEST_DELETE=true to require cleanup of test posts.")


def test_x_live_configuration_requires_explicit_destructive_consent() -> None:
    assert os.getenv("RUN_X_INTEGRATION_TESTS", "").lower() == "true"
    _require_live_configuration()


async def test_x_live_oauth_discovery_publish_status_analytics_and_delete() -> None:
    """Exercise official endpoints with a dedicated, approved X project.

    Browser consent remains an operator action. If a fresh authorization code
    and its PKCE verifier are supplied, this test also performs the live code
    exchange. Otherwise OAuth exchange remains NOT VERIFIED even though the
    authorization URL/PKCE contract and bearer-token lifecycle are exercised.
    """

    _require_live_configuration()
    from app.core.config import Settings
    from app.services.ffprobe_service import FFprobeService
    from app.services.validator import MediaValidator
    from app.social.providers.x import XProvider

    settings = Settings(
        _env_file=None,
        auth_enabled=False,
        x_client_id=os.environ["X_CLIENT_ID"],
        x_client_secret=os.environ["X_CLIENT_SECRET"],
        x_redirect_uri=os.environ["X_REDIRECT_URI"],
        x_publishing_enabled=True,
        whisper_model="tiny",
    )
    provider = XProvider(settings)
    token: dict[str, object] = {
        "access_token": os.environ["X_LIVE_TEST_ACCESS_TOKEN"]
    }
    if refresh := os.getenv("X_LIVE_TEST_REFRESH_TOKEN"):
        token["refresh_token"] = refresh
        token = {**token, **await provider.refresh_token(token)}
    if code := os.getenv("X_LIVE_TEST_AUTHORIZATION_CODE"):
        verifier = os.getenv("X_LIVE_TEST_PKCE_VERIFIER")
        if not verifier:
            pytest.skip(
                "X_LIVE_TEST_PKCE_VERIFIER is required with a live authorization code."
            )
        token = await provider.exchange_code(
            code=code,
            redirect_uri=os.environ["X_REDIRECT_URI"],
            code_verifier=verifier,
        )

    created_ids: list[str] = []

    async def persist(_: dict[str, object]) -> None:
        return None

    try:
        verifier = secrets.token_urlsafe(64)
        challenge = base64.urlsafe_b64encode(
            hashlib.sha256(verifier.encode("ascii")).digest()
        ).rstrip(b"=").decode("ascii")
        authorization_url = await provider.get_authorization_url(
            state="phase5c-live-state-value-that-is-long-enough",
            redirect_uri=os.environ["X_REDIRECT_URI"],
            code_challenge=challenge,
        )
        assert authorization_url.startswith("https://x.com/i/oauth2/authorize?")
        account = await provider.get_account(token)
        assert account["external_account_id"]

        text = await provider.publish(
            token,
            {
                "x_post_metadata": {
                    "text": "MediaRouter Phase 5C live integration verification"
                },
                "upload": {"identity_type": "none"},
                "provider_state": {"x_post_submission_attempted": False},
                "persist_provider_state": persist,
            },
        )
        created_ids.append(str(text["id"]))

        media_value = os.getenv("X_LIVE_TEST_MEDIA_PATH")
        if media_value:
            media_path = Path(media_value).expanduser().resolve()
            if not media_path.is_file():
                pytest.skip("X_LIVE_TEST_MEDIA_PATH is not a readable test asset.")
            probe = await FFprobeService(settings).probe(media_path)
            mime_type = MediaValidator(settings).infer_mime(media_path)
            media_state: dict[str, object] = {}

            async def persist_media(value: dict[str, object]) -> None:
                media_state.clear()
                media_state.update(value)

            media = {
                "path": media_path,
                "mime_type": mime_type,
                "file_size": media_path.stat().st_size,
                "probe": probe,
                "provider_state": media_state,
                "persist_provider_state": persist_media,
            }
            await provider.validate_media(media)
            uploaded = await provider.upload_media(token, media)
            published = await provider.publish(
                token,
                {
                    "x_post_metadata": {
                        "text": "MediaRouter Phase 5C media verification"
                    },
                    "upload": uploaded,
                    "provider_state": {
                        **media_state,
                        "x_post_submission_attempted": False,
                    },
                    "persist_provider_state": persist_media,
                },
            )
            created_ids.append(str(published["id"]))

        for external_id in created_ids:
            status: dict[str, object] | None = None
            for _ in range(12):
                status = await provider.get_publish_status(token, external_id)
                if status.get("status") == "published":
                    break
                await asyncio.sleep(5)
            assert status is not None and status.get("status") == "published"
            metrics = await provider.get_metrics(token, external_id)
            assert metrics["status"] in {"available", "unavailable"}
    finally:
        for external_id in reversed(created_ids):
            await provider.delete_post(token, external_id)
        await provider.close()
