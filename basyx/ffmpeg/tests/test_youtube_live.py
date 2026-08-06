"""Opt-in, destructive YouTube Data API integration test.

OAuth browser consent remains an operator action.  The access token supplied
to this test must therefore come from the staging channel after that consent
flow. CI never runs this module implicitly and the test refuses to upload
unless explicit cleanup has been requested.
"""

from __future__ import annotations

import os

import pytest


pytestmark = pytest.mark.skipif(
    os.getenv("RUN_YOUTUBE_INTEGRATION_TESTS") != "true",
    reason="YouTube live integration is NOT VERIFIED; set RUN_YOUTUBE_INTEGRATION_TESTS=true with staging credentials.",
)


def _require_live_configuration() -> None:
    required = (
        "GOOGLE_CLIENT_ID",
        "GOOGLE_CLIENT_SECRET",
        "YOUTUBE_LIVE_TEST_ACCESS_TOKEN",
        "YOUTUBE_LIVE_TEST_MEDIA_PATH",
    )
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        pytest.skip(f"YouTube live integration is NOT VERIFIED; missing {', '.join(missing)}")
    if os.getenv("YOUTUBE_LIVE_TEST_DELETE") != "true":
        pytest.skip("Set YOUTUBE_LIVE_TEST_DELETE=true to permit cleanup of the staged test video.")


def test_youtube_live_configuration_is_explicit() -> None:
    """Protect the opt-in switch from accidentally becoming an implicit test."""
    assert os.getenv("RUN_YOUTUBE_INTEGRATION_TESTS") == "true"
    _require_live_configuration()


@pytest.mark.asyncio
async def test_youtube_live_channel_upload_status_metrics_and_delete() -> None:
    """Exercise the official API against an operator-provisioned staging grant.

    The access token is never printed or returned.  The test discovers the
    channel, streams a real local test asset through the resumable endpoint,
    reconciles the normalized status and statistics, then deletes the video.
    """
    # Imports stay inside the opt-in test so a normal collection on a minimal
    # machine does not need the backend's dependency set.
    _require_live_configuration()
    from pathlib import Path

    from app.core.config import Settings
    from app.services.ffprobe_service import FFprobeService
    from app.services.validator import MediaValidator
    from app.social.providers.youtube import YouTubeProvider
    from app.social.schemas.youtube import YouTubePostMetadata

    path = Path(os.environ["YOUTUBE_LIVE_TEST_MEDIA_PATH"]).expanduser().resolve()
    if not path.is_file():
        pytest.skip("YOUTUBE_LIVE_TEST_MEDIA_PATH does not point to a readable staged video.")
    settings = Settings(
        _env_file=None,
        auth_enabled=False,
        google_client_id=os.environ["GOOGLE_CLIENT_ID"],
        google_client_secret=os.environ["GOOGLE_CLIENT_SECRET"],
    )
    provider = YouTubeProvider(settings)
    token: dict[str, object] = {"access_token": os.environ["YOUTUBE_LIVE_TEST_ACCESS_TOKEN"]}
    if refresh_token := os.getenv("YOUTUBE_LIVE_TEST_REFRESH_TOKEN"):
        token["refresh_token"] = refresh_token
        refreshed = await provider.refresh_token(token)
        token = {**token, **refreshed}

    uploaded_id: str | None = None
    try:
        account = await provider.get_account(token)
        assert account["external_account_id"]
        probe = await FFprobeService(settings).probe(path)
        mime_type = MediaValidator(settings).infer_mime(path)
        metadata = YouTubePostMetadata(
            title="MediaRouter YouTube integration test",
            description="Automatically deleted staging verification video.",
            privacy_status="private",
            made_for_kids=False,
            notify_subscribers=False,
        )
        uploaded = await provider.upload_media(
            token,
            {
                "path": path,
                "mime_type": mime_type,
                "file_size": path.stat().st_size,
                "probe": probe,
                "youtube_resource": metadata.to_youtube_resource(),
                "notify_subscribers": False,
            },
        )
        uploaded_id = str(uploaded["id"])
        status = await provider.get_publish_status(token, uploaded_id)
        assert status["status"] in {"processing", "published"}
        metrics = await provider.get_metrics(token, uploaded_id)
        assert metrics["status"] in {"available", "unavailable"}
    finally:
        if uploaded_id:
            await provider.delete_post(token, uploaded_id)
        await provider.close()
