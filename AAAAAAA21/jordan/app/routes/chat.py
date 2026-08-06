# Live human support: short-circuit /chat and /chat/stream when handoff is active or triggered.
from __future__ import annotations

import json
import logging
import asyncio

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.config import settings
from app.services.chat_service import chat_service
from app.services.conversation_log import conversation_log_service
from app.services.conversation_service import conversation_service
from app.services.human_handoff import evaluate_handoff, handoff_reply
from app.services.order_lookup_flow import order_lookup_flow
from app.services.phi_service import phi_service
from app.services.firebase_connection import firebase_connection

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["chat"])


class HistoryMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    session_id: str = Field(default="anonymous")
    message: str = Field(min_length=1, max_length=4000)
    history: list[HistoryMessage] = Field(default_factory=list)
    lab_context: str | None = Field(default=None, max_length=12000)
    user_id: str | None = Field(default=None, max_length=256)
    auth_type: str = Field(default="anonymous", max_length=32)
    auth_verified: bool = Field(default=False)
    anon_id: str | None = Field(default=None, max_length=128)
    page_url: str | None = Field(default=None, max_length=2048)


class Recommendation(BaseModel):
    id: str | None = None
    type: str | None = None
    name: str | None = None
    status: str | None = None
    price_from: str | None = None
    url: str | None = None
    eligibility_url: str | None = None
    description: str | None = None
    tagline: str | None = None


AUTH_BLOCKED_REPLY = "Something went wrong. Please try to contact admin."


class ChatResponse(BaseModel):
    reply: str
    recommendations: list[Recommendation] = Field(default_factory=list)
    cta_url: str | None = None
    can_recommend: bool = False
    conversation_stage: str | None = None
    contains_phi: bool = False
    human_agent_active: bool = False
    human_cursor: int | None = None
    auth_blocked: bool = False


class HumanMessagesResponse(BaseModel):
    human_agent_active: bool = False
    cursor: int = 0
    messages: list[HistoryMessage] = Field(default_factory=list)


class OnboardingPriority(BaseModel):
    label: str
    message: str


class OnboardingResponse(BaseModel):
    greeting: str
    persona_title: str = ""
    priorities: list[OnboardingPriority] = Field(default_factory=list)
    min_user_messages_before_recommendations: int = 4
    reprompt_priorities_after_free_text: bool = True


@router.get("/health")
async def health() -> dict:
    return {
        "status": "ok",
        "service": "aryvv-chatbot",
        "phi_anonymization_enabled": phi_service.enabled,
        "firebase_enabled": firebase_connection.enabled,
        "firebase_available": firebase_connection.is_available if firebase_connection.enabled else False,
        "human_handoff_enabled": settings.human_handoff_enabled,
    }


@router.get("/onboarding", response_model=OnboardingResponse)
async def onboarding() -> OnboardingResponse:
    config = conversation_service.get_onboarding_config()
    return OnboardingResponse(**config)


def _client_ip(http_request: Request) -> str | None:
    forwarded = http_request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    real_ip = http_request.headers.get("x-real-ip")
    if real_ip:
        return real_ip.strip()
    return http_request.client.host if http_request.client else None


async def _prepare_request(request: ChatRequest):
    message = request.message.strip()
    history = [h.model_dump() for h in request.history]
    prepared = await phi_service.prepare_chat_inputs(
        message=message,
        history=history,
        lab_context=request.lab_context,
    )
    logger.info(
        "Chat request session=%s history_len=%d msg_len=%d contains_phi=%s phi_types=%s",
        request.session_id,
        len(history),
        len(message),
        prepared.contains_phi,
        prepared.entity_type_counts,
    )
    return prepared


def _identity_kwargs(request: ChatRequest, http_request: Request) -> dict:
    return {
        "session_id": request.session_id,
        "user_id": request.user_id,
        "auth_type": request.auth_type,
        "auth_verified": request.auth_verified,
        "anon_id": request.anon_id,
        "ip_address": _client_ip(http_request),
        "user_agent": http_request.headers.get("user-agent"),
        "page_url": request.page_url,
    }


def _handoff_payload(reply: str, *, human_cursor: int | None = None) -> dict:
    return {
        "reply": reply,
        "recommendations": [],
        "cta_url": None,
        "can_recommend": False,
        "conversation_stage": "human_handoff",
        "human_agent_active": True,
        "human_cursor": human_cursor,
        "auth_blocked": False,
    }


def _auth_blocked_payload() -> dict:
    return {
        "reply": AUTH_BLOCKED_REPLY,
        "recommendations": [],
        "cta_url": None,
        "can_recommend": False,
        "conversation_stage": "auth_blocked",
        "human_agent_active": False,
        "human_cursor": None,
        "auth_blocked": True,
    }


async def _maybe_auth_blocked(session_id: str) -> dict | None:
    """Return a blocked response if auth_status is blocked; else None."""
    if await conversation_log_service.is_auth_blocked(session_id):
        logger.info("Auth blocked session=%s", session_id)
        return _auth_blocked_payload()
    return None


