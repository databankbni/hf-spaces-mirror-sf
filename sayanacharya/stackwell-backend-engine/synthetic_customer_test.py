import os, json, requests, time, smtplib, sys, uuid
from datetime import datetime
from email.mime.text import MIMEText

BACKEND = os.getenv("BACKEND_URL", "https://sayanacharya-stackwell-backend-engine.hf.space")
FRONTEND = os.getenv("FRONTEND_URL", "https://stackwellautomation.online")
ADMIN_KEY = os.getenv("ADMIN_SECRET_KEY", "sw-978a2d3f4b5c")
ALERT_EMAIL = os.getenv("ALERT_EMAIL", "sayanrockz222@gmail.com")
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.zoho.in")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "team@stackwellautomation.online")
SMTP_PASS = os.getenv("SMTP_PASS", "KgMgyNXbUTwp")

TRIAL_LIMIT = 10
results = []

def check(step, ok, detail=""):
    results.append({"step": step, "ok": ok, "detail": detail})
    mark = "PASS" if ok else "FAIL"
    print(f"  [{mark}] {step}" + (f" — {detail}" if detail else ""))

def send_alert(subject, body):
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
        print(f"  [WARN] Email send failed: {e}")

def sleep(sec=1.5):
    time.sleep(sec)

print("=" * 60)
print("SYNTHETIC CUSTOMER TEST")
print("Started:", datetime.utcnow().isoformat())
print("=" * 60)

# ── Phase 1: Pre-Signup ──
print("\n--- Phase 1: Pre-Signup ---")
for page in ["/", "/pricing", "/signup", "/login"]:
    r = requests.get(FRONTEND + page, timeout=15)
    check(f"Frontend {page} loads", r.status_code == 200, str(r.status_code))

signup_html = requests.get(FRONTEND + "/signup", timeout=15).text
check("Signup has Company Name field", "Company Name" in signup_html)
check("Signup has Email field", "Email" in signup_html)
check("Signup has Show password", "Show" in signup_html or "Hide" in signup_html)
sleep()

# ── Phase 2: Create PAID user (normal signup flow) ──
print("\n--- Phase 2: Paid User Signup ---")
ts = int(time.time())
paid_tid = None
paid_email = f"paid{ts}@stackwell.test"
try:
    r = requests.post(f"{BACKEND}/api/v1/auth/signup", json={
        "email": paid_email,
        "company_name": f"Paid Corp {ts}",
        "country": "India",
        "business_id": f"PAID{ts}",
    }, timeout=15)
    ok = r.status_code == 200
    data = r.json()
    paid_tid = data.get("tenant_id", "")
    sub_id = data.get("razorpay_subscription_id", "")
    check("Paid signup returns 200", ok, str(r.status_code))
    check("Paid tenant ID created", bool(paid_tid), paid_tid)
    check("LIVE Razorpay sub created", bool(sub_id) and sub_id.startswith("sub_"), sub_id)
    check("Trial expiry far future", data.get("trial_expires_at") == "2099-12-31T23:59:59", data.get("trial_expires_at"))
except Exception as e:
    check("Paid signup", False, str(e))

if not paid_tid:
    print("  Cannot continue without paid tenant — aborting.")
    send_alert("SYNTHETIC TEST: Signup failed", "\n".join(f"{'PASS' if r['ok'] else 'FAIL'} {r['step']}" for r in results))
    sys.exit(1)

sleep()

# ── Phase 3: Create TRIAL user (no subscription — for paywall test) ──
print("\n--- Phase 3: Trial User (no sub) ---")
trial_tid = f"TRIAL-{uuid.uuid4().hex[:8].upper()}"
trial_email = f"trial{ts}@trial-only.test"
try:
    r = requests.post(f"{BACKEND}/api/v1/admin/users", headers={"x-admin-key": ADMIN_KEY, "Content-Type": "application/json"}, json={
        "tenant_id": trial_tid,
        "company_name": f"Trial Corp {ts}",
        "email": trial_email,
        "domain": "trial-only.test",
        "business_id": f"TRIAL{ts}",
    }, timeout=15)
    check("Trial user created via Admin API", r.status_code == 200, str(r.status_code))
    if r.status_code == 200:
        requests.put(f"{BACKEND}/api/v1/admin/users/{trial_tid}", headers={"x-admin-key": ADMIN_KEY}, json={"razorpay_subscription_id": "sub_mock_synthetic"}, timeout=15)
except Exception as e:
    check("Trial user creation", False, str(e))
sleep()

