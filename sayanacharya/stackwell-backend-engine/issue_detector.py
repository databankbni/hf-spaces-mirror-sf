import os
import re
import json
import requests
from datetime import datetime, timezone
from typing import Any, List, Dict
from database import get_conn, P

SENTRY_ORG = os.getenv("SENTRY_ORG", "stackwell-hq")
SENTRY_AUTH_TOKEN = os.getenv("SENTRY_AUTH_TOKEN", "")
SENTRY_DSN = os.getenv("SENTRY_DSN", "")
BETTERUPTIME_API_TOKEN = os.getenv("BETTERUPTIME_API_TOKEN", "")
BACKEND_URL = "https://sayanacharya-stackwell-backend-engine.hf.space"
FRONTEND_URL = "https://stackwellautomation.online"

KNOWN_ISSUES = {
    "supabase_paused": {
        "pattern": r"(supabase|database).*(paused|inactive)",
        "fix": "unpause_supabase",
        "message": "Supabase database was paused due to inactivity.",
        "severity": "critical",
    },
    "groq_timeout": {
        "pattern": r"(groq|ai|extraction).*(timeout|slow|rate limit)",
        "fix": "retry_with_backoff",
        "message": "AI extraction timed out. Retrying with longer timeout.",
        "severity": "medium",
    },
    "rate_limit": {
        "pattern": r"(rate|limit).*(exceeded|429)",
        "fix": "clear_rate_limits",
        "message": "Rate limit exceeded. Resetting rate limit counters.",
        "severity": "medium",
    },
    "upload_failed": {
        "pattern": r"(upload|file).*(failed|error|corrupt)",
        "fix": "retry_upload",
        "message": "File upload failed. Retrying with error recovery.",
        "severity": "medium",
    },
    "payment_failed": {
        "pattern": r"(payment|subscription).*(failed|declined)",
        "fix": "retry_payment",
        "message": "Payment processing failed. Attempting retry.",
        "severity": "high",
    },
    "session_expired": {
        "pattern": r"(session|auth|token).*(expired|invalid)",
        "fix": "refresh_session",
        "message": "User session expired. Auto-refreshing session.",
        "severity": "low",
    },
    "db_connection": {
        "pattern": r"(database|connection).*(refused|timeout|closed)",
        "fix": "reconnect_db",
        "message": "Database connection lost. Reconnecting.",
        "severity": "critical",
    },
    "backend_down": {
        "pattern": r"(backend|api|server).*(down|unreachable|500|502|503)",
        "fix": "restart_backend",
        "message": "Backend server is down. Attempting restart via HF API.",
        "severity": "critical",
    },
    "frontend_down": {
        "pattern": r"(frontend|website|vercel).*(down|unreachable|404|500)",
        "fix": "restart_frontend",
        "message": "Frontend is unreachable. Check Vercel deployment.",
        "severity": "critical",
    },
}


def scan_health() -> list:
    detected = []
    try:
        r = requests.get(f"{BACKEND_URL}/health", timeout=10)
        if r.status_code != 200:
            detected.append({
                "source": "health_check", "title": "Backend health check failed",
                "message": f"HTTP {r.status_code}", "timestamp": datetime.now(timezone.utc).isoformat(),
            })
    except Exception as e:
        detected.append({
            "source": "health_check", "title": "Backend unreachable",
            "message": str(e), "timestamp": datetime.now(timezone.utc).isoformat(),
        })
    try:
        r2 = requests.get(FRONTEND_URL, timeout=10)
        if r2.status_code >= 500:
            detected.append({
                "source": "health_check", "title": "Frontend error",
                "message": f"HTTP {r2.status_code}", "timestamp": datetime.now(timezone.utc).isoformat(),
            })
    except Exception as e:
        detected.append({
            "source": "health_check", "title": "Frontend unreachable",
            "message": str(e), "timestamp": datetime.now(timezone.utc).isoformat(),
        })
    try:
        conn = get_conn()
        conn.execute("SELECT 1")
        conn.close()
    except Exception as e:
        detected.append({
            "source": "health_check", "title": "Database connection failed",
            "message": str(e), "timestamp": datetime.now(timezone.utc).isoformat(),
        })
    return detected


def scan_sentry() -> list:
    if not SENTRY_AUTH_TOKEN or not SENTRY_ORG:
        return []
    detected = []
    try:
        url = f"https://sentry.io/api/0/organizations/{SENTRY_ORG}/events/"
        params = {"query": "is:unresolved level:error", "limit": 10}
        headers = {"Authorization": f"Bearer {SENTRY_AUTH_TOKEN}"}
        r = requests.get(url, headers=headers, params=params, timeout=15)
        if r.status_code == 200:
            for event in r.json().get("data", []):
                detected.append({
                    "source": "sentry",
                    "title": event.get("title", "Unknown error"),
                    "message": event.get("message", event.get("title", "")),
                    "timestamp": event.get("timestamp", datetime.now(timezone.utc).isoformat()),
                })
    except Exception as e:
        pass
    return detected


def scan_betteruptime() -> list:
    if not BETTERUPTIME_API_TOKEN:
        return []
    detected = []
    try:
        headers = {"Authorization": f"Bearer {BETTERUPTIME_API_TOKEN}"}
        url = "https://betteruptime.com/api/v2/monitors"
        r = requests.get(url, headers=headers, timeout=15)
        if r.status_code == 200:
            for mon in r.json().get("data", []):
                attrs = mon.get("attributes", {})
                if attrs.get("status") not in ("up", "paused"):
                    url_name = attrs.get("url", "unknown")
                    detected.append({
                        "source": "betteruptime",
                        "title": f"{attrs.get('pronounceable_name', url_name)} is down",
                        "message": f"Monitor {attrs.get('pronounceable_name', url_name)} status: {attrs.get('status')}",
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    })
    except Exception as e:
        pass
    return detected


def scan_feedback() -> list:
    detected = []
    try:
        conn = get_conn()
        p = P()
        try:
            cur = conn.execute(f"SELECT message, email, created_at FROM feedback WHERE resolved = 0 ORDER BY created_at DESC LIMIT 20")
        except Exception:
            try:
                cur = conn.execute(f"SELECT message, email, created_at FROM feedback ORDER BY created_at DESC LIMIT 20")
            except Exception:
                cur = conn.execute(f"SELECT message, email, created_at FROM user_feedback ORDER BY created_at DESC LIMIT 20")
        for row in cur.fetchall():
            message, email, ts = row
            detected.append({
                "source": "feedback",
                "title": f"User feedback from {email}",
                "message": str(message),
                "timestamp": ts if ts else datetime.now(timezone.utc).isoformat(),
            })
        conn.close()
    except Exception:
        pass
    return detected


def classify_issue(message: str, title: str = "") -> dict:
    text = (message + " " + title).lower()
    for key, cfg in KNOWN_ISSUES.items():
        if re.search(cfg["pattern"], text, re.IGNORECASE):
            return {
                "type": key, "fix": cfg["fix"], "message": cfg["message"],
                "severity": cfg["severity"],
            }
    return {"type": "unknown", "fix": "escalate_to_human", "message": "Unknown issue detected from user feedback.", "severity": "high"}


def detect_issues() -> list:
    issues = []
    issues.extend(scan_health())
    issues.extend(scan_sentry())
    issues.extend(scan_betteruptime())
    issues.extend(scan_feedback())
    for issue in issues:
        issue["classification"] = classify_issue(issue.get("message", ""), issue.get("title", ""))
    return issues
