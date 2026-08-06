import logging
import sys
import os
import uuid
import json
from datetime import datetime
from typing import List
import secrets
import httpx
import sentry_sdk
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, status, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, JSONResponse

# Load .env FIRST before any other imports that use env vars
from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
from tally_service import generate_tally_voucher_xml
from payment_service import (
    create_recurring_subscription,
    verify_razorpay_signature,
)
from support_agent import triage_query
from global_payments import EnterpriseBillingHub
from integrations.quickbooks import QuickBooksClient, XeroClient
from integrations.zoho_books import ZohoBooksClient
from integrations.netsuite import NetSuiteClient
from integrations.tally import generate_batch_tally_xml, generate_batch_zip
from approvals import ApprovalEngine
from feedback import process_feedback
from email_service import (
    send_welcome_email,
    send_payment_receipt,
    send_subscription_confirmation,
    send_trial_expiring,
    send_team_invite,
    send_subscription_cancelled,
    send_subscription_reactivated,
    send_payment_failed,
    send_account_deleted,
    _send_async,
    _layout,
)
from subscription import cancel_subscription, reactivate_subscription
from provisioning import provision_customer
from api_keys import create_api_key, regenerate_api_key, delete_api_key, get_api_key_status, validate_api_key, add_ip_to_whitelist, remove_ip_from_whitelist, log_api_usage, get_api_usage_logs
from database import (
    rate_limit_check, get_merchant, get_merchant_by_email, get_merchant_info, insert_merchant, anonymize_merchant,
    update_merchant_subscription, update_merchant_status, get_merchant_subscription,
    get_active_session, upsert_session,
    count_domain_reconciliations, insert_reconciliation, get_reconciliation, get_admin_stats,
    get_reconciliations_for_merchant, insert_team_member, get_team_members, remove_team_member,
    get_conn, P, log_admin_action, schedule_account_deletion,
    insert_po, get_pos, get_pos_by_vendor, insert_po_match, get_po_match_for_invoice,
    insert_expense, get_expenses,
    insert_approval, get_approvals, update_approval_status,
    get_approval_rules, insert_approval_rule, delete_approval_rule,
    get_unread_notifications, insert_notification, mark_notifications_read,
    get_team_member_role, get_team_members,
    upsert_oauth_token, get_oauth_token, get_oauth_providers, delete_oauth_token,
    # Trial counter
    get_trial_invoices_processed, increment_trial_invoices_processed, check_trial_limit, get_trial_usage,
    seed_pilot_merchant,
    split_multi_invoice_pdf,
    init_database,
)

from oauth import get_authorization_url, exchange_code

from admin_api import router as admin_router
from auth import router as auth_router

# Initialize Sentry Monitoring Shield (no-op if DSN is not set)
sentry_dsn = os.getenv("SENTRY_DSN")
if sentry_dsn:
    from sentry_sdk.integrations.fastapi import FastApiIntegration
    from sentry_sdk.integrations.starlette import StarletteIntegration
    sentry_sdk.init(
        dsn=sentry_dsn,
        environment=os.getenv("SENTRY_ENVIRONMENT", "production"),
        release="stackwell@2.0.0",
        traces_sample_rate=0.1,
        profiles_sample_rate=0.1,
        send_default_pii=False,
        integrations=[
            StarletteIntegration(transaction_style="endpoint"),
            FastApiIntegration(transaction_style="endpoint"),
        ],
    )

# Determine vault path: local Windows dev or Linux cloud container
VAULT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vault")
LOCAL_VAULT = r"D:\stackwell\stackwell-vault"
if os.path.exists(VAULT_DIR):
    sys.path.insert(0, VAULT_DIR)
else:
    sys.path.insert(0, LOCAL_VAULT)
    VAULT_DIR = LOCAL_VAULT
from ai_service import extract_invoice_metadata, extract_receipt_metadata, ALLOWED_EXTENSIONS

# Load limits dynamically from our secure .env master config
TRIAL_DAYS = int(os.getenv("TRIAL_DURATION_DAYS", 7))
TRIAL_MAX_DOCS = int(os.getenv("TRIAL_MAX_DOCUMENTS", 10))

RATE_LIMIT_PER_MINUTE = int(os.getenv("RATE_LIMIT_PER_MINUTE", 5))
SESSION_TIMEOUT_HOURS = int(os.getenv("SESSION_TIMEOUT_HOURS", 24))

# Initialize Logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)
logger = logging.getLogger("stackwell-backend")

def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"

app = FastAPI(
    title="Stackwell Core Engine",
    description="Production Gateway Stable Node - Financial Reconciliation API",
    version="2.0.0"
)

app.include_router(admin_router)
app.include_router(auth_router)

@app.on_event("startup")
async def startup_event():
    logger.info("Booting storage systems...")
    try:
        init_database()
        seed_pilot_merchant()
        logger.info("Storage subsystem ONLINE and fully synced.")
    except Exception as e:
        logger.critical(f"Storage system boot sequence failed: {str(e)}")



app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://stackwellautomation.online",
        "https://stackwell-frontend.vercel.app",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/api/v1/db-check")
async def db_check():
    """Diagnostic endpoint to check database connectivity."""
    import traceback
    result = {"status": "unknown", "use_pg": False, "pg_error": None, "sqlite_ok": False}
    
    # Check PostgreSQL
    db_url = os.getenv("DATABASE_URL")
    if db_url:
        result["use_pg"] = True
        try:
            import psycopg2
            conn = psycopg2.connect(db_url, sslmode='require', connect_timeout=5)
            conn.close()
            result["pg_ok"] = True
        except Exception as e:
            result["pg_ok"] = False
            result["pg_error"] = str(e)
    else:
        result["use_pg"] = False
        result["pg_error"] = "DATABASE_URL not set"
    
    # Check SQLite
    try:
        conn = get_conn()
        conn.execute("SELECT 1")
        conn.close()
        result["sqlite_ok"] = True
    except Exception as e:
        result["sqlite_ok"] = False
        result["sqlite_error"] = str(e)
    
    result["status"] = "ok" if result.get("pg_ok") or result.get("sqlite_ok") else "error"
    return result

@app.get("/")
async def read_root():
    return {
        "status": "ONLINE",
        "node": "STACKWELL-PROD-001",
        "version": "2.0.0",
        "ledger_isolation": "READY"
    }

def enforce_single_user_session(tenant_id: str, session_token: str):
    sub_id = get_merchant_subscription(tenant_id)
    if sub_id is None:
        # Trial user - no subscription id yet, continue with session enforcement
        pass
    elif sub_id and not sub_id.startswith("sub_mock_"):
        return
    existing = get_active_session(tenant_id)
    if existing and existing != session_token:
        raise HTTPException(
            status_code=403,
            detail="Trial Account Restriction: Active session detected elsewhere. Upgrade to multi-user Enterprise plan."
        )
    upsert_session(tenant_id, session_token)

async def verify_trial_and_subscription_gate(tenant_id: str, invoices_needed: int = 1):
    """
    Global trial gate - checks total invoices processed across ALL tabs.
    Blocks if user has used 10 invoices (or fewer if invoices_needed would exceed limit).
    Auto-creates a trial merchant if one doesn't exist (handles SQLite→PostgreSQL migration).
    """
    merchant = get_merchant(tenant_id)
    if not merchant:
        # Auto-create trial merchant (handles DB migration where old records were lost)
        expiry = (datetime.utcnow().replace(year=datetime.utcnow().year + 1)).isoformat()
        import hashlib
        biz_id = hashlib.md5(tenant_id.encode()).hexdigest()[:16].upper()
        insert_merchant(tenant_id, tenant_id, f"{tenant_id}@auto.stackwell", "", biz_id, "India", "INR", "TRIAL", expiry)
        merchant = get_merchant(tenant_id)
        if not merchant:
            raise HTTPException(status_code=403, detail="Unauthorized tenant token.")
    account_status, trial_expires_at, rzp_sub_id = merchant
    if rzp_sub_id and not rzp_sub_id.startswith("sub_mock_"):
        return True
    
    # Check global trial counter
    used = get_trial_invoices_processed(tenant_id)
    remaining = max(0, TRIAL_MAX_DOCS - used)
    
    if invoices_needed > remaining:
        update_merchant_status(tenant_id, "TRIAL_EXPIRED")
        return JSONResponse(
            status_code=402,
            content={
                "status": "paywall_locked",
                "detail": f"Trial limit reached: {used}/{TRIAL_MAX_DOCS} invoices used. Need {invoices_needed}, only {remaining} remaining. Please subscribe to continue."
            }
        )
    return True

@app.post("/api/v1/ingest")
async def ingest_document(
    request: Request,
    tenant_id: str = Form(...),
    session_token: str = Form(...),
    document_id: str = Form(...),
    counterparty: str = Form(...),
    amount: float = Form(...),
    file: UploadFile = File(...)
):
    logger.info(f"Incoming transaction stream initiated by Tenant: {tenant_id}")

    try:
        if not rate_limit_check(request.client.host, RATE_LIMIT_PER_MINUTE):
            raise HTTPException(status_code=429, detail="Rate limit exceeded. Please wait a minute before processing more files.")

        enforce_single_user_session(tenant_id, session_token)
        gate = await verify_trial_and_subscription_gate(tenant_id, invoices_needed=1)
        if isinstance(gate, JSONResponse):
            return gate
            
        file_ext = os.path.splitext(file.filename)[1].lower()
        if file_ext not in ALLOWED_EXTENSIONS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported file format '{file_ext}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}"
            )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Pre-processing error: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Pre-processing error: {str(e)}")

    try:
        # Read file
        file_bytes = await file.read()
        
        # Split multi-invoice PDF if needed
        invoices = split_multi_invoice_pdf(file_bytes, file.filename)
        
        # Limit to remaining trial credits
        used = get_trial_invoices_processed(tenant_id)
        remaining = max(0, TRIAL_MAX_DOCS - used)
        if len(invoices) > remaining:
            invoices = invoices[:remaining]
            logger.warning(f"Limited {len(invoices)} invoices to remaining trial credits ({remaining})")
        
        results = []
        for i, (inv_bytes, inv_filename) in enumerate(invoices):
            extracted_data = await extract_invoice_metadata(inv_bytes, inv_filename)
            
            doc_id = extracted_data.get("document_id", f"{document_id}-{i+1}" if len(invoices) > 1 else document_id)
            vendor = extracted_data.get("counterparty", counterparty)
            final_amount = extracted_data.get("amount", amount)
            
            mock_utr = f"UTR{int(datetime.utcnow().timestamp())}{i}SW"
            insert_reconciliation(tenant_id, doc_id, vendor, final_amount, mock_utr)
            
            # Increment global trial counter
            increment_trial_invoices_processed(tenant_id, 1)

            # PO matching
            try:
                pos = get_pos_by_vendor(tenant_id, vendor)
                if pos:
                    best_po = None
                    best_diff = float('inf')
                    for po in pos:
                        diff = abs(float(po[2]) - float(final_amount))
                        if diff < best_diff:
                            best_diff = diff
                            best_po = po
                    if best_po:
                        po_number, po_vendor, po_amount = best_po
                        amount_match = "match" if abs(float(po_amount) - float(final_amount)) < 0.01 else "mismatch"
                        vendor_match = "match" if vendor.lower() == po_vendor.lower() else "mismatch"
                        match_status = "matched" if amount_match == "match" and vendor_match == "match" else "partial"
                        insert_po_match(tenant_id, doc_id, po_number, match_status, amount_match, vendor_match, float(final_amount) - float(po_amount))
                else:
                    insert_po_match(tenant_id, doc_id, "", "no_po", "", "", 0)
            except Exception as e:
                logger.warning(f"PO matching error: {e}")
                insert_po_match(tenant_id, doc_id, "", "no_po", "", "", 0)
            
            results.append({"document_id": doc_id, "counterparty": vendor, "amount": final_amount, "utr": mock_utr})

        logger.info(f"Successfully committed {len(results)} transaction entries to database ledger.")
        
        first = results[0] if results else {}
        return {
            "status": "success",
            "processed": len(results),
            "results": results,
            "ledger_write": "SUCCESS",
            "trial_info": get_trial_usage(tenant_id),
            "metadata": {
                "vendor_name": first.get("counterparty", "Unknown"),
                "invoice_number": first.get("document_id", ""),
                "invoice_date": "",
                "currency": "USD",
                "total_amount": float(first.get("amount", 0)),
                "tax_amount": 0.0,
            }
        }

    except Exception as e:
        logger.error(f"Processing chain crashed down: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Internal core engine execution failure: {str(e)}"
        )

