from __future__ import annotations

from urllib.parse import urlencode

from app.social.domain.errors import SocialProviderUnavailableError
from app.social.providers.base import SocialProviderAdapter


class OAuthFoundationAdapter(SocialProviderAdapter):
    authorization_endpoint: str
    client_id: str

    async def get_authorization_url(
        self,
        *,
        state: str,
        redirect_uri: str,
        code_challenge: str | None = None,
        additional_scopes: list[str] | None = None,
    ) -> str:
        if not self.client_id:
            raise SocialProviderUnavailableError(
                f"{self.provider} OAuth credentials are not configured."
            )
        params = {
            "client_id": self.client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "state": state,
            "scope": " ".join(
                dict.fromkeys(
                    [*self.capabilities.required_scopes, *(additional_scopes or [])]
                )
            ),
        }
        if code_challenge:
            params["code_challenge"] = code_challenge
            params["code_challenge_method"] = "S256"
        return f"{self.authorization_endpoint}?{urlencode(params)}"
