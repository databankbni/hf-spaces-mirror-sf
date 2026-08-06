import logging
from datetime import datetime

logger = logging.getLogger("stackwell-backend.auth_audit")

try:
    from database import get_conn, P
except ImportError:
    import sys, os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from database import get_conn, P

def log_auth_event(event_type: str, email: str, status: str, ip: str = "", details: str = ""):
    try:
        conn = get_conn()
        p = P()
        conn.execute(f"""
            INSERT INTO auth_audit_logs (event_type, email, status, ip_address, details)
            VALUES ({p}, {p}, {p}, {p}, {p})
        """, (event_type, email, status, ip, details[:500]))
        conn.commit()
        conn.close()
    except Exception as e:
        logger.error(f"Failed to log auth event: {e}")

def log_signup(email: str, status: str, ip: str = "", details: str = ""):
    log_auth_event("signup", email, status, ip, details)

def log_login(email: str, status: str, ip: str = "", details: str = ""):
    log_auth_event("login", email, status, ip, details)

def log_logout(email: str, status: str, ip: str = "", details: str = ""):
    log_auth_event("logout", email, status, ip, details)

def log_verify(email: str, status: str, ip: str = "", details: str = ""):
    log_auth_event("verify_email", email, status, ip, details)

def log_password_reset_request(email: str, status: str, ip: str = "", details: str = ""):
    log_auth_event("password_reset_request", email, status, ip, details)

def log_password_reset_complete(email: str, status: str, ip: str = "", details: str = ""):
    log_auth_event("password_reset_complete", email, status, ip, details)

def log_health_check(status: str, details: str = ""):
    try:
        conn = get_conn()
        p = P()
        conn.execute(f"""
            INSERT INTO auth_audit_logs (event_type, email, status, details)
            VALUES ({p}, {p}, {p}, {p})
        """, ("health_check", "system@health", status, details[:500]))
        conn.commit()
        conn.close()
    except Exception as e:
        logger.error(f"Failed to log health check: {e}")