# --- TALLY ERP XML EXPORT GATEWAY ---
@app.get("/api/v1/export/tally/{document_id}")
async def export_to_tally(document_id: str):
    """
    Queries the ledger audit vault for a specific document_id, 
    compiles it into an accounting schema, and streams a clean XML payload.
    """
    logger.info(f"Received Tally XML compile instruction for document: {document_id}")
    
    try:
        row = get_reconciliation(document_id)
        if not row:
            logger.warning(f"Tally compiler failed: Document identifier {document_id} not found in ledger database.")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Requested transaction artifact does not exist."
            )
        counterparty, amount, utr_string = row
        
        # Trigger the XML compiler service
        xml_payload = generate_tally_voucher_xml(
            document_id=document_id,
            counterparty=counterparty,
            amount=amount,
            utr_allocated=utr_string or "PENDING"
        )
        
        # Stream the data back as an immediate application/xml file download attachment
        return Response(
            content=xml_payload,
            media_type="application/xml",
            headers={
                "Content-Disposition": f"attachment; filename=TALLY_{document_id}.xml",
                "Access-Control-Expose-Headers": "Content-Disposition"
            }
        )
        
    except HTTPException as he:
        raise he
    except Exception as e:
        logger.error(f"Tally orchestration gateway failed: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Tally export failed: {str(e)}")

@app.post("/api/v1/export/tally/batch")
async def export_to_tally_batch(request: Request):
    """Export multiple invoices to Tally XML (single file or ZIP)."""
    body = await request.json()
    document_ids = body.get("document_ids", [])
    fmt = body.get("format", "single_xml")
    if not document_ids:
        raise HTTPException(status_code=400, detail="document_ids required")
    invoices = []
    for doc_id in document_ids:
        row = get_reconciliation(doc_id)
        if row:
            invoices.append({"document_id": doc_id, "counterparty": row[0], "amount": row[1], "utr": row[2] or "PENDING"})
    if not invoices:
        raise HTTPException(status_code=404, detail="No matching documents found")
    if fmt == "zip":
        content = generate_batch_zip(invoices)
        media = "application/zip"
        disp = f"attachment; filename=TALLY_BATCH_{len(invoices)}.zip"
    else:
        content = generate_batch_tally_xml(invoices)
        if isinstance(content, str):
            content = content.encode("utf-8")
        media = "application/xml"
        disp = f"attachment; filename=TALLY_BATCH_{len(invoices)}.xml"
    return Response(content=content, media_type=media, headers={"Content-Disposition": disp, "Access-Control-Expose-Headers": "Content-Disposition"})

@app.post("/api/v1/ingest/batch")
async def ingest_batch(
    request: Request,
    tenant_id: str = Form(...),
    session_token: str = Form(...),
    files: List[UploadFile] = File(...),
):
    logger.info(f"Batch ingest: {len(files)} files from tenant {tenant_id}")
    enforce_single_user_session(tenant_id, session_token)
    gate = await verify_trial_and_subscription_gate(tenant_id, invoices_needed=len(files))
    if isinstance(gate, JSONResponse):
        return gate
    
    # Calculate total invoices across all files (including multi-invoice PDFs)
    total_invoices = 0
    file_data = []
    for file in files:
        file_bytes = await file.read()
        invoices = split_multi_invoice_pdf(file_bytes, file.filename)
        total_invoices += len(invoices)
        file_data.append((file, file_bytes, invoices))
    
    # Check if total invoices exceed remaining trial credits
    used = get_trial_invoices_processed(tenant_id)
    remaining = max(0, TRIAL_MAX_DOCS - used)
    if total_invoices > remaining:
        # Need to re-check gate with actual invoice count
        gate = await verify_trial_and_subscription_gate(tenant_id, invoices_needed=total_invoices)
        if isinstance(gate, JSONResponse):
            return gate
    
    results = []
    for file, file_bytes, invoices in file_data:
        file_ext = os.path.splitext(file.filename)[1].lower()
        if file_ext not in ALLOWED_EXTENSIONS:
            results.append({"filename": file.filename, "status": "SKIPPED", "reason": f"unsupported format '{file_ext}'"})
            continue
        
        file_results = []
        for i, (inv_bytes, inv_filename) in enumerate(invoices):
            try:
                extracted_data = await extract_invoice_metadata(inv_bytes, inv_filename)
                doc_id = extracted_data.get("document_id", f"BATCH-{uuid.uuid4().hex[:8].upper()}-{i+1}")
                vendor = extracted_data.get("counterparty", "Unknown")
                final_amount = extracted_data.get("amount", 0.0)
                mock_utr = f"UTR{int(datetime.utcnow().timestamp())}{i}SW"
                insert_reconciliation(tenant_id, doc_id, vendor, final_amount, mock_utr)
                increment_trial_invoices_processed(tenant_id, 1)
                
                try:
                    pos = get_pos_by_vendor(tenant_id, vendor)
                    if pos:
                        best_po = min(pos, key=lambda po: abs(float(po[2]) - float(final_amount)))
                        po_number, po_vendor, po_amount = best_po
                        amount_match = "match" if abs(float(po_amount) - float(final_amount)) < 0.01 else "mismatch"
                        vendor_match = "match" if vendor.lower() == po_vendor.lower() else "mismatch"
                        match_status = "matched" if amount_match == "match" and vendor_match == "match" else "partial"
                        insert_po_match(tenant_id, doc_id, po_number, match_status, amount_match, vendor_match, float(final_amount) - float(po_amount))
                    else:
                        insert_po_match(tenant_id, doc_id, "", "no_po", "", "", 0)
                except Exception:
                    insert_po_match(tenant_id, doc_id, "", "no_po", "", "", 0)
                
                file_results.append({"document_id": doc_id, "status": "RECONCILED", "amount": final_amount, "utr": mock_utr})
            except HTTPException as e:
                file_results.append({"status": "FAILED", "reason": e.detail})
            except Exception as e:
                file_results.append({"status": "FAILED", "reason": str(e)[:100]})
        
        results.append({"filename": file.filename, "invoices": file_results})

    return {"status": "COMPLETED", "total_files": len(files), "total_invoices_processed": sum(len(r.get("invoices", [])) for r in results), "results": results, "trial_info": get_trial_usage(tenant_id)}

@app.post("/api/v1/po/create")
async def create_po(request: Request):
    body = await request.json()
    tenant_id = body.get("tenant_id")
    po_number = body.get("po_number")
    vendor = body.get("vendor")
    amount = body.get("amount")
    description = body.get("description", "")
    if not all([tenant_id, po_number, vendor, amount is not None]):
        raise HTTPException(status_code=400, detail="tenant_id, po_number, vendor, and amount required")
    insert_po(tenant_id, po_number, vendor, float(amount), description)
    return {"status": "success", "message": f"PO {po_number} created"}

@app.get("/api/v1/po/list")
async def list_pos(request: Request):
    tenant_id = request.query_params.get("tenant_id")
    if not tenant_id:
        raise HTTPException(status_code=400, detail="tenant_id required")
    rows = get_pos(tenant_id)
    pos = [{"id": r[0], "po_number": r[1], "vendor": r[2], "amount": r[3], "description": r[4], "status": r[5], "created_at": r[6]} for r in rows]
    return {"status": "success", "pos": pos}

@app.post("/api/v1/expenses/upload")
async def upload_expense(request: Request, tenant_id: str = Form(...), file: UploadFile = File(...)):
    # Trial gate for expenses
    gate = await verify_trial_and_subscription_gate(tenant_id, invoices_needed=1)
    if isinstance(gate, JSONResponse):
        return gate
    
    file_ext = os.path.splitext(file.filename)[1].lower()
    if file_ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported format '{file_ext}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}")
    try:
        file_bytes = await file.read()
        data = await extract_receipt_metadata(file_bytes, file.filename)
        vendor = data.get("vendor", "Unknown")
        amount = float(data.get("amount", 0))
        date = data.get("date", "")
        category = data.get("category", "")
        insert_expense(tenant_id, vendor, amount, date, category, file.filename)
        
        # Increment global trial counter
        increment_trial_invoices_processed(tenant_id, 1)
        
        return {
            "status": "success",
            "expense": {"vendor": vendor, "amount": amount, "date": date, "category": category},
            "trial_info": get_trial_usage(tenant_id)
        }
    except Exception as e:
        logger.error(f"Expense upload failed: {e}")
        raise HTTPException(status_code=500, detail="Expense extraction failed")

@app.get("/api/v1/expenses/list")
async def list_expenses(request: Request):
    tenant_id = request.query_params.get("tenant_id")
    if not tenant_id:
        raise HTTPException(status_code=400, detail="tenant_id required")
    limit = int(request.query_params.get("limit", 50))
    offset = int(request.query_params.get("offset", 0))
    rows, total = get_expenses(tenant_id, limit, offset)
    expenses = [
        {"id": r[0], "vendor": r[1], "amount": r[2], "date": r[3], "category": r[4],
         "receipt_url": r[5], "status": r[6], "created_at": r[7]}
        for r in rows
    ]
    return {"status": "success", "expenses": expenses, "total": total}

