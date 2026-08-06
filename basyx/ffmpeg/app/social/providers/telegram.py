from app.core.config import Settings
from app.social.domain.capabilities import ProviderCapabilities
from app.social.domain.enums import ConnectionStrategy, Provider
from app.social.providers.base import SocialProviderAdapter


class TelegramProvider(SocialProviderAdapter):
    def __init__(self, settings: Settings) -> None:
        self.capabilities = ProviderCapabilities(
            provider=Provider.TELEGRAM, connection_strategy=ConnectionStrategy.TOKEN_BOT,
            account_types=["bot", "channel"],
            implementation_status="registered",
        )
