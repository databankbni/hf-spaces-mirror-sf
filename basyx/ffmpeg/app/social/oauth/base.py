from __future__ import annotations

from typing import Protocol


class OAuthProvider(Protocol):
    async def get_authorization_url(self, *, state: str, redirect_uri: str) -> str:
        ...

    async def exchange_code(
        self, *, code: str, redirect_uri: str
    ) -> dict[str, object]:
        ...

    async def refresh_token(self, token: dict[str, object]) -> dict[str, object]:
        ...

    async def revoke_token(self, token: dict[str, object]) -> None:
        ...