async def _maybe_human_handoff(
    *,
    session_id: str,
    raw_message: str,
    raw_history: list[dict],
    identity: dict,
) -> dict | None:
    """Return a handoff response dict if session should divert; else None."""
    if not settings.human_handoff_enabled:
        return None

    already_active = await conversation_log_service.is_human_agent_active(session_id)
    if already_active:
        reply = handoff_reply()
        await conversation_log_service.log_turn(
            user_message=raw_message,
            bot_reply=reply,
            conversation_stage="human_handoff",
            **identity,
        )
        cursor = await conversation_log_service.get_human_cursor(session_id)
        return _handoff_payload(reply, human_cursor=cursor)

    decision = evaluate_handoff(raw_message, raw_history)
    if not decision.should_escalate:
        return None

    reply = handoff_reply()
    logger.info(
        "Human handoff escalate session=%s reason=%s score=%d hard=%s",
        session_id,
        decision.reason,
        decision.score,
        decision.hard,
    )
    await conversation_log_service.log_turn(
        user_message=raw_message,
        bot_reply=reply,
        conversation_stage="human_handoff",
        activate_human_agent=True,
        **identity,
    )
    cursor = await conversation_log_service.get_human_cursor(session_id)
    return _handoff_payload(reply, human_cursor=cursor)


@router.post("/chat/human/message", response_model=ChatResponse)
async def human_chat_message(
    request: ChatRequest,
    http_request: Request,
) -> ChatResponse:
    """Append a visitor message while a human agent owns the conversation."""
    raw_message = request.message.strip()
    identity = _identity_kwargs(request, http_request)

    blocked = await _maybe_auth_blocked(request.session_id)
    if blocked:
        return ChatResponse(**blocked, contains_phi=False)

    active = await conversation_log_service.is_human_agent_active(request.session_id)
    if not active:
        raise HTTPException(status_code=409, detail="Human agent is not active")

    await conversation_log_service.log_turn(
        user_message=raw_message,
        bot_reply="",
        conversation_stage="human_handoff",
        **identity,
    )
    cursor = await conversation_log_service.get_human_cursor(request.session_id)
    return ChatResponse(
        reply="",
        recommendations=[],
        cta_url=None,
        can_recommend=False,
        conversation_stage="human_handoff",
        contains_phi=False,
        human_agent_active=True,
        human_cursor=cursor,
        auth_blocked=False,
    )


@router.get("/chat/human/messages", response_model=HumanMessagesResponse)
async def human_chat_messages(
    session_id: str = Query(min_length=1, max_length=256),
    after_index: int = Query(default=0, ge=0),
) -> HumanMessagesResponse:
    """Fetch human/admin replies appended to the active handoff document."""
    payload = await conversation_log_service.get_human_agent_messages(
        session_id,
        after_index=after_index,
    )
    return HumanMessagesResponse(**payload)


@router.get("/chat/human/stream")
async def human_chat_stream(
    session_id: str = Query(min_length=1, max_length=256),
    after_index: int = Query(default=0, ge=0),
) -> StreamingResponse:
    """SSE stream that polls Firestore for real-time human/admin replies."""

    async def event_generator():
        cursor = after_index
        idle_ticks = 0
        try:
            while idle_ticks < 60:
                payload = await conversation_log_service.get_human_agent_messages(
                    session_id,
                    after_index=cursor,
                )
                cursor = int(payload.get("cursor") or cursor)
                messages = payload.get("messages") or []
                if messages:
                    idle_ticks = 0
                    for message in messages:
                        yield f"data: {json.dumps({'message': message, 'cursor': cursor})}\n\n"
                else:
                    idle_ticks += 1
                    yield f"data: {json.dumps({'heartbeat': True, 'cursor': cursor, 'human_agent_active': payload.get('human_agent_active', False)})}\n\n"
                if not payload.get("human_agent_active") and cursor > 0:
                    break
                await asyncio.sleep(2)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Human stream failed session=%s: %s", session_id, exc)
            yield f"data: {json.dumps({'error': 'Human support stream failed'})}\n\n"
        finally:
            yield f"data: {json.dumps({'done': True, 'cursor': cursor})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "X-Contains-PHI": "false",
        },
    )