# ── Phase 4: Verify merchants via Admin API ──
print("\n--- Phase 4: Merchant Verification ---")
for label, tid in [("Paid user", paid_tid), ("Trial user", trial_tid)]:
    r = requests.get(f"{BACKEND}/api/v1/admin/users/{tid}", headers={"x-admin-key": ADMIN_KEY}, timeout=15)
    ok = r.status_code == 200
    check(f"{label} merchant fetched", ok, str(r.status_code))
    if ok:
        u = r.json().get("data", {}).get("user", {})
        check(f"  Status ACTIVE", u.get("account_status") == "ACTIVE", u.get("account_status"))
sleep()

# ── Phase 5: Upload invoices (paid user — should bypass trial) ──
print("\n--- Phase 5: Paid User Uploads ---")
r = requests.post(f"{BACKEND}/api/v1/ingest", data={
    "tenant_id": paid_tid, "session_token": f"synth_{ts}",
    "document_id": f"PAID-DOC-{ts}", "counterparty": "Paid Vendor", "amount": "5000",
}, files={"file": ("inv.pdf", b"%PDF-1.4 paid", "application/pdf")}, timeout=30)
check("Paid user upload succeeds", r.status_code == 200, str(r.status_code))
if r.status_code == 200:
    d = r.json()
    check("  RECONCILED", d.get("status") == "RECONCILED", d.get("status"))
    check("  UTR allocated", bool(d.get("utr_allocated")), "")
    check("  AI extracted > 0", d.get("amount", 0) > 0, str(d.get("amount")))
sleep()

# ── Phase 6: Trial user — upload until exhausted ──
print(f"\n--- Phase 6: Trial User — Exhaust {TRIAL_LIMIT} Credits ---")
trial_upload_oks = 0
for i in range(TRIAL_LIMIT):
    r = requests.post(f"{BACKEND}/api/v1/ingest", data={
        "tenant_id": trial_tid, "session_token": f"trial_{ts}",
        "document_id": f"TRIAL-DOC-{ts}-{i}", "counterparty": f"Trial Vendor {i}", "amount": "100",
    }, files={"file": ("inv.pdf", b"%PDF-1.4 trial", "application/pdf")}, timeout=30)
    if r.status_code == 200:
        trial_upload_oks += 1
    sleep(12)
check(f"All {TRIAL_LIMIT} trial uploads succeeded", trial_upload_oks == TRIAL_LIMIT, f"{trial_upload_oks} of {TRIAL_LIMIT}")

# Verify trial usage
r = requests.get(f"{BACKEND}/api/v1/admin/trials/usage", headers={"x-admin-key": ADMIN_KEY}, timeout=15)
usage = r.json().get("data", [])
my_u = [u for u in usage if u.get("tenant_id") == trial_tid]
check("Trial usage tracked", len(my_u) > 0, "")
if my_u:
    u = my_u[0]
    check(f"  Used = {TRIAL_LIMIT}", u.get("used") == TRIAL_LIMIT, str(u.get("used")))
    check(f"  Remaining = 0", u.get("remaining") == 0, str(u.get("remaining")))
    check(f"  Limit = {TRIAL_LIMIT}", u.get("limit") == TRIAL_LIMIT, str(u.get("limit")))
sleep()

# ── Phase 7: Paywall Test (wait for rate limit to reset) ──
print("\n--- Phase 7: Paywall Test (waiting 60s for rate limit reset) ---")
time.sleep(60)
r = requests.post(f"{BACKEND}/api/v1/ingest", data={
    "tenant_id": trial_tid, "session_token": f"trial_{ts}",
    "document_id": f"TRIAL-EXCESS-{ts}", "counterparty": "Excess Vendor", "amount": "100",
}, files={"file": ("inv.pdf", b"%PDF-1.4 excess", "application/pdf")}, timeout=30)
check("Paywall triggers 402", r.status_code == 402, str(r.status_code))
d = r.json()
detail = d.get("detail", "")
check("  Message says subscribe", "subscribe" in detail.lower(), detail[:120])
sleep()

# ── Phase 8: Admin API bypasses paywall for trial user ──
print("\n--- Phase 8: Subscription Bypass (Admin API) ---")
r = requests.post(f"{BACKEND}/api/v1/admin/subscriptions/create", headers={"x-admin-key": ADMIN_KEY}, json={"tenant_id": trial_tid}, timeout=15)
check("Admin creates sub for trial user", r.status_code == 200, str(r.status_code))
check("  Subscription created", r.json().get("message") == "Subscription created", r.json().get("message", ""))
sleep()

