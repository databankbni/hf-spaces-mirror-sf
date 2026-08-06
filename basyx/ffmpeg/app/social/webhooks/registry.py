from app.social.domain.errors import SocialProviderUnavailableError
from app.social.webhooks.base import SocialWebhookAdapter


class WebhookRegistry:
    def __init__(self, adapters: list[SocialWebhookAdapter] | None = None) -> None:
        self._adapters = {adapter.provider: adapter for adapter in adapters or []}

    def get(self, provider: str) -> SocialWebhookAdapter:
        try:
            return self._adapters[provider.strip().lower()]
        except KeyError as exc:
            raise SocialProviderUnavailableError(
                f"Webhook processing is not configured for '{provider}'."
            ) from exc
