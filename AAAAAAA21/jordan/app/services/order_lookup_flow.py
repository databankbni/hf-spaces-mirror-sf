"""Conversational flow: collect email + order number, fetch order from Firestore."""

from __future__ import annotations

import re
from typing import Any

from app.services.order_service import (
    order_service,
    parse_email,
    parse_order_number,
)

ORDER_INQUIRY_PHRASES = (
    "order status",
    "order history",
    "order details",
    "order information",
    "details of my order",
    "details about my order",
    "details on my order",
    "recent order",
    "my recent order",
    "previous order",
    "my previous order",
    "prior order",
    "past order",
    "old order",
    "last order",
    "my last order",
    "process my order",
    "process order",
    "track my order",
    "track order",
    "where is my order",
    "my order",
    "order number",
    "shipment status",
    "delivery status",
    "shipping status",
    "check my order",
    "lookup order",
    "look up order",
    "find my order",
)

ORDER_TYPO_FIXES = {
    "orevious": "previous",
    "prevoius": "previous",
    "previus": "previous",
    "previuos": "previous",
    "ordeer": "order",
    "ordr": "order",
}

ORDER_INTENT_WORDS = (
    "detail",
    "previous",
    "prior",
    "past",
    "recent",
    "history",
    "status",
    "track",
    "shipment",
    "shipping",
    "delivery",
    "lookup",
    "find",
    "where",
    "check",
    "number",
    "info",
    "information",
    "purchase",
    "bought",
    "placed",
)

CREDENTIAL_PROMPT_MARKERS = (
    "email address you used at checkout",
    "order number",
)

ORDER_LOOKUP_ASSISTANT_MARKERS = (
    "look up your aryvv order",
    "aryvv order status",
)


def _normalize(text: str) -> str:
    cleaned = (text or "").strip().lower()
    cleaned = re.sub(r"\*\*|__|`", "", cleaned)
    for typo, fix in ORDER_TYPO_FIXES.items():
        cleaned = cleaned.replace(typo, fix)
    return re.sub(r"\s+", " ", cleaned)


def _mentions_order_intent(text: str) -> bool:
    if "order" not in text and "lyv-" not in text:
        return False
    return any(word in text for word in ORDER_INTENT_WORDS)


def _last_assistant_message(history: list[dict[str, str]]) -> str:
    for msg in reversed(history):
        if msg.get("role") == "assistant":
            return msg.get("content") or ""
    return ""


def _awaiting_order_credentials(history: list[dict[str, str]]) -> bool:
    last = _normalize(_last_assistant_message(history))
    if all(marker in last for marker in CREDENTIAL_PROMPT_MARKERS):
        return True
    return any(marker in last for marker in ORDER_LOOKUP_ASSISTANT_MARKERS)


def _has_order_credentials(message: str) -> bool:
    return bool(parse_email(message) and parse_order_number(message))


def is_order_inquiry(message: str, history: list[dict[str, str]]) -> bool:
    if _awaiting_order_credentials(history):
        return True
    if _has_order_credentials(message):
        return True
    text = _normalize(message)
    if any(phrase in text for phrase in ORDER_INQUIRY_PHRASES):
        return True
    return _mentions_order_intent(text)


def _collect_credentials_from_history(
    message: str,
    history: list[dict[str, str]],
) -> tuple[str | None, str | None]:
    email = parse_email(message)
    order_number = parse_order_number(message)

    if email and order_number:
        return email, order_number

    for msg in reversed(history):
        if msg.get("role") != "user":
            continue
        content = msg.get("content") or ""
        if not email:
            email = parse_email(content)
        if not order_number:
            order_number = parse_order_number(content)
        if email and order_number:
            break

    return email, order_number


def _prompt_for_credentials(email: str | None, order_number: str | None) -> str:
    if not email and not order_number:
        return (
            "I can look up your ARYVV order status. Please share the **email address** "
            "you used at checkout and your **order number** (for example, `LYV-XXXXXXXX-XXXX`).\n\n"
            "I'll show status, products, and pricing only — not payment details."
        )
    if email and not order_number:
        return (
            "Thanks — I have your email. What is your **order number**? "
            "It usually starts with `LYV-`."
        )
    if order_number and not email:
        return (
            "Thanks — I have your order number. What **email address** did you use at checkout?"
        )
    return ""


class OrderLookupFlow:
    async def try_handle(
        self,
        message: str,
        history: list[dict[str, str]],
    ) -> dict[str, Any] | None:
        if not is_order_inquiry(message, history):
            return None

        email, order_number = _collect_credentials_from_history(message, history)

        if not email or not order_number:
            reply = _prompt_for_credentials(email, order_number)
            return {
                "reply": reply,
                "recommendations": [],
                "cta_url": None,
                "can_recommend": False,
                "conversation_stage": "order_lookup",
            }

        result = await order_service.lookup_order(email, order_number)

        if result.error:
            return {
                "reply": result.error,
                "recommendations": [],
                "cta_url": None,
                "can_recommend": False,
                "conversation_stage": "order_lookup",
            }

        if not result.found:
            if result.not_authorized:
                reply = (
                    "I couldn't match that order number with the email provided. "
                    "Please double-check both and try again, or contact **info@lyvvn.com** for help."
                )
            else:
                reply = (
                    f"I couldn't find an order with number **{order_number}**. "
                    "Please verify the order number and try again, or contact **info@lyvvn.com**."
                )
            return {
                "reply": reply,
                "recommendations": [],
                "cta_url": None,
                "can_recommend": False,
                "conversation_stage": "order_lookup",
            }

        assert result.order is not None
        return {
            "reply": order_service.format_order_reply(result.order),
            "recommendations": [],
            "cta_url": None,
            "can_recommend": False,
            "conversation_stage": "order_lookup",
        }


order_lookup_flow = OrderLookupFlow()