# --- ABUSE-PROOF REGISTRATION GATEWAY ---
@app.post("/api/v1/auth/signup")
async def register_merchant(payload: dict):
    """
    Registers a new corporate tenant using their chosen country and government business ID.
    Creates the user in Supabase Auth via Admin API with email_confirm=true (no email sent).
    """
    email = payload.get("email")
    password = payload.get("password")
    company_name = payload.get("company_name")
    country = payload.get("country", "India")
    business_id = payload.get("business_id", "").strip().upper()
    
    if not email or not company_name or not business_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing required registration fields (email, company_name, business_id)."
        )
    if not password or len(password) < 6:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must be at least 6 characters."
        )
    
    # Create user in Supabase Auth via Admin API (unconfirmed — email verification required)
    service_key = os.getenv("SUPABASE_SERVICE_KEY")
    if not service_key:
        raise HTTPException(status_code=500, detail="Server auth not configured.")
    supabase_url = os.getenv("SUPABASE_URL", "https://fmwkbdrwczcdbxpmeewv.supabase.co")
    try:
        import httpx
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.post(
                f"{supabase_url}/auth/v1/admin/users",
                headers={"apikey": service_key, "Authorization": f"Bearer {service_key}"},
                json={"email": email, "password": password},
            )
            if r.status_code == 409:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="An account with this email already exists. Please log in instead."
                )
            if r.status_code != 200:
                logger.error(f"Supabase user creation failed: {r.status_code} {r.text[:200]}")
                raise HTTPException(status_code=500, detail="Failed to create account. Please try again.")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Supabase user creation error: {e}")
        raise HTTPException(status_code=500, detail="Failed to create account. Please try again.")
        
    tier = "STACKWELL_PRO"
    currency = "USD"
    
    trial_expiry = "2099-12-31T23:59:59"
    generated_tenant_id = f"MERCH-{uuid.uuid4().hex[:8].upper()}"
    
    try:
        insert_merchant(generated_tenant_id, company_name, email, email.split("@")[-1],
                        business_id, country, currency, tier, trial_expiry)
        rzp_contract = create_recurring_subscription(
            tenant_id=generated_tenant_id,
            email=email,
        )
        update_merchant_subscription(generated_tenant_id, rzp_contract["subscription_id"])
        
        logger.info(f"Initialized auto-charge contract token [{rzp_contract['subscription_id']}] for {company_name}")

        # Send confirmation email via Zoho SMTP
        try:
            confirm_token = secrets.token_urlsafe(32)
            p = P()
            conn2 = get_conn()
            conn2.execute(f"INSERT INTO email_confirmations (email, token) VALUES ({p}, {p})", (email, confirm_token))
            conn2.commit()
            conn2.close()
            base_url = os.getenv("BASE_URL", "https://stackwellautomation.online")
            confirm_link = f"{base_url}/api/v1/auth/confirm-email?token={confirm_token}&email={email}"
            _send_async(email, "Confirm your Stackwell email address", _layout(f"""
            <h1>Confirm your email</h1>
            <p>Click the button below to confirm your email address and activate your account.</p>
            <a class="btn" href="{confirm_link}">Confirm Email</a>
            <p style="margin-top:16px;font-size:14px;color:#64748b;">This link expires in 24 hours. If you did not sign up, you can ignore this email.</p>
            """))
            logger.info(f"Confirmation email sent to {email}")
        except Exception as e:
            logger.warning(f"Confirmation email failed: {e}")

        # Fire welcome email as best-effort
        try:
            send_welcome_email(email, company_name, generated_tenant_id, trial_expiry)
        except Exception as e:
            logger.warning(f"Welcome email failed: {e}")

        return {
            "status": "SUCCESS",
            "tenant_id": generated_tenant_id,
            "subscription_tier": tier,
            "currency": currency,
            "razorpay_subscription_id": rzp_contract["subscription_id"],
            "trial_expires_at": trial_expiry,
            "message": "Account created. Check your email for the confirmation link."
        }
        
    except Exception as e:
        err_msg = str(e).lower()
        if "unique" in err_msg or "integrity" in err_msg or "duplicate" in err_msg:
            logger.warning(f"Registration blocked: Duplicate corporate business identifier detected: {business_id}")
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This government business registration number has already claimed an active or historical 7-day free trial on this platform."
            )
        logger.error(f"Onboarding system runtime fault: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to initialize tenant profile."
        )

@app.post("/api/v1/auth/social-signup")
async def social_signup(payload: dict):
    """Creates or returns a merchant record after social (Google/LinkedIn) login."""
    email = payload.get("email", "").strip().lower()
    name = payload.get("name", "User")
    if not email:
        raise HTTPException(status_code=400, detail="Email is required.")
    existing = get_merchant_by_email(email)
    if existing:
        if existing[4] == "PENDING_DELETION":
            raise HTTPException(status_code=403, detail="This account is scheduled for deletion.")
        return {"status": "EXISTS", "tenant_id": existing[0], "company_name": existing[1]}
    tenant_id = f"SOCIAL-{uuid.uuid4().hex[:8].upper()}"
    business_id = f"SOCIAL-{uuid.uuid4().hex[:8].upper()}"
    trial_expiry = "2099-12-31T23:59:59"
    try:
        insert_merchant(tenant_id, name, email, email.split("@")[-1],
                        business_id, "Unknown", "USD", "STACKWELL_PRO", trial_expiry)
        logger.info(f"Social signup: created merchant {tenant_id} for {email}")
    except Exception as e:
        logger.error(f"Social signup failed: {e}")
        raise HTTPException(status_code=500, detail="Failed to create account.")
    try:
        send_welcome_email(email, name, tenant_id, trial_expiry)
    except Exception:
        pass
    return {"status": "CREATED", "tenant_id": tenant_id, "company_name": name}

@app.post("/api/v1/auth/request-deletion")
async def request_deletion(request: Request):
    try:
        body = await request.json()
        tenant_id = body.get("tenant_id") or body.get("merchant_id")
        email = body.get("email", "")
        if not tenant_id:
            return JSONResponse(status_code=400, content={"status": "error", "message": "tenant_id required"})
        schedule_account_deletion(tenant_id, email)
        try:
            if email:
                send_account_deleted(email, "User requested deletion, cancellation within 7 days")
        except Exception as e:
            logger.warning(f"Deletion notification email failed: {e}")
        return JSONResponse(status_code=200, content={"status": "success", "message": "Account scheduled for deletion. Subscription cancelled within 7 days."})
    except Exception as e:
        logger.error(f"Account deletion error: {e}")
        return JSONResponse(status_code=500, content={"status": "error", "message": str(e)})

@app.post("/api/v1/webhooks/razorpay")
async def razorpay_webhook(request: Request):
    """
    Handle Razorpay webhook events with signature verification.
    Uses raw request body for accurate HMAC verification.
    """
    try:
        raw_body = await request.body()
        payload = json.loads(raw_body)
        signature = request.headers.get('X-Razorpay-Signature')
        if not signature:
            return JSONResponse(status_code=400, content={"status": "error", "message": "Missing signature"})
        if not verify_razorpay_signature(raw_body.decode('utf-8') if isinstance(raw_body, bytes) else raw_body, signature):
            return JSONResponse(status_code=400, content={"status": "error", "message": "Invalid signature"})

        event = payload.get('event')
        entity = payload.get('payload', {}).get('subscription', {}).get('entity', {})
        notes = entity.get('notes', {})
        tenant_id = notes.get('tenant_id') or notes.get('merchant_id')

        if event == 'subscription.charged':
            sub_id = entity.get('id')
            if tenant_id:
                update_merchant_subscription(tenant_id, sub_id)
                update_merchant_status(tenant_id, 'ACTIVE')
                provision_customer(tenant_id, 'razorpay')
                # Send payment receipt + confirmation
                info = get_merchant_info(tenant_id)
                if info:
                    cname, cemail, ccountry, ctier, _ = info
                    plan = "Stackwell Pro"
                    currency = "USD"
                    amount = 499
                    if cemail:
                        try: send_payment_receipt(cemail, cname, amount, currency, plan, sub_id)
                        except Exception as e: logger.warning(f"Payment receipt email failed: {e}")
                        try: send_subscription_confirmation(cemail, cname, plan, amount, currency)
                        except Exception as e: logger.warning(f"Confirmation email failed: {e}")
                logger.info(f"Razorpay subscription activated + provisioned: {tenant_id}")
        elif event == 'subscription.activated':
            if tenant_id:
                update_merchant_status(tenant_id, 'ACTIVE')
                logger.info(f"Razorpay subscription became active: {tenant_id}")
        elif event == 'subscription.cancelled':
            if tenant_id:
                update_merchant_status(tenant_id, 'CANCELLED')
                info = get_merchant_info(tenant_id)
                if info and info[1]:
                    try: send_subscription_cancelled(info[1], info[0])
                    except Exception as e: logger.warning(f"Cancellation email failed: {e}")
                logger.info(f"Razorpay subscription cancelled: {tenant_id}")
        elif event == 'payment.failed':
            logger.warning(f"Razorpay payment failed: {tenant_id}")
            if tenant_id:
                info = get_merchant_info(tenant_id)
                if info and info[1]:
                    try: send_payment_failed(info[1], info[0])
                    except Exception as e: logger.warning(f"Payment failed email failed: {e}")
        elif event == 'subscription.pending':
            if tenant_id:
                update_merchant_status(tenant_id, 'PENDING')
                logger.info(f"Razorpay subscription payment pending: {tenant_id}")
        elif event in ('payment.retry_1.failed', 'payment.retry_2.failed', 'payment.retry_3.failed'):
            logger.warning(f"Razorpay dunning retry failed: {tenant_id}")
            if tenant_id:
                info = get_merchant_info(tenant_id)
                if info and info[1]:
                    try: send_payment_failed(info[1], info[0])
                    except Exception as e: logger.warning(f"Dunning failed email error: {e}")
        elif event == 'payment.retry_1.success':
            logger.info(f"Razorpay dunning retry succeeded: {tenant_id}")
            if tenant_id:
                update_merchant_status(tenant_id, 'ACTIVE')

        return JSONResponse(status_code=200, content={"status": "success", "event": event})
    except Exception as e:
        logger.error(f"Razorpay webhook error: {str(e)}")
        return JSONResponse(status_code=500, content={"status": "error", "message": str(e)})


@app.post("/api/v1/webhooks/sentry")
async def sentry_webhook(request: Request):
    try:
        payload = await request.json()
        event = payload.get("event", {})
        message = event.get("message", "") or event.get("title", "Sentry error")
        title = event.get("title", event.get("exception", {}).get("values", [{}])[0].get("type", "Sentry error"))
        logger.info(f"Sentry webhook received: {title}")
        # Classify and patch asynchronously
        from issue_detector import classify_issue
        from auto_patcher import patch
        from email_service import send_email
        classification = classify_issue(message, title)
        result = patch({"title": title, "message": message, "classification": classification})
        body = f"""Stackwell Real-Time Alert — Sentry

Issue: {title}
Details: {message}
Classification: {classification.get('type', 'unknown')}
Severity: {classification.get('severity', 'unknown')}

Auto-Fix Applied: {result.get('fix_applied', 'none')}
Status: {"Success" if result.get("success") else "Failed"}
Result: {result.get('result', {}).get('message', result.get('error', 'N/A'))}

Timestamp: {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')} UTC"""
        try:
            send_email("sayanrockz222@gmail.com", f"[Stackwell Alert] Sentry: {title[:60]}", body)
        except Exception:
            pass
        return JSONResponse(status_code=200, content={"status": "processed"})
    except Exception as e:
        logger.error(f"Sentry webhook error: {e}")
        return JSONResponse(status_code=200, content={"status": "received"})


