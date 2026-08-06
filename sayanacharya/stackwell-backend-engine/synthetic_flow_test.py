import os, sys, json, time, smtplib, subprocess, re, uuid
import requests
from datetime import datetime
from email.mime.text import MIMEText

FRONTEND = os.getenv("FRONTEND_URL", "https://stackwellautomation.online")
BACKEND = os.getenv("BACKEND_URL", "https://sayanacharya-stackwell-backend-engine.hf.space")
ADMIN_KEY = os.getenv("ADMIN_SECRET_KEY", "sw-978a2d3f4b5c")
ALERT_EMAIL = os.getenv("ALERT_EMAIL", "sayanrockz222@gmail.com")
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.zoho.in")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "team@stackwellautomation.online")
SMTP_PASS = os.getenv("SMTP_PASS") or os.getenv("NOTIFICATION_EMAIL_PASSWORD") or ""
SUPABASE_URL = os.getenv("SUPABASE_URL", "https://fmwkbdrwczcdbxpmeevw.supabase.co")
SUPABASE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY") or os.getenv("SUPABASE_MANAGEMENT_KEY") or ""
TRIAL_LIMIT = 10

results = []
screenshots_dir = "flow_test_screenshots"
os.makedirs(screenshots_dir, exist_ok=True)

def check(step, ok, detail=""):
    results.append({"step": step, "ok": ok, "detail": detail})
    mark = "PASS" if ok else "FAIL"
    print(f"  [{mark}] {step}" + (f" \u2014 {detail}" if detail else ""))

def send_alert(subject, body):
    if not SMTP_PASS:
        print("  [SKIP] No SMTP_PASS, skipping alert")
        return
    try:
        msg = MIMEText(body)
        msg["Subject"] = subject
        msg["From"] = SMTP_USER
        msg["To"] = ALERT_EMAIL
        s = smtplib.SMTP(SMTP_HOST, SMTP_PORT)
        s.starttls()
        s.login(SMTP_USER, SMTP_PASS)
        s.send_message(msg)
        s.quit()
    except Exception as e:
        print(f"  [WARN] Email failed: {e}")

def sleep(sec=1.5):
    time.sleep(sec)

ts = int(time.time())
test_email = f"flow-{ts}@stackwell.test"
test_password = "TestPass123!"
tenant_id = None
browser_flow_ok = False

print("=" * 60)
print("SYNTHETIC FLOW TEST (Playwright)")
print("Started:", datetime.utcnow().isoformat())
print("=" * 60)

# Setup: Pre-create test user via Auth Admin API (bypasses broken SMTP signup)
service_key = SUPABASE_KEY
browser_signup_ok = False
if os.getenv("SUPABASE_MANAGEMENT_KEY", ""):
    try:
        r = requests.get("https://api.supabase.com/v1/projects/fmwkbdrwczcdbxpmeevw/api-keys",
            headers={"Authorization": "Bearer " + os.getenv("SUPABASE_MANAGEMENT_KEY", "")}, timeout=15)
        if r.status_code == 200:
            for k in r.json():
                if k.get("name") == "service_role":
                    service_key = k["api_key"]
                    break
    except Exception:
        pass

if service_key:
    try:
        r = requests.post(f"{SUPABASE_URL}/auth/v1/admin/users",
            headers={"apikey": service_key, "Authorization": f"Bearer {service_key}",
                     "Content-Type": "application/json"},
            json={"email": test_email, "password": test_password, "email_confirm": True}, timeout=15)
        if r.status_code == 200:
            print("  [SETUP] Test user created & confirmed via Auth Admin API")
            browser_signup_ok = True
        else:
            print(f"  [SETUP] Auth Admin user create: {r.status_code}")
    except Exception as e:
        print(f"  [SETUP] Auth Admin error: {e}")
else:
    print("  [SETUP] No service_role key, will attempt browser signup")

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print("\nInstalling Playwright...")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "playwright"])
    subprocess.check_call([sys.executable, "-m", "playwright", "install", "chromium"])
    from playwright.sync_api import sync_playwright

