from app.core.config import Settings
from app.social.domain.capabilities import ProviderCapabilities
from app.social.domain.enums import ConnectionStrategy, Provider
from app.social.providers.base import SocialProviderAdapter


class WhatsAppProvider(SocialProviderAdapter):
    def __init__(self, settings: Settings) -> None:
        self.capabilities = ProviderCapabilities(
            provider=Provider.WHATSAPP, connection_strategy=ConnectionStrategy.BUSINESS_API,
            account_types=["business_account", "phone_number"],
            implementation_status="registered",
        )
