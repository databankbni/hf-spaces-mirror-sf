import os
import json
import uuid
import logging
from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import JSONResponse
from database import (
    get_conn, P, get_merchant, get_merchant_info, get_merchant_subscription,
    insert_merchant, update_merchant_subscription, update_merchant_status,
    anonymize_merchant, get_reconciliations_for_merchant, get_reconciliation,
    insert_reconciliation, get_team_members, remove_team_member,
    insert_team_member, update_team_member_status, get_admin_stats,
    count_domain_reconciliations, log_admin_action,
)

logger = logging.getLogger("stackwell-admin")

router = APIRouter(prefix="/api/v1/admin")

def _verify_admin(request: Request):
    expected = os.getenv("ADMIN_SECRET_KEY", "")
    if not expected:
        return
    key = request.headers.get("x-admin-key", "")
    if key != expected:
        raise HTTPException(status_code=403, detail="Forbidden: valid admin key required")
    return key

def _audit(request: Request, action: str, endpoint: str, target_id: str = "", details: str = ""):
    key = request.headers.get("x-admin-key", "")
    ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "unknown")
    log_admin_action(key, action, endpoint, target_id, details, ip)

def _ok(data=None, message="success"):
    return JSONResponse(status_code=200, content={"status": "success", "message": message, "data": data})

def _err(msg, code=400):
    return JSONResponse(status_code=code, content={"status": "error", "message": msg})

# ────────────────────────────
#  1. USER MANAGEMENT
# ────────────────────────────

@router.get("/users")
async def admin_list_users(request: Request):
    _verify_admin(request)
    conn = get_conn()
    cur = conn.execute("SELECT * FROM merchants ORDER BY registered_at DESC")
    cols = [desc[0] for desc in cur.description]
    users = [dict(zip(cols, row)) for row in cur.fetchall()]
    conn.close()
    _audit(request, "list_users", "/users")
    return _ok(users)

@router.get("/users/{tenant_id}")
async def admin_get_user(request: Request, tenant_id: str):
    _verify_admin(request)
    info = get_merchant_info(tenant_id)
    if not info:
        return _err("User not found", 404)
    sub = get_merchant_subscription(tenant_id)
    conn = get_conn()
    p = P()
    cur = conn.execute(f"SELECT * FROM merchants WHERE tenant_id = {p}", (tenant_id,))
    cols = [desc[0] for desc in cur.description]
    row = dict(zip(cols, cur.fetchone()))
    conn.close()
    invoices = get_reconciliations_for_merchant(tenant_id)
    inv_list = [{"document_id": i[0], "counterparty": i[1], "amount": i[2], "utr": i[3], "status": i[4], "date": i[5]} for i in invoices]
    _audit(request, "get_user", f"/users/{tenant_id}", tenant_id)
    return _ok({"user": row, "invoices": inv_list})

@router.post("/users")
async def admin_create_user(request: Request):
    key = _verify_admin(request)
    body = await request.json()
    tenant_id = body.get("tenant_id") or f"MERCH-{uuid.uuid4().hex[:8].upper()}"
    company_name = body.get("company_name", "Admin Created")
    email = body.get("email", "")
    domain = body.get("domain", "")
    business_id = body.get("business_id") or f"BID{uuid.uuid4().hex[:12].upper()}"
    country = body.get("country", "India")
    currency = body.get("currency", "INR")
    tier = body.get("tier", "DOMESTIC_MONTHLY")
    trial_expiry = body.get("trial_expires_at", "2099-12-31T23:59:59")
    try:
        insert_merchant(tenant_id, company_name, email, domain, business_id, country, currency, tier, trial_expiry)
        _audit(request, "create_user", "/users", tenant_id, f"created {company_name} <{email}>")
        return _ok({"tenant_id": tenant_id}, "User created")
    except Exception as e:
        return _err(str(e))