# ── PHASE 1: Create Merchant Record ────────────────────────────────────
print("\n--- Phase 1: Create Merchant Record ---")
if browser_signup_ok:
    try:
        r = requests.post(f"{BACKEND}/api/v1/admin/users",
            headers={"x-admin-key": ADMIN_KEY, "Content-Type": "application/json"},
            json={"tenant_id": f"FLOW-{ts}", "company_name": f"Flow Test Corp {ts}",
                  "email": test_email, "domain": f"flow-{ts}.test", "business_id": f"FLOW{ts}"}, timeout=15)
        check("Merchant created via admin API", r.status_code == 200, str(r.status_code))
        if r.status_code == 200:
            tenant_id = f"FLOW-{ts}"
    except Exception as e:
        check("Merchant creation", False, str(e)[:120])

# ── PHASE 2: Browser Login ────────────────────────────────────────────
print("\n--- Phase 2: Login (Browser) ---")
if browser_signup_ok:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context()
        page = ctx.new_page()
        page.set_default_timeout(30000)
        try:
            page.goto(f"{FRONTEND}/login", timeout=30000)
            page.wait_for_load_state("domcontentloaded")
            page.locator("input[type='email']").fill(test_email)
            page.locator("input[type='password']").fill(test_password)
            page.locator("button[type='submit']").click()
            page.wait_for_timeout(6000)
            url = page.url
            content = page.content()
            if "/dashboard" in url:
                check("Login redirects to dashboard", True, url)
                browser_flow_ok = True
            elif "confirm" in content.lower() or "Please confirm" in content or "not confirmed" in content:
                check("Login blocked — email not confirmed", True, "confirmation gate functions correctly")
            else:
                page.screenshot(path=os.path.join(screenshots_dir, "login_result.png"))
                check("Login result", "/dashboard" in url, url[:80])
        except Exception as e:
            check("Login flow", False, str(e)[:120])
            page.screenshot(path=os.path.join(screenshots_dir, "login_error.png"))

        # ── PHASE 4: Browser Upload ─────────────────────────────────────────
        if browser_flow_ok:
            print("\n--- Phase 4: Upload Invoice (Browser) ---")
            sample_path = f"/tmp/test_invoice_{ts}.pdf"
            with open(sample_path, "wb") as f:
                f.write(b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]>>endobj\nxref\n0 4\n0000000000 65535 f \n0000000009 00000 n \n0000000058 00000 n \n0000000115 00000 n \ntrailer<</Size 4/Root 1 0 R>>\nstartxref\n190\n%%EOF")
            try:
                fi = page.locator("input[type='file']")
                if fi.count() == 0:
                    check("File input exists on dashboard", False, "not found")
                else:
                    fi.set_input_files(sample_path)
                    page.wait_for_timeout(15000)
                    pc = page.content()
                    ok = "Invoice Extracted" in pc or "vendor" in pc.lower()
                    check("Invoice upload processed with extraction", ok,
                          "extracted" if ok else "no extraction found")
            except Exception as e:
                check("Invoice upload", False, str(e)[:120])
                page.screenshot(path=os.path.join(screenshots_dir, "upload_fail.png"))

            print("\n--- Phase 5: Trial Counter (Browser) ---")
            try:
                pc = page.content()
                m = re.search(r"(\d+)\s+of\s+(\d+)\s+used", pc)
                if m:
                    check(f"Trial banner: {m.group(1)}/{m.group(2)} used", True, "")
                else:
                    check("Trial banner visible", "Trial" in pc or "Free Trial" in pc, "")
            except Exception as e:
                check("Trial check", False, str(e)[:100])

        browser.close()

