import os
import time
import logging
from supabase import create_client, Client

logger = logging.getLogger("db")

# ─── Retry helper ─────────────────────────────────────────────────────────────
_MAX_RETRIES = 3
_RETRY_DELAYS = [1.0, 2.0, 4.0]


def _is_retryable(err_str: str) -> bool:
    transient = ("525", "ssl", "timeout", "connection", "network", "502", "503", "504")
    el = err_str.lower()
    return any(k in el for k in transient)


# ─── Client ───────────────────────────────────────────────────────────────────

def get_supabase() -> Client | None:
    url = os.environ.get("SUPABASE_URL", "")
    key = os.environ.get("SUPABASE_KEY", "")
    if not url or not key:
        return None
    try:
        return create_client(url, key)
    except Exception as e:
        logger.error(f"Failed to init Supabase client: {e}")
        return None


# ═══════════════════════════════════════════════════════════════════════════════
# EXIMPLE TABLE
# ═══════════════════════════════════════════════════════════════════════════════

def save_eximple_call(
    phone: str,
    duration: int,
    transcript: str,
    summary: str = "",
    caller_name: str = "",
    sentiment: str = "unknown",
    estimated_cost_usd: float | None = None,
    call_date: str | None = None,
    call_hour: int | None = None,
    call_day_of_week: str | None = None,
    was_booked: bool = False,
    interrupt_count: int = 0,
    # Inquiry fields
    email: str = "",
    company_name: str = "",
    services: list | None = None,
    license_details: list | None = None,
    trade_direction: str = "",
    port_of_loading: str = "",
    port_of_destination: str = "",
    pickup_address: str = "",
    drop_off_address: str = "",
    goods_description: str = "",
    quantity: float | None = None,
    quantity_unit: str = "",
    shipment_value: float | None = None,
    shipment_currency: str = "",
    incoterm: str = "",
    dispatch_date: str | None = None,
    container_type: str = "",
    fcl_container_details: list | None = None,
    cargo_weight_kg: float | None = None,
    cargo_length_cm: float | None = None,
    cargo_width_cm: float | None = None,
    cargo_height_cm: float | None = None,
    cargo_volume_cbm: float | None = None,
    remarks: str = "",
    compliance_status: str = "not_screened",
    inquiry_complete: bool = False,
    missing_fields: list | None = None,
    extraction_conflicts: list | None = None,
    # Cost & Token tracking (v6)
    telephony_cost_inr: float = 0.0,
    input_text_tokens: int = 0,
    input_audio_tokens: int = 0,
    output_text_tokens: int = 0,
    output_audio_tokens: int = 0,
    llm_cost_usd: float = 0.0,
    total_cost_inr: float = 0.0,
    # Room name tracking (v7)
    room_name: str = "",
    # Lead status and assignment (v8)
    assigned_to: str | None = None,
    lead_status: str | None = None,
    # Call recording URL
    recording_url: str | None = None,
) -> dict:
    """Insert or update a call log in the eximple_calls table."""
    supabase = get_supabase()
    if not supabase:
        logger.info(f"Supabase not configured. Local log → {phone} {duration}s")
        return {"success": False, "message": "Supabase not configured"}

    import json as _json

    data: dict = {
        "phone_number":    phone,
        "duration_seconds": duration,
        "transcript":      transcript,
        "summary":         summary,
        "sentiment":       sentiment,
        "was_booked":      was_booked,
        "interrupt_count": interrupt_count,
        "inquiry_complete": inquiry_complete,
    }
    if caller_name:                      data["caller_name"]            = caller_name
    if estimated_cost_usd is not None:   data["estimated_cost_usd"]     = estimated_cost_usd
    if call_date:                        data["call_date"]              = call_date
    if call_hour is not None:            data["call_hour"]              = call_hour
    if call_day_of_week:                 data["call_day_of_week"]       = call_day_of_week
    # Inquiry fields
    if email:                            data["email"]                  = email
    if company_name:                     data["company_name"]           = company_name
    if services:                         data["services"]               = services
    if license_details:                  data["license_details"]        = license_details
    if trade_direction:                  data["trade_direction"]        = trade_direction
    if port_of_loading:                  data["port_of_loading"]        = port_of_loading
    if port_of_destination:              data["port_of_destination"]    = port_of_destination
    if pickup_address:                   data["pickup_address"]         = pickup_address
    if drop_off_address:                 data["drop_off_address"]       = drop_off_address
    if goods_description:                data["goods_description"]      = goods_description
    if quantity is not None:             data["quantity"]               = quantity
    if quantity_unit:                    data["quantity_unit"]           = quantity_unit
    if shipment_value is not None:       data["shipment_value"]         = shipment_value
    if shipment_currency:                data["shipment_currency"]      = shipment_currency
    if incoterm:                         data["incoterm"]               = incoterm
    if dispatch_date:                    data["dispatch_date"]          = dispatch_date
    if container_type:                   data["container_type"]         = container_type
    if fcl_container_details:            data["fcl_container_details"]  = fcl_container_details
    if cargo_weight_kg is not None:      data["cargo_weight_kg"]        = cargo_weight_kg
    if cargo_length_cm is not None:      data["cargo_length_cm"]        = cargo_length_cm
    if cargo_width_cm is not None:       data["cargo_width_cm"]         = cargo_width_cm
    if cargo_height_cm is not None:      data["cargo_height_cm"]        = cargo_height_cm
    if cargo_volume_cbm is not None:     data["cargo_volume_cbm"]       = cargo_volume_cbm
    if remarks:                          data["remarks"]                = remarks
    if compliance_status:                data["compliance_status"]      = compliance_status
    if missing_fields:                   data["missing_fields"]         = missing_fields
    if extraction_conflicts:             data["extraction_conflicts"]   = extraction_conflicts
    # Cost & Token tracking
    if telephony_cost_inr is not None:   data["telephony_cost_inr"]     = telephony_cost_inr
    if input_text_tokens is not None:    data["input_text_tokens"]      = input_text_tokens
    if input_audio_tokens is not None:   data["input_audio_tokens"]     = input_audio_tokens
    if output_text_tokens is not None:   data["output_text_tokens"]     = output_text_tokens
    if output_audio_tokens is not None:  data["output_audio_tokens"]    = output_audio_tokens
    if llm_cost_usd is not None:         data["llm_cost_usd"]           = llm_cost_usd
    if total_cost_inr is not None:       data["total_cost_inr"]         = total_cost_inr
    # Room name tracking
    if room_name:                        data["room_name"]              = room_name
    # Lead assignment and status tracking
    if assigned_to is not None:          data["assigned_to"]            = assigned_to
    if lead_status is not None:          data["lead_status"]            = lead_status
    if recording_url:                    data["recording_url"]          = recording_url

    return _insert_with_retry(supabase, "eximple_calls", data, phone)


