from __future__ import annotations

import logging
from typing import Any

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


class GroqClient:
    def __init__(self) -> None:
        self.api_key = settings.effective_groq_api_key
        self.model = settings.groq_model

    async def chat_completion(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict | None = "auto",
        max_tokens: int | None = None,
    ) -> dict[str, Any]:
        if not self.api_key:
            raise ValueError("GROQ_API_KEY is not configured. Copy .env.example to .env and set your key.")

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": 0.4,
            "max_tokens": max_tokens if max_tokens is not None else 1024,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = tool_choice

        async with httpx.AsyncClient(timeout=60.0) as client:
            try:
                response = await client.post(
                    GROQ_URL,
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
                    "Groq HTTP error status=%s body=%s",
                    e.response.status_code,
                    e.response.text[:500],
                )
                raise
            except httpx.RequestError as e:
                logger.error("Groq request failed: %s", e)
                raise


groq_client = GroqClient()
