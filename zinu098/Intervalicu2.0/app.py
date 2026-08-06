import gradio as gr
import httpx
import os
import json
from datetime import datetime, timedelta
from garminconnect import Garmin

ATHLETE_ID = os.environ.get("ATHLETE_ID")
API_KEY = os.environ.get("API_KEY")
GARMIN_EMAIL = os.environ.get("GARMIN_EMAIL")
GARMIN_PASSWORD = os.environ.get("GARMIN_PASSWORD")
GARMIN_CLIENT = None

WELLNESS_LOG_PATH = "wellness_log.json"
COACHING_NOTES_PATH = "coaching_notes.json"


# ── File helpers ──────────────────────────────────────────────────────────────

def load_json(path, default):
    if os.path.exists(path):
        with open(path, "r") as f:
            return json.load(f)
    return default


def save_json(path, data):
    with open(path, "w") as f:
        json.dump(data, f, indent=2)


# ── Wellness log ──────────────────────────────────────────────────────────────

def log_wellness_data(date_str, stats, sleep_summary, body_battery):
    log = load_json(WELLNESS_LOG_PATH, {})
    total_sleep = sleep_summary.get("totalSleepSeconds") or 0
    deep = sleep_summary.get("deepSleepSeconds") or 0
    light = sleep_summary.get("lightSleepSeconds") or 0
    rem = sleep_summary.get("remSleepSeconds") or 0
    awake = sleep_summary.get("awakeSleepSeconds") or 0
    sleep_scores = sleep_summary.get("sleepScores") or {}
    overall_score = sleep_scores.get("overall", {}).get("value") if sleep_scores else None
    bb_event = body_battery.get("bodyBatteryDynamicFeedbackEvent", {}) if isinstance(body_battery, dict) else {}

    log[date_str] = {
        "date": date_str,
        "sleep": {
            "totalMinutes": round(total_sleep / 60, 1),
            "deepMinutes": round(deep / 60, 1),
            "lightMinutes": round(light / 60, 1),
            "remMinutes": round(rem / 60, 1),
            "awakeMinutes": round(awake / 60, 1),
            "deepPct": round(deep / total_sleep * 100, 1) if total_sleep > 0 else None,
            "remPct": round(rem / total_sleep * 100, 1) if total_sleep > 0 else None,
            "score": overall_score,
            "avgSpO2": sleep_summary.get("averageSpO2Value"),
            "lowestSpO2": sleep_summary.get("lowestSpO2Value"),
            "avgStress": sleep_summary.get("avgSleepStress"),
            "avgRespiration": sleep_summary.get("averageRespirationValue"),
            "stageRatings": {
                "deep": (sleep_scores.get("deepPercentage") or {}).get("qualifierKey"),
                "rem": (sleep_scores.get("remPercentage") or {}).get("qualifierKey"),
                "light": (sleep_scores.get("lightPercentage") or {}).get("qualifierKey"),
                "awakeCount": (sleep_scores.get("awakeCount") or {}).get("qualifierKey"),
                "duration": (sleep_scores.get("totalDuration") or {}).get("qualifierKey"),
                "stress": (sleep_scores.get("stress") or {}).get("qualifierKey"),
                "restlessness": (sleep_scores.get("restlessness") or {}).get("qualifierKey"),
            }
        },
        "recovery": {
            "rhr": stats.get("restingHeartRate"),
            "rhr7DayAvg": stats.get("lastSevenDaysAvgRestingHeartRate"),
            "avgStress": stats.get("averageStressLevel"),
            "maxStress": stats.get("maxStressLevel"),
            "restStressPct": stats.get("restStressPercentage"),
            "highStressPct": stats.get("highStressPercentage"),
            "bbAtWake": stats.get("bodyBatteryAtWakeTime"),
            "bbCharged": stats.get("bodyBatteryChargedValue"),
            "bbLowest": stats.get("bodyBatteryLowestValue"),
            "bbHighest": stats.get("bodyBatteryHighestValue"),
            "bbFeedback": bb_event.get("feedbackLongType") if bb_event else None,
        }
    }
    save_json(WELLNESS_LOG_PATH, log)
    return log[date_str]


# ── Intervals.icu ─────────────────────────────────────────────────────────────

