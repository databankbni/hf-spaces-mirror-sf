from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from app.core.exceptions import MediaAPIError
from app.services.cleanup import CleanupService
from app.services.ffprobe_service import FFprobeService
from app.services.validator import MediaValidator
from app.social.domain.errors import SocialMediaInvalidError
from app.social.models import SocialMediaAsset
from app.social.repositories.assets import SocialMediaAssetRepository
from app.social.schemas.assets import SocialMediaAssetRegister, SocialMediaAssetView


class SocialMediaAssetService:
    """Binds existing MediaRouter outputs to a social workspace safely."""

    def __init__(
        self,
        repository: SocialMediaAssetRepository,
        cleanup: CleanupService,
        ffprobe: FFprobeService,
        validator: MediaValidator,
    ) -> None:
        self.repository = repository
        self.cleanup = cleanup
        self.ffprobe = ffprobe
        self.validator = validator

    async def register(
        self, workspace_id: str, payload: SocialMediaAssetRegister
    ) -> SocialMediaAssetView:
        request_id = str(payload.request_id)
        path = self.cleanup.resolve_download(request_id, payload.filename)
        if not path.is_file() or not os.access(path, os.R_OK):
            raise SocialMediaInvalidError("Media asset is not readable.")
        mime_type = self.validator.infer_mime(path)
        if not (mime_type.startswith("video/") or mime_type.startswith("image/")):
            raise SocialMediaInvalidError(
                "Social publishing supports image and video media assets."
            )
        try:
            probe = await self.ffprobe.probe(path)
            self.validator.validate_probe(probe)
        except MediaAPIError as exc:
            raise SocialMediaInvalidError("Media asset could not be validated for social publishing.") from exc
        record = await self.repository.create(
            SocialMediaAsset(
                workspace_id=workspace_id,
                request_id=request_id,
                filename=path.name,
                mime_type=mime_type,
                file_size=path.stat().st_size,
                metadata_json=probe,
            )
        )
        return SocialMediaAssetView.from_record(record)

    async def list(self, workspace_id: str, *, offset: int = 0, limit: int = 100) -> list[SocialMediaAssetView]:
        return [
            SocialMediaAssetView.from_record(record)
            for record in await self.repository.list(workspace_id, offset=offset, limit=limit)
        ]

    async def resolve_for_publish(
        self, workspace_id: str, asset_id: str, *, source_variant_id: str | None = None
    ) -> dict[str, Any]:
        # Variants remain represented by the Phase 1 model. The owned source
        # asset is authoritative until the existing template pipeline records
        # a concrete variant asset reference.
        asset = await self.repository.get(workspace_id, asset_id)
        path = self.cleanup.resolve_download(asset.request_id, asset.filename)
        if not path.is_file() or not os.access(path, os.R_OK):
            raise SocialMediaInvalidError("Media asset is no longer readable; create a new MediaRouter output.")
        actual_size = path.stat().st_size
        if actual_size != asset.file_size:
            raise SocialMediaInvalidError("Media asset changed after it was registered.")
        try:
            probe = await self.ffprobe.probe(path)
            self.validator.validate_probe(probe)
        except MediaAPIError as exc:
            raise SocialMediaInvalidError("Media asset could not be validated for social publishing.") from exc
        return {
            "media_asset_id": asset.id,
            "path": path,
            "mime_type": asset.mime_type,
            "filename": asset.filename,
            "file_size": actual_size,
            "probe": probe,
            "source_variant_id": source_variant_id,
        }

    async def assert_owned_and_readable(self, workspace_id: str, asset_id: str) -> None:
        """Fast enqueue-time check; full FFprobe validation remains in worker."""
        asset = await self.repository.get(workspace_id, asset_id)
        path = self.cleanup.resolve_download(asset.request_id, asset.filename)
        if not path.is_file() or not os.access(path, os.R_OK):
            raise SocialMediaInvalidError("Media asset is no longer readable; create a new MediaRouter output.")
