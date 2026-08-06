"""
backend_server.py — Unified FastAPI backend for the Eximple voice agent.

Serves:
  - Shared internal endpoints (/api/internal/*)
  - Call dispatch (/api/dispatch-call)
  - System health check (/api/system-check — SSE)

Runs on port 7860 (HF Spaces default) or 8001 locally.
"""

import os
import math
import json
import random
import logging
import asyncio
from datetime import datetime, timedelta

import pytz
from dotenv import load_dotenv
from fastapi import FastAPI, BackgroundTasks, Request
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware

# Pre-load all shared modules at startup for speed
import db
import notify
import calendar_tools

# ── GCP Credentials Injection (for Vertex AI on HF Spaces) ───────────────────
# On HF Spaces, the GCP JSON key is stored as a Secret (env var).
# We write it to a temp file so Google's SDK can authenticate.
_gcp_creds = os.environ.get("GCP_CREDENTIALS_JSON")
if _gcp_creds:
    _gcp_path = "/tmp/gcp.json"
    with open(_gcp_path, "w") as f:
        f.write(_gcp_creds)
    os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = _gcp_path
    logging.getLogger("backend-server").info(f"[GCP] Credentials written to {_gcp_path}")

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("backend-server")

# Write python logs to shared /tmp/combined.log for live-streaming log console
try:
    _log_format = logging.Formatter('%(asctime)s %(levelname)s %(name)s: %(message)s', '%H:%M:%S')
    _file_handler = logging.FileHandler("/tmp/combined.log", encoding="utf-8")
    _file_handler.setFormatter(_log_format)
    logging.getLogger().addHandler(_file_handler)
    logger.info("[LOGGING] Configured shared log file: /tmp/combined.log")
except Exception as _le:
    logger.warning(f"[LOGGING] Failed to configure file handler: {_le}")

_exchange_rate_cache = {
    "rate": 94.5,
    "last_fetched": 0.0
}

async def get_usd_inr_rate() -> float:
    import time
    import httpx
    now = time.time()
    # Cache for 12 hours (43200 seconds)
    if now - _exchange_rate_cache["last_fetched"] < 43200:
        return _exchange_rate_cache["rate"]
    
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            res = await client.get("https://api.exchangerate-api.com/v4/latest/USD")
            if res.status_code == 200:
                data = res.json()
                rate = data.get("rates", {}).get("INR")
                if rate:
                    _exchange_rate_cache["rate"] = float(rate)
                    _exchange_rate_cache["last_fetched"] = now
                    logger.info(f"[EXCHANGE-RATE] Successfully fetched dynamic USD to INR exchange rate: {rate}")
                    return float(rate)
    except Exception as e:
        logger.error(f"[EXCHANGE-RATE] Failed to fetch dynamic exchange rate: {e}")
    
    logger.warning(f"[EXCHANGE-RATE] Using fallback exchange rate of 94.5")
    return 94.5

app = FastAPI(title="Voice Agent Backend")

# CORS — allow frontend on Vercel
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)





# ══════════════════════════════════════════════════════════════════════════════
# CALL DISPATCH — Frontend triggers outbound calls
# ══════════════════════════════════════════════════════════════════════════════