def _fetch_intervals(endpoint, params=None):
    """Internal helper — raw fetch, not exposed as MCP tool."""
    if not ATHLETE_ID or not API_KEY:
        return None
    url = f"https://intervals.icu/api/v1/athlete/{ATHLETE_ID}/{endpoint}"
    try:
        with httpx.Client() as client:
            r = client.get(url, auth=("API_KEY", API_KEY), params=params or {})
            return r.json()
    except Exception as e:
        return None


def Intervalsicu_query_intervals_icu(endpoint: str = "events"):
    """
    Fetch training data from Intervals.icu.
    endpoint: events | wellness | activities
    Returns slim fields only — no raw blobs.
    """
    if not ATHLETE_ID or not API_KEY:
        return "Error: Missing Intervals.icu secrets."

    oldest = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
    newest = (datetime.now() + timedelta(days=30)).strftime("%Y-%m-%d")

    try:
        raw = _fetch_intervals(endpoint, {"oldest": oldest, "newest": newest})
        if raw is None:
            return "Error: fetch failed."

        # Slim down events — only fields Claude needs for coaching decisions
        if endpoint == "events" and isinstance(raw, list):
            return [
                {
                    "id": e.get("id"),
                    "name": e.get("name"),
                    "type": e.get("type"),
                    "start_date_local": e.get("start_date_local"),
                    "description": e.get("description"),
                    "moving_time": e.get("moving_time"),
                    "icu_training_load": e.get("icu_training_load"),
                    "icu_atl": e.get("icu_atl"),
                    "icu_ctl": e.get("icu_ctl"),
                    "category": e.get("category"),
                }
                for e in raw
            ]

        # Slim down completed activities
        if endpoint == "activities" and isinstance(raw, list):
            return [
                {
                    "id": e.get("id"),
                    "name": e.get("name"),
                    "type": e.get("type"),
                    "start_date_local": e.get("start_date_local"),
                    "moving_time": e.get("moving_time"),
                    "distance": e.get("distance"),
                    "average_watts": e.get("average_watts"),
                    "icu_training_load": e.get("icu_training_load"),
                    "icu_ef": e.get("icu_ef"),
                    "average_heartrate": e.get("average_heartrate"),
                    "perceived_exertion": e.get("perceived_exertion"),
                }
                for e in raw
            ]

        return raw

    except Exception as e:
        return f"Intervals Error: {str(e)}"


# ── Garmin ────────────────────────────────────────────────────────────────────

def Intervalsicu_query_garmin_wellness():
    """
    Get Body Battery, health stats, and sleep stage breakdown from Garmin for today.
    Auto-logs to wellness_log.json. Returns slim summary only — no raw blobs.
    """
    global GARMIN_CLIENT
    if not GARMIN_EMAIL or not GARMIN_PASSWORD:
        return "Error: Missing Garmin secrets."
    try:
        if GARMIN_CLIENT is None:
            GARMIN_CLIENT = Garmin(GARMIN_EMAIL, GARMIN_PASSWORD)
            GARMIN_CLIENT.login()

        today = datetime.now().strftime("%Y-%m-%d")
        bb = GARMIN_CLIENT.get_body_battery(today)
        stats = GARMIN_CLIENT.get_stats(today)

        sleep_summary = None
        try:
            raw_sleep = GARMIN_CLIENT.get_sleep_data(today)
            if isinstance(raw_sleep, dict):
                daily = raw_sleep.get("dailySleepDTO", {})
                sleep_summary = {
                    "totalSleepSeconds": daily.get("sleepTimeSeconds"),
                    "deepSleepSeconds": daily.get("deepSleepSeconds"),
                    "lightSleepSeconds": daily.get("lightSleepSeconds"),
                    "remSleepSeconds": daily.get("remSleepSeconds"),
                    "awakeSleepSeconds": daily.get("awakeSleepSeconds"),
                    "averageSpO2Value": daily.get("averageSpO2Value"),
                    "lowestSpO2Value": daily.get("lowestSpO2Value"),
                    "averageRespirationValue": daily.get("averageRespirationValue"),
                    "sleepScores": daily.get("sleepScores"),
                    "avgSleepStress": daily.get("avgSleepStress"),
                }
        except Exception:
            sleep_summary = {}

        bb_obj = bb[-1] if bb else {}

        if sleep_summary and stats:
            try:
                log_wellness_data(today, stats, sleep_summary, bb_obj if isinstance(bb_obj, dict) else {})
            except Exception:
                pass

        # Return slim summary only — raw blobs never touch the conversation
        total = sleep_summary.get("totalSleepSeconds") or 0
        deep = sleep_summary.get("deepSleepSeconds") or 0
        rem = sleep_summary.get("remSleepSeconds") or 0
        sleep_scores = sleep_summary.get("sleepScores") or {}
        score = sleep_scores.get("overall", {}).get("value") if sleep_scores else None

        return {
            "date": today,
            "sleep": {
                "score": score,
                "totalMinutes": round(total / 60, 1),
                "deepMinutes": round(deep / 60, 1),
                "remMinutes": round(rem / 60, 1),
                "deepPct": round(deep / total * 100, 1) if total > 0 else None,
                "remPct": round(rem / total * 100, 1) if total > 0 else None,
                "avgSpO2": sleep_summary.get("averageSpO2Value"),
                "avgStress": sleep_summary.get("avgSleepStress"),
            },
            "recovery": {
                "rhr": stats.get("restingHeartRate"),
                "rhr7DayAvg": stats.get("lastSevenDaysAvgRestingHeartRate"),
                "bbAtWake": stats.get("bodyBatteryAtWakeTime"),
                "bbHighest": stats.get("bodyBatteryHighestValue"),
                "avgStress": stats.get("averageStressLevel"),
            }
        }

    except Exception as e:
        GARMIN_CLIENT = None
        return f"Garmin Error: {str(e)}"