# Verify subscription
r = requests.get(f"{BACKEND}/api/v1/admin/subscriptions", headers={"x-admin-key": ADMIN_KEY}, timeout=15)
subs = r.json().get("data", [])
match = [s for s in subs if s.get("tenant_id") == trial_tid]
check("Subscription visible in listing", len(match) > 0, "")
if match:
    check("  Has sub ID", bool(match[0].get("razorpay_subscription_id")), "")
sleep()

# ── Phase 9: Post-Subscription Upload (wait for rate limit) ──
time.sleep(60)
print("\n--- Phase 9: Post-Subscription Upload ---")
r = requests.post(f"{BACKEND}/api/v1/ingest", data={
    "tenant_id": trial_tid, "session_token": f"trial_{ts}",
    "document_id": f"POSTSUB-{ts}", "counterparty": "PostSub Vendor", "amount": "9999",
}, files={"file": ("inv.pdf", b"%PDF-1.4 postsub", "application/pdf")}, timeout=30)
check("Post-sub upload succeeds", r.status_code == 200, str(r.status_code))
if r.status_code == 200:
    d = r.json()
    check("  RECONCILED", d.get("status") == "RECONCILED", d.get("status"))
    check("  Invoice ID returned", bool(d.get("document_id")), "")
sleep()

# ── Phase 10: Team Features ──
print("\n--- Phase 10: Team Features ---")
r = requests.post(f"{BACKEND}/api/v1/admin/teams/{paid_tid}/members", headers={"x-admin-key": ADMIN_KEY}, json={
    "action": "add", "email": f"teammate{ts}@test.com", "role": "member",
}, timeout=15)
check("Team member added", r.status_code == 200, str(r.status_code))
r2 = requests.get(f"{BACKEND}/api/v1/team/members?tenant_id={paid_tid}", timeout=15)
check("Team members listed", r2.status_code == 200, str(r2.status_code))
sleep()

# ── Phase 11: Admin Audit Logs ──
print("\n--- Phase 11: Admin Audit ---")
r = requests.get(f"{BACKEND}/api/v1/admin/audit-logs", headers={"x-admin-key": ADMIN_KEY}, timeout=15)
logs = r.json().get("data", [])
check("Audit logs exist", len(logs) > 0, f"{len(logs)} entries")
if logs:
    actions = set(l.get("action") for l in logs)
    check("  User creation logged", "create_user" in actions, str(list(actions)[:5]))
    check("  Subscription logged", "create_subscription" in actions, "")
sleep()

# ── Phase 12: Workflow Test (built-in) ──
print("\n--- Phase 12: Workflow Tests ---")
r = requests.post(f"{BACKEND}/api/v1/admin/workflows/run", headers={"x-admin-key": ADMIN_KEY}, json={}, timeout=60)
check("Workflow run returns 200", r.status_code == 200, str(r.status_code))
if r.status_code == 200:
    wf = r.json().get("data", {}).get("results", {})
    wf_status = wf.get("status", "?")
    check(f"  Status: {wf_status}", wf_status == "all_pass", str(wf))
sleep()

# ── Cleanup ──
print("\n--- Cleanup ---")
for tid in [paid_tid, trial_tid]:
    try:
        r = requests.delete(f"{BACKEND}/api/v1/admin/users/{tid}", headers={"x-admin-key": ADMIN_KEY}, timeout=15)
        check(f"User {tid[:16]}... deleted", r.status_code == 200, str(r.status_code))
    except Exception as e:
        check(f"Cleanup {tid[:16]}...", False, str(e))

# ── Summary ──
passed = sum(1 for r in results if r["ok"])
failed = sum(1 for r in results if not r["ok"])
total = len(results)
print("\n" + "=" * 60)
print(f"RESULTS: {passed}/{total} passed, {failed} failed")
print("=" * 60)
for r in results:
    if not r["ok"]:
        print(f"  FAIL: {r['step']} | {r['detail']}")

report_body = "\n".join(f"{'PASS' if r['ok'] else 'FAIL'} {r['step']}" + (f" | {r['detail']}" if r['detail'] else "") for r in results)
subject = f"Stackwell Synthetic Test: {passed}/{total} passed" + (" ✅" if failed == 0 else " ❌")
send_alert(subject, f"Stackwell Synthetic Customer Test\nTimestamp: {datetime.utcnow().isoformat()}\nTarget: {BACKEND}\nFrontend: {FRONTEND}\n\n{report_body}")

if failed > 0:
    sys.exit(1)