@app.post("/api/dispatch-call")
async def dispatch_call(request: Request):
    """Create a LiveKit room and dispatch the requested agent to call a phone number."""
    data = await request.json()
    agent_type = data.get("agent_type", "")  # "real-estate-agent" or "doctor-nehra"
    phone_number = data.get("phone_number", "")

    if not agent_type or not phone_number:
        return JSONResponse(status_code=400, content={"error": "agent_type and phone_number required"})
    if not phone_number.startswith("+"):
        return JSONResponse(status_code=400, content={"error": "Phone number must start with +"})

    url = os.getenv("LIVEKIT_URL")
    api_key = os.getenv("LIVEKIT_API_KEY")
    api_secret = os.getenv("LIVEKIT_API_SECRET")

    if not (url and api_key and api_secret):
        return JSONResponse(status_code=500, content={"error": "LiveKit credentials not configured"})

    try:
        from livekit import api as lk_api
        lk = lk_api.LiveKitAPI(url=url, api_key=api_key, api_secret=api_secret)

        lk_agent_name = agent_type
        if agent_type == "eximple":
            lk_agent_name = "eximple-agent"
        elif agent_type and not agent_type.endswith("-agent"):
            lk_agent_name = f"{agent_type}-agent"

        room_name = f"call-{agent_type}-{phone_number.replace('+', '')}-{random.randint(1000, 9999)}"
        dispatch_request = lk_api.CreateAgentDispatchRequest(
            agent_name=lk_agent_name,
            room=room_name,
            metadata=json.dumps({"phone_number": phone_number}),
        )
        dispatch = await lk.agent_dispatch.create_dispatch(dispatch_request)
        await lk.aclose()

        logger.info(f"[DISPATCH] {agent_type} (using worker {lk_agent_name}) → {phone_number} in room {room_name}")

        # Insert initial call log record immediately so we track dispatch even if agent crashes
        try:
            import pytz
            ist = pytz.timezone("Asia/Kolkata")
            call_dt = datetime.now(ist)
            db.save_eximple_call(
                phone=phone_number,
                duration=0,
                transcript="[OUTBOUND CALL DISPATCHED - WAITING FOR CONNECTION]",
                summary="Call dispatched, connection pending.",
                call_date=call_dt.date().isoformat(),
                call_hour=call_dt.hour,
                call_day_of_week=call_dt.strftime("%A"),
                room_name=room_name
            )
            logger.info(f"[DISPATCH] Created initial call log record for {phone_number} in room {room_name}")
        except Exception as db_err:
            logger.error(f"[DISPATCH] Failed to write initial call log to Supabase: {db_err}")

        return {"success": True, "room": room_name, "dispatch_id": dispatch.id}
    except Exception as e:
        logger.error(f"[DISPATCH] Failed: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


# ══════════════════════════════════════════════════════════════════════════════
# INTERNAL ENDPOINTS — Shared by both agents
# ══════════════════════════════════════════════════════════════════════════════


@app.post("/api/internal/call-completed", status_code=202)
async def internal_call_completed(request: Request, background_tasks: BackgroundTasks):
    data = await request.json()
    logger.info(f"[CALL-COMPLETED] Processing for {data.get('phone')} (agent: {data.get('agent_type')})")
    background_tasks.add_task(_process_call_completed, data)
    return {"accepted": True}


async def _process_call_completed(data: dict):
    """Post-call pipeline: Azure LLM transcript analysis → booking → notifications → DB save."""
    phone = data.get("phone", "unknown")
    caller_name = data.get("caller_name", "")
    duration = data.get("duration", 0)
    transcript = data.get("transcript", "")
    agent_type = data.get("agent_type", "real_estate")
    booking_intent = data.get("booking_intent")  # may come from normal mode
    interrupt_count = data.get("interrupt_count", 0)
    tts_voice = data.get("tts_voice", "")

    # Agent-specific fields
    property_preferences = data.get("property_preferences", "")
    dental_concern = data.get("dental_concern", "")
    inquiry_data = data.get("inquiry_data", {})  # Eximple: tool-captured fields

    # ══════════════════════════════════════════════════════════════════════
    # EXIMPLE AGENT — Dual-source extraction + unification
    # ══════════════════════════════════════════════════════════════════════
    if agent_type == "eximple":
        await _process_eximple_call(data, phone, caller_name, duration, transcript,
                                    interrupt_count, tts_voice, inquiry_data)
        return

    # ── Azure GPT-4o-mini: Extract booking + sentiment from transcript ────
    sentiment = "unknown"
    extracted_booking = None
    extracted_summary = ""

    if transcript and transcript != "unavailable" and not booking_intent:
        try:
            import openai as _oai

            _azure_endpoint = os.environ.get("AZURE_OPENAI_ENDPOINT", "")
            _azure_key = os.environ.get("AZURE_OPENAI_API_KEY", "")
            _azure_deployment = os.environ.get("AZURE_OPENAI_DEPLOYMENT", "gpt-4o-mini")
            _azure_version = os.environ.get("AZURE_OPENAI_API_VERSION", "2024-10-01-preview")

            if _azure_endpoint and _azure_key:
                _client = _oai.AsyncAzureOpenAI(
                    azure_endpoint=_azure_endpoint,
                    api_key=_azure_key,
                    api_version=_azure_version,
                )
                model_name = _azure_deployment
            else:
                # Fallback to regular OpenAI if Azure not configured
                _client = _oai.AsyncOpenAI(api_key=os.environ.get("OPENAI_API_KEY", ""))
                model_name = "gpt-4o-mini"

            if agent_type == "doctor":
                extraction_prompt = (
                    "Analyze this dental clinic call transcript. Return ONLY valid JSON:\n"
                    "{\n"
                    '  "sentiment": "positive" | "neutral" | "negative" | "frustrated",\n'
                    '  "summary": "one-line summary of the call",\n'
                    '  "booking": null or {\n'
                    '    "patient_name": "...",\n'
                    '    "phone": "...",\n'
                    '    "start_time": "ISO 8601 datetime with +05:30 timezone e.g. 2026-05-26T09:00:00+05:30",\n'
                    '    "dental_concern": "...",\n'
                    '    "notes": "any extra notes"\n'
                    "  }\n"
                    "}\n\n"
                    "RULES:\n"
                    "- Only set booking if the patient CONFIRMED an appointment (said yes to a specific time).\n"
                    "- If they just asked about availability but didn't confirm, set booking to null.\n"
                    f"- The caller's phone number is: {phone}\n"
                    f"- Today's date is: {datetime.now(pytz.timezone('Asia/Kolkata')).strftime('%Y-%m-%d')}\n\n"
                    f"TRANSCRIPT:\n{transcript[:2000]}"
                )
            else:
                extraction_prompt = (
                    "Analyze this real estate call transcript. Return ONLY valid JSON:\n"
                    "{\n"
                    '  "sentiment": "positive" | "neutral" | "negative" | "frustrated",\n'
                    '  "summary": "one-line summary of the call",\n'
                    '  "site_visit": null or {\n'
                    '    "visitor_name": "...",\n'
                    '    "phone": "...",\n'
                    '    "visit_time": "ISO 8601 datetime with +05:30 timezone",\n'
                    '    "property_preferences": "...",\n'
                    '    "notes": "any extra notes"\n'
                    "  }\n"
                    "}\n\n"
                    "RULES:\n"
                    "- Only set site_visit if the caller CONFIRMED a visit.\n"
                    f"- The caller's phone number is: {phone}\n"
                    f"- Today's date is: {datetime.now(pytz.timezone('Asia/Kolkata')).strftime('%Y-%m-%d')}\n\n"
                    f"TRANSCRIPT:\n{transcript[:2000]}"
                )

            resp = await _client.chat.completions.create(
                model=model_name,
                max_tokens=300,
                temperature=0,
                response_format={"type": "json_object"},
                messages=[{"role": "user", "content": extraction_prompt}],
            )

            raw_json = resp.choices[0].message.content.strip()
            logger.info(f"[POST-CALL] Azure LLM extraction: {raw_json[:500]}")

            extracted = json.loads(raw_json)
            sentiment = extracted.get("sentiment", "unknown")
            extracted_summary = extracted.get("summary", "")

            if agent_type == "doctor" and extracted.get("booking"):
                extracted_booking = extracted["booking"]
                caller_name = extracted_booking.get("patient_name", caller_name)
                dental_concern = extracted_booking.get("dental_concern", dental_concern)
                logger.info(f"[POST-CALL] Booking extracted: {extracted_booking}")
            elif agent_type != "doctor" and extracted.get("site_visit"):
                extracted_booking = extracted["site_visit"]
                caller_name = extracted_booking.get("visitor_name", caller_name)
                property_preferences = extracted_booking.get("property_preferences", property_preferences)
                logger.info(f"[POST-CALL] Site visit extracted: {extracted_booking}")

        except json.JSONDecodeError as e:
            logger.warning(f"[POST-CALL] JSON parse failed: {e}")
        except Exception as e:
            logger.warning(f"[POST-CALL] Azure extraction failed: {e}")

    elif transcript and transcript != "unavailable" and booking_intent:
        # Normal mode — booking already done by tools, just do sentiment
        try:
            import openai as _oai
            _azure_endpoint = os.environ.get("AZURE_OPENAI_ENDPOINT", "")
            _azure_key = os.environ.get("AZURE_OPENAI_API_KEY", "")
            if _azure_endpoint and _azure_key:
                _client = _oai.AsyncAzureOpenAI(
                    azure_endpoint=_azure_endpoint,
                    api_key=_azure_key,
                    api_version=os.environ.get("AZURE_OPENAI_API_VERSION", "2024-10-01-preview"),
                )
                model_name = os.environ.get("AZURE_OPENAI_DEPLOYMENT", "gpt-4o-mini")
            else:
                _client = _oai.AsyncOpenAI(api_key=os.environ.get("OPENAI_API_KEY", ""))
                model_name = "gpt-4o-mini"
            resp = await _client.chat.completions.create(
                model=model_name, max_tokens=5,
                messages=[{"role": "user", "content": f"Classify this call as one word: positive, neutral, negative, or frustrated.\n\n{transcript[:800]}"}],
            )
            sentiment = resp.choices[0].message.content.strip().lower()
        except Exception as e:
            logger.warning(f"[SENTIMENT] Failed: {e}")

    # ── Execute Cal.com booking if extracted from transcript ───────────────
    if extracted_booking and not booking_intent:
        if agent_type == "doctor":
            start_time = extracted_booking.get("start_time", "")
            if start_time:
                logger.info(f"[POST-CALL] Booking via Cal.com: {caller_name} at {start_time}")
                # Use doctor Cal.com creds
                _orig_key = os.environ.get("CAL_API_KEY", "")
                _orig_eid = os.environ.get("CAL_EVENT_TYPE_ID", "")
                os.environ["CAL_API_KEY"] = os.environ.get("DOC_CAL_API_KEY", _orig_key)
                os.environ["CAL_EVENT_TYPE_ID"] = os.environ.get("DOC_CAL_EVENT_TYPE_ID", _orig_eid)
                try:
                    result = await calendar_tools.async_create_booking(
                        start_time=start_time,
                        caller_name=caller_name,
                        caller_phone=phone,
                        notes=f"Dental concern: {dental_concern}. {extracted_booking.get('notes', '')}",
                    )
                    if result.get("success"):
                        booking_intent = {
                            "start_time": start_time,
                            "caller_name": caller_name,
                            "caller_phone": phone,
                            "booking_id": result.get("booking_id", ""),
                        }
                        logger.info(f"[POST-CALL] ✅ Cal.com booking confirmed: {result.get('booking_id')}")
                        # Send WhatsApp confirmation
                        notify.notify_appointment_confirmed(
                            caller_name=caller_name, caller_phone=phone,
                            appointment_time=start_time,
                            dental_concern=dental_concern,
                            booking_id=result.get("booking_id", ""),
                        )
                    else:
                        logger.error(f"[POST-CALL] ❌ Cal.com booking failed: {result.get('message')}")
                        # Notify about failed booking
                        notify.notify_doctor_call_no_booking(
                            caller_name=caller_name, caller_phone=phone,
                            call_summary=f"Booking attempted but failed: {result.get('message')}. Time: {start_time}",
                            duration_seconds=duration,
                        )
                finally:
                    os.environ["CAL_API_KEY"] = _orig_key
                    os.environ["CAL_EVENT_TYPE_ID"] = _orig_eid
            else:
                logger.warning("[POST-CALL] Booking extracted but no start_time found")

    # ── Cost estimation ───────────────────────────────────────────────────
    def estimate_cost(dur: int, chars: int) -> float:
        return round(
            (dur / 60) * 0.002 + (dur / 60) * 0.006
            + (chars / 1000) * 0.003 + (chars / 4000) * 0.0001, 5
        )

    estimated_cost = estimate_cost(duration, len(transcript))

    # ── Timestamps ────────────────────────────────────────────────────────
    ist = pytz.timezone("Asia/Kolkata")
    call_dt = datetime.now(ist)

    # ── Booking status + notifications ────────────────────────────────────
    was_booked = bool(booking_intent)

    if not was_booked:
        if agent_type == "doctor":
            notify.notify_doctor_call_no_booking(
                caller_name=caller_name, caller_phone=phone,
                call_summary=extracted_summary or "Patient did not book during this call.",
                duration_seconds=duration,
            )
        else:
            notify.notify_call_no_booking(
                caller_name=caller_name, caller_phone=phone,
                call_summary=extracted_summary or "Caller did not schedule during this call.",
                tts_voice=tts_voice, duration_seconds=duration,
            )

    # ── n8n webhook ───────────────────────────────────────────────────────
    _n8n_url = os.getenv("N8N_WEBHOOK_URL")
    if _n8n_url:
        try:
            import httpx
            async with httpx.AsyncClient(timeout=5.0) as client:
                await client.post(_n8n_url, json={
                    "event": "call_completed", "agent_type": agent_type,
                    "phone": phone, "caller_name": caller_name,
                    "duration": duration, "booked": was_booked,
                    "sentiment": sentiment, "interrupt_count": interrupt_count,
                })
        except Exception as e:
            logger.warning(f"[N8N] Webhook failed: {e}")

    # ── Save to Supabase (agent-specific table) ──────────────────────────
    if agent_type == "doctor":
        db.save_doctor_call(
            phone=phone, duration=duration, transcript=transcript,
            summary=extracted_summary or (f"Booking: {booking_intent}" if was_booked else "No appointment"),
            caller_name=caller_name, sentiment=sentiment,
            estimated_cost_usd=estimated_cost,
            call_date=call_dt.date().isoformat(),
            call_hour=call_dt.hour,
            call_day_of_week=call_dt.strftime("%A"),
            was_booked=was_booked, interrupt_count=interrupt_count,
            dental_concern=dental_concern,
            appointment_time=booking_intent.get("start_time") if booking_intent else "",
            booking_id=booking_intent.get("booking_id", "") if booking_intent else "",
        )
    else:
        db.save_real_estate_call(
            phone=phone, duration=duration, transcript=transcript,
            summary=extracted_summary or (f"Site visit: {booking_intent}" if was_booked else "No booking"),
            caller_name=caller_name, sentiment=sentiment,
            estimated_cost_usd=estimated_cost,
            call_date=call_dt.date().isoformat(),
            call_hour=call_dt.hour,
            call_day_of_week=call_dt.strftime("%A"),
            was_booked=was_booked, interrupt_count=interrupt_count,
            property_preferences=property_preferences,
            site_visit_time=booking_intent.get("visit_time") if booking_intent else "",
        )


async def _send_inquiry_to_bcp(
    phone: str,
    caller_name: str,
    unified_inquiry: dict,
    quantity: float | None,
    shipment_value: float | None,
    dispatch_date: str | None,
    services: list | None,
    license_details: list | None,
    fcl_details: list | None,
    cargo_weight_kg: float | None,
    cargo_volume_cbm: float | None,
    cargo_length_cm: float | None,
    cargo_width_cm: float | None,
    cargo_height_cm: float | None
) -> dict:
    """Send extracted eximple inquiry details to BCP WhatsApp-Agent API with HMAC-SHA256 signature."""
    bcp_url = os.getenv("BCP_API_URL", "http://localhost:3000").rstrip("/")
    webhook_key_id = os.getenv("WEBHOOK_KEY_ID", "PROD")
    webhook_secret = os.getenv("WEBHOOK_SECRET", "")

    if not webhook_secret:
        logger.warning("[BCP-API] WEBHOOK_SECRET is not configured. Request will likely fail BCP signature check.")

    containers = None
    lcl_details = None

    container_type = (unified_inquiry.get("container_type") or "").upper()
    if container_type == "FCL" and fcl_details:
        containers = []
        for detail in fcl_details:
            if isinstance(detail, dict) and "container_size" in detail and "quantity" in detail:
                containers.append({
                    "type": str(detail["container_size"]),
                    "qty": int(detail["quantity"])
                })
    elif container_type == "LCL":
        dims = None
        if cargo_length_cm or cargo_width_cm or cargo_height_cm:
            l = cargo_length_cm or 0
            w = cargo_width_cm or 0
            h = cargo_height_cm or 0
            dims = f"{l}x{w}x{h}"

        lcl_details = {
            "weight": str(cargo_weight_kg) if cargo_weight_kg is not None else None,
            "volume": str(cargo_volume_cbm) if cargo_volume_cbm is not None else None,
            "dimensions": dims
        }

    incoterm = unified_inquiry.get("incoterm")
    if incoterm:
        incoterm = incoterm.upper().strip()
        if incoterm not in ["EXW", "FCA", "FAS", "FOB", "CFR", "CIF", "CPT", "CIP", "DAP", "DPU", "DDP"]:
            incoterm = None

    payload = {
        "phoneNumber": phone,
        "sourceAddress": phone,
        "sourceChannel": "call",
        "name": caller_name or "New Lead",
        "companyName": unified_inquiry.get("company_name"),
        "emailFrom": unified_inquiry.get("email"),
        "importExport": unified_inquiry.get("trade_direction"),
        "goodsAddress": unified_inquiry.get("pickup_address"),
        "dropoffAddress": unified_inquiry.get("drop_off_address"),
        "portOfLoading": unified_inquiry.get("port_of_loading"),
        "portOfDestination": unified_inquiry.get("port_of_destination"),
        "descriptionOfGoods": unified_inquiry.get("goods_description"),
        "cargoDescription": unified_inquiry.get("goods_description"),
        "quantity": quantity,
        "shipmentValue": shipment_value,
        "remarks": unified_inquiry.get("remarks"),
        "incoTerms": incoterm,
        "tradeDirection": unified_inquiry.get("trade_direction"),
        "dateOfDispatch": dispatch_date,
    }

    if containers:
        payload["containers"] = containers
    if lcl_details:
        payload["lclDetails"] = lcl_details
    if license_details:
        payload["licenses"] = [
            {"type": l.get("type", "License"), "name": l.get("name", "")} for l in license_details if isinstance(l, dict)
        ]
    if services:
        payload["services"] = services

    payload = {k: v for k, v in payload.items() if v is not None}

    import hmac
    import hashlib
    import base64
    import time
    import httpx

    timestamp = str(int(time.time()))
    raw_body = json.dumps(payload)
    signed_payload = f"v1.{timestamp}.{raw_body}"
    
    signature = "v1=" + base64.b64encode(
        hmac.new(webhook_secret.encode("utf-8"), signed_payload.encode("utf-8"), hashlib.sha256).digest()
    ).decode("utf-8")

    headers = {
        "x-webhook-signature": signature,
        "x-webhook-timestamp": timestamp,
        "x-webhook-key-id": webhook_key_id,
        "Content-Type": "application/json"
    }

    url = f"{bcp_url}/whatsapp-agent/inquiries"
    logger.info(f"[BCP-API] Posting new inquiry for {phone} to {url} with key-id {webhook_key_id}")
    
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(url, json=payload, headers=headers)
            logger.info(f"[BCP-API] Response: {resp.status_code} - {resp.text[:500]}")
            if resp.status_code in [200, 201]:
                return {"success": True, "data": resp.json()}
            else:
                return {"success": False, "status_code": resp.status_code, "message": resp.text}
    except Exception as e:
        logger.error(f"[BCP-API] Request failed: {e}")
        return {"success": False, "message": str(e)}


async def _process_eximple_call(data: dict, phone: str, caller_name: str, duration: int,
                                transcript: str, interrupt_count: int, tts_voice: str,
                                tool_inquiry_data: dict):
    """Eximple post-call pipeline: GPT dual-source extraction → validation → DB → Telegram."""
    room_name = data.get("room_name", "")
    logger.info(f"[EXIMPLE] Processing inquiry for {phone} in room {room_name}. Tool-captured fields: {list(tool_inquiry_data.keys())}")

    sentiment = "unknown"
    extracted_summary = ""
    unified_inquiry = {}
    missing_fields = []
    conflicts = []
    inquiry_complete = False

    # ── GPT-4o-mini: Dual-source extraction + unification ─────────────────
    if transcript and transcript != "unavailable":
        try:
            import openai as _oai

            _azure_endpoint = os.environ.get("AZURE_OPENAI_ENDPOINT", "")
            _azure_key = os.environ.get("AZURE_OPENAI_API_KEY", "")
            _azure_deployment = os.environ.get("AZURE_OPENAI_DEPLOYMENT", "gpt-4o-mini")
            _azure_version = os.environ.get("AZURE_OPENAI_API_VERSION", "2024-10-01-preview")

            if _azure_endpoint and _azure_key:
                _client = _oai.AsyncAzureOpenAI(
                    azure_endpoint=_azure_endpoint,
                    api_key=_azure_key,
                    api_version=_azure_version,
                )
                model_name = _azure_deployment
            else:
                _client = _oai.AsyncOpenAI(api_key=os.environ.get("OPENAI_API_KEY", ""))
                model_name = "gpt-4o-mini"

            extraction_prompt = (
                "Please act as a data extraction assistant for shipment information. "
                "Please extract values accurately and only use information explicitly mentioned in the text. "
                "If a field's value is unclear or not mentioned, set it to null.\n\n"
                "Important reading instruction:\n"
                "Please read the transcript sequentially. Callers may correct themselves during the conversation. "
                "If a field is mentioned multiple times, use the most recent confirmed value. For example, if the caller initially says 'CIF' but later corrects it to 'CNF', use 'CNF'.\n\n"
                "The voice agent captured the following initial fields (Source A):\n"
                f"{json.dumps(tool_inquiry_data, indent=2)}\n\n"
                "Please extract all inquiry fields from the call transcript below (Source B).\n"
                "Compare Source A and Source B. If there are differences, rely on the transcript as it provides more context.\n\n"
                "Please return the output as valid JSON matching this structure:\n"
                "{\n"
                '  "sentiment": "positive" | "neutral" | "negative" | "frustrated",\n'
                '  "summary": "Detailed multi-sentence summary of the call explaining the client\'s needs, the goods being traded, shipping routes, and any other important context. A sales person should be able to read this and understand the full scope of the inquiry.",\n'
                '  "inquiry_complete": true | false,\n'
                '  "inquiry": {\n'
                '    "phone": "..." or null,\n'
                '    "email": "..." or null,\n'
                '    "company_name": "..." or null,\n'
                '    "services": ["Freight Forwarding", ...] or null,\n'
                '    "license_details": [{"type":"...", "name":"..."}] or null,\n'
                '    "trade_direction": "export" | "import" or null,\n'
                '    "port_of_loading": "..." or null,\n'
                '    "port_of_destination": "..." or null,\n'
                '    "pickup_address": "..." or null,\n'
                '    "drop_off_address": "..." or null,\n'
                '    "goods_description": "..." or null,\n'
                '    "quantity": number or null,\n'
                '    "quantity_unit": "..." or null,\n'
                '    "shipment_value": number or null,\n'
                '    "shipment_currency": "..." or null,\n'
                '    "incoterm": "FOB"|"CIF"|"CNF"|"CFR"|"EXW"|"DAP"|"FCA"|"DDP"|"CPT"|"CIP"|"DPU"|"FAS" or null,\n'
                '    "dispatch_date": "YYYY-MM-DD" or null,\n'
                '    "container_type": "FCL" | "LCL" or null,\n'
                '    "fcl_container_details": [{"container_size":"20ft","quantity":1}] or null,\n'
                '    "cargo_weight_kg": number or null,\n'
                '    "cargo_length_cm": number or null,\n'
                '    "cargo_width_cm": number or null,\n'
                '    "cargo_height_cm": number or null,\n'
                '    "cargo_volume_cbm": number or null,\n'
                '    "remarks": "..." or null,\n'
                '    "compliance_status": "cleared" | "restricted_item_flagged" | "permits_claimed" | "rejected_no_permits" | "rejected_illegal" or null\n'
                '  },\n'
                '  "missing_mandatory_fields": ["field1", ...],\n'
                '  "conflicts": [{"field":"...","tool_value":"...","transcript_value":"...","used":"..."}]\n'
                "}\n\n"
                "Required fields: company_name, services, trade_direction, port_of_loading, "
                "port_of_destination, goods_description, quantity, quantity_unit, incoterm, "
                "dispatch_date, container_type\n"
                "If container_type=FCL: fcl_container_details is required\n"
                "If container_type=LCL: cargo_weight_kg + at least one dimension field is required\n\n"
                f"The caller's phone number is: {phone}\n"
                f"Today's date is: {datetime.now(pytz.timezone('Asia/Kolkata')).strftime('%Y-%m-%d')}\n\n"
                f"TRANSCRIPT:\n{transcript[:3000]}"
            )

            resp = await _client.chat.completions.create(
                model=model_name,
                max_tokens=800,
                temperature=0,
                response_format={"type": "json_object"},
                messages=[{"role": "user", "content": extraction_prompt}],
            )

            raw_json = resp.choices[0].message.content.strip()
            logger.info(f"[EXIMPLE] GPT extraction: {raw_json[:800]}")

            extracted = json.loads(raw_json)
            sentiment = extracted.get("sentiment", "unknown")
            extracted_summary = extracted.get("summary", "")
            inquiry_complete = extracted.get("inquiry_complete", False)
            unified_inquiry = extracted.get("inquiry", {})
            missing_fields = extracted.get("missing_mandatory_fields", [])
            conflicts = extracted.get("conflicts", [])

            if conflicts:
                logger.info(f"[EXIMPLE] Conflicts detected: {conflicts}")

            # Update caller_name from extraction if available
            if unified_inquiry.get("company_name"):
                caller_name = unified_inquiry["company_name"]

        except json.JSONDecodeError as e:
            logger.warning(f"[EXIMPLE] JSON parse failed: {e}")
        except Exception as e:
            logger.warning(f"[EXIMPLE] GPT extraction failed: {e}")

    # If GPT extraction failed entirely, fall back to tool-captured data
    if not unified_inquiry and tool_inquiry_data:
        logger.info("[EXIMPLE] GPT extraction failed — using tool-captured data as fallback")
        unified_inquiry = tool_inquiry_data.copy()

    # ── Python-side validation ────────────────────────────────────────────
    def _safe_float(val):
        if val is None:
            return None
        try:
            return float(val)
        except (ValueError, TypeError):
            return None

    def _safe_date(val):
        if not val:
            return None
        try:
            datetime.strptime(str(val), "%Y-%m-%d")
            return str(val)
        except ValueError:
            return None

    # Sanitize numeric fields
    quantity = _safe_float(unified_inquiry.get("quantity"))
    shipment_value = _safe_float(unified_inquiry.get("shipment_value"))
    cargo_weight_kg = _safe_float(unified_inquiry.get("cargo_weight_kg"))
    cargo_length_cm = _safe_float(unified_inquiry.get("cargo_length_cm"))
    cargo_width_cm = _safe_float(unified_inquiry.get("cargo_width_cm"))
    cargo_height_cm = _safe_float(unified_inquiry.get("cargo_height_cm"))
    cargo_volume_cbm = _safe_float(unified_inquiry.get("cargo_volume_cbm"))
    dispatch_date = _safe_date(unified_inquiry.get("dispatch_date"))

    # Normalize services to list
    services = unified_inquiry.get("services")
    if isinstance(services, str):
        services = [s.strip() for s in services.split(",") if s.strip()]
    elif not isinstance(services, list):
        services = None

    # Normalize license_details
    license_details = unified_inquiry.get("license_details")
    if isinstance(license_details, str):
        license_details = [{"type": "License", "name": license_details}]

    # Normalize fcl_container_details
    fcl_details = unified_inquiry.get("fcl_container_details")
    if isinstance(fcl_details, str):
        try:
            fcl_details = json.loads(fcl_details)
        except Exception:
            fcl_details = None

    # ── Cost & Token tracking ─────────────────────────────────────────────
    input_text_tokens = data.get("input_text_tokens", 0)
    input_audio_tokens = data.get("input_audio_tokens", 0)
    output_text_tokens = data.get("output_text_tokens", 0)
    output_audio_tokens = data.get("output_audio_tokens", 0)

    # Gemini 2.5 Flash Live Paid Tier Pricing:
    # Input: Text ($0.50/M tokens), Audio ($3.00/M tokens)
    # Output: Text ($2.00/M tokens), Audio ($12.00/M tokens)
    llm_cost_usd = (
        (input_text_tokens / 1000000.0) * 0.50 +
        (input_audio_tokens / 1000000.0) * 3.00 +
        (output_text_tokens / 1000000.0) * 2.00 +
        (output_audio_tokens / 1000000.0) * 12.00
    )

    # Telephony Cost: ₹0.45 per min (fractional minutes charged as full minutes)
    telephony_cost_inr = math.ceil(duration / 60.0) * 0.45

    # Exchange Rate API
    exchange_rate = await get_usd_inr_rate()
    total_cost_inr = telephony_cost_inr + (llm_cost_usd * exchange_rate)

    # ── Timestamps ────────────────────────────────────────────────────────
    ist = pytz.timezone("Asia/Kolkata")
    call_dt = datetime.now(ist)

    # ── Qualify recording URL ─────────────────────────────────────────────
    recording_path = data.get("recording_url")
    recording_url = None
    if recording_path:
        if recording_path.startswith("http"):
            recording_url = recording_path
        else:
            sb_url = os.getenv("SUPABASE_URL", "")
            if sb_url.endswith("/"):
                sb_url = sb_url[:-1]
            bucket = os.getenv("CALL_RECORDING_BUCKET", "call-recordings")
            recording_url = f"{sb_url}/storage/v1/object/public/{bucket}/{recording_path}"

    # ── Save to Supabase ──────────────────────────────────────────────────
    db.save_eximple_call(
        phone=phone, duration=duration, transcript=transcript,
        summary=extracted_summary or "Trade inquiry call",
        caller_name=caller_name, sentiment=sentiment,
        estimated_cost_usd=llm_cost_usd,
        call_date=call_dt.date().isoformat(),
        call_hour=call_dt.hour,
        call_day_of_week=call_dt.strftime("%A"),
        was_booked=inquiry_complete, interrupt_count=interrupt_count,
        # Inquiry fields
        email=unified_inquiry.get("email") or "",
        company_name=unified_inquiry.get("company_name") or "",
        services=services,
        license_details=license_details,
        trade_direction=unified_inquiry.get("trade_direction") or "",
        port_of_loading=unified_inquiry.get("port_of_loading") or "",
        port_of_destination=unified_inquiry.get("port_of_destination") or "",
        pickup_address=unified_inquiry.get("pickup_address") or "",
        drop_off_address=unified_inquiry.get("drop_off_address") or "",
        goods_description=unified_inquiry.get("goods_description") or "",
        quantity=quantity,
        quantity_unit=unified_inquiry.get("quantity_unit") or "",
        shipment_value=shipment_value,
        shipment_currency=unified_inquiry.get("shipment_currency") or "",
        incoterm=unified_inquiry.get("incoterm") or "",
        dispatch_date=dispatch_date,
        container_type=unified_inquiry.get("container_type") or "",
        fcl_container_details=fcl_details,
        cargo_weight_kg=cargo_weight_kg,
        cargo_length_cm=cargo_length_cm,
        cargo_width_cm=cargo_width_cm,
        cargo_height_cm=cargo_height_cm,
        cargo_volume_cbm=cargo_volume_cbm,
        remarks=unified_inquiry.get("remarks") or "",
        compliance_status=unified_inquiry.get("compliance_status") or tool_inquiry_data.get("compliance_status") or "not_screened",
        inquiry_complete=inquiry_complete,
        missing_fields=missing_fields if missing_fields else None,
        extraction_conflicts=conflicts if conflicts else None,
        # Cost & Token tracking
        telephony_cost_inr=telephony_cost_inr,
        input_text_tokens=input_text_tokens,
        input_audio_tokens=input_audio_tokens,
        output_text_tokens=output_text_tokens,
        output_audio_tokens=output_audio_tokens,
        llm_cost_usd=llm_cost_usd,
        total_cost_inr=total_cost_inr,
        # Room name & recording tracking
        room_name=room_name,
        recording_url=recording_url,
    )
    logger.info(f"[EXIMPLE] Saved to Supabase. Complete: {inquiry_complete}")

    # ── Save to BCP API (if mode is 'bcp') ────────────────────────────────
    api_mode = os.getenv("INQUIRY_API_MODE", "backend").lower().strip()
    if api_mode == "bcp":
        bcp_res = await _send_inquiry_to_bcp(
            phone=phone,
            caller_name=caller_name,
            unified_inquiry=unified_inquiry,
            quantity=quantity,
            shipment_value=shipment_value,
            dispatch_date=dispatch_date,
            services=services,
            license_details=license_details,
            fcl_details=fcl_details,
            cargo_weight_kg=cargo_weight_kg,
            cargo_volume_cbm=cargo_volume_cbm,
            cargo_length_cm=cargo_length_cm,
            cargo_width_cm=cargo_width_cm,
            cargo_height_cm=cargo_height_cm
        )
        if bcp_res.get("success"):
            logger.info(f"[EXIMPLE] Successfully forwarded inquiry to BCP: {bcp_res.get('data')}")
        else:
            logger.error(f"[EXIMPLE] Failed to forward inquiry to BCP: {bcp_res.get('message')}")

    # ── Telegram notification ─────────────────────────────────────────────
    has_any_data = bool(unified_inquiry.get("company_name") or unified_inquiry.get("goods_description"))
    if has_any_data:
        notify.notify_eximple_inquiry(
            caller_name=caller_name, caller_phone=phone,
            company_name=unified_inquiry.get("company_name", ""),
            trade_direction=unified_inquiry.get("trade_direction", ""),
            port_of_loading=unified_inquiry.get("port_of_loading", ""),
            port_of_destination=unified_inquiry.get("port_of_destination", ""),
            goods_description=unified_inquiry.get("goods_description", ""),
            quantity=str(quantity) if quantity else "",
            quantity_unit=unified_inquiry.get("quantity_unit", ""),
            incoterm=unified_inquiry.get("incoterm", ""),
            dispatch_date=dispatch_date or "",
            container_type=unified_inquiry.get("container_type", ""),
            inquiry_complete=inquiry_complete,
            duration_seconds=duration,
            services=services,
            email=unified_inquiry.get("email", ""),
            remarks=unified_inquiry.get("remarks", ""),
            shipment_value=str(shipment_value) if shipment_value else "",
            shipment_currency=unified_inquiry.get("shipment_currency", ""),
            pickup_address=unified_inquiry.get("pickup_address", ""),
            drop_off_address=unified_inquiry.get("drop_off_address", ""),
            license_details=license_details,
            cargo_weight_kg=str(cargo_weight_kg) if cargo_weight_kg else "",
            cargo_length_cm=str(cargo_length_cm) if cargo_length_cm else "",
            cargo_width_cm=str(cargo_width_cm) if cargo_width_cm else "",
            cargo_height_cm=str(cargo_height_cm) if cargo_height_cm else "",
            cargo_volume_cbm=str(cargo_volume_cbm) if cargo_volume_cbm else "",
            fcl_container_details=fcl_details,
            missing_fields=missing_fields,
        )
    else:
        notify.notify_eximple_call_no_inquiry(
            caller_name=caller_name, caller_phone=phone,
            call_summary=extracted_summary or "Caller did not provide inquiry details.",
            duration_seconds=duration,
        )

    # ── n8n webhook ───────────────────────────────────────────────────────
    _n8n_url = os.getenv("N8N_WEBHOOK_URL")
    if _n8n_url:
        try:
            import httpx
            async with httpx.AsyncClient(timeout=5.0) as client:
                await client.post(_n8n_url, json={
                    "event": "call_completed", "agent_type": "eximple",
                    "phone": phone, "caller_name": caller_name,
                    "duration": duration, "inquiry_complete": inquiry_complete,
                    "sentiment": sentiment, "interrupt_count": interrupt_count,
                })
        except Exception as e:
            logger.warning(f"[N8N] Webhook failed: {e}")


@app.post("/api/internal/transcript", status_code=202)
async def internal_transcript(request: Request, background_tasks: BackgroundTasks):
    data = await request.json()
    background_tasks.add_task(_save_transcript, data)
    return {"accepted": True}


async def _save_transcript(data: dict):
    try:
        sb = db.get_supabase()
        if sb:
            sb.table("call_transcripts").insert({
                "call_room_id": data.get("room_id", ""),
                "phone": data.get("phone", ""),
                "role": data.get("role", "user"),
                "content": data.get("content", ""),
            }).execute()
    except Exception as e:
        logger.debug(f"[TRANSCRIPT] Write failed: {e}")


@app.post("/api/internal/active-call", status_code=202)
async def internal_active_call(request: Request, background_tasks: BackgroundTasks):
    data = await request.json()
    background_tasks.add_task(_upsert_active_call, data)
    return {"accepted": True}


async def _upsert_active_call(data: dict):
    try:
        sb = db.get_supabase()
        if sb:
            sb.table("active_calls").upsert({
                "room_id": data.get("room_id", ""),
                "phone": data.get("phone", ""),
                "caller_name": data.get("caller_name", ""),
                "status": data.get("status", "active"),
                "last_updated": datetime.utcnow().isoformat(),
            }).execute()
    except Exception as e:
        logger.debug(f"[ACTIVE-CALL] {e}")


@app.post("/api/internal/call-timeline", status_code=202)
async def internal_call_timeline(request: Request, background_tasks: BackgroundTasks):
    data = await request.json()
    background_tasks.add_task(_save_timeline, data)
    return {"accepted": True}


async def _save_timeline(data: dict):
    try:
        room_id = data.get("room_id", "")
        phone = data.get("phone", "")
        raw_events = data.get("events", [])
        
        processed_events = []
        if raw_events:
            events = [e for e in raw_events if e.get("start") is not None and e.get("end") is not None]
            events.sort(key=lambda x: x["start"])
            
            # Pre-processing: drop segments with no content or tiny duration
            cleaned = []
            for ev in events:
                content = ev.get("content", "").strip()
                duration = ev["end"] - ev["start"]
                if not content or duration < 0.1:
                    continue
                cleaned.append(ev)
            
            # Merge consecutive user segments (VAD splits one utterance)
            merged = []
            for ev in cleaned:
                if (merged and merged[-1]["role"] == "user" and ev["role"] == "user"
                        and ev["start"] - merged[-1]["end"] < 0.5):
                    # Merge: extend end time and concatenate content
                    merged[-1]["end"] = ev["end"]
                    prev_content = merged[-1].get("content", "").strip()
                    new_content = ev.get("content", "").strip()
                    if new_content and new_content != prev_content:
                        merged[-1]["content"] = f"{prev_content} {new_content}".strip()
                    elif new_content and not prev_content:
                        merged[-1]["content"] = new_content
                else:
                    merged.append(dict(ev))
            
            prev_end = 0.0
            for ev in merged:
                start = ev["start"]
                end = ev["end"]
                role = ev["role"]
                content = ev.get("content", "").strip()
                interrupted = ev.get("interrupted", False)
                
                # Silence gap
                if start > prev_end + 0.1:
                    processed_events.append({
                        "role": "silence",
                        "start": prev_end,
                        "end": start,
                        "duration": round(start - prev_end, 2),
                        "content": f"Silence: {round(start - prev_end, 2)}s"
                    })
                
                processed_events.append({
                    "role": role,
                    "start": start,
                    "end": end,
                    "content": content,
                    "interrupted": interrupted
                })
                prev_end = end
        
        db.save_call_timeline(room_id, phone, processed_events)
    except Exception as e:
        logger.error(f"[TIMELINE] Error processing/saving timeline: {e}")


@app.get("/api/admin/calls/{room_id}/timeline")
async def get_admin_call_timeline(room_id: str):
    timeline = db.fetch_call_timeline(room_id)
    if timeline:
        return timeline
    return JSONResponse(status_code=404, content={"error": "Timeline not found"})



# ══════════════════════════════════════════════════════════════════════════════
# SYSTEM CHECK — SSE endpoint for frontend health verification
# ══════════════════════════════════════════════════════════════════════════════


@app.get("/api/system-check")
async def system_check():
    """SSE endpoint that streams system component status checks."""
    async def event_stream():
        import httpx

        # 1. Backend (always OK if we got here)
        yield _sse_event("backend", "ok", "✅ Backend server running")
        await asyncio.sleep(0.3)

        # 2. Supabase
        yield _sse_event("supabase", "checking", "Checking database connection...")
        try:
            sb = db.get_supabase()
            if sb:
                sb.table("real_estate_calls").select("id").limit(1).execute()
                yield _sse_event("supabase", "ok", "✅ Supabase connected")
            else:
                yield _sse_event("supabase", "warn", "⚠️ Supabase not configured")
        except Exception as e:
            yield _sse_event("supabase", "error", f"❌ Supabase error: {str(e)[:60]}")
        await asyncio.sleep(0.3)

        # 3. LiveKit
        yield _sse_event("livekit", "checking", "Checking LiveKit connection...")
        try:
            url = os.getenv("LIVEKIT_URL", "")
            api_key = os.getenv("LIVEKIT_API_KEY", "")
            api_secret = os.getenv("LIVEKIT_API_SECRET", "")
            if url and api_key and api_secret:
                from livekit import api as lk_api
                lk = lk_api.LiveKitAPI(url=url, api_key=api_key, api_secret=api_secret)
                rooms = await lk.room.list_rooms(lk_api.ListRoomsRequest())
                await lk.aclose()
                yield _sse_event("livekit", "ok", f"✅ LiveKit connected ({len(rooms.rooms)} active rooms)")
            else:
                yield _sse_event("livekit", "warn", "⚠️ LiveKit credentials not set")
        except Exception as e:
            yield _sse_event("livekit", "error", f"❌ LiveKit error: {str(e)[:60]}")
        await asyncio.sleep(0.3)

        # 4. Cal.com (Doctor)
        yield _sse_event("calcom", "checking", "Checking Cal.com (Doctor)...")
        doc_cal_key = os.getenv("DOC_CAL_API_KEY", "")
        if doc_cal_key:
            try:
                async with httpx.AsyncClient(timeout=5.0) as client:
                    resp = await client.get(
                        "https://api.cal.com/v2/me",
                        headers={"Authorization": f"Bearer {doc_cal_key}", "cal-api-version": "2024-08-13"},
                    )
                    if resp.status_code == 200:
                        yield _sse_event("calcom", "ok", "✅ Cal.com (Doctor) connected")
                    else:
                        yield _sse_event("calcom", "warn", f"⚠️ Cal.com returned {resp.status_code}")
            except Exception as e:
                yield _sse_event("calcom", "error", f"❌ Cal.com error: {str(e)[:60]}")
        else:
            yield _sse_event("calcom", "warn", "⚠️ DOC_CAL_API_KEY not set")
        await asyncio.sleep(0.3)

        # 5. Twilio/WhatsApp
        yield _sse_event("twilio", "checking", "Checking Twilio/WhatsApp...")
        if os.getenv("TWILIO_ACCOUNT_SID") and os.getenv("TWILIO_AUTH_TOKEN"):
            yield _sse_event("twilio", "ok", "✅ Twilio credentials configured")
        else:
            yield _sse_event("twilio", "warn", "⚠️ Twilio not configured (WhatsApp disabled)")
        await asyncio.sleep(0.3)

        # 6. Done
        yield _sse_event("done", "ok", "All checks completed")

    return StreamingResponse(event_stream(), media_type="text/event-stream")


def _sse_event(step: str, status: str, message: str) -> str:
    data = json.dumps({"step": step, "status": status, "message": message})
    return f"data: {data}\n\n"

# ══════════════════════════════════════════════════════════════════════════════
# ADMIN DATA ENDPOINTS
# ══════════════════════════════════════════════════════════════════════════════


@app.get("/api/admin/stats")
async def admin_stats(start_date: str | None = None, end_date: str | None = None):
    """Aggregated stats for the Eximple agent, optionally filtered by date range."""
    eximple_logs = db.fetch_eximple_calls_with_filters(start_date, end_date, limit=1000)

    total = len(eximple_logs)
    completed = sum(1 for r in eximple_logs if r.get("inquiry_complete"))
    incomplete = total - completed

    durations = [r["duration_seconds"] for r in eximple_logs if r.get("duration_seconds")]
    avg_dur = round(sum(durations) / len(durations)) if durations else 0

    # Lead status counts
    fresh_leads = sum(1 for r in eximple_logs if (r.get("lead_status") or "new") == "new")
    picked_up_leads = sum(1 for r in eximple_logs if r.get("lead_status") == "picked_up")
    quoted_leads = sum(1 for r in eximple_logs if r.get("lead_status") == "quoted")
    closed_leads = sum(1 for r in eximple_logs if r.get("lead_status") == "closed")

    # Tokens totals
    input_text = sum(int(r.get("input_text_tokens") or 0) for r in eximple_logs)
    input_audio = sum(int(r.get("input_audio_tokens") or 0) for r in eximple_logs)
    output_text = sum(int(r.get("output_text_tokens") or 0) for r in eximple_logs)
    output_audio = sum(int(r.get("output_audio_tokens") or 0) for r in eximple_logs)

    telephony_cost = sum(float(r.get("telephony_cost_inr") or 0) for r in eximple_logs)
    llm_cost = sum(float(r.get("llm_cost_usd") or 0) for r in eximple_logs)
    total_cost = sum(float(r.get("total_cost_inr") or 0) for r in eximple_logs)

    # Fill in legacy rows that don't have telemetry cost or total cost
    for r in eximple_logs:
        if not r.get("total_cost_inr") and r.get("duration_seconds"):
            dur = r["duration_seconds"]
            tel = math.ceil(dur / 60.0) * 0.45
            llm_est = float(r.get("estimated_cost_usd") or 0)
            telephony_cost += tel
            llm_cost += llm_est
            total_cost += tel + (llm_est * 94.5)

    # Group calls by date for daily chart breakdown
    daily_groups = {}
    for r in eximple_logs:
        c_date = r.get("call_date")
        if not c_date and r.get("created_at"):
            c_date = r["created_at"][:10]  # fallback to 'YYYY-MM-DD' from created_at timestamp
        if not c_date:
            continue

        # calculate row cost
        row_cost = float(r.get("total_cost_inr") or 0)
        row_tel = float(r.get("telephony_cost_inr") or 0)
        row_llm_usd = float(r.get("llm_cost_usd") or 0)
        if not row_cost and r.get("duration_seconds"):
            dur = r["duration_seconds"]
            row_tel = math.ceil(dur / 60.0) * 0.45
            row_llm_usd = float(r.get("estimated_cost_usd") or 0)
            row_cost = row_tel + (row_llm_usd * 94.5)

        if c_date not in daily_groups:
            daily_groups[c_date] = {
                "calls": 0,
                "cost": 0.0,
                "telephony_cost": 0.0,
                "llm_cost_usd": 0.0,
                "input_text_tokens": 0,
                "input_audio_tokens": 0,
                "output_text_tokens": 0,
                "output_audio_tokens": 0
            }
        daily_groups[c_date]["calls"] += 1
        daily_groups[c_date]["cost"] += row_cost
        daily_groups[c_date]["telephony_cost"] += row_tel
        daily_groups[c_date]["llm_cost_usd"] += row_llm_usd
        daily_groups[c_date]["input_text_tokens"] += int(r.get("input_text_tokens") or 0)
        daily_groups[c_date]["input_audio_tokens"] += int(r.get("input_audio_tokens") or 0)
        daily_groups[c_date]["output_text_tokens"] += int(r.get("output_text_tokens") or 0)
        daily_groups[c_date]["output_audio_tokens"] += int(r.get("output_audio_tokens") or 0)

    # Sort daily stats by date ascending
    daily_breakdown = []
    for k in sorted(daily_groups.keys()):
        daily_breakdown.append({
            "date": k,
            "calls": daily_groups[k]["calls"],
            "cost": round(daily_groups[k]["cost"], 2),
            "telephony_cost": round(daily_groups[k]["telephony_cost"], 2),
            "llm_cost_usd": round(daily_groups[k]["llm_cost_usd"], 4),
            "input_text_tokens": daily_groups[k]["input_text_tokens"],
            "input_audio_tokens": daily_groups[k]["input_audio_tokens"],
            "output_text_tokens": daily_groups[k]["output_text_tokens"],
            "output_audio_tokens": daily_groups[k]["output_audio_tokens"]
        })

    return {
        "eximple": {
            "total": total,
            "completed": completed,
            "incomplete": incomplete,
            "avg_duration": avg_dur,
            "total_cost_inr": round(total_cost, 2),
            "telephony_cost_inr": round(telephony_cost, 2),
            "llm_cost_usd": round(llm_cost, 4),
            "fresh_leads": fresh_leads,
            "picked_up_leads": picked_up_leads,
            "quoted_leads": quoted_leads,
            "closed_leads": closed_leads,
            "input_text_tokens": input_text,
            "input_audio_tokens": input_audio,
            "output_text_tokens": output_text,
            "output_audio_tokens": output_audio,
        },
        "daily_breakdown": daily_breakdown
    }


@app.get("/api/admin/calls")
async def admin_calls(start_date: str | None = None, end_date: str | None = None, limit: int = 50):
    """Fetch call logs for Eximple agent with filters."""
    return db.fetch_eximple_calls_with_filters(start_date, end_date, limit=limit)


@app.patch("/api/admin/calls/{room_name_or_id}")
async def patch_admin_call(room_name_or_id: str, request: Request):
    """Update editable fields of an inquiry."""
    body = await request.json()
    res = db.update_eximple_call(room_name_or_id, body)
    if res.get("success"):
        return res
    return JSONResponse(status_code=400, content=res)


@app.post("/api/admin/calls/{room_name_or_id}/assign")
async def assign_admin_call(room_name_or_id: str, request: Request):
    """Quick assign a lead to a sales representative."""
    body = await request.json()
    assigned_to = body.get("assigned_to", "")
    lead_status = body.get("lead_status", "picked_up")
    
    update_data = {"lead_status": lead_status}
    if assigned_to:
        update_data["assigned_to"] = assigned_to
        
    res = db.update_eximple_call(room_name_or_id, update_data)
    if res.get("success"):
        return res
    return JSONResponse(status_code=400, content=res)


# ─── Inquiry Memory Layer Endpoints ──────────────────────────────────────────

@app.get("/api/admin/memory")
async def get_all_memory():
    """List all active managed shipment memory records."""
    return db.fetch_all_memory_records()


@app.post("/api/admin/memory/promote")
async def promote_lead(request: Request):
    """Promote an existing call/inquiry log to active memory."""
    body = await request.json()
    call_id = body.get("call_id", "")
    if not call_id:
        return JSONResponse(status_code=400, content={"success": False, "message": "Missing call_id"})
    
    res = db.promote_call_to_memory(call_id)
    if res.get("success"):
        return res
    return JSONResponse(status_code=400, content=res)


@app.get("/api/admin/memory/{memory_id}")
async def get_memory_detail(memory_id: str):
    """Get active shipment memory details by UUID ID or phone number."""
    # Try uuid first, fallback to phone
    res = db.fetch_memory_by_id(memory_id)
    if not res:
        res = db.fetch_memory_by_phone(memory_id)
    if res:
        return res
    return JSONResponse(status_code=404, content={"success": False, "message": "Memory record not found"})


@app.patch("/api/admin/memory/{memory_id}")
async def patch_memory_record(memory_id: str, request: Request):
    """Update active shipment memory fields."""
    body = await request.json()
    res = db.update_memory_record(memory_id, body)
    if res.get("success"):
        return res
    return JSONResponse(status_code=400, content=res)


@app.delete("/api/admin/memory/{memory_id}")
async def delete_memory_record(memory_id: str):
    """Delete an active shipment memory record."""
    res = db.delete_memory_record(memory_id)
    if res.get("success"):
        return res
    return JSONResponse(status_code=400, content=res)


@app.post("/api/admin/memory/{memory_id}/ai-update")
async def ai_update_memory(memory_id: str, request: Request):
    """Run an LLM-based analysis of user instructions to update the shipment record."""
    try:
        body = await request.json()
        instructions = body.get("instructions", "")
        targets = body.get("targets", [])
        depth = body.get("depth", "low")
        current_record = body.get("current_record", {})

        logger.info(f"[AI-UPDATE] Received request for memory_id={memory_id}")
        logger.info(f"[AI-UPDATE] Instructions: {instructions!r}")
        logger.info(f"[AI-UPDATE] Targets: {targets}")
        logger.info(f"[AI-UPDATE] Depth: {depth}")
        logger.info(f"[AI-UPDATE] Current record keys: {list(current_record.keys()) if current_record else 'EMPTY'}")

        if not instructions:
            return JSONResponse({"success": False, "message": "No update instructions provided"}, status_code=400)

        # Initialize Gemini Client using google-genai
        from google import genai
        from google.genai import types
        project = os.getenv("GOOGLE_CLOUD_PROJECT", "easy-git")
        
        # Use asia-south1 for API updates to separate quota from the voice agent stream (us-central1)
        location = os.getenv("GOOGLE_CLOUD_LOCATION_API") or "asia-south1"
        client = genai.Client(vertexai=True, project=project, location=location)

        # Construct prompt
        system_instruction = (
            "You are a helpful logistics and trade finance operations assistant at Eximple. "
            "Your task is to take a current shipment/inquiry record (in JSON), analyze the user's natural language "
            "update instructions, and return a JSON object containing only the updated fields of the record.\n\n"
            "Here are the rules:\n"
            f"1. You are only allowed to modify keys that belong to the following selected TARGET categories: {targets}.\n"
            "Key mappings per category:\n"
            "- 'finance': [finance_status, finance_docs_to_upload, finance_vendors]\n"
            "- 'logistics': [shipment_status, shipment_vendor, container_number, vessel_voyage, shipment_location, estimated_delivery]\n"
            "- 'customs': [cha_partner, bill_of_entry, duty_status]\n"
            "- 'billing': [freight_invoice_inr, duty_invoice_inr, billing_status]\n"
            "- 'milestones': [shipment_milestones]\n"
            "- 'missing_docs': [documents_needed]\n"
            "- 'cargo': [goods_description, port_of_loading, port_of_destination, quantity, quantity_unit, estimated_cost_usd, services, license_details, trade_direction, pickup_address, drop_off_address]\n\n"
            f"2. Apply changes based on the DEPTH level: '{depth}'.\n"
            "- 'low': Only modify fields explicitly mentioned in the user's instructions. Do not infer anything else.\n"
            "- 'medium': In addition to low, infer simple logical updates (e.g. if container is arriving, update shipment_status or add a basic milestone log entry).\n"
            "- 'high': Perform deep operations. Infer logical status transitions (e.g. if NBFC approved finance, change finance_status to 'approved' and remove docs from documents_needed). Structure milestone logs with dates and detailed descriptions. Formulate cost adjustments if mentioned.\n\n"
            "3. Format & Constraint Rules:\n"
            "- The keys in your returned JSON MUST EXACTLY MATCH the lowercase keys of the current record. Do not invent keys, change case, or use user-friendly labels.\n"
            "- Status columns MUST use these exact lowercase string values only (otherwise the UI inputs will not render them):\n"
            "  * 'shipment_status': one of ['draft', 'booking_confirmed', 'cargo_received', 'customs_cleared', 'in_transit', 'delivered']\n"
            "  * 'finance_status': one of ['none', 'pending_documents', 'submitted_to_nbfc', 'approved', 'disbursed']\n"
            "  * 'duty_status': one of ['pending', 'paid', 'exempt']\n"
            "  * 'billing_status': one of ['unpaid', 'partially_paid', 'paid']\n"
            "  * 'trade_direction': one of ['export', 'import', '']\n"
            "- Dates (like 'estimated_delivery') must be formatted strictly as 'YYYY-MM-DD'.\n"
            "- All number/float fields (like 'freight_invoice_inr', 'duty_invoice_inr', 'estimated_cost_usd', 'quantity') must be numbers (e.g. 5000 or 12.5), NOT strings.\n"
            "- Return a JSON object with only the updated fields (keys and their new values). Do not include unchanged fields.\n"
            "- For 'shipment_milestones', which is a list of objects with 'date' (YYYY-MM-DD) and 'update' (string), format new entries clean and append/sort them with existing milestones.\n"
            "- For list fields (like TEXT[] columns: 'finance_docs_to_upload', 'finance_vendors', 'documents_needed'), return standard JSON arrays of strings.\n"
            "- Return ONLY valid JSON. No markdown backticks, no wrap, just the raw JSON string."
        )

        prompt = (
            f"Current Record Details:\n{json.dumps(current_record, indent=2)}\n\n"
            f"User Update Instructions:\n\"{instructions}\"\n\n"
            "Generate and return the JSON object with the updated fields."
        )

        # Disable automatic function calling explicitly to enforce exactly 1 LLM call
        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            response_mime_type="application/json",
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True)
        )

        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config=config
        )

        raw_text = response.text.strip() if response.text else ""
        logger.info(f"[AI-UPDATE] Raw Gemini response: {raw_text[:500]}")
        updated_fields = json.loads(raw_text) if raw_text else {}
        logger.info(f"[AI-UPDATE] Parsed updated_fields keys: {list(updated_fields.keys())}")
        return {"success": True, "updated_fields": updated_fields}

    except Exception as e:
        logger.error(f"[AI-UPDATE] Error during AI update: {e}")
        return JSONResponse({"success": False, "message": f"AI Update failed: {str(e)}"}, status_code=500)



