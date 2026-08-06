# Live human support: read/write humanAgentActive (and related flags) on aiConversations.
"""Persist chatbot conversations to Firestore (aiConversations collection).

Each browser session maps to one document keyed by session_id with shape:
    {
      "auth_id": "<firebase uid | anon cookie id>",
      "ip": "<client ip>",
      "messages": [ { "role": "user|assistant", "content": "..." }, ... ],
      "created_at": "<iso>",
      "updated_at": "<iso>",
      "auth_status": "active|blocked|...",
      "humanAgentActive": false,
      "agentRequested": false,
      "humanAgentRequestedAt": "<iso>",
    }
New turns are appended to the messages array.
"""

from __future__ import annotations

import asyncio
import logging
import re
from datetime import datetime, timezone
from typing import Any

from app.config import settings
from app.services.firebase_connection import firebase_connection

logger = logging.getLogger(__name__)

_EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
_HUMAN_AGENT_ROLES = {
    "admin",
    "agent",
    "human",
    "human_agent",
    "operator",
    "staff",
    "support",
}


def _redact(text: str) -> str:
    """Light redaction of emails so raw PII is not persisted in the log."""
    if not text:
        return text
    return _EMAIL_RE.sub("<EMAIL>", text)


class ConversationLogService:
    @property
    def enabled(self) -> bool:
        return settings.conversation_logging_enabled and firebase_connection.enabled

    def _append_sync(
        self,
        *,
        session_id: str,
        auth_id: str,
        ip_address: str | None,
        new_messages: list[dict[str, str]],
        extra_fields: dict[str, Any] | None = None,
    ) -> None:
        collection = settings.firebase_conversations_collection
        now = datetime.now(timezone.utc).isoformat()
        set_fields: dict[str, Any] = {
            "auth_id": auth_id,
            "ip": ip_address,
            "updated_at": now,
        }
        if extra_fields:
            set_fields.update(extra_fields)
        # Append without a prior read (backend has write-only access to this
        # collection) via an arrayUnion transform.
        firebase_connection.append_to_array(
            collection,
            session_id,
            set_fields=set_fields,
            array_field="messages",
            elements=new_messages,
        )

    def _is_human_agent_active_sync(self, session_id: str) -> bool:
        if not self.enabled or not session_id:
            return False
        try:
            doc = firebase_connection.get_document(
                settings.firebase_conversations_collection,
                session_id,
            )
        except Exception as exc:
            logger.warning(
                "humanAgentActive read failed session=%s: %s", session_id, exc
            )
            return False
        if not doc:
            return False
        return bool(doc.get("humanAgentActive"))

    def _is_auth_blocked_sync(self, session_id: str) -> bool:
        if not self.enabled or not session_id:
            return False
        try:
            doc = firebase_connection.get_document(
                settings.firebase_conversations_collection,
                session_id,
            )
        except Exception as exc:
            logger.warning("auth_status read failed session=%s: %s", session_id, exc)
            return False
        if not doc:
            return False
        status = doc.get("auth_status")
        if status is None:
            status = doc.get("authStatus")
        return str(status or "").strip().lower() == "blocked"

    def _get_document_sync(self, session_id: str) -> dict[str, Any] | None:
        if not self.enabled or not session_id:
            return None
        return firebase_connection.get_document(
            settings.firebase_conversations_collection,
            session_id,
        )

    async def is_human_agent_active(self, session_id: str) -> bool:
        """Return True if this session already diverted to a human agent.

        Fails open (False) when Firestore is unavailable so chat still works.
        """
        if not self.enabled:
            return False
        try:
            return await asyncio.to_thread(self._is_human_agent_active_sync, session_id)
        except Exception as exc:
            logger.warning(
                "humanAgentActive check failed session=%s: %s", session_id, exc
            )
            return False

    async def is_auth_blocked(self, session_id: str) -> bool:
        """Return True if this session's auth_status is blocked.

        Fails open (False) when Firestore is unavailable so chat still works.
        """
        if not self.enabled:
            return False
        try:
            return await asyncio.to_thread(self._is_auth_blocked_sync, session_id)
        except Exception as exc:
            logger.warning("auth_status check failed session=%s: %s", session_id, exc)
            return False

    async def get_human_cursor(self, session_id: str) -> int:
        """Return the current message-array length for a handoff session."""
        if not self.enabled:
            return 0
        try:
            doc = await asyncio.to_thread(self._get_document_sync, session_id)
        except Exception as exc:
            logger.warning("human cursor read failed session=%s: %s", session_id, exc)
            return 0
        messages = doc.get("messages") if doc else []
        return len(messages) if isinstance(messages, list) else 0

    @staticmethod
    def _is_human_agent_message(message: dict[str, Any]) -> bool:
        role = str(message.get("role") or "").lower()
        source = str(message.get("source") or "").lower()
        if role == "assistant" and source != "bot":
            return True
        markers = [
            role,
            message.get("source"),
            message.get("sender"),
            message.get("sender_type"),
            message.get("senderType"),
            message.get("from"),
        ]
        return any(str(marker or "").lower() in _HUMAN_AGENT_ROLES for marker in markers)

    async def get_human_agent_messages(
        self,
        session_id: str,
        *,
        after_index: int = 0,
    ) -> dict[str, Any]:
        """Read admin/human messages appended after ``after_index``.

        The admin portal writes to the same aiConversations document. This
        method keeps the schema permissive so portal messages can use role,
        source, sender, or sender_type to identify human-originated replies.
        """
        result: dict[str, Any] = {
            "human_agent_active": False,
            "cursor": max(after_index, 0),
            "messages": [],
        }
        if not self.enabled:
            return result
        try:
            doc = await asyncio.to_thread(self._get_document_sync, session_id)
        except Exception as exc:
            logger.warning("human messages read failed session=%s: %s", session_id, exc)
            return result
        if not doc:
            return result

        messages = doc.get("messages") if isinstance(doc.get("messages"), list) else []
        start = min(max(after_index, 0), len(messages))
        human_messages: list[dict[str, Any]] = []
        for index, message in enumerate(messages[start:], start=start):
            if not isinstance(message, dict):
                continue
            content = str(message.get("content") or message.get("message") or "").strip()
            if not content or not self._is_human_agent_message(message):
                continue
            human_messages.append(
                {
                    "index": index + 1,
                    "role": "assistant",
                    "content": content,
                    "ts": message.get("ts")
                    or message.get("created_at")
                    or message.get("createdAt")
                    or message.get("timestamp"),
                }
            )
        result["human_agent_active"] = bool(doc.get("humanAgentActive"))
        result["cursor"] = len(messages)
        result["messages"] = human_messages
        return result

    async def log_turn(
        self,
        *,
        session_id: str,
        user_message: str,
        bot_reply: str,
        user_id: str | None = None,
        auth_type: str = "anonymous",
        auth_verified: bool = False,
        anon_id: str | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
        page_url: str | None = None,
        conversation_stage: str | None = None,
        contains_phi: bool = False,
        redact_message: bool = False,
        activate_human_agent: bool = False,
    ) -> None:
        """Fire-and-forget append of one conversation turn. Never raises."""
        logger.info(
            "Conversation log_turn called session=%s enabled=%s human_agent=%s",
            session_id,
            self.enabled,
            activate_human_agent,
        )
        if not self.enabled:
            return

        auth_id = user_id or anon_id or session_id
        # A per-message timestamp keeps otherwise-identical messages distinct so
        # the arrayUnion append never de-duplicates a legitimately repeated turn.
        ts = datetime.now(timezone.utc).isoformat()
        new_messages: list[dict[str, str]] = []
        user_content = _redact(user_message) if redact_message else user_message
        if user_content:
            new_messages.append(
                {
                    "role": "user",
                    "source": "client",
                    "content": user_content,
                    "ts": ts,
                }
            )
        if bot_reply:
            new_messages.append(
                {
                    "role": "assistant",
                    "source": "bot",
                    "content": bot_reply,
                    "ts": ts,
                }
            )
        if not new_messages:
            return

        extra_fields: dict[str, Any] | None = None
        if activate_human_agent:
            extra_fields = {
                "humanAgentActive": True,
                "agentRequested": True,
                "humanAgentRequestedAt": ts,
            }

        try:
            await asyncio.to_thread(
                self._append_sync,
                session_id=session_id,
                auth_id=auth_id,
                ip_address=ip_address,
                new_messages=new_messages,
                extra_fields=extra_fields,
            )
            logger.info(
                "Conversation log write OK collection=%s doc=%s auth_id=%s msgs=%d humanAgentActive=%s",
                settings.firebase_conversations_collection,
                session_id,
                auth_id,
                len(new_messages),
                activate_human_agent,
            )
        except Exception as exc:  # never break the chat response over logging
            logger.warning("Conversation log write failed: %s", exc)


conversation_log_service = ConversationLogService()