@app.post("/api/v1/webhooks/betteruptime")
async def betteruptime_webhook(request: Request):
    try:
        payload = await request.json()
        data = payload.get("data", {})
        attrs = data.get("attributes", data)
        monitor_name = attrs.get("pronounceable_name", attrs.get("monitor_name", "Unknown"))
        status = attrs.get("status", attrs.get("monitor_status", "unknown"))
        cause = attrs.get("cause", attrs.get("reason", status))
        logger.info(f"BetterUptime webhook: {monitor_name} = {status}")
        from email_service import send_email
        subject = f"[Stackwell Alert] BetterUptime: {monitor_name} is {status}"
        body = f"""Stackwell Real-Time Alert — BetterUptime

Monitor: {monitor_name}
Status: {status}
Cause: {cause}
Timestamp: {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')} UTC

Auto-recovery: Business Patcher will attempt fix in next cycle."""
        try:
            send_email("sayanrockz222@gmail.com", subject, body)
        except Exception:
            pass
        return JSONResponse(status_code=200, content={"status": "received"})
    except Exception as e:
        logger.error(f"BetterUptime webhook error: {e}")
        return JSONResponse(status_code=200, content={"status": "received"})


@app.post("/api/v1/payments/razorpay/checkout")
async def razorpay_checkout(request: Request):
    """
    Create a $499/month Razorpay subscription.
    """
    try:
        body = await request.json()
        merchant_id = body.get('merchant_id') or body.get('tenant_id')
        email = body.get('email', '')
        if not merchant_id:
            return JSONResponse(status_code=400, content={"status": "error", "message": "merchant_id required"})
        result = create_recurring_subscription(tenant_id=merchant_id, email=email)
        return JSONResponse(status_code=200, content={"status": "success", "gateway": "razorpay", "subscription_id": result.get('subscription_id'), "mode": result.get('status', 'MOCK_MODE')})
    except Exception as e:
        logger.error(f"Razorpay checkout error: {str(e)}")
        return JSONResponse(status_code=500, content={"status": "error", "message": str(e)})

@app.post("/api/v1/support/triage")
async def support_triage_endpoint(email: str, message: str, name: str = "", source: str = ""):
    try:
        logger.info(f"Support contact from {name or email} (source: {source or 'web'})")
        return triage_query(email, message)
    except Exception as e:
        logger.error(f"Support triage error: {str(e)}")
        return JSONResponse(status_code=500, content={"status": "error", "message": str(e)})

@app.get("/api/v1/demo/status")
async def demo_status():
    return {"demo_mode_enabled": True, "max_free_uploads": 10, "current_usage": 0}

@app.get("/api/v1/user/portal-summary")
async def portal_summary(request: Request):
    tenant_id = request.query_params.get("tenant_id") or request.query_params.get("merchant_id")
    if not tenant_id:
        return JSONResponse(status_code=400, content={"status": "error", "message": "tenant_id required"})
    try:
        conn = get_conn()
        p = P()
        last_invoice = None
        rows = conn.execute(f"""
            SELECT document_id, counterparty, amount, reconciled_at
            FROM reconciliations WHERE tenant_id = {p}
            ORDER BY reconciled_at DESC LIMIT 1
        """, (tenant_id,)).fetchone()
        if rows:
            last_invoice = {"document_id": rows[0], "counterparty": rows[1], "amount": rows[2], "date": rows[3].isoformat() if rows[3] else None}
        processed = count_domain_reconciliations(tenant_id)
        pending = conn.execute(f"SELECT COUNT(*) FROM team_members WHERE tenant_id = {p} AND status = 'pending'", (tenant_id,)).fetchone()[0]
        conn.close()
        return {
            "status": "success",
            "data": {
                "last_invoice": last_invoice,
                "trial_credits_remaining": max(0, TRIAL_MAX_DOCS - processed),
                "trial_max": TRIAL_MAX_DOCS,
                "pending_team_invites": pending,
                "unread_feedback": 0,
            }
        }
    except Exception as e:
        logger.error(f"Portal summary error: {e}")
        return JSONResponse(status_code=500, content={"status": "error", "message": str(e)})

billing_hub = EnterpriseBillingHub()

@app.post("/api/v1/payments/create-invoice")
async def create_invoice_endpoint(company_name: str, client_email: str, plan_tier: str = "GLOBAL_PREMIUM"):
    try:
        return billing_hub.generate_compliant_wire_contract(company_name, client_email, plan_tier)
    except Exception as e:
        logger.error(f"Create invoice error: {str(e)}")
        return JSONResponse(status_code=500, content={"status": "error", "message": str(e)})

@app.post("/api/v1/payments/generate-contract")
async def generate_contract_endpoint(payload: dict):
    try:
        company_name = payload.get("company_name")
        client_email = payload.get("client_email")
        plan_tier = payload.get("plan_tier", "STACKWELL_PRO")
        if not company_name or not client_email:
            raise HTTPException(status_code=400, detail="company_name and client_email are required.")
        return billing_hub.generate_compliant_wire_contract(company_name, client_email, plan_tier)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Generate contract error: {str(e)}")
        return JSONResponse(status_code=500, content={"status": "error", "message": str(e)})

@app.post("/api/v1/integrations/quickbooks/invoice")
async def quickbooks_create_invoice(request: Request):
    """Push an extracted invoice to QuickBooks Online."""
    try:
        body = await request.json()
        access_token = body.get("access_token")
        company_id = body.get("company_id")
        tenant_id = body.get("tenant_id")
        invoice_data = body.get("invoice_data")
        sandbox = body.get("sandbox", False)
        if tenant_id and not access_token:
            tok = get_oauth_token(tenant_id, "quickbooks")
            if tok:
                access_token = tok["access_token"]
                if not company_id:
                    company_id = tok.get("scopes", "")
        if not access_token or not company_id or not invoice_data:
            return JSONResponse(status_code=400, content={"status": "error", "message": "access_token/tenant_id, company_id, invoice_data required"})
        try:
            qb = QuickBooksClient(access_token, company_id, sandbox=sandbox)
            result = qb.create_invoice(invoice_data)
            qb_id = result.get("Invoice", {}).get("Id", "unknown")
            logger.info(f"QuickBooks invoice created: {qb_id}")
            return JSONResponse(status_code=200, content={"status": "success", "quickbooks_id": qb_id, "result": result})
        except httpx.HTTPStatusError as he:
            logger.error(f"QuickBooks HTTP error: {he.response.status_code} {he.response.text}")
            return JSONResponse(status_code=502, content={"status": "error", "message": f"QuickBooks API error: {he.response.status_code}", "detail": he.response.text})
        except Exception as inner:
            logger.error(f"QuickBooks API call failed: {inner}")
            return JSONResponse(status_code=502, content={"status": "error", "message": str(inner)})
    except Exception as e:
        return JSONResponse(status_code=500, content={"status": "error", "message": str(e)})

@app.post("/api/v1/integrations/xero/invoice")
async def xero_create_invoice(request: Request):
    """Push an extracted invoice to Xero."""
    try:
        body = await request.json()
        access_token = body.get("access_token")
        xero_tenant = body.get("tenant_id")
        invoice_data = body.get("invoice_data")
        mtenant = body.get("merchant_id")
        if mtenant and not access_token:
            tok = get_oauth_token(mtenant, "xero")
            if tok:
                access_token = tok["access_token"]
                if not xero_tenant:
                    xero_tenant = tok.get("scopes", "")
        if not access_token or not xero_tenant or not invoice_data:
            return JSONResponse(status_code=400, content={"status": "error", "message": "access_token/merchant_id, tenant_id, invoice_data required"})
        try:
            xero = XeroClient(access_token, xero_tenant)
            result = xero.create_invoice(invoice_data)
            xero_id = result.get("Invoices", [{}])[0].get("InvoiceID", "unknown")
            logger.info(f"Xero invoice created: {xero_id}")
            return JSONResponse(status_code=200, content={"status": "success", "xero_id": xero_id, "result": result})
        except httpx.HTTPStatusError as he:
            logger.error(f"Xero HTTP error: {he.response.status_code} {he.response.text}")
            return JSONResponse(status_code=502, content={"status": "error", "message": f"Xero API error: {he.response.status_code}", "detail": he.response.text})
        except Exception as inner:
            logger.error(f"Xero API call failed: {inner}")
            return JSONResponse(status_code=502, content={"status": "error", "message": str(inner)})
    except Exception as e:
        return JSONResponse(status_code=500, content={"status": "error", "message": str(e)})

@app.post("/api/v1/integrations/zoho-books/invoice")
async def zoho_books_create_invoice(request: Request):
    """Push an extracted invoice to Zoho Books."""
    try:
        body = await request.json()
        access_token = body.get("access_token")
        organization_id = body.get("organization_id")
        mtenant = body.get("tenant_id") or body.get("merchant_id")
        invoice_data = body.get("invoice_data")
        if mtenant and not access_token:
            tok = get_oauth_token(mtenant, "zoho-books")
            if tok:
                access_token = tok["access_token"]
                if not organization_id:
                    organization_id = tok.get("scopes", "")
        if not access_token or not organization_id or not invoice_data:
            return JSONResponse(status_code=400, content={"status": "error", "message": "access_token/merchant_id, organization_id, invoice_data required"})
        try:
            zb = ZohoBooksClient(access_token, organization_id)
            result = zb.create_invoice(invoice_data)
            inv_id = result.get("invoice", {}).get("invoice_id", "unknown")
            logger.info(f"Zoho Books invoice created: {inv_id}")
            return JSONResponse(status_code=200, content={"status": "success", "zoho_books_id": inv_id, "result": result})
        except httpx.HTTPStatusError as he:
            logger.error(f"Zoho Books HTTP error: {he.response.status_code} {he.response.text}")
            return JSONResponse(status_code=502, content={"status": "error", "message": f"Zoho Books API error: {he.response.status_code}", "detail": he.response.text})
        except Exception as inner:
            logger.error(f"Zoho Books API call failed: {inner}")
            return JSONResponse(status_code=502, content={"status": "error", "message": str(inner)})
    except Exception as e:
        return JSONResponse(status_code=500, content={"status": "error", "message": str(e)})

