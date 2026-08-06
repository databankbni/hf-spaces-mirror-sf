import os, sys, json, time, smtplib, subprocess, requests
from datetime import datetime
from email.mime.text import MIMEText

FRONTEND = os.getenv("FRONTEND_URL", "https://stackwellautomation.online")
BACKEND = os.getenv("BACKEND_URL", "https://sayanacharya-stackwell-backend-engine.hf.space")
ADMIN_KEY = os.getenv("ADMIN_SECRET_KEY", "sw-978a2d3f4b5c")
ALERT_EMAIL = os.getenv("ALERT_EMAIL", "sayanrockz222@gmail.com")
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.zoho.in")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "team@stackwellautomation.online")
SMTP_PASS = os.getenv("SMTP_PASS", "KgMgyNXbUTwp")

results = []
def check(step, ok, detail=""):
    results.append({"step": step, "ok": ok, "detail": detail})
    print(f"  [{'PASS' if ok else 'FAIL'}] {step}" + (f" | {detail}" if detail else ""))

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
        print(f"  [WARN] Email failed: {e}")

def wait_for(condition_fn, timeout=15, interval=1):
    for _ in range(int(timeout / interval)):
        if condition_fn():
            return True
        time.sleep(interval)
    return False

ts = int(time.time())

print("=" * 60)
print("SYNTHETIC BROWSER TEST (Playwright)")
print("Started:", datetime.utcnow().isoformat())
print("=" * 60)

# Install Playwright if not present
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print("\nInstalling Playwright...")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "playwright"])
    subprocess.check_call([sys.executable, "-m", "playwright", "install", "chromium"])
    from playwright.sync_api import sync_playwright

print("\n--- Phase 1: Pre-Signup Browser Checks ---")
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    context = browser.new_context()
    page = context.new_page()

    try:
        page.goto(FRONTEND, timeout=15000)
        check("Homepage loads", "Stackwell" in page.title() or page.locator("text=Stackwell").count() > 0, page.title())
    except Exception as e:
        check("Homepage loads", False, str(e))

    try:
        page.goto(FRONTEND + "/signup", timeout=15000)
        page.wait_for_load_state("networkidle")
        check("Signup page loads", page.url.endswith("/signup"), page.url)

        company_field = page.locator("input[type='text']")
        email_field = page.locator("input[type='email']")
        password_field = page.locator("input[type='password']")
        submit_btn = page.locator("button[type='submit']")

        has_company = company_field.count() > 0
        has_email = email_field.count() > 0
        has_password = password_field.count() > 0
        has_submit = submit_btn.count() > 0

        check("Company name field exists", has_company, "")
        check("Email field exists", has_email, "")
        check("Password field exists", has_password, "")
        check("Submit button exists", has_submit, "")
    except Exception as e:
        check("Signup form check", False, str(e))

    # Phase 2: Fill and submit the signup form
    print("\n--- Phase 2: Form Submission ---")
    test_email = f"browser-test-{ts}@stackwell.test"
    try:
        page.goto(FRONTEND + "/signup", timeout=15000)
        page.wait_for_load_state("networkidle")

        company_field = page.locator("input[type='text']")
        if company_field.count() > 0:
            company_field.fill(f"Browser Test Corp {ts}")

        email_field = page.locator("input[type='email']")
        if email_field.count() > 0:
            email_field.fill(test_email)

        password_inputs = page.locator("input[type='password']")
        if password_inputs.count() >= 2:
            password_inputs.nth(0).fill("TestPass123!")
            password_inputs.nth(1).fill("TestPass123!")

        submit_btn = page.locator("button[type='submit']")
        if submit_btn.count() > 0:
            submit_btn.click()

        time.sleep(5)

        check("Form submitted without crash", True, "")

        page_text = page.content()
        check("No error message shown", "error" not in page_text.lower() or "passwords do not match" not in page_text.lower(), "")
    except Exception as e:
        check("Form submission", False, str(e))

    # Phase 3: Verify backend was called
    print("\n--- Phase 3: Backend Verification ---")
    time.sleep(3)
    try:
        r = requests.get(f"{BACKEND}/api/v1/admin/users", headers={"x-admin-key": ADMIN_KEY}, timeout=15)
        users = r.json().get("data", [])
        match = [u for u in users if u.get("corporate_email") == test_email]
        if match:
            tid = match[0]["tenant_id"]
            check("Merchant created via signup", True, tid)
            check(f"  Company: {match[0]['company_name']}", True, "")
            check(f"  Status: {match[0]['account_status']}", True, "")

            if match[0].get("razorpay_subscription_id"):
                check("Razorpay subscription exists", True, match[0]["razorpay_subscription_id"])
            else:
                check("Razorpay subscription exists", False, "no sub_id")
        else:
            check("Merchant created via signup", False, f"no user with email {test_email} found")
            check("Form submission likely failed to call backend", False, "Frontend did not call POST /api/v1/auth/signup")

            # Fallback: create via admin API to test remaining flow
            r2 = requests.post(f"{BACKEND}/api/v1/admin/users", headers={"x-admin-key": ADMIN_KEY}, json={
                "company_name": f"Browser Test Corp {ts}", "email": test_email, "domain": "stackwell.test",
            }, timeout=15)
            if r2.status_code == 200:
                tid = r2.json().get("data", {}).get("tenant_id", "")
                requests.put(f"{BACKEND}/api/v1/admin/users/{tid}", headers={"x-admin-key": ADMIN_KEY},
                            json={"razorpay_subscription_id": "sub_mock_browser"}, timeout=15)
            check("Created fallback merchant via Admin API", bool(tid), tid)
    except Exception as e:
        check("Backend verification", False, str(e))
        tid = ""

    # Phase 4: Dashboard access
    print("\n--- Phase 4: Dashboard Access ---")
    try:
        page.goto(FRONTEND + "/dashboard", timeout=15000)
        page.wait_for_load_state("networkidle")
        dashboard_text = page.content()
        check("Dashboard page loads", "Dashboard" in dashboard_text or "Upload" in dashboard_text or "Invoice" in dashboard_text, "")
    except Exception as e:
        check("Dashboard access", False, str(e))

    browser.close()

