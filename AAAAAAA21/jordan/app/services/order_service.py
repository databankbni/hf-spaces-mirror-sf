"""Order lookup from Firestore with PHI-safe response shaping."""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from app.config import settings
from app.services.firebase_connection import firebase_connection

logger = logging.getLogger(__name__)

ORDER_NUMBER_RE = re.compile(r"\b(LYV-[A-Z0-9]+-[A-Z0-9]+)\b", re.IGNORECASE)
EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")

SENSITIVE_ORDER_FIELDS = frozenset({
    "paymentMethod",
    "paymentmethod",
    "shippingAddress",
    "shippingaddress",
    "billingAddress",
    "billingaddress",
    "userId",
    "userid",
    "doctorNotes",
    "doctornotes",
    "stripeCustomerId",
    "paymentIntentId",
})


@dataclass
class OrderItemSummary:
    product_name: str
    price: float | None
    quantity: int | None
    subtotal: float | None


@dataclass
class OrderSummary:
    order_number: str
    status: str
    created_at: str | None
    items: list[OrderItemSummary]
    subtotal: float | None
    tax: float | None
    shipping: float | None
    total: float | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "order_number": self.order_number,
            "status": self.status,
            "created_at": self.created_at,
            "items": [
                {
                    "product_name": i.product_name,
                    "price": i.price,
                    "quantity": i.quantity,
                    "subtotal": i.subtotal,
                }
                for i in self.items
            ],
            "subtotal": self.subtotal,
            "tax": self.tax,
            "shipping": self.shipping,
            "total": self.total,
        }


@dataclass
class OrderLookupResult:
    found: bool
    order: OrderSummary | None = None
    error: str | None = None
    not_authorized: bool = False


def parse_email(text: str) -> str | None:
    match = EMAIL_RE.search(text or "")
    return match.group(0).strip().lower() if match else None


def parse_order_number(text: str) -> str | None:
    match = ORDER_NUMBER_RE.search(text or "")
    return match.group(1).upper() if match else None


def _to_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _format_timestamp(value: Any) -> str | None:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def _sanitize_order_doc(data: dict[str, Any]) -> OrderSummary:
    items_raw = data.get("items") or []
    items: list[OrderItemSummary] = []
    for item in items_raw:
        if not isinstance(item, dict):
            continue
        items.append(
            OrderItemSummary(
                product_name=str(item.get("productName") or item.get("name") or "Product"),
                price=_to_float(item.get("price")),
                quantity=int(item.get("quantity")) if item.get("quantity") is not None else None,
                subtotal=_to_float(item.get("subtotal")),
            )
        )

    return OrderSummary(
        order_number=str(data.get("orderNumber") or data.get("order_number") or ""),
        status=str(data.get("status") or "unknown"),
        created_at=_format_timestamp(data.get("createdAt") or data.get("created_at")),
        items=items,
        subtotal=_to_float(data.get("subtotal")),
        tax=_to_float(data.get("tax")),
        shipping=_to_float(data.get("shipping")),
        total=_to_float(data.get("total")),
    )


def _strip_sensitive_fields(data: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in data.items() if k not in SENSITIVE_ORDER_FIELDS}


class OrderService:
    def lookup_order_sync(self, email: str, order_number: str) -> OrderLookupResult:
        if not firebase_connection.is_available:
            return OrderLookupResult(
                found=False,
                error="Order lookup is temporarily unavailable. Please email info@lyvvn.com for help.",
            )

        normalized_email = email.strip().lower()
        normalized_order = order_number.strip().upper()

        try:
            collection = firebase_connection.query_equal(
                settings.firebase_orders_collection,
                "orderNumber",
                normalized_order,
                limit=5,
            )
        except Exception:
            logger.exception("Firestore order lookup failed")
            return OrderLookupResult(
                found=False,
                error="I couldn't retrieve that order right now. Please try again or contact info@lyvvn.com.",
            )

        if not collection:
            return OrderLookupResult(found=False)

        for raw in collection:
            raw = _strip_sensitive_fields(raw)
            doc_email = str(raw.get("userEmail") or raw.get("email") or "").strip().lower()
            if doc_email and doc_email != normalized_email:
                continue
            order = _sanitize_order_doc(raw)
            if order.order_number:
                return OrderLookupResult(found=True, order=order)

        return OrderLookupResult(found=False, not_authorized=True)

    async def lookup_order(self, email: str, order_number: str) -> OrderLookupResult:
        return await asyncio.to_thread(self.lookup_order_sync, email, order_number)

    @staticmethod
    def format_order_reply(order: OrderSummary) -> str:
        lines = [
            f"Here's what I found for order **{order.order_number}**:",
            "",
            f"- **Status:** {order.status.replace('_', ' ').title()}",
        ]
        if order.created_at:
            lines.append(f"- **Placed:** {order.created_at[:10]}")

        if order.items:
            lines.append("- **Items:**")
            for item in order.items:
                price_part = f"${item.price:,.2f}" if item.price is not None else "N/A"
                qty = item.quantity if item.quantity is not None else 1
                if item.subtotal is not None:
                    lines.append(
                        f"  - {item.product_name} — {price_part} × {qty} = ${item.subtotal:,.2f}"
                    )
                else:
                    lines.append(f"  - {item.product_name} — {price_part} × {qty}")

        if order.total is not None:
            lines.append(f"- **Order total:** ${order.total:,.2f}")

        lines.extend([
            "",
            "For payment method or billing details, please contact **info@lyvvn.com** — "
            "I can't display payment information in chat.",
        ])
        return "\n".join(lines)


order_service = OrderService()