# ── Wellness summary (aggregated, not raw) ────────────────────────────────────

def Intervalsicu_get_wellness_summary(days: int = 7):
    """
    Returns averaged key metrics over the last N days.
    Much smaller than the raw log — use this for coaching context, not get_wellness_log.
    days: 7 | 14 | 30
    """
    log = load_json(WELLNESS_LOG_PATH, {})
    if not log:
        return {"error": "No wellness data logged yet. Fetch Garmin wellness first."}

    days = min(int(days), 30)
    cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    recent = {d: v for d, v in log.items() if d >= cutoff}

    if not recent:
        return {"error": "No data in range."}

    entries = list(recent.values())

    def avg(key, sub):
        vals = [e[sub][key] for e in entries if e.get(sub, {}).get(key) is not None]
        return round(sum(vals) / len(vals), 1) if vals else None

    def trend(key, sub):
        vals = [e[sub][key] for e in entries if e.get(sub, {}).get(key) is not None]
        if len(vals) < 2:
            return "insufficient data"
        delta = vals[-1] - vals[0]
        if abs(delta) < 1:
            return "stable"
        return f"{'↑' if delta > 0 else '↓'} {abs(round(delta, 1))}"

    latest = entries[-1]

    return {
        "period": f"Last {days} days ({len(entries)} entries)",
        "sleep_avg": {
            "totalMinutes": avg("totalMinutes", "sleep"),
            "deepPct": avg("deepPct", "sleep"),
            "remPct": avg("remPct", "sleep"),
            "score": avg("score", "sleep"),
            "avgSpO2": avg("avgSpO2", "sleep"),
        },
        "recovery_avg": {
            "rhr": avg("rhr", "recovery"),
            "rhr_trend": trend("rhr", "recovery"),
            "avgStress": avg("avgStress", "recovery"),
            "bbAtWake": avg("bbAtWake", "recovery"),
        },
        "latest": {
            "date": latest.get("date"),
            "sleepScore": latest["sleep"].get("score"),
            "totalMinutes": latest["sleep"].get("totalMinutes"),
            "rhr": latest["recovery"].get("rhr"),
            "bbAtWake": latest["recovery"].get("bbAtWake"),
        }
    }


def Intervalsicu_get_wellness_log(days: int = 14):
    """
    Retrieve raw daily wellness entries for the last N days.
    Prefer get_wellness_summary for general coaching context.
    Use this only when you need to inspect a specific date range in detail.
    days: number of days to return (default 14, max 90)
    """
    log = load_json(WELLNESS_LOG_PATH, {})
    if not log:
        return {"error": "No wellness data logged yet."}
    days = min(int(days), 90)
    cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    filtered = {date: data for date, data in log.items() if date >= cutoff}
    return {
        "days_requested": days,
        "days_available": len(filtered),
        "data": dict(sorted(filtered.items()))
    }


# ── Coaching notes ────────────────────────────────────────────────────────────

