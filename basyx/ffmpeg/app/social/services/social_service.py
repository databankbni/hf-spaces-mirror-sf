from __future__ import annotations

from app.core.config import Settings
from app.core.logger import get_logger
from app.social.database import SocialDatabase
from app.social.domain.errors import SocialProviderUnavailableError
from app.social.services.account_service import AccountService
from app.social.services.analytics_service import AnalyticsService
from app.social.services.audit_service import SocialAuditService
from app.social.services.job_service import JobService
from app.social.services.media_asset_service import SocialMediaAssetService
from app.social.services.oauth_service import OAuthService
from app.social.services.publishing_service import PublishingService
from app.social.services.scheduling_service import SchedulingService

logger = get_logger(__name__)


class SocialService:
    """Transport-neutral facade shared by REST, MCP, workers, and SDK contracts."""

    def __init__(
        self,
        *,
        settings: Settings,
        database: SocialDatabase,
        accounts: AccountService,
        oauth: OAuthService,
        publishing: PublishingService,
        scheduling: SchedulingService,
        jobs: JobService,
        media_assets: SocialMediaAssetService,
        analytics: AnalyticsService,
        audit: SocialAuditService,
    ) -> None:
        self.settings = settings
        self.database = database
        self.accounts = accounts
        self.oauth = oauth
        self.publishing = publishing
        self.scheduling = scheduling
        self.jobs = jobs
        self.media_assets = media_assets
        self.analytics = analytics
        self.audit = audit
        self.ready = False

    async def initialize(self) -> None:
        if not self.settings.social_enabled:
            logger.info("social automation disabled")
            return
        try:
            await self.database.initialize()
            self.ready = await self.database.schema_ready()
        except Exception:
            self.ready = False
            logger.exception("social database initialization check failed")
            return
        if not self.ready:
            missing_tables = await self.database.missing_tables()
            logger.warning(
                "social schema unavailable; apply all social migrations or enable SOCIAL_AUTO_MIGRATE for local development",
                extra={"missing_social_tables": missing_tables},
            )
        else:
            logger.info("social automation initialized")

    def ensure_ready(self) -> None:
        if not self.settings.social_enabled:
            raise SocialProviderUnavailableError("Social automation is disabled.")
        if not self.ready:
            raise SocialProviderUnavailableError(
                "Social database schema is unavailable. Apply the social migration."
            )

    async def close(self) -> None:
        await self.accounts.providers.close()
        await self.database.close()
