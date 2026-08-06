from __future__ import annotations

from app.core.config import Settings
from app.social.domain.enums import Provider
from app.social.domain.errors import SocialProviderUnavailableError
from app.social.providers.base import SocialProviderAdapter
from app.social.providers.facebook import FacebookProvider
from app.social.providers.instagram import InstagramProvider
from app.social.providers.linkedin import LinkedInProvider
from app.social.providers.telegram import TelegramProvider
from app.social.providers.tiktok import TikTokProvider
from app.social.providers.whatsapp import WhatsAppProvider
from app.social.providers.x import XProvider
from app.social.providers.youtube import YouTubeProvider


class ProviderRegistry:
    def __init__(self, providers: list[SocialProviderAdapter]) -> None:
        self._providers = {provider.provider: provider for provider in providers}

    def list(self) -> list[SocialProviderAdapter]:
        return [self._providers[key] for key in sorted(self._providers)]

    def get(self, provider: str | Provider) -> SocialProviderAdapter:
        key = provider.value if isinstance(provider, Provider) else provider.strip().lower()
        try:
            return self._providers[key]
        except KeyError as exc:
            raise SocialProviderUnavailableError(f"Unknown social provider '{key}'.") from exc

    async def close(self) -> None:
        for provider in self._providers.values():
            close = getattr(provider, "close", None)
            if close is not None:
                await close()


def build_provider_registry(settings: Settings) -> ProviderRegistry:
    return ProviderRegistry([
        YouTubeProvider(settings), FacebookProvider(settings), InstagramProvider(settings),
        TikTokProvider(settings), XProvider(settings), LinkedInProvider(settings),
        TelegramProvider(settings), WhatsAppProvider(settings),
    ])