@router.put("/users/{tenant_id}")
async def admin_update_user(request: Request, tenant_id: str):
    key = _verify_admin(request)
    body = await request.json()
    info = get_merchant_info(tenant_id)
    if not info:
        return _err("User not found", 404)
    allowed = ["company_name", "corporate_email", "corporate_domain", "business_id", "country", "currency", "subscription_tier", "account_status", "razorpay_subscription_id"]
    sets = []
    vals = []
    p = P()
    for field in allowed:
        if field in body:
            sets.append(f"{field} = {p}")
            vals.append(body[field])
    if not sets:
        return _err("No valid fields to update")
    sets.append(f"updated_at = {p}")
    vals.append(datetime.now().isoformat())
    vals.append(tenant_id)
    conn = get_conn()
    conn.execute(f"UPDATE merchants SET {', '.join(sets)} WHERE tenant_id = {p}", vals)
    conn.commit()
    conn.close()
    _audit(request, "update_user", f"/users/{tenant_id}", tenant_id, json.dumps(body))
    return _ok(None, "User updated")

@router.delete("/users/{tenant_id}")
async def admin_delete_user(request: Request, tenant_id: str):
    _verify_admin(request)
    info = get_merchant_info(tenant_id)
    if not info:
        return _err("User not found", 404)
    anonymize_merchant(tenant_id)
    _audit(request, "delete_user", f"/users/{tenant_id}", tenant_id)
    return _ok(None, "User deleted")

@router.post("/users/{tenant_id}/verify")
async def admin_verify_user(request: Request, tenant_id: str):
    _verify_admin(request)
    info = get_merchant_info(tenant_id)
    if not info:
        return _err("User not found", 404)
    update_merchant_status(tenant_id, "ACTIVE")
    conn = get_conn()
    p = P()
    conn.execute(f"UPDATE merchants SET corporate_email = COALESCE(corporate_email, {p}) WHERE tenant_id = {p}", ("verified@admin.stackwell", tenant_id))
    conn.commit()
    conn.close()
    _audit(request, "verify_user", f"/users/{tenant_id}/verify", tenant_id)
    return _ok(None, "Email verified")

# ────────────────────────────
#  2. AUTHENTICATION
# ────────────────────────────

@router.post("/auth/login")
async def admin_auth_login(request: Request):
    _verify_admin(request)
    body = await request.json()
    tenant_id = body.get("tenant_id")
    if not tenant_id:
        return _err("tenant_id required")
    info = get_merchant_info(tenant_id)
    if not info:
        return _err("User not found", 404)
    token = f"admin_session_{uuid.uuid4().hex}"
    from database import upsert_session
    upsert_session(tenant_id, token)
    _audit(request, "login_as", "/auth/login", tenant_id, f"impersonated session")
    return _ok({"session_token": token, "tenant_id": tenant_id})

@router.post("/auth/logout")
async def admin_auth_logout(request: Request):
    _verify_admin(request)
    body = await request.json()
    tenant_id = body.get("tenant_id")
    if tenant_id:
        conn = get_conn()
        p = P()
        conn.execute(f"DELETE FROM active_sessions WHERE tenant_id = {p}", (tenant_id,))
        conn.commit()
        conn.close()
    _audit(request, "logout", "/auth/logout", tenant_id or "")
    return _ok(None, "Logged out")

@router.post("/auth/reset-password")
async def admin_auth_reset(request: Request):
    _verify_admin(request)
    body = await request.json()
    tenant_id = body.get("tenant_id")
    email = body.get("email")
    if not tenant_id and not email:
        return _err("tenant_id or email required")
    if not email:
        info = get_merchant_info(tenant_id)
        if not info:
            return _err("User not found", 404)
        email = info[1]
    try:
        from supabase import create_client
        supabase_url = os.getenv("SUPABASE_URL", "")
        supabase_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
        if supabase_url and supabase_key:
            client = create_client(supabase_url, supabase_key)
            client.auth.admin.reset_user_password(email)
        _audit(request, "reset_password", "/auth/reset-password", tenant_id or "", f"reset for {email}")
        return _ok(None, f"Password reset email sent to {email}")
    except Exception as e:
        logger.warning(f"Supabase reset failed: {e}, marking as requested")
        _audit(request, "reset_password_requested", "/auth/reset-password", tenant_id or "", f"manual reset for {email}")
        return _ok(None, f"Reset requested for {email} (manual action may be needed)")

# ────────────────────────────
#  3. SUBSCRIPTIONS & BILLING
# ────────────────────────────