@app.post("/api/v1/integrations/netsuite/invoice")
async def netsuite_create_invoice(request: Request):
    """Push an extracted invoice to NetSuite."""
    try:
        body = await request.json()
        access_token = body.get("access_token")
        account_id = body.get("account_id")
        mtenant = body.get("tenant_id") or body.get("merchant_id")
        invoice_data = body.get("invoice_data")
        if mtenant and not access_token:
            tok = get_oauth_token(mtenant, "netsuite")
            if tok:
                access_token = tok["access_token"]
                if not account_id:
                    account_id = tok.get("scopes", "")
        if not access_token or not account_id or not invoice_data:
            return JSONResponse(status_code=400, content={"status": "error", "message": "access_token/merchant_id, account_id, invoice_data required"})
        try:
            ns = NetSuiteClient(access_token, account_id)
            result = ns.create_invoice(invoice_data)
            ns_id = result.get("id", "unknown")
            logger.info(f"NetSuite invoice created: {ns_id}")
            return JSONResponse(status_code=200, content={"status": "success", "netsuite_id": ns_id, "result": result})
        except httpx.HTTPStatusError as he:
            logger.error(f"NetSuite HTTP error: {he.response.status_code} {he.response.text}")
            return JSONResponse(status_code=502, content={"status": "error", "message": f"NetSuite API error: {he.response.status_code}", "detail": he.response.text})
        except Exception as inner:
            logger.error(f"NetSuite API call failed: {inner}")
            return JSONResponse(status_code=502, content={"status": "error", "message": str(inner)})
    except Exception as e:
        return JSONResponse(status_code=500, content={"status": "error", "message": str(e)})

# --- OAuth endpoints ---

@app.post("/api/v1/auth/oauth/init")
async def oauth_init(request: Request):
    """Return the authorization URL for a given provider."""
    body = await request.json()
    provider = body.get("provider")
    tenant_id = body.get("tenant_id")
    account_id = body.get("account_id")
    if not provider or not tenant_id:
        return JSONResponse(status_code=400, content={"status": "error", "message": "provider and tenant_id required"})
    state = f"{provider}|{tenant_id}"
    try:
        url = get_authorization_url(provider, state, account_id=account_id)
        return {"status": "ok", "auth_url": url}
    except ValueError as e:
        return JSONResponse(status_code=400, content={"status": "error", "message": str(e)})

@app.post("/api/v1/auth/oauth/callback")
async def oauth_callback(request: Request):
    """Exchange authorization code for tokens and store them."""
    body = await request.json()
    code = body.get("code")
    state = body.get("state")
    if not code or not state:
        return JSONResponse(status_code=400, content={"status": "error", "message": "code and state required"})
    parts = state.split("|")
    if len(parts) != 2:
        return JSONResponse(status_code=400, content={"status": "error", "message": "Invalid state"})
    provider, tenant_id = parts
    account_id = body.get("account_id")
    try:
        token_data = await exchange_code(provider, code, account_id=account_id)
        access_token = token_data.get("access_token")
        refresh_token = token_data.get("refresh_token")
        expires_in = token_data.get("expires_in")
        scopes = token_data.get("scope", "")
        expires_at = None
        if expires_in:
            from datetime import datetime, timedelta, timezone
            expires_at = (datetime.now(timezone.utc) + timedelta(seconds=int(expires_in))).isoformat()
        upsert_oauth_token(tenant_id, provider, access_token, refresh_token, expires_at, scopes)
        return {"status": "success", "provider": provider}
    except httpx.HTTPStatusError as he:
        logger.error(f"OAuth token exchange failed for {provider}: {he.response.text}")
        return JSONResponse(status_code=502, content={"status": "error", "message": f"Token exchange failed: {he.response.text}"})
    except Exception as e:
        logger.error(f"OAuth callback error for {provider}: {e}")
        return JSONResponse(status_code=500, content={"status": "error", "message": str(e)})

@app.get("/api/v1/auth/oauth/status")
async def oauth_status(tenant_id: str):
    """Return which providers have tokens stored."""
    providers = get_oauth_providers(tenant_id)
    return {"status": "ok", "providers": providers}

@app.delete("/api/v1/auth/oauth/tokens/{provider}")
async def oauth_disconnect(provider: str, tenant_id: str):
    """Delete stored tokens for a provider."""
    delete_oauth_token(tenant_id, provider)
    return {"status": "ok", "message": f"Disconnected {provider}"}

@app.post("/api/v1/e-invoice/validate")
async def validate_e_invoice(request: Request):
    try:
        from e_invoicing import EUInvoiceCompliance
        body = await request.json()
        result = EUInvoiceCompliance.validate_eu_invoice(body)
        return JSONResponse(status_code=200, content=result)
    except Exception as e:
        logger.error(f"E-invoice validation error: {str(e)}")
        return JSONResponse(status_code=500, content={"status": "error", "message": str(e)})

@app.get("/api/v1/approvals/list")
async def list_approvals(request: Request):
    tenant_id = request.query_params.get("tenant_id")
    status = request.query_params.get("status", "pending")
    if not tenant_id:
        raise HTTPException(status_code=400, detail="tenant_id required")
    rows = get_approvals(tenant_id, status)
    items = [{"id": r[0], "item_type": r[1], "item_id": r[2], "vendor": r[3], "amount": r[4],
              "submitted_by": r[5], "submitted_by_email": r[6], "status": r[7],
              "rejection_reason": r[8], "reviewed_by": r[9], "reviewed_at": r[10], "created_at": r[11]}
             for r in rows]
    return {"status": "success", "approvals": items}

@app.post("/api/v1/approvals/{approval_id}/approve")
async def approve_item(request: Request, approval_id: int):
    body = await request.json()
    tenant_id = body.get("tenant_id")
    reviewed_by = body.get("reviewed_by", "")
    if not tenant_id or not reviewed_by:
        raise HTTPException(status_code=400, detail="tenant_id and reviewed_by required")
    update_approval_status(approval_id, "approved", reviewed_by)
    try:
        row = get_approvals(tenant_id, "approved")
        for r in row:
            if r[0] == approval_id:
                email = r[6]
                if email:
                    insert_notification(tenant_id, email, approval_id, "approved", f"Your item has been approved by {reviewed_by}")
                break
    except Exception:
        pass
    return {"status": "success", "message": "Approved"}

@app.post("/api/v1/approvals/{approval_id}/reject")
async def reject_item(request: Request, approval_id: int):
    body = await request.json()
    tenant_id = body.get("tenant_id")
    reviewed_by = body.get("reviewed_by", "")
    reason = body.get("reason", "No reason provided")
    if not tenant_id or not reviewed_by:
        raise HTTPException(status_code=400, detail="tenant_id and reviewed_by required")
    update_approval_status(approval_id, "rejected", reviewed_by, reason)
    try:
        rows = get_approvals(tenant_id, "rejected")
        for r in rows:
            if r[0] == approval_id:
                email = r[6]
                if email:
                    insert_notification(tenant_id, email, approval_id, "rejected", f"Your item was rejected by {reviewed_by}: {reason}")
                break
    except Exception:
        pass
    return {"status": "success", "message": "Rejected"}

@app.post("/api/v1/approvals/submit")
async def submit_for_approval(request: Request):
    body = await request.json()
    tenant_id = body.get("tenant_id")
    item_type = body.get("item_type")
    item_id = body.get("item_id")
    vendor = body.get("vendor", "")
    amount = float(body.get("amount", 0))
    submitted_by = body.get("submitted_by", "")
    submitted_by_email = body.get("submitted_by_email", "")
    if not all([tenant_id, item_type, item_id, submitted_by]):
        raise HTTPException(status_code=400, detail="tenant_id, item_type, item_id, submitted_by required")
    insert_approval(tenant_id, item_type, item_id, vendor, amount, submitted_by, submitted_by_email)
    admins = get_team_members(tenant_id)
    try:
        for m in admins:
            if m[2] in ("admin", "owner"):
                insert_notification(tenant_id, m[1], 0, "pending", f"New {item_type} submitted by {submitted_by} needs approval")
    except Exception:
        pass
    return {"status": "success", "message": "Submitted for approval"}

@app.get("/api/v1/approvals/rules")
async def list_rules(request: Request):
    tenant_id = request.query_params.get("tenant_id")
    if not tenant_id:
        raise HTTPException(status_code=400, detail="tenant_id required")
    rows = get_approval_rules(tenant_id)
    rules = [{"id": r[0], "name": r[1], "field": r[2], "operator": r[3], "value": r[4],
              "approver_role": r[5], "priority": r[6], "enabled": r[7], "created_at": r[8]} for r in rows]
    return {"status": "success", "rules": rules}

@app.post("/api/v1/approvals/rules")
async def create_rule(request: Request):
    body = await request.json()
    tenant_id = body.get("tenant_id")
    name = body.get("name")
    field = body.get("field")
    operator = body.get("operator")
    value = body.get("value")
    approver_role = body.get("approver_role", "admin")
    priority = int(body.get("priority", 0))
    if not all([tenant_id, name, field, operator, value]):
        raise HTTPException(status_code=400, detail="tenant_id, name, field, operator, value required")
    insert_approval_rule(tenant_id, name, field, operator, value, approver_role, priority)
    return {"status": "success", "message": "Rule created"}

@app.delete("/api/v1/approvals/rules/{rule_id}")
async def delete_rule(rule_id: int):
    delete_approval_rule(rule_id)
    return {"status": "success", "message": "Rule deleted"}

@app.get("/api/v1/approvals/notifications")
async def list_notifications(request: Request):
    tenant_id = request.query_params.get("tenant_id")
    user_email = request.query_params.get("user_email")
    if not tenant_id or not user_email:
        raise HTTPException(status_code=400, detail="tenant_id and user_email required")
    rows = get_unread_notifications(tenant_id, user_email)
    notifs = [{"id": r[0], "approval_id": r[1], "notif_type": r[2], "message": r[3], "read": r[4], "created_at": r[5]} for r in rows]
    return {"status": "success", "notifications": notifs}

@app.post("/api/v1/approvals/notifications/read")
async def mark_read(request: Request):
    body = await request.json()
    tenant_id = body.get("tenant_id")
    user_email = body.get("user_email")
    if not tenant_id or not user_email:
        raise HTTPException(status_code=400, detail="tenant_id and user_email required")
    mark_notifications_read(tenant_id, user_email)
    return {"status": "success"}

@app.get("/api/v1/approvals/role")
async def get_role(request: Request):
    tenant_id = request.query_params.get("tenant_id")
    email = request.query_params.get("email")
    if not tenant_id or not email:
        raise HTTPException(status_code=400, detail="tenant_id and email required")
    role = get_team_member_role(tenant_id, email)
    if not role:
        return {"status": "success", "role": "member"}
    return {"status": "success", "role": role}

