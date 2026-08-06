import logging
from datetime import datetime

logger = logging.getLogger("stackwell-backend.auth_health")

try:
    from database import get_conn, P
except ImportError:
    import sys, os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from database import get_conn, P

def run_auth_health() -> dict:
    checks = {
        "database": False,
        "supabase_auth": False,
        "smtp": False,
    }
    details = []

    try:
        conn = get_conn()
        conn.execute("SELECT 1 FROM auth_audit_logs LIMIT 1")
        conn.close()
        checks["database"] = True
        details.append("auth_audit_logs table accessible")
    except Exception as e:
        details.append(f"database: {str(e)[:80]}")

    try:
        import httpx
        supabase_url = "https://fmwkbdrwczcdbxpmeevw.supabase.co"
        r = httpx.get(f"{supabase_url}/auth/v1/health", timeout=5)
        if r.status_code < 500:
            checks["supabase_auth"] = True
            details.append("supabase auth endpoint reachable")
        else:
            details.append(f"supabase auth returned {r.status_code}")
    except Exception as e:
        details.append(f"supabase_auth: {str(e)[:80]}")

    try:
        from email_service import BREVO_API_KEY
        if BREVO_API_KEY:
            checks["smtp"] = True
            details.append("brevo api key configured")
        else:
            details.append("brevo api key not configured")
    except Exception as e:
        details.append(f"brevo check: {str(e)[:80]}")

    all_pass = all(checks.values())
    result = "PASS" if all_pass else "FAIL"
    return {
        "status": result,
        "timestamp": datetime.utcnow().isoformat(),
        "checks": checks,
        "details": details,
    }
