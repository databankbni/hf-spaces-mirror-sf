from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from typing import Any

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

OPENAI_URL = "https://api.openai.com/v1/chat/completions"


class OpenAIClient:
    def __init__(self) -> None:
        self.api_key = settings.effective_openai_api_key
        self.model = settings.openai_model

    async def chat_completion(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict | None = "auto",
        max_tokens: int | None = None,
    ) -> dict[str, Any]:
        if not self.api_key:
            raise ValueError(
                "OPENAI_API_KEY is not configured. Copy .env.example to .env and set your key."
            )

        payload = self._build_payload(messages, tools, tool_choice, max_tokens)

        async with httpx.AsyncClient(timeout=90.0) as client:
            try:
                response = await client.post(
                    OPENAI_URL,
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
                response.raise_for_status()
                return response.json()
            except httpx.HTTPStatusError as e:
                logger.error(
                    "OpenAI HTTP error status=%s body=%s",
                    e.response.status_code,
                    e.response.text[:500],
                )
                raise
            except httpx.RequestError as e:
                logger.error("OpenAI request failed: %s", e)
                raise

    def _build_payload(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict | None = "auto",
        max_tokens: int | None = None,
        stream: bool = False,
    ) -> dict[str, Any]:
        token_limit = max_tokens if max_tokens is not None else 1024
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
        }
        if stream:
            payload["stream"] = True
        if self.model.startswith("gpt-5") or self.model.startswith("o"):
            payload["max_completion_tokens"] = token_limit
        else:
            payload["max_tokens"] = token_limit
            payload["temperature"] = 0.4

        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = tool_choice
        return payload

    async def chat_completion_stream(
        self,
        messages: list[dict[str, Any]],
        max_tokens: int | None = None,
    ) -> AsyncIterator[str]:
        if not self.api_key:
            raise ValueError(
                "OPENAI_API_KEY is not configured. Copy .env.example to .env and set your key."
            )

        payload = self._build_payload(messages, max_tokens=max_tokens, stream=True)

        async with httpx.AsyncClient(timeout=90.0) as client:
            try:
                async with client.stream(
                    "POST",
                    OPENAI_URL,
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                ) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if not line.startswith("data: "):
                            continue
                        data = line[6:].strip()
                        if data == "[DONE]":
                            break
                        try:
                            chunk = json.loads(data)
                        except json.JSONDecodeError:
                            continue
                        choices = chunk.get("choices") or []
                        if not choices:
                            continue
                        delta = choices[0].get("delta") or {}
                        content = delta.get("content")
                        if content:
                            yield content
            except httpx.HTTPStatusError as e:
                logger.error(
                    "OpenAI stream HTTP error status=%s body=%s",
                    e.response.status_code,
                    e.response.text[:500],
                )
                raise
            except httpx.RequestError as e:
                logger.error("OpenAI stream request failed: %s", e)
                raise


openai_client = OpenAIClient()
