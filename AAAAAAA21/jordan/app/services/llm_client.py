from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from typing import Any

from app.services.openai_client import openai_client

logger = logging.getLogger(__name__)


class LLMClient:
    @property
    def is_available(self) -> bool:
        return bool(openai_client.api_key)

    @property
    def primary_provider(self) -> str | None:
        return "openai" if openai_client.api_key else None

    async def chat_completion(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict | None = "auto",
        max_tokens: int | None = None,
    ) -> dict[str, Any]:
        if not openai_client.api_key:
            raise ValueError(
                "OPENAI_API_KEY is not configured. Copy .env.example to .env and set your key."
            )

        result = await openai_client.chat_completion(
            messages,
            tools=tools,
            tool_choice=tool_choice,
            max_tokens=max_tokens,
        )
        logger.info("LLM provider=openai model=%s", openai_client.model)
        return result

    async def chat_completion_stream(
        self,
        messages: list[dict[str, Any]],
        max_tokens: int | None = None,
    ) -> AsyncIterator[str]:
        if not openai_client.api_key:
            raise ValueError(
                "OPENAI_API_KEY is not configured. Copy .env.example to .env and set your key."
            )

        logger.info("LLM stream provider=openai model=%s", openai_client.model)
        async for token in openai_client.chat_completion_stream(messages, max_tokens=max_tokens):
            yield token


llm_client = LLMClient()