@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest, http_request: Request) -> ChatResponse:
    raw_message = request.message.strip()
    raw_history = [h.model_dump() for h in request.history]
    identity = _identity_kwargs(request, http_request)

    blocked = await _maybe_auth_blocked(request.session_id)
    if blocked:
        return ChatResponse(**blocked, contains_phi=False)

    handoff = await _maybe_human_handoff(
        session_id=request.session_id,
        raw_message=raw_message,
        raw_history=raw_history,
        identity=identity,
    )
    if handoff:
        return ChatResponse(**handoff, contains_phi=False)

    order_reply = await order_lookup_flow.try_handle(raw_message, raw_history)
    if order_reply:
        await conversation_log_service.log_turn(
            user_message=raw_message,
            bot_reply=order_reply.get("reply") or "",
            conversation_stage=order_reply.get("conversation_stage"),
            redact_message=True,
            **identity,
        )
        return ChatResponse(**order_reply, contains_phi=False)

    prepared = await _prepare_request(request)

    try:
        result = await chat_service.chat(
            message=prepared.message,
            history=prepared.history,
            lab_context=prepared.lab_context,
        )

        can_recommend = result.get("can_recommend", False)
        if not can_recommend:
            result["recommendations"] = []
            result["cta_url"] = None

        logger.info(
            "Chat success session=%s stage=%s can_recommend=%s reply_len=%d",
            request.session_id,
            result.get("conversation_stage"),
            can_recommend,
            len(result.get("reply") or ""),
        )

        await conversation_log_service.log_turn(
            user_message=prepared.message,
            bot_reply=result.get("reply") or "",
            conversation_stage=result.get("conversation_stage"),
            contains_phi=prepared.contains_phi,
            **identity,
        )

        return ChatResponse(**result, contains_phi=prepared.contains_phi)

    except ValueError as e:
        logger.warning("Chat unavailable session=%s: %s", request.session_id, e)
        raise HTTPException(status_code=503, detail=str(e)) from e

    except Exception as e:
        logger.exception("Chat failed session=%s", request.session_id)
        raise HTTPException(status_code=500, detail=f"Chat error: {e}") from e


@router.post("/chat/stream")
async def chat_stream(request: ChatRequest, http_request: Request) -> StreamingResponse:
    raw_message = request.message.strip()
    raw_history = [h.model_dump() for h in request.history]
    identity = _identity_kwargs(request, http_request)

    blocked = await _maybe_auth_blocked(request.session_id)
    if blocked:
        async def blocked_event_generator():
            yield f"data: {json.dumps({'done': True, **blocked})}\n\n"

        return StreamingResponse(
            blocked_event_generator(),
            media_type="text/event-stream",
            headers={"X-Contains-PHI": "false"},
        )

    handoff = await _maybe_human_handoff(
        session_id=request.session_id,
        raw_message=raw_message,
        raw_history=raw_history,
        identity=identity,
    )
    if handoff:
        async def handoff_event_generator():
            reply = handoff["reply"]
            for i in range(0, len(reply), 16):
                yield f"data: {json.dumps({'token': reply[i : i + 16]})}\n\n"
            done_payload = {
                "done": True,
                **handoff,
            }
            yield f"data: {json.dumps(done_payload)}\n\n"

        return StreamingResponse(
            handoff_event_generator(),
            media_type="text/event-stream",
            headers={"X-Contains-PHI": "false"},
        )

    order_reply = await order_lookup_flow.try_handle(raw_message, raw_history)
    if order_reply:
        async def order_event_generator():
            reply = order_reply.get("reply") or ""
            for i in range(0, len(reply), 16):
                yield f"data: {json.dumps({'token': reply[i : i + 16]})}\n\n"
            done_payload = {
                "done": True,
                "reply": reply,
                "recommendations": [],
                "cta_url": None,
                "can_recommend": False,
                "conversation_stage": order_reply.get("conversation_stage"),
                "human_agent_active": False,
            }
            yield f"data: {json.dumps(done_payload)}\n\n"
            await conversation_log_service.log_turn(
                user_message=raw_message,
                bot_reply=reply,
                conversation_stage=order_reply.get("conversation_stage"),
                redact_message=True,
                **identity,
            )

        return StreamingResponse(
            order_event_generator(),
            media_type="text/event-stream",
            headers={"X-Contains-PHI": "false"},
        )

    prepared = await _prepare_request(request)
    contains_phi = prepared.contains_phi

    async def event_generator():
        final_reply = ""
        final_stage = None
        try:
            async for chunk in chat_service.chat_stream(
                message=prepared.message,
                history=prepared.history,
                lab_context=prepared.lab_context,
            ):
                yield chunk
                if chunk.startswith("data: "):
                    try:
                        payload = json.loads(chunk[6:].strip())
                    except (json.JSONDecodeError, ValueError):
                        payload = None
                    if isinstance(payload, dict) and payload.get("done"):
                        final_reply = payload.get("reply") or ""
                        final_stage = payload.get("conversation_stage")
        except ValueError as e:
            logger.warning("Chat stream unavailable session=%s: %s", request.session_id, e)
            yield f"data: {json.dumps({'error': str(e)})}\n\n"
        except Exception as e:
            logger.exception("Chat stream failed session=%s", request.session_id)
            yield f"data: {json.dumps({'error': f'Chat error: {e}'})}\n\n"
        else:
            if final_reply:
                await conversation_log_service.log_turn(
                    user_message=prepared.message,
                    bot_reply=final_reply,
                    conversation_stage=final_stage,
                    contains_phi=contains_phi,
                    **identity,
                )

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "X-Contains-PHI": "true" if contains_phi else "false",
        },
    )
