"""Verify direct-answer intent routing for the transcript test sequence."""
from __future__ import annotations

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.services.chat_service import chat_service
from app.services.conversation_service import conversation_service
from app.services.openai_client import openai_client

openai_client.api_key = ""


async def main() -> None:
    history: list[dict[str, str]] = []
    cases = [
        ("Vitality", "clarify", False),
        ("Which products do you have", "direct_answer", True),
        ("Can i share my goals with you?", "direct_answer", True),
        ("List down all the peptides", "direct_answer", True),
        ("What is the cheapest product", "direct_answer", True),
    ]

    failures = 0
    for msg, expected_stage, expect_direct in cases:
        perms = conversation_service.get_effective_permissions(history, msg)
        intent = conversation_service.detect_query_intent(msg)
        stage = perms.get("stage_id")
        direct = perms.get("direct_answer", False)
        ok = (stage == expected_stage) and (direct == expect_direct)
        if not ok:
            failures += 1
        print(f"[{'OK' if ok else 'FAIL'}] {msg!r}")
        print(f"  stage={stage} direct={direct} intent={intent.get('id') if intent else None}")
        print(
            f"  catalog={perms['allow_catalog_context']} recommend={perms['can_recommend']}"
        )

        if direct and intent:
            reply = chat_service._build_direct_answer(intent)
            assert reply, f"empty direct answer for {intent.get('id')}"
            print(f"  direct_reply preview: {reply[:120]}...")

        result = await chat_service.chat(msg, history)
        print(f"  chat stage={result['conversation_stage']} can_recommend={result['can_recommend']}")
        print(f"  reply preview: {result['reply'][:160]}...")

        if expect_direct:
            if result["conversation_stage"] != "direct_answer":
                failures += 1
                print("  FAIL: expected direct_answer stage from chat()")
            if result["can_recommend"]:
                failures += 1
                print("  FAIL: should not recommend on direct intent")
        elif msg == "Vitality":
            if "confidence" not in result["reply"].lower() and "energy" not in result["reply"].lower():
                failures += 1
                print("  FAIL: Vitality clarify should mention confidence/energy options")

        history.append({"role": "user", "content": msg})
        history.append({"role": "assistant", "content": result["reply"]})
        print()

    if failures:
        print(f"FAILED: {failures} assertion(s)")
        sys.exit(1)
    print("All transcript checks passed.")


if __name__ == "__main__":
    asyncio.run(main())