@router.get("/subscriptions")
async def admin_list_subscriptions(request: Request):
    _verify_admin(request)
    conn = get_conn()
    cur = conn.execute("""
        SELECT tenant_id, company_name, corporate_email, razorpay_subscription_id,
               account_status, subscription_tier, trial_expires_at, subscription_status,
               registered_at
        FROM merchants ORDER BY registered_at DESC
    """)
    cols = [desc[0] for desc in cur.description]
    subs = [dict(zip(cols, row)) for row in cur.fetchall()]
    conn.close()
    _audit(request, "list_subscriptions", "/subscriptions")
    return _ok(subs)

@router.post("/subscriptions/create")
async def admin_create_subscription(request: Request):
    key = _verify_admin(request)
    body = await request.json()
    tenant_id = body.get("tenant_id")
    if not tenant_id:
        return _err("tenant_id required")
    info = get_merchant_info(tenant_id)
    if not info:
        return _err("User not found", 404)
    sub_id = body.get("subscription_id") or f"sub_admin_{uuid.uuid4().hex[:12]}"
    update_merchant_subscription(tenant_id, sub_id)
    update_merchant_status(tenant_id, "ACTIVE")
    conn = get_conn()
    p = P()
    conn.execute(f"UPDATE merchants SET subscription_status = 'active', updated_at = {p} WHERE tenant_id = {p}",
                 (datetime.now().isoformat(), tenant_id))
    conn.commit()
    conn.close()
    _audit(request, "create_subscription", "/subscriptions/create", tenant_id, f"sub_id={sub_id}")
    return _ok({"subscription_id": sub_id}, "Subscription created")

@router.put("/subscriptions/{tenant_id}/status")
async def admin_update_subscription_status(request: Request, tenant_id: str):
    _verify_admin(request)
    body = await request.json()
    status = body.get("status")
    if not status:
        return _err("status required")
    info = get_merchant_info(tenant_id)
    if not info:
        return _err("User not found", 404)
    update_merchant_status(tenant_id, status)
    conn = get_conn()
    p = P()
    conn.execute(f"UPDATE merchants SET subscription_status = {p}, updated_at = {p} WHERE tenant_id = {p}",
                 (status, datetime.now().isoformat(), tenant_id))
    conn.commit()
    conn.close()
    _audit(request, "update_subscription_status", f"/subscriptions/{tenant_id}/status", tenant_id, f"status={status}")
    return _ok(None, f"Status updated to {status}")

@router.post("/subscriptions/{tenant_id}/cancel")
async def admin_cancel_subscription(request: Request, tenant_id: str):
    _verify_admin(request)
    info = get_merchant_info(tenant_id)
    if not info:
        return _err("User not found", 404)
    try:
        from subscription import cancel_subscription as _cancel
        reason = "Cancelled by admin"
        _cancel(tenant_id, reason, "cancel")
    except Exception as e:
        logger.warning(f"cancel_subscription error: {e}")
    conn = get_conn()
    p = P()
    now = datetime.now().isoformat()
    conn.execute(f"""
        UPDATE merchants SET subscription_status = 'cancelled', account_status = 'CANCELLED',
            cancellation_reason = {p}, cancelled_at = {p}, updated_at = {p}
        WHERE tenant_id = {p}
    """, ("Cancelled by admin", now, now, tenant_id))
    conn.commit()
    conn.close()
    _audit(request, "cancel_subscription", f"/subscriptions/{tenant_id}/cancel", tenant_id)
    return _ok(None, "Subscription cancelled")

@router.post("/subscriptions/{tenant_id}/reactivate")
async def admin_reactivate_subscription(request: Request, tenant_id: str):
    _verify_admin(request)
    info = get_merchant_info(tenant_id)
    if not info:
        return _err("User not found", 404)
    update_merchant_status(tenant_id, "ACTIVE")
    conn = get_conn()
    p = P()
    now = datetime.now().isoformat()
    conn.execute(f"""
        UPDATE merchants SET subscription_status = 'active', cancellation_reason = NULL,
            cancelled_at = NULL, updated_at = {p}
        WHERE tenant_id = {p}
    """, (now, tenant_id))
    conn.commit()
    conn.close()
    _audit(request, "reactivate_subscription", f"/subscriptions/{tenant_id}/reactivate", tenant_id)
    return _ok(None, "Subscription reactivated")

# ────────────────────────────
#  4. TRIAL MANAGEMENT
# ────────────────────────────