def Intervalsicu_save_coaching_note(note: str, category: str = "general"):
    """
    Save a coaching observation or decision for future sessions.
    This persists context so new conversations don't need long history.
    category: general | sleep | form | plan_change | race_prep | nutrition
    note: plain text observation or decision
    """
    notes = load_json(COACHING_NOTES_PATH, [])
    notes.append({
        "date": datetime.now().strftime("%Y-%m-%d"),
        "category": category,
        "note": note.strip()
    })
    notes = notes[-50:]  # cap at 50 entries
    save_json(COACHING_NOTES_PATH, notes)
    return f"Saved note under '{category}'."


def Intervalsicu_get_coaching_notes(days: int = 14):
    """
    Retrieve recent coaching notes.
    Call this at the start of a new conversation to restore context.
    days: how far back to look (default 14, max 60)
    """
    notes = load_json(COACHING_NOTES_PATH, [])
    if not notes:
        return []
    days = min(int(days), 60)
    cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    return [n for n in notes if n["date"] >= cutoff]


# ── Session context (single call to start any conversation) ──────────────────

def Intervalsicu_get_session_context():
    """
    Returns everything Claude needs to coach effectively in a brand-new conversation.
    Call this FIRST at the start of every chat — replaces scrolling back through history.
    Combines: today's wellness summary, recent training, upcoming sessions, coaching notes.
    """
    today_str = datetime.now().strftime("%Y-%m-%d")
    today_iso = datetime.now().isoformat()

    # Wellness: 7-day summary + today's snapshot
    wellness = Intervalsicu_get_wellness_summary(days=7)

    # Training: slim events from Intervals
    all_events = _fetch_intervals(
        "events",
        {
            "oldest": (datetime.now() - timedelta(days=14)).strftime("%Y-%m-%d"),
            "newest": (datetime.now() + timedelta(days=14)).strftime("%Y-%m-%d"),
        }
    ) or []

    # Split into past (completed) and upcoming
    past = [
        {
            "name": e.get("name"),
            "type": e.get("type"),
            "date": e.get("start_date_local", "")[:10],
            "load": e.get("icu_training_load"),
            "ctl": e.get("icu_ctl"),
        }
        for e in all_events
        if e.get("start_date_local", "") < today_iso and e.get("category") != "NOTE"
    ][-3:]  # last 3 completed only

    upcoming = [
        {
            "id": e.get("id"),
            "name": e.get("name"),
            "type": e.get("type"),
            "date": e.get("start_date_local", "")[:10],
            "description": e.get("description"),
            "load": e.get("icu_training_load"),
        }
        for e in all_events
        if e.get("start_date_local", "") >= today_iso and e.get("category") == "WORKOUT"
    ][:3]  # next 3 planned only

    # Coaching notes: last 14 days
    notes = Intervalsicu_get_coaching_notes(days=14)

    return {
        "today": today_str,
        "wellness_7d": wellness,
        "last_3_sessions": past,
        "next_3_planned": upcoming,
        "coaching_notes": notes,
    }


# ── Calendar management ───────────────────────────────────────────────────────

def Intervalsicu_update_intervals_calendar(
    name: str,
    type: str,
    start_date_local: str,
    notes: str = "",
    workout_text: str = ""
):
    """
    Add or update a workout on the Intervals.icu calendar.
    name: workout name
    type: Ride | VirtualRide | Run | Swim
    start_date_local: YYYY-MM-DDTHH:MM:SS
    notes: coach notes visible in the workout
    workout_text: structured steps e.g.
        - 10m 50w Warmup
        - 3x 5m 110w Work
        - 10m 45w Cooldown
    """
    if not ATHLETE_ID or not API_KEY:
        return "Error: Missing secrets."

    payload = {
        "name": name,
        "type": type,
        "start_date_local": start_date_local,
        "description": notes,
        "workout_text": workout_text,
        "category": "WORKOUT"
    }

    try:
        url = f"https://intervals.icu/api/v1/athlete/{ATHLETE_ID}/events"
        with httpx.Client() as client:
            r = client.post(url, auth=("API_KEY", API_KEY), json=payload)
            if r.status_code in [200, 201]:
                event_id = r.json().get("id", "unknown")
                return f"Success: Event '{name}' created. ID: {event_id}"
            else:
                return f"Error {r.status_code}: {r.text}"
    except Exception as e:
        return f"Error: {str(e)}"