def update_eximple_call(room_name_or_id: str, fields: dict) -> dict:
    """Update specific fields of an eximple call by room_name or id."""
    supabase = get_supabase()
    if not supabase:
        return {"success": False, "message": "Supabase not configured"}

    try:
        # Determine if room_name_or_id is a UUID or room name
        is_uuid = False
        if len(room_name_or_id) == 36 and room_name_or_id.count("-") == 4:
            is_uuid = True

        query = supabase.table("eximple_calls")
        if is_uuid:
            res = query.update(fields).eq("id", room_name_or_id).execute()
        else:
            res = query.update(fields).eq("room_name", room_name_or_id).execute()

        logger.info(f"Updated call log {room_name_or_id} fields: {list(fields.keys())}")
        return {"success": True, "data": res.data}
    except Exception as e:
        logger.error(f"Failed to update call log {room_name_or_id}: {e}")
        return {"success": False, "message": str(e)}



# ─── Shared insert with retry ─────────────────────────────────────────────────

def _insert_with_retry(supabase: Client, table: str, data: dict, phone: str) -> dict:
    import re
    has_room = "room_name" in data and data["room_name"]
    for attempt in range(_MAX_RETRIES + 2):  # Extra attempts for missing column stripping
        try:
            if has_room:
                res = supabase.table(table).upsert(data, on_conflict="room_name").execute()
            else:
                res = supabase.table(table).insert(data).execute()
            logger.info(f"Saved call log (upsert={has_room}) to {table} for {phone}")
            return {"success": True, "data": res.data}
        except Exception as e:
            err = str(e)

            # Fallback: If a column doesn't exist in Supabase schema (e.g. PGRST204), strip it and retry
            match = re.search(r"Could not find the '([^']+)' column", err)
            if match:
                missing_col = match.group(1)
                if missing_col in data:
                    logger.warning(f"Column '{missing_col}' missing in Supabase table '{table}' — stripping and retrying save")
                    data.pop(missing_col)
                    continue

            if _is_retryable(err) and attempt < _MAX_RETRIES - 1:
                delay = _RETRY_DELAYS[min(attempt, len(_RETRY_DELAYS) - 1)]
                logger.warning(f"Transient error (attempt {attempt+1}), retrying in {delay}s: {err[:80]}")
                time.sleep(delay)
                continue
            logger.error(f"Failed to save to {table}: {e}")
            return {"success": False, "message": err}
    return {"success": False, "message": "Max retries exceeded"}