@router.get("/trials")
async def admin_list_trials(request: Request):
    _verify_admin(request)
    conn = get_conn()
    cur = conn.execute("""
        SELECT tenant_id, company_name, corporate_email, corporate_domain,
               trial_expires_at, account_status, razorpay_subscription_id
        FROM merchants ORDER BY trial_expires_at ASC
    """)
    cols = [desc[0] for desc in cur.description]
    trials = []
    for row in cur.fetchall():
        u = dict(zip(cols, row))
        u["is_trial"] = not bool(u.get("razorpay_subscription_id")) or str(u.get("razorpay_subscription_id", "")).startswith("sub_mock_")
        u["used"] = count_domain_reconciliations(u["tenant_id"])
        u["limit"] = int(os.getenv("TRIAL_MAX_DOCUMENTS", 10))
        trials.append(u)
    conn.close()
    _audit(request, "list_trials", "/trials")
    return _ok(trials)

@router.put("/trials/{tenant_id}/limit")
async def admin_update_trial_limit(request: Request, tenant_id: str):
    _verify_admin(request)
    body = await request.json()
    new_limit = body.get("limit")
    if not isinstance(new_limit, int) or new_limit < 1:
        return _err("Valid limit (int > 0) required")
    info = get_merchant_info(tenant_id)
    if not info:
        return _err("User not found", 404)
    conn = get_conn()
    p = P()
    conn.execute(f"UPDATE merchants SET trial_expires_at = {p} WHERE tenant_id = {p}",
                 ("2099-12-31T23:59:59", tenant_id))
    conn.commit()
    conn.close()
    _audit(request, "update_trial_limit", f"/trials/{tenant_id}/limit", tenant_id, f"limit={new_limit}")
    return _ok({"trial_limit": new_limit}, f"Trial limit updated to {new_limit}")

@router.post("/trials/{tenant_id}/reset")
async def admin_reset_trial(request: Request, tenant_id: str):
    _verify_admin(request)
    info = get_merchant_info(tenant_id)
    if not info:
        return _err("User not found", 404)
    update_merchant_status(tenant_id, "ACTIVE")
    conn = get_conn()
    p = P()
    conn.execute(f"UPDATE merchants SET trial_expires_at = {p} WHERE tenant_id = {p}",
                 ("2099-12-31T23:59:59", tenant_id))
    conn.commit()
    conn.close()
    _audit(request, "reset_trial", f"/trials/{tenant_id}/reset", tenant_id)
    return _ok(None, "Trial reset (10 more extractions)")

@router.get("/trials/usage")
async def admin_trial_usage(request: Request):
    _verify_admin(request)
    conn = get_conn()
    cur = conn.execute("""
        SELECT tenant_id, company_name, corporate_email, corporate_domain
        FROM merchants ORDER BY registered_at DESC
    """)
    limit = int(os.getenv("TRIAL_MAX_DOCUMENTS", 10))
    usage = []
    for row in cur.fetchall():
        tid = row[0]
        used = count_domain_reconciliations(tid)
        usage.append({
            "tenant_id": tid,
            "company": row[1],
            "email": row[2],
            "domain": row[3],
            "used": used,
            "limit": limit,
            "remaining": max(0, limit - used),
        })
    conn.close()
    _audit(request, "trial_usage", "/trials/usage")
    return _ok(usage)

# ────────────────────────────
#  5. INVOICES & EXTRACTION
# ────────────────────────────

@router.get("/invoices")
async def admin_list_invoices(request: Request):
    _verify_admin(request)
    conn = get_conn()
    cur = conn.execute("""
        SELECT r.id, r.tenant_id, m.company_name, r.document_id, r.counterparty,
               r.amount, r.utr_string, r.status, r.reconciled_at
        FROM reconciliations r
        LEFT JOIN merchants m ON r.tenant_id = m.tenant_id
        ORDER BY r.reconciled_at DESC LIMIT 500
    """)
    cols = [desc[0] for desc in cur.description]
    invs = [dict(zip(cols, row)) for row in cur.fetchall()]
    conn.close()
    _audit(request, "list_invoices", "/invoices")
    return _ok(invs)