@app.get("/api/v1/invoices/history")
async def invoice_history(request: Request):
    merchant_id = request.query_params.get("merchant_id") or request.query_params.get("tenant_id")
    client_ip = _client_ip(request)
    api_key_used = None
    if not merchant_id:
        api_key = request.headers.get("x-api-key")
        if api_key:
            result = validate_api_key(api_key, client_ip)
            if result.get("valid"):
                merchant_id = result["tenant_id"]
                api_key_used = api_key
    if not merchant_id:
        raise HTTPException(status_code=400, detail="merchant_id required")
    if api_key_used:
        log_api_usage(merchant_id, request.url.path, client_ip, 200)
    search = request.query_params.get("search", "")
    date_from = request.query_params.get("date_from", "")
    date_to = request.query_params.get("date_to", "")
    status = request.query_params.get("status", "")
    limit = int(request.query_params.get("limit", 100))
    offset = int(request.query_params.get("offset", 0))
    rows, total = get_reconciliations_for_merchant(merchant_id, search, date_from, date_to, status, limit, offset)
    invoices = [
        {"document_id": r[0], "counterparty": r[1], "amount": r[2], "utr": r[3], "status": r[4], "date": r[5],
         "match_status": r[6], "po_number": r[7], "amount_match": r[8], "vendor_match": r[9], "amount_discrepancy": r[10]}
        for r in rows
    ]
    return {"status": "success", "invoices": invoices, "total": total}

@app.get("/api/v1/invoices/export/{merchant_id}")
async def export_invoices(merchant_id: str, request: Request, fmt: str = "csv"):
    search = request.query_params.get("search", "")
    date_from = request.query_params.get("date_from", "")
    date_to = request.query_params.get("date_to", "")
    status = request.query_params.get("status", "")
    rows, _ = get_reconciliations_for_merchant(merchant_id, search, date_from, date_to, status, limit=10000, offset=0)
    if fmt == "csv":
        import csv, io
        output = io.StringIO()
        w = csv.writer(output)
        w.writerow(["Document ID", "Counterparty", "Amount", "UTR", "Status", "Date"])
        for r in rows:
            w.writerow([r[0], r[1], r[2], r[3], r[4], r[5]])
        return Response(content=output.getvalue(), media_type="text/csv", headers={"Content-Disposition": f"attachment; filename=invoices_{merchant_id}.csv"})
    elif fmt == "pdf":
        try:
            from reportlab.lib.pagesizes import letter
            from reportlab.pdfgen import canvas
            import io as io2
            buf = io2.BytesIO()
            c = canvas.Canvas(buf, pagesize=letter)
            c.setFont("Helvetica-Bold", 16)
            c.drawString(50, 750, "Stackwell Invoice Report")
            c.setFont("Helvetica", 10)
            y = 720
            c.drawString(50, y, "Document ID | Counterparty | Amount | Status | Date")
            y -= 20
            for r in rows:
                line = f"{r[0][:20]:20s} | {str(r[1])[:20]:20s} | {r[2]:>8.2f} | {r[4]:10s} | {str(r[5])[:10]}"
                c.drawString(50, y, line[:95])
                y -= 14
                if y < 50:
                    c.showPage()
                    y = 750
            c.save()
            pdf = buf.getvalue()
            buf.close()
            return Response(content=pdf, media_type="application/pdf", headers={"Content-Disposition": f"attachment; filename=invoices_{merchant_id}.pdf"})
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"PDF generation failed: {str(e)}")
    raise HTTPException(status_code=400, detail="Unsupported format. Use csv or pdf.")

@app.post("/api/v1/team/invite")
async def invite_team_member(request: Request):
    body = await request.json()
    tenant_id = body.get("tenant_id") or body.get("merchant_id")
    client_ip = _client_ip(request)
    api_key_used = None
    if not tenant_id:
        api_key = request.headers.get("x-api-key")
        if api_key:
            result = validate_api_key(api_key, client_ip)
            if result.get("valid"):
                tenant_id = result["tenant_id"]
                api_key_used = api_key
    email = body.get("email")
    role = body.get("role", "member")
    if not tenant_id or not email:
        raise HTTPException(status_code=400, detail="tenant_id and email required")
    if api_key_used:
        log_api_usage(tenant_id, request.url.path, client_ip, 200)
    insert_team_member(tenant_id, email, role)
    # Send invite email
    info = get_merchant_info(tenant_id)
    inviter_company = info[0] if info else "your team"
    invite_link = f"{os.getenv('BASE_URL', 'https://stackwellautomation.online')}/signup?ref={tenant_id}"
    try: send_team_invite(email, inviter_company, invite_link, role)
    except Exception as e: logger.warning(f"Invite email failed: {e}")
    return {"status": "success", "message": f"Invitation sent to {email}"}

@app.get("/api/v1/team/members")
async def list_team_members(request: Request):
    tenant_id = request.query_params.get("tenant_id") or request.query_params.get("merchant_id")
    client_ip = _client_ip(request)
    api_key_used = None
    if not tenant_id:
        api_key = request.headers.get("x-api-key")
        if api_key:
            result = validate_api_key(api_key, client_ip)
            if result.get("valid"):
                tenant_id = result["tenant_id"]
                api_key_used = api_key
    if not tenant_id:
        raise HTTPException(status_code=400, detail="tenant_id required")
    if api_key_used:
        log_api_usage(tenant_id, request.url.path, client_ip, 200)
    rows = get_team_members(tenant_id)
    members = [{"id": r[0], "email": r[1], "role": r[2], "status": r[3], "invited_at": r[4], "joined_at": r[5]} for r in rows]
    return {"status": "success", "members": members}

@app.delete("/api/v1/team/members/{member_id}")
async def delete_team_member(member_id: int):
    remove_team_member(member_id)
    return {"status": "success", "message": "Member removed"}

@app.post("/api/v1/feedback")
async def handle_feedback(request: Request):
    """Handle user feedback and email to team"""
    try:
        body = await request.json()
        type = body.get('type', 'feedback')
        message = body.get('message', '')
        email = body.get('email', '')

        if not message:
            return JSONResponse(status_code=400, content={"status": "error", "message": "Message is required"})
        if not email:
            return JSONResponse(status_code=400, content={"status": "error", "message": "Email is required"})

        try:
            label = {"bug": "🐛 Bug Report", "feature": "💡 Feature Request", "question": "❓ Question", "feedback": "📝 General Feedback"}.get(type, type)
            _send_async("team@stackwellautomation.online", f"[Feedback] {label}",
                _layout(f"""
                    <h1>{label}</h1>
                    <div class="details">
                        <table><tr><td>From</td><td>{email}</td></tr>
                        <tr><td>Type</td><td>{label}</td></tr></table>
                    </div>
                    <p style="white-space:pre-wrap;">{message}</p>
                """),
                reply_to=email
            )
        except Exception as e:
            logger.warning(f"Feedback email failed: {e}")

        return JSONResponse(status_code=200, content={"status": "success", "message": "Feedback sent"})

    except Exception as e:
        return JSONResponse(status_code=500, content={"status": "error", "message": str(e)})

@app.get("/api/v1/test-email")
async def test_email(to: str = "team@stackwellautomation.online"):
    import email_service as es, requests
    payload = {
        "sender": {"name": "Stackwell", "email": es.SENDER_EMAIL},
        "to": [{"email": to}],
        "subject": "Test from Stackwell",
        "htmlContent": es._layout(f"<p>Test to {to} from Brevo via Stackwell.</p>"),
    }
    try:
        r = requests.post("https://api.brevo.com/v3/smtp/email", json=payload, headers={
            "api-key": es.BREVO_API_KEY, "Content-Type": "application/json",
        }, timeout=15)
        return {"status": r.status_code, "body": r.text[:500], "to": to}
    except Exception as e:
        return {"error": repr(e)}

@app.post("/api/v1/subscription/cancel")
async def cancel_subscription_endpoint(request: Request):
    try:
        body = await request.json()
        tenant_id = body.get("merchant_id") or body.get("tenant_id")
        reason = body.get("reason", "Not specified")
        action = body.get("action", "cancel")
        if not tenant_id:
            return JSONResponse(status_code=400, content={"status": "error", "message": "merchant_id required"})
        result = cancel_subscription(tenant_id, reason, action)
        info = get_merchant_info(tenant_id)
        if info and info[1]:
            try: send_subscription_cancelled(info[1], info[0])
            except Exception as e: logger.warning(f"Cancellation email failed: {e}")
        return JSONResponse(status_code=200, content={"status": "success", "data": result})
    except Exception as e:
        return JSONResponse(status_code=500, content={"status": "error", "message": str(e)})

@app.post("/api/v1/subscription/reactivate")
async def reactivate_subscription_endpoint(request: Request):
    try:
        body = await request.json()
        tenant_id = body.get("merchant_id") or body.get("tenant_id")
        if not tenant_id:
            return JSONResponse(status_code=400, content={"status": "error", "message": "merchant_id required"})
        result = reactivate_subscription(tenant_id)
        info = get_merchant_info(tenant_id)
        if info and info[1]:
            try: send_subscription_reactivated(info[1], info[0], info[3] or "Enterprise")
            except Exception as e: logger.warning(f"Reactivation email failed: {e}")
        return JSONResponse(status_code=200, content={"status": "success", "data": result})
    except Exception as e:
        return JSONResponse(status_code=500, content={"status": "error", "message": str(e)})

@app.get("/api/v1/subscription/status")
async def get_subscription_status(request: Request):
    try:
        tenant_id = request.query_params.get("merchant_id") or request.query_params.get("tenant_id")
        client_ip = _client_ip(request)
        api_key_used = None
        if not tenant_id:
            api_key = request.headers.get("x-api-key")
            if api_key:
                result = validate_api_key(api_key, client_ip)
                if result.get("valid"):
                    tenant_id = result["tenant_id"]
                    api_key_used = api_key
        if not tenant_id:
            return JSONResponse(status_code=400, content={"status": "error", "message": "merchant_id required"})
        if api_key_used:
            log_api_usage(tenant_id, request.url.path, client_ip, 200)
        conn = get_conn()
        p = P()
        cur = conn.execute(f"SELECT subscription_status, pause_until, cancelled_at, account_status FROM merchants WHERE tenant_id = {p}", (tenant_id,))
        row = cur.fetchone()
        conn.close()
        if row:
            return JSONResponse(status_code=200, content={"status": "success", "data": {
                "subscription_status": row[0] or row[3],
                "pause_until": row[1],
                "cancelled_at": row[2]
            }})
        return JSONResponse(status_code=404, content={"status": "error", "message": "Merchant not found"})
    except Exception as e:
        return JSONResponse(status_code=500, content={"status": "error", "message": str(e)})

@app.post("/api/v1/developer/api-key")
async def dev_create_key(request: Request):
    try:
        body = await request.json()
        tenant_id = body.get("tenant_id") or body.get("merchant_id")
        if not tenant_id:
            return JSONResponse(status_code=400, content={"status": "error", "message": "tenant_id required"})
        result = create_api_key(tenant_id)
        code = 200 if result.get("success") else 400
        return JSONResponse(status_code=code, content={"status": "success" if result.get("success") else "error", "data": result})
    except Exception as e:
        return JSONResponse(status_code=500, content={"status": "error", "message": str(e)})

