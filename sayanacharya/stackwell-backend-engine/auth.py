import logging
import os
from fastapi import APIRouter, HTTPException, Request, status

logger = logging.getLogger("stackwell-backend.auth")

try:
    from database import get_conn, P, USE_PG
    from auth_audit import log_login, log_logout
    from auth_health import run_auth_health
except ImportError:
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from database import get_conn, P, USE_PG
    from auth_audit import log_login, log_logout
    from auth_health import run_auth_health

router = APIRouter()

BASE_URL = os.getenv("BASE_URL", "https://stackwellautomation.online")


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


@router.post("/api/v1/auth/login")
async def auth_login(request: Request, payload: dict):
    email = payload.get("email", "").strip().lower()
    ip = _client_ip(request)
    if not email:
        log_login(email, "FAILED", ip, "missing email")
        raise HTTPException(status_code=400, detail="Email is required.")
    log_login(email, "SUCCESS", ip, "login endpoint called")
    return {"status": "success", "message": "Login handled by Supabase OAuth"}


@router.post("/api/v1/auth/logout")
async def auth_logout(request: Request, payload: dict = {}):
    email = payload.get("email", "").strip().lower()
    ip = _client_ip(request)
    log_logout(email or "anonymous", "SUCCESS", ip)
    return {"status": "success", "message": "Logged out"}


@router.get("/auth-health")
async def auth_health_endpoint():
    result = run_auth_health()
    status_code = 200 if result["status"] == "PASS" else 503
    return result