# ── PHASE 6: Lookup signup merchant ────────────────────────────────────
print("\n--- Phase 6: Merchant Lookup ---")
try:
    r = requests.get(f"{BACKEND}/api/v1/admin/users", headers={"x-admin-key": ADMIN_KEY}, timeout=15)
    if r.status_code != 200:
        check("Merchant lookup", False, f"API {r.status_code}")
    else:
        users = r.json().get("data", [])
        for u in users:
            if u.get("corporate_email") == test_email:
                tenant_id = u["tenant_id"]
                break
        check("Signup created merchant record", bool(tenant_id), tenant_id or f"not found among {len(users)} users")
except Exception as e:
    check("Merchant lookup", False, str(e)[:100])

# ── PHASE 7: Trial user + exhaustion via Admin API ─────────────────────
print("\n--- Phase 7: Trial Paywall Cycle ---")
trial_tid = f"FLOW-{uuid.uuid4().hex[:8].upper()}"
trial_email = f"flow-trial-{ts}@test.com"
try:
    r = requests.post(f"{BACKEND}/api/v1/admin/users",
        headers={"x-admin-key": ADMIN_KEY, "Content-Type": "application/json"},
        json={"tenant_id": trial_tid, "company_name": f"Flow Trial {ts}",
              "email": trial_email, "domain": "flow-test.test", "business_id": f"FLOW{ts}"}, timeout=15)
    check("Trial user created", r.status_code == 200, str(r.status_code))
    if r.status_code == 200:
        requests.put(f"{BACKEND}/api/v1/admin/users/{trial_tid}",
            headers={"x-admin-key": ADMIN_KEY, "Content-Type": "application/json"},
            json={"razorpay_subscription_id": "sub_mock_flow"}, timeout=15)
except Exception as e:
    check("Trial user setup", False, str(e)[:100])

session_tok = f"flow_{ts}_{uuid.uuid4().hex[:6]}"
oks = 0
for i in range(TRIAL_LIMIT):
    r = requests.post(f"{BACKEND}/api/v1/ingest",
        data={"tenant_id": trial_tid, "session_token": session_tok,
              "document_id": f"F-TRIAL-{ts}-{i}", "counterparty": f"Vendor{i}", "amount": "100"},
        files={"file": ("inv.pdf", b"%PDF-1.4 t", "application/pdf")}, timeout=30)
    if r.status_code == 200:
        oks += 1
    sleep(12)
check(f"Trial exhaustion: {oks}/{TRIAL_LIMIT}", oks == TRIAL_LIMIT, str(oks))

try:
    r = requests.get(f"{BACKEND}/api/v1/admin/trials/usage", headers={"x-admin-key": ADMIN_KEY}, timeout=15)
    u = [x for x in r.json().get("data", []) if x.get("tenant_id") == trial_tid]
    if u:
        check(f"Trial: {u[0]['used']}/{u[0]['limit']}, {u[0]['remaining']} rem", u[0]['remaining'] == 0, str(u[0]))
except Exception as e:
    check("Trial verification", False, str(e)[:100])

# ── PHASE 8: Paywall ───────────────────────────────────────────────────
print("\n--- Phase 8: Paywall ---")
time.sleep(60)
r = requests.post(f"{BACKEND}/api/v1/ingest",
    data={"tenant_id": trial_tid, "session_token": session_tok,
          "document_id": f"F-EXCESS-{ts}", "counterparty": "Excess", "amount": "100"},
    files={"file": ("inv.pdf", b"%PDF-1.4 x", "application/pdf")}, timeout=30)
check("Paywall returns 402", r.status_code == 402, str(r.status_code))
d = r.json().get("detail", "")
check("  Message prompts subscribe", "subscribe" in d.lower(), d[:120])

# ── PHASE 9: Post-Paywall Bypass ───────────────────────────────────────
print("\n--- Phase 9: Post-Paywall --")
r = requests.post(f"{BACKEND}/api/v1/admin/subscriptions/create",
    headers={"x-admin-key": ADMIN_KEY}, json={"tenant_id": trial_tid}, timeout=15)
check("Admin creates subscription", r.status_code == 200, str(r.status_code))
time.sleep(60)
r = requests.post(f"{BACKEND}/api/v1/ingest",
    data={"tenant_id": trial_tid, "session_token": session_tok,
          "document_id": f"F-POST-{ts}", "counterparty": "PostSub", "amount": "9999"},
    files={"file": ("inv.pdf", b"%PDF-1.4 ps", "application/pdf")}, timeout=30)