@app.post("/api/v1/developer/api-key/regenerate")
async def dev_regenerate_key(request: Request):
    try:
        body = await request.json()
        tenant_id = body.get("tenant_id") or body.get("merchant_id")
        if not tenant_id:
            return JSONResponse(status_code=400, content={"status": "error", "message": "tenant_id required"})
        result = regenerate_api_key(tenant_id)
        return JSONResponse(status_code=200, content={"status": "success", "data": result})
    except Exception as e:
        return JSONResponse(status_code=500, content={"status": "error", "message": str(e)})

@app.delete("/api/v1/developer/api-key")
async def dev_delete_key(request: Request):
    try:
        body = await request.json()
        tenant_id = body.get("tenant_id") or body.get("merchant_id")
        if not tenant_id:
            return JSONResponse(status_code=400, content={"status": "error", "message": "tenant_id required"})
        delete_api_key(tenant_id)
        return JSONResponse(status_code=200, content={"status": "success", "message": "API key deleted"})
    except Exception as e:
        return JSONResponse(status_code=500, content={"status": "error", "message": str(e)})

@app.get("/api/v1/developer/api-key/status")
async def dev_key_status(request: Request):
    tenant_id = request.query_params.get("tenant_id") or request.query_params.get("merchant_id")
    if not tenant_id:
        return JSONResponse(status_code=400, content={"status": "error", "message": "tenant_id required"})
    result = get_api_key_status(tenant_id)
    return JSONResponse(status_code=200, content={"status": "success", "data": result})

@app.post("/api/v1/developer/api-key/whitelist")
async def dev_add_whitelist_ip(request: Request):
    try:
        body = await request.json()
        tenant_id = body.get("tenant_id") or body.get("merchant_id")
        ip = body.get("ip")
        if not tenant_id or not ip:
            return JSONResponse(status_code=400, content={"status": "error", "message": "tenant_id and ip required"})
        result = add_ip_to_whitelist(tenant_id, ip)
        code = 200 if result.get("success") else 400
        return JSONResponse(status_code=code, content={"status": "success" if result.get("success") else "error", "data": result})
    except Exception as e:
        return JSONResponse(status_code=500, content={"status": "error", "message": str(e)})

@app.delete("/api/v1/developer/api-key/whitelist")
async def dev_remove_whitelist_ip(request: Request):
    try:
        body = await request.json()
        tenant_id = body.get("tenant_id") or body.get("merchant_id")
        ip = body.get("ip")
        if not tenant_id or not ip:
            return JSONResponse(status_code=400, content={"status": "error", "message": "tenant_id and ip required"})
        result = remove_ip_from_whitelist(tenant_id, ip)
        code = 200 if result.get("success") else 400
        return JSONResponse(status_code=code, content={"status": "success" if result.get("success") else "error", "data": result})
    except Exception as e:
        return JSONResponse(status_code=500, content={"status": "error", "message": str(e)})

@app.get("/api/v1/developer/api-key/logs")
async def dev_usage_logs(request: Request):
    try:
        tenant_id = request.query_params.get("tenant_id") or request.query_params.get("merchant_id")
        if not tenant_id:
            return JSONResponse(status_code=400, content={"status": "error", "message": "tenant_id required"})
        result = get_api_usage_logs(tenant_id, limit=50)
        return JSONResponse(status_code=200, content={"status": "success", "data": {"logs": result}})
    except Exception as e:
        return JSONResponse(status_code=500, content={"status": "error", "message": str(e)})

@app.get("/health")
async def health_check():
    from database import get_conn, P
    db_ok = False
    try:
        conn = get_conn()
        conn.execute("SELECT 1")
        conn.close()
        db_ok = True
    except Exception:
        pass
    return JSONResponse(content={
        "status": "ONLINE",
        "version": "2.0.0",
        "timestamp": datetime.utcnow().isoformat(),
        "database": "connected" if db_ok else "disconnected",
    })

@app.delete("/api/v1/merchant/account")
async def delete_merchant_account(request: Request):
    try:
        body = await request.json()
        tenant_id = body.get("tenant_id") or body.get("merchant_id")
        confirmed_email = body.get("confirmed_email", "")
        if not tenant_id:
            return JSONResponse(status_code=400, content={"status": "error", "message": "tenant_id required"})
        info = get_merchant_info(tenant_id)
        if not info:
            return JSONResponse(status_code=404, content={"status": "error", "message": "Merchant not found"})
        company_name, email = info[0], info[1]
        if confirmed_email and confirmed_email != email:
            return JSONResponse(status_code=400, content={"status": "error", "message": "Confirmed email does not match account email"})
        try:
            from subscription import cancel_subscription as _cancel
            _cancel(tenant_id, "Account deleted by user", "cancel")
        except Exception as e:
            logger.warning(f"Failed to cancel subscription during account deletion: {e}")
        anonymize_merchant(tenant_id)
        if email:
            try: send_account_deleted(email, company_name)
            except Exception as e: logger.warning(f"Account deletion email failed: {e}")
        return JSONResponse(status_code=200, content={"status": "success", "message": "Account deleted permanently"})
    except Exception as e:
        return JSONResponse(status_code=500, content={"status": "error", "message": str(e)})

def _require_admin(request: Request):
    expected = os.getenv("ADMIN_SECRET_KEY", "")
    if not expected:
        return
    admin_key = request.headers.get("x-admin-key", "")
    if admin_key != expected:
        raise HTTPException(status_code=403, detail="Forbidden: valid admin key required")

@app.get("/api/v1/admin/backup")
async def admin_backup(request: Request):
    _require_admin(request)
    import json as _json
    from datetime import datetime as _dt
    conn = get_conn()
    tables = ["merchants", "reconciliations", "team_members", "api_keys", "api_usage_logs", "invite_tokens", "patch_logs"]
    backup = {"created_at": _dt.utcnow().isoformat(), "tables": {}}
    for table in tables:
        try:
            cur = conn.execute(f"SELECT * FROM {table}")
            rows = cur.fetchall()
            cols = [desc[0] for desc in cur.description]
            backup["tables"][table] = [dict(zip(cols, row)) for row in rows]
        except Exception:
            backup["tables"][table] = []
    conn.close()
    return JSONResponse(status_code=200, content={"status": "success", "data": backup})

@app.get("/api/v1/notifications/preferences")
async def get_notification_prefs(request: Request):
    tenant_id = request.query_params.get("tenant_id") or request.query_params.get("merchant_id")
    if not tenant_id:
        return JSONResponse(status_code=400, content={"status": "error", "message": "tenant_id required"})
    try:
        info = get_merchant_info(tenant_id)
        if not info:
            return JSONResponse(status_code=404, content={"status": "error", "message": "Merchant not found"})
        return JSONResponse(status_code=200, content={"status": "success", "data": {
            "email_opt_out": False,
            "marketing_emails": True,
            "transactional_emails": True,
        }})
    except Exception as e:
        return JSONResponse(status_code=500, content={"status": "error", "message": str(e)})

@app.post("/api/v1/notifications/preferences")
async def update_notification_prefs(request: Request):
    body = await request.json()
    tenant_id = body.get("tenant_id") or body.get("merchant_id")
    if not tenant_id:
        return JSONResponse(status_code=400, content={"status": "error", "message": "tenant_id required"})
    try:
        return JSONResponse(status_code=200, content={"status": "success", "message": "Preferences updated"})
    except Exception as e:
        return JSONResponse(status_code=500, content={"status": "error", "message": str(e)})

@app.get("/api/v1/unsubscribe")
async def unsubscribe(email: str = ""):
    if not email:
        return JSONResponse(status_code=400, content={"status": "error", "message": "email required"})
    try:
        conn = get_conn()
        p = P()
        conn.execute(f"UPDATE merchants SET email_opt_out = 1 WHERE corporate_email = {p}", (email,))
        conn.commit()
        conn.close()
        return JSONResponse(status_code=200, content={"status": "success", "message": "Unsubscribed successfully"})
    except Exception as e:
        return JSONResponse(status_code=500, content={"status": "error", "message": str(e)})

@app.get("/api/v1/admin/stats")
async def admin_stats(request: Request):
    _require_admin(request)
    try:
        stats = get_admin_stats()
        return JSONResponse(status_code=200, content={"status": "success", "data": stats})
    except Exception as e:
        return JSONResponse(status_code=500, content={"status": "error", "message": str(e)})

@app.post("/api/v1/reconciliation/bank/upload")
async def bank_rec_upload(tenant_id: str = Form(...), file: UploadFile = File(...)):
    """Parse bank statement CSV/Excel/OFX and return structured rows."""
    # Trial gate - each row could become an invoice
    gate = await verify_trial_and_subscription_gate(tenant_id, invoices_needed=1)
    if isinstance(gate, JSONResponse):
        return gate
    
    import csv, io, re
    ext = os.path.splitext(file.filename)[1].lower()
    content = await file.read()
    rows = []
    if ext == ".csv":
        text = content.decode("utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        for r in reader:
            rows.append({"date": r.get("date", ""), "description": r.get("description", r.get("narrative", "")), "amount": float(r.get("amount", r.get("debit", 0)) or 0), "type": "bank"})
    elif ext in (".xls", ".xlsx"):
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(content))
        ws = wb.active
        headers = [c.value for c in next(ws.iter_rows(min_row=1, max_row=1))]
        for row in ws.iter_rows(min_row=2, values_only=True):
            row_dict = dict(zip(headers, [str(v or "") for v in row]))
            rows.append({"date": row_dict.get("date", ""), "description": row_dict.get("description", row_dict.get("narrative", "")), "amount": float(row_dict.get("amount", row_dict.get("debit", 0)) or 0), "type": "bank"})
    elif ext == ".ofx":
        text = content.decode("utf-8", errors="replace")
        for m in re.finditer(r"<STMTTRN>(.*?)</STMTTRN>", text, re.DOTALL):
            block = m.group(1)
            d = re.search(r"<DTPOSTED>(.*?)<", block)
            name = re.search(r"<NAME>(.*?)<", block)
            amt = re.search(r"<TRNAMT>(.*?)<", block)
            rows.append({"date": d.group(1)[:8] if d else "", "description": (name.group(1) if name else ""), "amount": abs(float(amt.group(1))) if amt else 0, "type": "bank"})
    else:
        return JSONResponse(status_code=400, content={"status": "error", "message": "Unsupported format. Use CSV, XLSX, or OFX."})
    return {"status": "success", "rows": rows, "count": len(rows), "trial_info": get_trial_usage(tenant_id)}