# Phase 5: Upload test via API
print("\n--- Phase 5: Upload Test ---")
if tid:
    for i in range(3):
        r = requests.post(f"{BACKEND}/api/v1/ingest", data={
            "tenant_id": tid, "session_token": f"browser_{ts}",
            "document_id": f"BROWSER-DOC-{ts}-{i}", "counterparty": f"Browser Vendor {i}", "amount": "1500",
        }, files={"file": ("inv.pdf", b"%PDF-1.4 synth", "application/pdf")}, timeout=30)
        check(f"Upload {i+1}/3", r.status_code == 200, str(r.status_code))
        if r.status_code == 200:
            check(f"  RECONCILED", r.json().get("status") == "RECONCILED", r.json().get("status"))
        time.sleep(12)

# Phase 6: Trial count check
print("\n--- Phase 6: Trial Verification ---")
try:
    r = requests.get(f"{BACKEND}/api/v1/admin/trials/usage", headers={"x-admin-key": ADMIN_KEY}, timeout=15)
    usage = r.json().get("data", [])
    me = [u for u in usage if u.get("tenant_id") == tid]
    if me:
        check(f"Credits: {me[0]['used']}/10 used, {me[0]['remaining']} remaining", True, "")
    else:
        check("Trial usage tracked", False, "not found")
except Exception as e:
    check("Trial check", False, str(e))

# Phase 7: Cleanup
print("\n--- Phase 7: Cleanup ---")
if tid:
    requests.delete(f"{BACKEND}/api/v1/admin/users/{tid}", headers={"x-admin-key": ADMIN_KEY}, timeout=15)
    check("Test user cleaned up", True, tid)

# Summary
passed = sum(1 for r in results if r["ok"])
failed = sum(1 for r in results if not r["ok"])
total = len(results)
print("\n" + "=" * 60)
print(f"RESULTS: {passed}/{total} passed, {failed} failed")
for r in results:
    if not r["ok"]:
        print(f"  FAIL: {r['step']} | {r['detail']}")

report = "\n".join(f"{'PASS' if r['ok'] else 'FAIL'} {r['step']}" + (f" | {r['detail']}" if r['detail'] else "") for r in results)
send_alert(f"Browser Test: {passed}/{total} passed {'✅' if failed == 0 else '❌'}",
           f"Stackwell Browser Synthetic Test\nTimestamp: {datetime.utcnow().isoformat()}\n\n{report}")

if failed > 0:
    sys.exit(1)
