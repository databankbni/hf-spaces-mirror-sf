# Live human support: detect hard/soft handoff triggers and divert to a human agent.
"""Detect when a chat session should divert to a human support agent.

Escalation rules:
  - Any hard trigger → escalate immediately
  - Soft score >= threshold (default 3) over recent history → escalate
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.config import settings

DEFAULT_HANDOFF_REPLY = (
    "I'm connecting you with a human support agent. "
    "Someone from our team will follow up with you shortly. "
    "Thanks for your patience."
)

HUMAN_REQUEST_PHRASES: tuple[str, ...] = (
    "talk to a human",
    "talk to human",
    "speak to a human",
    "speak to an agent",
    "speak to agent",
    "talk to an agent",
    "talk to agent",
    "real person",
    "real human",
    "customer service",
    "human support",
    "human agent",
    "live agent",
    "live person",
    "connect me to",
    "connect me with",
    "transfer me",
    "representative",
    "speak to someone",
    "talk to someone",
    "need a human",
    "want a human",
    "human please",
)

BOT_INABILITY_PHRASES: tuple[str, ...] = (
    "i don't know",
    "i do not know",
    "i'm not able to",
    "i am not able to",
    "i cannot help with",
    "i can't help with",
    "outside my scope",
    "beyond my scope",
    "contact support",
    "reach out to support",
    "i'm unable to",
    "i am unable to",
)

USER_FRUSTRATION_PHRASES: tuple[str, ...] = (
    "this isn't helping",
    "this is not helping",
    "not helping",
    "useless",
    "wrong answer",
    "you don't understand",
    "you do not understand",
    "frustrated",
    "waste of time",
    "still wrong",
    "doesn't help",
    "does not help",
)

NEGATIVE_CLARIFICATION: frozenset[str] = frozenset(
    {
        "no",
        "nope",
        "nah",
        "not that",
        "wrong",
        "none",
        "none of these",
        "none of those",
        "not this",
        "not those",
        "no thanks",
    }
)

# Immediate hard escalate (safety / legal)
EMERGENCY_HARD_PHRASES: tuple[str, ...] = (
    "chest pain",
    "heart attack",
    "can't breathe",
    "cannot breathe",
    "suicidal",
    "kill myself",
    "want to die",
    "overdose",
)

# Soft +2 (legal / out of scope pressure)
LEGAL_SOFT_PHRASES: tuple[str, ...] = (
    "lawsuit",
    "sue you",
    "attorney",
    "lawyer",
    "legal action",
)


@dataclass(frozen=True)
class HandoffDecision:
    should_escalate: bool
    reason: str
    score: int
    hard: bool


def _norm(text: str) -> str:
    return " ".join((text or "").lower().split())


def _contains_any(text: str, phrases: tuple[str, ...]) -> bool:
    return any(p in text for p in phrases)


def _is_human_request(text: str) -> bool:
    return _contains_any(text, HUMAN_REQUEST_PHRASES)


def _count_human_requests(history: list[dict[str, Any]], current: str) -> int:
    count = 1 if _is_human_request(current) else 0
    for msg in history:
        if (msg.get("role") or "").lower() == "user" and _is_human_request(
            _norm(str(msg.get("content") or ""))
        ):
            count += 1
    return count


def _last_assistant_text(history: list[dict[str, Any]]) -> str:
    for msg in reversed(history):
        role = (msg.get("role") or "").lower()
        if role in ("assistant", "model"):
            return _norm(str(msg.get("content") or ""))
    return ""


def _trailing_negative_user_streak(history: list[dict[str, Any]], current: str) -> int:
    streak = 0
    current_n = _norm(current)
    if current_n in NEGATIVE_CLARIFICATION:
        streak = 1
    else:
        return 0

    for msg in reversed(history):
        role = (msg.get("role") or "").lower()
        content = _norm(str(msg.get("content") or ""))
        if role == "user":
            if content in NEGATIVE_CLARIFICATION:
                streak += 1
            else:
                break
        # Ignore assistant turns while counting consecutive user negatives
    return streak


def evaluate_handoff(
    message: str,
    history: list[dict[str, Any]] | None = None,
    *,
    soft_threshold: int | None = None,
) -> HandoffDecision:
    """Score the current turn + recent history for human handoff."""
    history = history or []
    # Cap lookback to last ~10 user-visible turns (20 messages)
    window = history[-20:] if len(history) > 20 else history
    current = _norm(message)
    threshold = (
        soft_threshold
        if soft_threshold is not None
        else settings.human_handoff_soft_threshold
    )

    if not current:
        return HandoffDecision(False, "", 0, False)

    # --- Hard triggers ---
    if _contains_any(current, EMERGENCY_HARD_PHRASES):
        return HandoffDecision(True, "emergency_keyword", 0, True)

    human_request_count = _count_human_requests(window, current)
    if human_request_count >= 2:
        return HandoffDecision(True, "repeated_human_request", 0, True)
    if _is_human_request(current):
        return HandoffDecision(True, "explicit_human_request", 0, True)

    # --- Soft scoring ---
    score = 0
    reasons: list[str] = []

    last_assistant = _last_assistant_text(window)
    if last_assistant and _contains_any(last_assistant, BOT_INABILITY_PHRASES):
        score += 1
        reasons.append("bot_inability")

    if _contains_any(current, USER_FRUSTRATION_PHRASES):
        score += 1
        reasons.append("user_frustration")

    neg_streak = _trailing_negative_user_streak(window, current)
    if neg_streak >= 3:
        score += 1
        reasons.append("failed_clarification")

    if _contains_any(current, LEGAL_SOFT_PHRASES):
        score += 2
        reasons.append("legal_pressure")

    if score >= threshold:
        return HandoffDecision(
            True,
            "+".join(reasons) or "soft_threshold",
            score,
            False,
        )

    return HandoffDecision(False, "+".join(reasons), score, False)


def handoff_reply() -> str:
    custom = (settings.human_handoff_message or "").strip()
    return custom or DEFAULT_HANDOFF_REPLY