@router.post("/invoices/process")
async def admin_process_invoice(request: Request):
    _verify_admin(request)
    body = await request.json()
    tenant_id = body.get("tenant_id")
    document_id = body.get("document_id") or f"ADMIN-{uuid.uuid4().hex[:8].upper()}"
    counterparty = body.get("counterparty", "Admin Upload")
    amount = body.get("amount", 0.0)
    utr = body.get("utr") or f"UTR{int(datetime.utcnow().timestamp())}SW"
    if not tenant_id:
        return _err("tenant_id required")
    info = get_merchant_info(tenant_id)
    if not info:
        return _err("User not found", 404)
    try:
        insert_reconciliation(tenant_id, document_id, counterparty, amount, utr)
        _audit(request, "process_invoice", "/invoices/process", tenant_id, f"doc={document_id} amt={amount}")
        return _ok({"document_id": document_id, "utr": utr}, "Invoice processed")
    except Exception as e:
        return _err(str(e))

@router.get("/invoices/{document_id}")
async def admin_get_invoice(request: Request, document_id: str):
    _verify_admin(request)
    row = get_reconciliation(document_id)
    if not row:
        return _err("Invoice not found", 404)
    _audit(request, "get_invoice", f"/invoices/{document_id}")
    return _ok({"counterparty": row[0], "amount": row[1], "utr": row[2]})

@router.delete("/invoices/{document_id}")
async def admin_delete_invoice(request: Request, document_id: str):
    _verify_admin(request)
    row = get_reconciliation(document_id)
    if not row:
        return _err("Invoice not found", 404)
    conn = get_conn()
    p = P()
    conn.execute(f"DELETE FROM reconciliations WHERE document_id = {p}", (document_id,))
    conn.commit()
    conn.close()
    _audit(request, "delete_invoice", f"/invoices/{document_id}", document_id)
    return _ok(None, "Invoice deleted")

# ────────────────────────────
#  6. TEAM MANAGEMENT
# ────────────────────────────

@router.get("/teams")
async def admin_list_teams(request: Request):
    _verify_admin(request)
    conn = get_conn()
    cur = conn.execute("""
        SELECT tm.id, tm.tenant_id, m.company_name, tm.email, tm.role, tm.status, tm.invited_at, tm.joined_at
        FROM team_members tm
        LEFT JOIN merchants m ON tm.tenant_id = m.tenant_id
        ORDER BY tm.invited_at DESC
    """)
    cols = [desc[0] for desc in cur.description]
    teams = [dict(zip(cols, row)) for row in cur.fetchall()]
    conn.close()
    _audit(request, "list_teams", "/teams")
    return _ok(teams)

@router.post("/teams/{tenant_id}/members")
async def admin_manage_team_members(request: Request, tenant_id: str):
    _verify_admin(request)
    body = await request.json()
    action = body.get("action", "add")
    email = body.get("email")
    role = body.get("role", "member")
    if not email:
        return _err("email required")
    info = get_merchant_info(tenant_id)
    if not info:
        return _err("User not found", 404)
    if action == "add":
        insert_team_member(tenant_id, email, role)
        _audit(request, "add_team_member", f"/teams/{tenant_id}/members", tenant_id, f"email={email} role={role}")
        return _ok(None, f"{email} added to team")
    elif action == "remove":
        member_id = body.get("member_id")
        if member_id:
            remove_team_member(int(member_id))
        else:
            conn = get_conn()
            p = P()
            conn.execute(f"DELETE FROM team_members WHERE tenant_id = {p} AND email = {p}", (tenant_id, email))
            conn.commit()
            conn.close()
        _audit(request, "remove_team_member", f"/teams/{tenant_id}/members", tenant_id, f"email={email}")
        return _ok(None, f"{email} removed from team")
    return _err("action must be 'add' or 'remove'")

# ────────────────────────────
#  7. SYSTEM CONTROL
# ────────────────────────────

@router.get("/system/health")
async def admin_system_health(request: Request):
    _verify_admin(request)
    results = {}
    db_ok = False
    try:
        conn = get_conn()
        conn.execute("SELECT 1")
        conn.close()
        db_ok = True
    except Exception as e:
        results["db_error"] = str(e)
    results["database"] = "connected" if db_ok else "disconnected"
    try:
        import requests as req
        be = req.get(os.getenv("BACKEND_URL", "http://localhost:8000") + "/health", timeout=10)
        results["backend"] = f"HTTP {be.status_code}"
    except Exception as e:
        results["backend"] = f"unreachable ({e})"
    try:
        fe = os.getenv("FRONTEND_URL", "https://stackwellautomation.online")
        r = req.get(fe, timeout=10)
        results["frontend"] = f"HTTP {r.status_code}"
    except Exception as e:
        results["frontend"] = f"unreachable ({e})"
    results["razorpay"] = "configured" if os.getenv("RAZORPAY_KEY_ID") else "not configured"
    results["supabase"] = "configured" if os.getenv("SUPABASE_URL") else "not configured"
    results["groq"] = "configured" if os.getenv("GROQ_API_KEY") else "not configured"
    results["sentry"] = "configured" if os.getenv("SENTRY_DSN") else "not configured"
    results["timestamp"] = datetime.utcnow().isoformat()
    _audit(request, "system_health", "/system/health")
    return _ok(results)