# ─── Fetch helpers ────────────────────────────────────────────────────────────

def fetch_call_logs(table: str = "call_logs", limit: int = 50) -> list:
    supabase = get_supabase()
    if not supabase:
        return []
    try:
        res = (supabase.table(table).select("*")
               .order("created_at", desc=True).limit(limit).execute())
        return res.data
    except Exception as e:
        logger.error(f"Failed to fetch from {table}: {e}")
        return []


def fetch_eximple_calls_with_filters(start_date: str | None = None, end_date: str | None = None, limit: int = 1000) -> list:
    supabase = get_supabase()
    if not supabase:
        return []
    try:
        query = supabase.table("eximple_calls").select("*").order("created_at", desc=True)
        if start_date:
            query = query.gte("call_date", start_date)
        if end_date:
            query = query.lte("call_date", end_date)
        res = query.limit(limit).execute()
        return res.data
    except Exception as e:
        logger.error(f"Failed to fetch eximple calls with filters: {e}")
        return []


def save_call_timeline(room_id: str, phone: str, events: list) -> dict:
    supabase = get_supabase()
    if not supabase:
        return {"success": False, "message": "Supabase not configured"}
    try:
        res = supabase.table("call_timeline").upsert({
            "room_id": room_id,
            "phone": phone,
            "events": events
        }, on_conflict="room_id").execute()
        logger.info(f"Saved call timeline for room {room_id}")
        return {"success": True, "data": res.data}
    except Exception as e:
        logger.error(f"Failed to save call timeline: {e}")
        return {"success": False, "message": str(e)}


def fetch_call_timeline(room_id: str) -> dict | None:
    supabase = get_supabase()
    if not supabase:
        return None
    try:
        res = supabase.table("call_timeline").select("*").eq("room_id", room_id).execute()
        if res.data:
            return res.data[0]
    except Exception as e:
        logger.error(f"Failed to fetch call timeline for room {room_id}: {e}")
    return None


# ═══════════════════════════════════════════════════════════════════════════════
# INQUIRY MEMORY TABLE
# ═══════════════════════════════════════════════════════════════════════════════

def fetch_all_memory_records() -> list:
    supabase = get_supabase()
    if not supabase:
        return []
    try:
        res = supabase.table("eximple_memory").select("*").order("updated_at", desc=True).execute()
        return res.data
    except Exception as e:
        logger.error(f"Failed to fetch all memory records: {e}")
        return []


def fetch_memory_by_phone(phone: str) -> dict | None:
    supabase = get_supabase()
    if not supabase:
        return None
    try:
        res = supabase.table("eximple_memory").select("*").eq("phone_number", phone).execute()
        if res.data:
            return res.data[0]
    except Exception as e:
        logger.error(f"Failed to fetch memory by phone {phone}: {e}")
    return None