def Intervalsicu_delete_event(event_id: str):
    """
    Delete a calendar event from Intervals.icu.
    event_id: the ID of the event to delete
    """
    if not ATHLETE_ID or not API_KEY:
        return "Error: Missing secrets."
    try:
        url = f"https://intervals.icu/api/v1/athlete/{ATHLETE_ID}/events/{event_id.strip()}"
        with httpx.Client() as client:
            r = client.delete(url, auth=("API_KEY", API_KEY))
            if r.status_code in [200, 204]:
                return f"Success: Event {event_id} deleted."
            else:
                return f"Error {r.status_code}: {r.text}"
    except Exception as e:
        return f"Error: {str(e)}"


# ── Gradio interfaces ─────────────────────────────────────────────────────────

query_interface = gr.Interface(
    fn=Intervalsicu_query_intervals_icu,
    inputs=[gr.Textbox(label="endpoint", value="events")],
    outputs=[gr.JSON(label="Result")],
    title="Query Intervals.icu",
    api_name="Intervalsicu_query_intervals_icu"
)

garmin_interface = gr.Interface(
    fn=Intervalsicu_query_garmin_wellness,
    inputs=[],
    outputs=[gr.JSON(label="Result")],
    title="Garmin Wellness",
    api_name="Intervalsicu_query_garmin_wellness"
)

wellness_summary_interface = gr.Interface(
    fn=Intervalsicu_get_wellness_summary,
    inputs=[gr.Slider(minimum=1, maximum=30, value=7, step=1, label="Days")],
    outputs=[gr.JSON(label="Summary")],
    title="Wellness Summary",
    api_name="Intervalsicu_get_wellness_summary"
)

wellness_log_interface = gr.Interface(
    fn=Intervalsicu_get_wellness_log,
    inputs=[gr.Slider(minimum=1, maximum=90, value=14, step=1, label="Days")],
    outputs=[gr.JSON(label="Wellness Log")],
    title="Wellness Log (raw)",
    api_name="Intervalsicu_get_wellness_log"
)

calendar_interface = gr.Interface(
    fn=Intervalsicu_update_intervals_calendar,
    inputs=[
        gr.Textbox(label="name"),
        gr.Textbox(label="type", value="VirtualRide"),
        gr.Textbox(label="start_date_local"),
        gr.Textbox(label="notes"),
        gr.Textbox(label="workout_text", lines=6)
    ],
    outputs=[gr.Textbox(label="Result")],
    title="Add Workout",
    api_name="Intervalsicu_update_intervals_calendar"
)

delete_interface = gr.Interface(
    fn=Intervalsicu_delete_event,
    inputs=[gr.Textbox(label="event_id")],
    outputs=[gr.Textbox(label="Result")],
    title="Delete Event",
    api_name="Intervalsicu_delete_event"
)

save_note_interface = gr.Interface(
    fn=Intervalsicu_save_coaching_note,
    inputs=[
        gr.Textbox(label="note", lines=3),
        gr.Dropdown(
            label="category",
            choices=["general", "sleep", "form", "plan_change", "race_prep", "nutrition"],
            value="general"
        )
    ],
    outputs=[gr.Textbox(label="Result")],
    title="Save Coaching Note",
    api_name="Intervalsicu_save_coaching_note"
)

get_notes_interface = gr.Interface(
    fn=Intervalsicu_get_coaching_notes,
    inputs=[gr.Slider(minimum=1, maximum=60, value=14, step=1, label="Days")],
    outputs=[gr.JSON(label="Notes")],
    title="Coaching Notes",
    api_name="Intervalsicu_get_coaching_notes"
)

session_context_interface = gr.Interface(
    fn=Intervalsicu_get_session_context,
    inputs=[],
    outputs=[gr.JSON(label="Session Context")],
    title="Session Context",
    api_name="Intervalsicu_get_session_context"
)

demo = gr.TabbedInterface(
    [
        session_context_interface,
        garmin_interface,
        wellness_summary_interface,
        query_interface,
        calendar_interface,
        delete_interface,
        save_note_interface,
        get_notes_interface,
        wellness_log_interface,
    ],
    [
        "Session Context",
        "Garmin Wellness",
        "Wellness Summary",
        "Query Data",
        "Add Workout",
        "Delete Event",
        "Save Note",
        "Coaching Notes",
        "Wellness Log (raw)",
    ],
    title="🚴 Athlete Command Center"
)

demo.launch(mcp_server=True)