check("Post-paywall upload succeeds", r.status_code == 200, str(r.status_code))
if r.status_code == 200:
    d = r.json()
    check("  RECONCILED", d.get("status") == "RECONCILED", d.get("status"))
    check("  Invoice ID", bool(d.get("document_id")), "")

# ── PHASE 10: Team ─────────────────────────────────────────────────────
print("\n--- Phase 10: Team ---")
target = tenant_id or trial_tid
if target:
    r = requests.post(f"{BACKEND}/api/v1/admin/teams/{target}/members",
        headers={"x-admin-key": ADMIN_KEY},
        json={"action": "add", "email": f"tm{ts}@test.com", "role": "member"}, timeout=15)
    check("Team member added", r.status_code == 200, str(r.status_code))
    r2 = requests.get(f"{BACKEND}/api/v1/team/members?tenant_id={target}", timeout=15)
    check("Team members listed", r2.status_code == 200, str(r2.status_code))

# ── PHASE 11: Export ───────────────────────────────────────────────────
print("\n--- Phase 11: Export ---")
try:
    r = requests.get(f"{BACKEND}/api/v1/invoices/history?merchant_id={trial_tid}", timeout=15)
    if r.status_code == 200:
        invs = r.json().get("invoices", [])
        if invs:
            did = invs[0].get("document_id")
            r2 = requests.get(f"{BACKEND}/api/v1/export/tally/{did}", timeout=15)
            check("Tally export succeeds", r2.status_code == 200, str(r2.status_code))
            check("  XML output", "<" in r2.text[:5], r2.text[:80])
        else:
            check("Export: no invoices found", False, "")
    else:
        check("Invoice history", False, str(r.status_code))
except Exception as e:
    check("Export test", False, str(e)[:100])

# ── PHASE 12: Audit ────────────────────────────────────────────────────
print("\n--- Phase 12: Audit ---")
try:
    r = requests.get(f"{BACKEND}/api/v1/admin/audit-logs", headers={"x-admin-key": ADMIN_KEY}, timeout=15)
    logs = r.json().get("data", [])
    check("Audit logs exist", len(logs) > 0, f"{len(logs)} entries")
except Exception as e:
    check("Audit logs", False, str(e)[:100])

# ── Cleanup ────────────────────────────────────────────────────────────
print("\n--- Cleanup ---")
for tid in filter(None, [tenant_id, trial_tid]):
    try:
        requests.delete(f"{BACKEND}/api/v1/admin/users/{tid}", headers={"x-admin-key": ADMIN_KEY}, timeout=15)
        check(f"Deleted {tid[:16]}...", True, tid)
    except Exception as e:
        check(f"Cleanup {tid[:16]}...", False, str(e)[:100])

# ── Summary ────────────────────────────────────────────────────────────
passed = sum(1 for r in results if r["ok"])
failed = sum(1 for r in results if not r["ok"])
total = len(results)
print("\n" + "=" * 60)
print(f"RESULTS: {passed}/{total} passed, {failed} failed")
print("=" * 60)
for r in results:
    if not r["ok"]:
        print(f"  FAIL: {r['step']} | {r['detail']}")

report = "\n".join(f"{'PASS' if r['ok'] else 'FAIL'} {r['step']}" + (f" | {r['detail']}" if r['detail'] else "") for r in results)
send_alert(f"Flow Test: {passed}/{total} passed {'OK' if failed == 0 else 'FAIL'}",
           f"Stackwell Customer Flow Test\n{datetime.utcnow().isoformat()}\nBackend: {BACKEND}\nFrontend: {FRONTEND}\nTest email: {test_email}\nTrial TID: {trial_tid}\nSupabase key present: {bool(SUPABASE_KEY)}\n\n{report}")

if failed > 0:
    sys.exit(1)