def fetch_memory_by_id(memory_id: str) -> dict | None:
    supabase = get_supabase()
    if not supabase:
        return None
    try:
        res = supabase.table("eximple_memory").select("*").eq("id", memory_id).execute()
        if res.data:
            return res.data[0]
    except Exception as e:
        logger.error(f"Failed to fetch memory by ID {memory_id}: {e}")
    return None


def promote_call_to_memory(call_id: str) -> dict:
    supabase = get_supabase()
    if not supabase:
        return {"success": False, "message": "Supabase not configured"}
    try:
        # Fetch the original call log
        call_res = supabase.table("eximple_calls").select("*").eq("id", call_id).execute()
        if not call_res.data:
            return {"success": False, "message": f"Call log {call_id} not found"}
        
        call = call_res.data[0]
        phone = (call.get("phone_number") or call.get("phone") or "").strip()
        if not phone:
            return {"success": False, "message": "Call log has no phone number"}

        # Check if a memory record already exists for this phone
        existing = fetch_memory_by_phone(phone)
        if existing:
            return {
                "success": False, 
                "message": f"Memory record for phone {phone} already exists",
                "id": existing["id"]
            }

        # Create memory record from call log details
        record = {
            "phone_number": phone,
            "caller_name": call.get("caller_name", ""),
            "company_name": call.get("company_name", ""),
            "email": call.get("email", ""),
            "goods_description": call.get("goods_description", ""),
            "port_of_loading": call.get("port_of_loading", ""),
            "port_of_destination": call.get("port_of_destination", ""),
            "original_call_id": call_id,
            "finance_status": "none",
            "shipment_status": "draft",
            "duty_status": "pending",
            "services": call.get("services", ""),
            "license_details": call.get("license_details", ""),
            "trade_direction": call.get("trade_direction", ""),
            "pickup_address": call.get("pickup_address", ""),
            "drop_off_address": call.get("drop_off_address", ""),
            "quantity": call.get("quantity"),
            "quantity_unit": call.get("quantity_unit", ""),
            "estimated_cost_usd": call.get("estimated_cost_usd", 0.00),
            "call_summary": call.get("summary", ""),
            "billing_status": "unpaid"
        }

        insert_res = supabase.table("eximple_memory").insert(record).execute()
        if insert_res.data:
            logger.info(f"Promoted call {call_id} to memory record {insert_res.data[0]['id']}")
            return {"success": True, "data": insert_res.data[0]}
        
        return {"success": False, "message": "Failed to create memory record"}
    except Exception as e:
        logger.error(f"Failed to promote call to memory: {e}")
        return {"success": False, "message": str(e)}


def update_memory_record(memory_id: str, updates: dict) -> dict:
    supabase = get_supabase()
    if not supabase:
        return {"success": False, "message": "Supabase not configured"}
    try:
        # Prevent manual overwrite of system fields
        updates.pop("id", None)
        updates.pop("created_at", None)
        updates["updated_at"] = "now()" # Database will auto-handle timestamp or we pass timezone update

        # Using PostgREST client update
        res = supabase.table("eximple_memory").update(updates).eq("id", memory_id).execute()
        if res.data:
            logger.info(f"Updated memory record {memory_id}")
            return {"success": True, "data": res.data[0]}
        
        return {"success": False, "message": f"Record {memory_id} not found or not updated"}
    except Exception as e:
        logger.error(f"Failed to update memory record {memory_id}: {e}")
        return {"success": False, "message": str(e)}


def delete_memory_record(memory_id: str) -> dict:
    supabase = get_supabase()
    if not supabase:
        return {"success": False, "message": "Supabase not configured"}
    try:
        res = supabase.table("eximple_memory").delete().eq("id", memory_id).execute()
        logger.info(f"Deleted memory record {memory_id}")
        return {"success": True, "message": "Memory record deleted successfully"}
    except Exception as e:
        logger.error(f"Failed to delete memory record {memory_id}: {e}")
        return {"success": False, "message": str(e)}



