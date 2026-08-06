from __future__ import annotations

from dataclasses import dataclass

from app.core.config import Settings
from app.security.audit import AuditService
from app.security.database import SecurityDatabase
from app.security.rate_limit import APIKeyRateLimiter
from app.security.service import APIKeyService
from app.services.cleanup import CleanupService
from app.services.downloader import Downloader
from app.services.ffmpeg_service import FFmpegService
from app.services.ffprobe_service import FFprobeService
from app.services.input_resolver import InputResolver
from app.services.media_service import MediaProcessor
from app.services.validator import MediaValidator
from app.services.whisper_service import WhisperService
from app.services.ytdlp_service import YTDLPService
from app.social.database import SocialDatabase
from app.social.oauth.encryption import TokenCipher
from app.social.oauth.state import OAuthStateService
from app.social.providers.registry import build_provider_registry
from app.social.repositories.accounts import AccountRepository
from app.social.repositories.assets import SocialMediaAssetRepository
from app.social.repositories.jobs import JobRepository
from app.social.repositories.posts import PostRepository
from app.social.repositories.tokens import TokenRepository
from app.social.services.account_service import AccountService
from app.social.services.analytics_service import AnalyticsService
from app.social.services.audit_service import SocialAuditService
from app.social.services.job_service import JobService
from app.social.services.media_asset_service import SocialMediaAssetService
from app.social.services.oauth_service import OAuthService
from app.social.services.publishing_service import PublishingService
from app.social.services.scheduling_service import SchedulingService
from app.social.services.social_service import SocialService
from app.social.services.token_service import TokenService
from app.templates.executor import OperationExecutor, TemplateExecutor
from app.templates.loader import TemplateLoader
from app.templates.registry import TemplateRegistry
from app.templates.validator import TemplateValidator


@dataclass(slots=True)
class Container:
    settings: Settings
    cleanup: CleanupService
    validator: MediaValidator
    downloader: Downloader
    ytdlp: YTDLPService
    ffmpeg: FFmpegService
    ffprobe: FFprobeService
    whisper: WhisperService
    resolver: InputResolver
    processor: MediaProcessor
    template_registry: TemplateRegistry
    template_executor: TemplateExecutor
    security_database: SecurityDatabase
    api_keys: APIKeyService
    rate_limiter: APIKeyRateLimiter
    audit: AuditService
    social: SocialService


def build_container(settings: Settings) -> Container:
    security_database = SecurityDatabase(settings.database_url)
    api_keys = APIKeyService(security_database, settings)
    rate_limiter = APIKeyRateLimiter(security_database)
    audit = AuditService(security_database)
    # Social publishing validates the same file-backed outputs as the normal
    # media pipeline, so build those shared services before wiring Social.
    cleanup = CleanupService(settings)
    validator = MediaValidator(settings)
    downloader = Downloader(settings, validator)
    ytdlp = YTDLPService(settings, validator)
    ffmpeg = FFmpegService(settings)
    ffprobe = FFprobeService(settings)
    whisper = WhisperService(settings)
    social_database = SocialDatabase(settings)
    providers = build_provider_registry(settings)
    account_repository = AccountRepository(social_database)
    post_repository = PostRepository(social_database)
    token_cipher = TokenCipher(
        settings.social_oauth_encryption_key.get_secret_value()
        if settings.social_oauth_encryption_key
        else None
    )
    job_repository = JobRepository(social_database, token_cipher)
    token_service = TokenService(
        TokenRepository(social_database),
        settings,
        token_cipher,
    )
    account_service = AccountService(account_repository, token_service, providers)
    social_audit = SocialAuditService(social_database)
    oauth_service = OAuthService(
        settings,
        providers,
        OAuthStateService(social_database, token_service.cipher),
        account_service,
        social_audit,
    )
    social_media_assets = SocialMediaAssetService(
        SocialMediaAssetRepository(social_database), cleanup, ffprobe, validator
    )
    social = SocialService(
        settings=settings,
        database=social_database,
        accounts=account_service,
        oauth=oauth_service,
        publishing=PublishingService(
            settings, post_repository, job_repository, account_repository, providers,
            social_media_assets, oauth_service,
        ),
        scheduling=SchedulingService(post_repository, social_media_assets),
        jobs=JobService(job_repository),
        media_assets=social_media_assets,
        analytics=AnalyticsService(social_database, account_repository, providers, oauth_service),
        audit=social_audit,
    )
    resolver = InputResolver(settings, cleanup, downloader, ytdlp, validator)
    processor = MediaProcessor(
        settings, resolver, cleanup, validator, ffmpeg, ffprobe, ytdlp, whisper
    )
    operation_executor = OperationExecutor(processor)
    template_validator = TemplateValidator(operation_executor.supported_operations)
    template_registry = TemplateRegistry(
        TemplateLoader(settings.template_dir, template_validator), template_validator
    )
    template_executor = TemplateExecutor(template_registry, operation_executor, processor)
    return Container(
        settings=settings,
        cleanup=cleanup,
        validator=validator,
        downloader=downloader,
        ytdlp=ytdlp,
        ffmpeg=ffmpeg,
        ffprobe=ffprobe,
        whisper=whisper,
        resolver=resolver,
        processor=processor,
        template_registry=template_registry,
        template_executor=template_executor,
        security_database=security_database,
        api_keys=api_keys,
        rate_limiter=rate_limiter,
        audit=audit,
        social=social,
    )