@app.get("/api/logs/stream")
async def sse_logs_stream():
    """SSE endpoint streaming the unified combined application logs in real-time."""
    async def log_generator():
        log_path = "/tmp/combined.log"
        
        # 1. Send recent backlog of last 100 lines on initial connection
        try:
            if os.path.exists(log_path):
                with open(log_path, "r", encoding="utf-8", errors="ignore") as f:
                    # Read last 100 lines
                    lines = f.readlines()[-150:]
                    for line in lines:
                        yield f"data: {json.dumps({'line': line.strip()})}\n\n"
        except Exception as err:
            logger.warning(f"[SSE-LOGS] Backlog read failed: {err}")

        # 2. Run background 'tail -f' to stream new entries live
        try:
            process = await asyncio.create_subprocess_exec(
                "tail", "-n", "0", "-f", log_path,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL
            )
            logger.info(f"[SSE-LOGS] Client connected to live log tail (pid={process.pid})")
            
            try:
                while True:
                    line = await process.stdout.readline()
                    if not line:
                        break
                    decoded = line.decode('utf-8', errors='ignore').strip()
                    yield f"data: {json.dumps({'line': decoded})}\n\n"
            finally:
                # Terminate tail process when client disconnects
                try:
                    process.terminate()
                    await process.wait()
                    logger.info(f"[SSE-LOGS] Client disconnected, killed tail (pid={process.pid})")
                except Exception:
                    pass
        except Exception as e:
            yield f"data: {json.dumps({'line': f'Log stream error: {e}'})}\n\n"

    return StreamingResponse(log_generator(), media_type="text/event-stream")


# ══════════════════════════════════════════════════════════════════════════════
# HEALTH
# ══════════════════════════════════════════════════════════════════════════════


@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "voice-agent-backend",
        "agents": ["eximple-agent"],
        "timestamp": datetime.utcnow().isoformat(),
    }


# ══════════════════════════════════════════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "7860")))