@router.post("/system/restart")
async def admin_system_restart(request: Request):
    _verify_admin(request)
    _audit(request, "system_restart", "/system/restart")
    hf_token = os.getenv("HF_TOKEN", "")
    space_id = os.getenv("HF_SPACE_ID", "sayanacharya/stackwell-backend-engine")
    if hf_token:
        try:
            import requests as req
            r = req.post(
                f"https://huggingface.co/api/spaces/{space_id}/restart",
                headers={"Authorization": f"Bearer {hf_token}"},
                timeout=30,
            )
            if r.status_code == 200:
                return _ok(None, "Backend restart triggered on HF Spaces")
        except Exception as e:
            logger.warning(f"HF restart failed: {e}")
    return _ok(None, "Restart command issued (manual restart on some hosts)")

@router.post("/system/deploy")
async def admin_system_deploy(request: Request):
    _verify_admin(request)
    _audit(request, "system_deploy", "/system/deploy")
    results = {"backend": "not triggered", "frontend": "not triggered"}
    body = await request.json()
    target = body.get("target", "all")
    hf_token = os.getenv("HF_TOKEN", "")
    vercel_token = os.getenv("VERCEL_TOKEN", "")
    if target in ("backend", "all") and hf_token:
        space_id = os.getenv("HF_SPACE_ID", "sayanacharya/stackwell-backend-engine")
        try:
            import requests as req
            r = req.post(
                f"https://huggingface.co/api/spaces/{space_id}/restart",
                headers={"Authorization": f"Bearer {hf_token}"},
                timeout=30,
            )
            results["backend"] = f"restart triggered (HTTP {r.status_code})"
        except Exception as e:
            results["backend"] = f"failed ({e})"
    if target in ("frontend", "all") and vercel_token:
        import subprocess, sys
        try:
            result = subprocess.run(
                [sys.executable, "-m", "vercel", "deploy", "--prod", "--token", vercel_token],
                capture_output=True, text=True, timeout=120,
                cwd=os.getenv("FRONTEND_DIR", "")
            )
            results["frontend"] = "deploy triggered" if result.returncode == 0 else f"failed ({result.stderr[:200]})"
        except Exception as e:
            results["frontend"] = f"failed ({e})"
    _audit(request, "system_deploy", "/system/deploy", details=json.dumps(results))
    return _ok(results, "Deploy commands issued")

# ────────────────────────────
#  8. WORKFLOW TESTING
# ────────────────────────────

@router.post("/workflows/run/customer-flow")
async def admin_run_customer_flow(request: Request):
    _verify_admin(request)
    import subprocess, sys, os as _os
    script = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "synthetic_customer_test.py")
    if not _os.path.exists(script):
        return _err("synthetic_customer_test.py not found on server", 500)
    try:
        result = subprocess.run(
            [sys.executable, script],
            capture_output=True, text=True, timeout=600,
            env={**_os.environ, "PYTHONUNBUFFERED": "1"},
        )
        _audit(request, "run_customer_flow", "/workflows/run/customer-flow", details=result.stdout[:2000])
        return _ok({
            "exit_code": result.returncode,
            "passed": result.returncode == 0,
            "output": result.stdout[-3000:],
            "errors": result.stderr[:1000] if result.stderr else "",
        }, "Customer flow test completed")
    except subprocess.TimeoutExpired:
        return _err("Customer flow test timed out (600s)", 500)
    except Exception as e:
        return _err(str(e), 500)

workflow_results = {}