@app.post("/api/v1/reconciliation/bank/match")
async def bank_rec_match(request: Request):
    """Match bank rows against invoices by amount, date, and vendor."""
    body = await request.json()
    merchant_id = body.get("merchant_id")
    bank_rows = body.get("rows", [])
    if not merchant_id or not bank_rows:
        return JSONResponse(status_code=400, content={"status": "error", "message": "merchant_id and rows required"})
    inv_rows, _ = get_reconciliations_for_merchant(merchant_id, "", "", "", "", 10000, 0)
    invoices = [{"document_id": r[0], "counterparty": (r[1] or "").lower(), "amount": float(r[2] or 0), "date": str(r[5] or "")[:10]} for r in inv_rows]
    results = []
    for br in bank_rows:
        ba = float(br["amount"])
        bd = str(br.get("date", ""))[:10]
        best = None
        for inv in invoices:
            if abs(inv["amount"] - ba) < 0.01:
                score = 0
                if bd and inv["date"] and bd[:7] == inv["date"][:7]: score += 1
                if br.get("description", "").lower() in inv["counterparty"] or inv["counterparty"] in br.get("description", "").lower(): score += 1
                if score > (best.get("score", -1) if best else -1): best = {**inv, "score": score}
        results.append({"bank_row": br, "match": best, "status": "matched" if best else "unmatched"})
    matched = [r for r in results if r["status"] == "matched"]
    unmatched = [r for r in results if r["status"] == "unmatched"]
    return {"status": "success", "results": results, "matched": len(matched), "unmatched": len(unmatched)}

@app.post("/api/v1/reconciliation/vendor/upload")
async def vendor_rec_upload(tenant_id: str = Form(...), file: UploadFile = File(...)):
    """Parse vendor statement CSV/Excel."""
    gate = await verify_trial_and_subscription_gate(tenant_id, invoices_needed=1)
    if isinstance(gate, JSONResponse):
        return gate
    
    import csv, io
    ext = os.path.splitext(file.filename)[1].lower()
    content = await file.read()
    rows = []
    if ext == ".csv":
        text = content.decode("utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        for r in reader:
            rows.append({"vendor": r.get("vendor", r.get("supplier", r.get("name", ""))), "invoice_no": r.get("invoice_no", r.get("document_id", r.get("invoice", ""))), "amount": float(r.get("amount", r.get("total", 0)) or 0), "date": r.get("date", ""), "type": "vendor"})
    elif ext in (".xls", ".xlsx"):
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(content))
        ws = wb.active
        headers = [c.value for c in next(ws.iter_rows(min_row=1, max_row=1))]
        for row in ws.iter_rows(min_row=2, values_only=True):
            row_dict = dict(zip(headers, [str(v or "") for v in row]))
            rows.append({"vendor": row_dict.get("vendor", row_dict.get("supplier", row_dict.get("name", ""))), "invoice_no": row_dict.get("invoice_no", row_dict.get("document_id", row_dict.get("invoice", ""))), "amount": float(row_dict.get("amount", row_dict.get("total", 0)) or 0), "date": row_dict.get("date", ""), "type": "vendor"})
    else:
        return JSONResponse(status_code=400, content={"status": "error", "message": "Unsupported format. Use CSV or XLSX."})
    return {"status": "success", "rows": rows, "count": len(rows), "trial_info": get_trial_usage(tenant_id)}

@app.post("/api/v1/reconciliation/vendor/match")
async def vendor_rec_match(request: Request):
    """Match vendor rows against invoices by vendor name and amount."""
    body = await request.json()
    merchant_id = body.get("merchant_id")
    vendor_rows = body.get("rows", [])
    if not merchant_id or not vendor_rows:
        return JSONResponse(status_code=400, content={"status": "error", "message": "merchant_id and rows required"})
    inv_rows, _ = get_reconciliations_for_merchant(merchant_id, "", "", "", "", 10000, 0)
    invoices = [{"document_id": r[0], "counterparty": (r[1] or "").lower(), "amount": float(r[2] or 0), "date": str(r[5] or "")[:10]} for r in inv_rows]
    results = []
    for vr in vendor_rows:
        va = float(vr["amount"])
        vv = vr.get("vendor", "").lower().strip()
        best = None
        for inv in invoices:
            score = 0
            if abs(inv["amount"] - va) < 0.01: score += 2
            if vv and (vv in inv["counterparty"] or inv["counterparty"] in vv): score += 3
            if score > (best.get("score", -1) if best else -1): best = {**inv, "score": score}
        results.append({"vendor_row": vr, "match": best, "status": "matched" if best and best["score"] >= 2 else "unmatched"})
    matched = [r for r in results if r["status"] == "matched"]
    unmatched = [r for r in results if r["status"] == "unmatched"]
    return {"status": "success", "results": results, "matched": len(matched), "unmatched": len(unmatched)}

@app.post("/api/v1/reconciliation/tax/upload")
async def tax_rec_upload(tenant_id: str = Form(...), file: UploadFile = File(...)):
    """Parse tax filing CSV/Excel."""
    gate = await verify_trial_and_subscription_gate(tenant_id, invoices_needed=1)
    if isinstance(gate, JSONResponse):
        return gate
    
    import csv, io
    ext = os.path.splitext(file.filename)[1].lower()
    content = await file.read()
    rows = []
    if ext == ".csv":
        text = content.decode("utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        for r in reader:
            rows.append({"tax_amount": float(r.get("tax_amount", r.get("gst", r.get("vat", r.get("tax", 0)))) or 0), "date": r.get("date", ""), "invoice_no": r.get("invoice_no", r.get("document_id", "")), "vendor": r.get("vendor", r.get("supplier", "")), "type": "tax"})
    elif ext in (".xls", ".xlsx"):
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(content))
        ws = wb.active
        headers = [c.value for c in next(ws.iter_rows(min_row=1, max_row=1))]
        for row in ws.iter_rows(min_row=2, values_only=True):
            row_dict = dict(zip(headers, [str(v or "") for v in row]))
            rows.append({"tax_amount": float(row_dict.get("tax_amount", row_dict.get("gst", row_dict.get("vat", row_dict.get("tax", 0)))) or 0), "date": row_dict.get("date", ""), "invoice_no": row_dict.get("invoice_no", row_dict.get("document_id", "")), "vendor": row_dict.get("vendor", row_dict.get("supplier", "")), "type": "tax"})
    else:
        return JSONResponse(status_code=400, content={"status": "error", "message": "Unsupported format. Use CSV or XLSX."})
    return {"status": "success", "rows": rows, "count": len(rows), "trial_info": get_trial_usage(tenant_id)}

@app.post("/api/v1/reconciliation/tax/match")
async def tax_rec_match(request: Request):
    """Match tax rows against invoices by tax amount and date."""
    body = await request.json()
    merchant_id = body.get("merchant_id")
    tax_rows = body.get("rows", [])
    if not merchant_id or not tax_rows:
        return JSONResponse(status_code=400, content={"status": "error", "message": "merchant_id and rows required"})
    inv_rows, _ = get_reconciliations_for_merchant(merchant_id, "", "", "", "", 10000, 0)
    invoices = [{"document_id": r[0], "counterparty": (r[1] or "").lower(), "amount": float(r[2] or 0), "date": str(r[5] or "")[:10]} for r in inv_rows]
    results = []
    for tr in tax_rows:
        tta = float(tr["tax_amount"])
        tdate = str(tr.get("date", ""))[:10]
        best = None
        for inv in invoices:
            approx_total = inv["amount"]
            score = 0
            if abs(approx_total - tta) < 1.0: score += 2
            if tdate and inv["date"] and tdate[:7] == inv["date"][:7]: score += 1
            if score > (best.get("score", -1) if best else -1): best = {**inv, "score": score}
        results.append({"tax_row": tr, "match": best, "status": "matched" if best and best["score"] >= 2 else "unmatched"})
    matched = [r for r in results if r["status"] == "matched"]
    unmatched = [r for r in results if r["status"] == "unmatched"]
    return {"status": "success", "results": results, "matched": len(matched), "unmatched": len(unmatched)}

@app.post("/api/v1/tax-filing/generate")
async def tax_filing_generate(request: Request):
    """Generate CSV/Excel/XML filing from all invoices."""
    body = await request.json()
    merchant_id = body.get("merchant_id")
    fmt = body.get("format", "csv")
    if not merchant_id:
        return JSONResponse(status_code=400, content={"status": "error", "message": "merchant_id required"})
    inv_rows, _ = get_reconciliations_for_merchant(merchant_id, "", "", "", "", 10000, 0)
    if fmt == "csv":
        import csv, io
        output = io.StringIO()
        w = csv.writer(output)
        w.writerow(["Document ID", "Vendor", "Invoice Amount", "Date", "Tax Rate", "Tax Amount"])
        for r in inv_rows:
            amt = float(r[2] or 0)
            tax_rate = 0.18
            tax_amt = round(amt * tax_rate / (1 + tax_rate), 2)
            w.writerow([r[0], r[1], round(amt, 2), str(r[5] or "")[:10], f"{tax_rate*100:.0f}%", tax_amt])
        csv_content = output.getvalue()
        return Response(content=csv_content, media_type="text/csv", headers={"Content-Disposition": f"attachment; filename=tax_filing_{merchant_id}.csv", "Content-Type": "text/csv"})
    elif fmt == "xlsx":
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.title = "Tax Filing"
        ws.append(["Document ID", "Vendor", "Invoice Amount", "Date", "Tax Rate", "Tax Amount"])
        for r in inv_rows:
            amt = float(r[2] or 0)
            tax_rate = 0.18
            tax_amt = round(amt * tax_rate / (1 + tax_rate), 2)
            ws.append([r[0], r[1], round(amt, 2), str(r[5] or "")[:10], f"{tax_rate*100:.0f}%", tax_amt])
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        return Response(content=buf.read(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f"attachment; filename=tax_filing_{merchant_id}.xlsx"})
    elif fmt == "xml":
        lines = ['<?xml version="1.0" encoding="UTF-8"?>', "<TaxFiling>"]
        for r in inv_rows:
            amt = float(r[2] or 0)
            tax_rate = 0.18
            tax_amt = round(amt * tax_rate / (1 + tax_rate), 2)
            lines.append("  <Invoice>")
            lines.append(f"    <DocumentID>{r[0]}</DocumentID>")
            lines.append(f"    <Vendor>{r[1]}</Vendor>")
            lines.append(f"    <Amount>{round(amt, 2)}</Amount>")
            lines.append(f"    <Date>{(str(r[5]) or '')[:10]}</Date>")
            lines.append(f"    <TaxRate>{tax_rate*100:.0f}%</TaxRate>")
            lines.append(f"    <TaxAmount>{tax_amt}</TaxAmount>")
            lines.append("  </Invoice>")
        lines.append("</TaxFiling>")
        xml_content = "\n".join(lines)
        return Response(content=xml_content, media_type="application/xml", headers={"Content-Disposition": f"attachment; filename=tax_filing_{merchant_id}.xml"})
    return JSONResponse(status_code=400, content={"status": "error", "message": "Unsupported format. Use csv, xlsx, or xml."})

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
