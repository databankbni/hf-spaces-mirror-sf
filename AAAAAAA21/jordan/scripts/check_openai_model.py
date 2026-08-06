"""Quick model availability check."""
from __future__ import annotations

import asyncio
import os
import sys

import httpx
from dotenv import load_dotenv

load_dotenv()

MODEL = sys.argv[1] if len(sys.argv) > 1 else "gpt-5.4-mini"
KEY = os.getenv("OPENAI_API_KEY", "")


async def main() -> None:
    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(
            "https://api.openai.com/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": MODEL,
                "messages": [{"role": "user", "content": "Reply with exactly: ok"}],
                "max_completion_tokens": 20,
            },
        )
        print(f"status={response.status_code}")
        if response.status_code == 200:
            body = response.json()
            text = body["choices"][0]["message"].get("content", "")
            print(f"model_ok={MODEL}")
            print(f"reply={text!r}")
            sys.exit(0)
        print(response.text[:500])
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