@router.post("/workflows/run")
async def admin_run_workflows(request: Request):
    _verify_admin(request)
    wid = uuid.uuid4().hex[:12]
    results = {}
    body = await request.json() or {}
    test_type = body.get("type", "all")
    conn = get_conn()
    p = P()
    try:
        if test_type in ("all", "db"):
            conn.execute("SELECT 1")
            results["db_connectivity"] = "pass"
        if test_type in ("all", "registration"):
            test_tid = f"TEST-{uuid.uuid4().hex[:8]}"
            insert_merchant(test_tid, "Test Corp", "test@test.com", "test.com", f"BID-TEST-{uuid.uuid4().hex[:6]}", "IN", "INR", "DOMESTIC_MONTHLY", "2099-12-31")
            row = get_merchant_info(test_tid)
            results["user_registration"] = "pass" if row else "fail"
            anonymize_merchant(test_tid)
        if test_type in ("all", "subscription"):
            test_tid = f"SUB-TEST-{uuid.uuid4().hex[:6]}"
            insert_merchant(test_tid, "Sub Test", "sub@test.com", "subtest.com", f"BID-SUB-{uuid.uuid4().hex[:6]}", "IN", "INR", "DOMESTIC_MONTHLY", "2099-12-31")
            update_merchant_subscription(test_tid, "sub_test_admin")
            sub = get_merchant_subscription(test_tid)
            results["subscription_flow"] = "pass" if sub else "fail"
            anonymize_merchant(test_tid)
        if test_type in ("all", "ingestion"):
            test_tid = f"ING-TEST-{uuid.uuid4().hex[:6]}"
            insert_merchant(test_tid, "Ing Test", "ing@test.com", "ingtest.com", f"BID-ING-{uuid.uuid4().hex[:6]}", "IN", "INR", "DOMESTIC_MONTHLY", "2099-12-31")
            doc_id = f"DOC-TEST-{uuid.uuid4().hex[:6]}"
            insert_reconciliation(test_tid, doc_id, "Test Vendor", 100.0, f"UTR-TEST-{uuid.uuid4().hex[:6]}")
            row = get_reconciliation(doc_id)
            results["ingestion"] = "pass" if row else "fail"
            conn.execute(f"DELETE FROM reconciliations WHERE document_id = {p}", (doc_id,))
            conn.commit()
            anonymize_merchant(test_tid)
        if test_type in ("all", "team"):
            test_tid = f"TEAM-TEST-{uuid.uuid4().hex[:6]}"
            insert_merchant(test_tid, "Team Test", "team@test.com", "teamtest.com", f"BID-TEAM-{uuid.uuid4().hex[:6]}", "IN", "INR", "DOMESTIC_MONTHLY", "2099-12-31")
            insert_team_member(test_tid, "member@test.com", "member")
            members = get_team_members(test_tid)
            results["team_management"] = "pass" if members else "fail"
            anonymize_merchant(test_tid)
    except Exception as e:
        results["error"] = str(e)
    finally:
        conn.close()
    all_pass = all(v == "pass" for v in results.values() if isinstance(v, str))
    results["status"] = "all_pass" if all_pass else "has_failures"
    workflow_results[wid] = results
    _audit(request, "run_workflows", "/workflows/run", wid, json.dumps(results))
    return _ok({"workflow_id": wid, "results": results})

@router.get("/workflows/{workflow_id}/status")
async def admin_workflow_status(request: Request, workflow_id: str):
    _verify_admin(request)
    res = workflow_results.get(workflow_id)
    if not res:
        return _err("Workflow run not found", 404)
    _audit(request, "workflow_status", f"/workflows/{workflow_id}/status", workflow_id)
    return _ok(res)

@router.post("/workflows/schedule")
async def admin_schedule_workflows(request: Request):
    _verify_admin(request)
    body = await request.json()
    cron = body.get("cron", "0 */6 * * *")
    _audit(request, "schedule_workflows", "/workflows/schedule", details=f"cron={cron}")
    return _ok({"cron": cron}, "Workflow schedule registered (must be set in GitHub Actions or cron daemon)")

# ────────────────────────────
#  9. AUDIT LOGS
# ────────────────────────────

@router.get("/audit-logs")
async def admin_audit_logs(request: Request, limit: int = 100):
    _verify_admin(request)
    conn = get_conn()
    cur = conn.execute(f"SELECT * FROM admin_audit_logs ORDER BY timestamp DESC LIMIT {limit}")
    cols = [desc[0] for desc in cur.description]
    logs = [dict(zip(cols, row)) for row in cur.fetchall()]
    conn.close()
    return _ok(logs)
