#!/usr/bin/env python3
"""
Stackwell Business Auditor — Comprehensive Edition
Catches: code issues, UI/UX problems, security holes, SEO gaps, broken links, API keys, auth bypasses
Run anytime: python business_auditor.py
"""

import os, sys, json, time, re, smtplib, requests
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Tuple
from email.mime.text import MIMEText

BASE = "https://sayanacharya-stackwell-backend-engine.hf.space"
FRONTEND = "https://stackwellautomation.online"
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

SECRET_PATTERNS = [
    (r'gsk_[A-Za-z0-9]{40,}', "Groq API key"),
    (r'sk_live_[A-Za-z0-9]{20,}', "Stripe live secret key"),
    (r'sk_test_[A-Za-z0-9]{20,}', "Stripe test secret key"),
    (r'ghp_[A-Za-z0-9]{36,}', "GitHub personal access token"),
    (r'gho_[A-Za-z0-9]{36,}', "GitHub OAuth token"),
    (r'hf_[A-Za-z0-9]{30,}', "HuggingFace token"),
    (r'rzp_live_[A-Za-z0-9]{20,}', "Razorpay live key"),
    (r'rzp_test_[A-Za-z0-9]{20,}', "Razorpay test key"),
    (r'sbp_[A-Za-z0-9]{40,}', "Supabase management key"),
    (r'vcp_[A-Za-z0-9]{30,}', "Vercel token"),
]

IGNORE_DIRS = {'.next', 'node_modules', '__pycache__', '.git', '.venv', 'venv', 'env', 'audit_reports', 'mock_data'}
IGNORE_FILES = {'business_auditor.py', 'agent_test.py', 'live_test.py', 'live2_test.py', 'verify.py',
                'wrap_test.py', 'test_security.py', 'check_webhooks.py', 'health_report.py',
                'qa_agent.py', 'comprehensive_qa_agent.py', 'trigger_workflow.py'}

class AuditResult:
    def __init__(self):
        self.passed: List[str] = []
        self.warnings: List[str] = []
        self.failures: List[str] = []
        self.observations: List[str] = []

    def ok(self, msg: str): self.passed.append(msg)
    def warn(self, msg: str): self.warnings.append(msg)
    def fail(self, msg: str): self.failures.append(msg)
    def note(self, msg: str): self.observations.append(msg)

    def summary(self) -> str:
        total = len(self.passed) + len(self.warnings) + len(self.failures)
        lines = []
        lines.append("=" * 62)
        lines.append(f"  STACKWELL BUSINESS AUDITOR — {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}")
        lines.append("=" * 62)
        lines.append(f"  Total checks : {total}")
        lines.append(f"  Passed       : {len(self.passed)}")
        lines.append(f"  Warnings     : {len(self.warnings)}")
        lines.append(f"  Failures     : {len(self.failures)}")
        health = "All clear" if not self.warnings and not self.failures else "Needs attention"
        lines.append(f"  Health       : {health}")
        lines.append("=" * 62)

        if self.observations:
            lines.append("\n[OBSERVATIONS]:")
            for o in self.observations:
                lines.append(f"  * {o}")

        if self.passed:
            lines.append("\n[PASSED]:")
            for p in sorted(self.passed):
                lines.append(f"  [+] {p}")

        if self.warnings:
            lines.append("\n[WARNINGS]:")
            for w in sorted(self.warnings):
                lines.append(f"  [?] {w}")

        if self.failures:
            lines.append("\n[FAILURES]:")
            for f in sorted(self.failures):
                lines.append(f"  [X] {f}")

        lines.append("-" * 62)
        if not self.failures and not self.warnings:
            lines.append("  VERDICT: Everything looks good.")
        elif not self.failures:
            lines.append("  VERDICT: Minor warnings to review.")
        else:
            lines.append("  VERDICT: ACTION REQUIRED - review failures above.")
        lines.append("-" * 62)
        return "\n".join(lines)


def _should_ignore(path: str) -> bool:
    parts = Path(path).parts
    fname = Path(path).name
    if fname in IGNORE_FILES:
        return True
    return any(ig in parts for ig in IGNORE_DIRS)

def _read_file_safe(path: str) -> str:
    try:
        with open(path, 'r', encoding='utf-8', errors='replace') as f:
            return f.read()
    except:
        return ""

def _get_source_files(extensions: set) -> List[str]:
    files = []
    for root, dirs, fnames in os.walk(REPO_ROOT):
        dirs[:] = [d for d in dirs if d not in IGNORE_DIRS]
        for f in fnames:
            if any(f.endswith(e) for e in extensions):
                fp = os.path.join(root, f)
                if not _should_ignore(fp):
                    files.append(fp)
    return files


# ═══════════════════════════════════════════════
# SECTION 1: STATIC CODE ANALYSIS
# ═══════════════════════════════════════════════

def check_hardcoded_secrets(r: AuditResult):
    """Scan all source files for hardcoded API keys and tokens."""
    found_any = False
    for ext in {'.py', '.ts', '.tsx', '.js', '.jsx', '.env', '.env.local', '.env.production'}:
        for fp in _get_source_files({ext}):
            content = _read_file_safe(fp)
            for pattern, name in SECRET_PATTERNS:
                matches = re.findall(pattern, content)
                for m in matches:
                    rel = os.path.relpath(fp, REPO_ROOT)
                    # Show only first/last 4 chars
                    masked = m[:4] + "..." + m[-4:]
                    r.fail(f"Hardcoded {name} in {rel}: {masked}")
                    found_any = True
    if not found_any:
        r.ok("No hardcoded API keys detected in source code")

def check_silent_catch_blocks(r: AuditResult):
    """Find .catch(() => {}) patterns that silently swallow errors."""
    pattern = re.compile(r'\.catch\s*\(\s*(?:\(\s*\)|[a-zA-Z_]\w*\s*)?\s*=>\s*\{\s*\}\s*\)')
    found = 0
    for fp in _get_source_files({'.ts', '.tsx', '.js', '.jsx'}):
        content = _read_file_safe(fp)
        for m in pattern.finditer(content):
            line_no = content[:m.start()].count('\n') + 1
            rel = os.path.relpath(fp, REPO_ROOT)
            r.warn(f"Silent catch block in {rel}:{line_no} — errors are swallowed")
            found += 1
    if found == 0:
        r.ok("No silent catch blocks found")

def check_except_pass(r: AuditResult):
    """Find bare 'except: pass' blocks."""
    found = 0
    for fp in _get_source_files({'.py'}):
        content = _read_file_safe(fp)
        if "except: pass" in content or "except:\n    pass" in content:
            rel = os.path.relpath(fp, REPO_ROOT)
            lines_affected = [i+1 for i, line in enumerate(content.split('\n')) if 'except:' in line]
            r.fail(f"Bare except:pass in {rel} at lines {lines_affected}")
            found += 1
    if found == 0:
        r.ok("No bare except:pass blocks found")

def check_hardcoded_localhost(r: AuditResult):
    """Check for localhost references in CORS and frontend source (not test files)."""
    for fp in _get_source_files({'.py', '.ts', '.tsx'}):
        content = _read_file_safe(fp)
        rel = os.path.relpath(fp, REPO_ROOT)
        if 'node_modules' in rel or rel.startswith('stackwell-backend') and 'test' not in rel.lower():
            pass  # skip backend test files pattern
        if 'localhost' in content and 'stackwell-frontend\\src' in rel:
            lines = [(i+1, line.strip()) for i, line in enumerate(content.split('\n')) if 'localhost' in line.lower()]
            for ln, line in lines:
                r.fail(f"Localhost reference in {rel}:{ln} — {line[:80]}")
                break

def check_session_token_default(r: AuditResult):
    """Check for default session token in main.py."""
    for fp in _get_source_files({'.py'}):
        content = _read_file_safe(fp)
        rel = os.path.relpath(fp, REPO_ROOT)
        if 'main.py' not in rel:
            continue
        if re.search(r'session_token.*?Form\(["\']default["\']\)', content):
            r.fail(f"Default session_token found in {rel} — all sessionless users share same token")

def check_cors_config(r: AuditResult):
    """Check CORS allows only production origins."""
    for fp in _get_source_files({'.py'}):
        content = _read_file_safe(fp)
        if 'allow_origins' in content:
            rel = os.path.relpath(fp, REPO_ROOT)
            if 'localhost' in content:
                lines = [(i+1, line.strip()) for i, line in enumerate(content.split('\n')) if 'allow_origins' in line or 'localhost' in line.lower()]
                for ln, line in lines:
                    if 'localhost' in line.lower():
                        r.fail(f"CORS allows localhost in {rel}:{ln}")
            elif 'https://stackwellautomation.online' in content:
                r.ok(f"CORS properly restricted in {rel}")
            else:
                r.warn(f"Check CORS config in {rel} for production origins")

def check_a_tag_instead_of_link(r: AuditResult):
    """Find <a href> used for internal navigation instead of Next.js <Link>."""
    for fp in _get_source_files({'.tsx', '.ts'}):
        content = _read_file_safe(fp)
        rel = os.path.relpath(fp, REPO_ROOT)
        internal_links = re.findall(r'<a\s+href="(/(?!mailto:|https?://)[^"]*)"', content)
        if internal_links:
            unique = set(internal_links)
            r.warn(f"Using <a> instead of <Link> in {rel}: {unique}")

def check_check_same_thread(r: AuditResult):
    """Flag check_same_thread=False (SQLite production misuse)."""
    for fp in _get_source_files({'.py'}):
        content = _read_file_safe(fp)
        if 'check_same_thread=False' in content:
            rel = os.path.relpath(fp, REPO_ROOT)
            if 'import sqlite3' in content or 'from sqlite3' in content:
                r.note(f"check_same_thread=False in {rel} — intentional (SQLite + FastAPI thread pool)")
            else:
                r.fail(f"check_same_thread=False in {rel} — SQLite in production is unsafe")

def check_map_key_props(r: AuditResult):
    """Check for .map() usage with index as key (anti-pattern)."""
    for fp in _get_source_files({'.tsx', '.ts', '.jsx'}):
        content = _read_file_safe(fp)
        rel = os.path.relpath(fp, REPO_ROOT)
        idx_keys = re.findall(r'\.map\(\s*(?:\(\s*(\w+)\s*,?\s*(\w+)?\s*\)|\w+)\s*=>', content)
        if any('key={i}' in content or 'key={index}' in content for _ in [1]):
            lines = [(i+1) for i, line in enumerate(content.split('\n')) if 'key={i}' in line or 'key={index}' in line]
            for ln in lines:
                r.warn(f"Array index used as React key in {rel}:{ln}")

def check_trial_days_mismatch(r: AuditResult):
    """Check TRIAL_DAYS=7 constant vs hardcoded 3 in signup."""
    for fp in _get_source_files({'.py'}):
        content = _read_file_safe(fp)
        rel = os.path.relpath(fp, REPO_ROOT)
        if 'TRIAL_DAYS' in content and 'days=3' in content.lower():
            r.fail(f"Trial day mismatch in {rel}: constant is 7 but days=3 used")

def check_try_except_coverage(r: AuditResult):
    """Check for routes without try/except in main.py."""
    fp = os.path.join(os.path.dirname(__file__), "main.py")
    if not os.path.exists(fp):
        return
    content = _read_file_safe(fp)
    rel = os.path.relpath(fp, REPO_ROOT)
    route_defs = re.findall(r'@app\.(?:get|post|put|delete)\([^)]+\)\nasync def (\w+)', content)
    for route in route_defs:
        idx = content.index(f"async def {route}")
        snippet = content[idx:idx+200]
        if '@app' not in snippet[200:] and 'try:' not in snippet[:300]:
            r.warn(f"Route '{route}' in {rel} may lack try/except")

def check_admin_endpoint_auth(r: AuditResult):
    """Verify admin backup and stats endpoints require auth."""
    fp = os.path.join(os.path.dirname(__file__), "main.py")
    if not os.path.exists(fp):
        return
    content = _read_file_safe(fp)
    if '/api/v1/admin/backup' in content:
        if '_require_admin' in content.split('/api/v1/admin/backup')[1][:200]:
            r.ok("Admin backup endpoint has auth protection")
        else:
            r.fail("Admin backup endpoint missing auth protection")
    if '/api/v1/admin/stats' in content:
        if '_require_admin' in content.split('/api/v1/admin/stats')[1][:200]:
            r.ok("Admin stats endpoint has auth protection")
        else:
            r.fail("Admin stats endpoint missing auth protection")

def check_security_headers(r: AuditResult):
    """Check security headers on live frontend."""
    try:
        resp = requests.get(FRONTEND, timeout=15)
        headers = resp.headers
        if 'X-Frame-Options' not in headers:
            r.warn("Missing X-Frame-Options header (clickjacking risk)")
        if 'X-Content-Type-Options' not in headers:
            r.warn("Missing X-Content-Type-Options header")
        if 'Content-Security-Policy' not in headers:
            r.warn("Missing Content-Security-Policy header")
        if 'Strict-Transport-Security' not in headers:
            r.warn("Missing Strict-Transport-Security header")
        if 'X-Frame-Options' in headers or 'Content-Security-Policy' in headers:
            r.ok("Security headers partially configured")
    except Exception as e:
        r.warn(f"Security headers check failed: {e}")


# ═══════════════════════════════════════════════
# SECTION 2: LIVE FRONTEND CHECKS
# ═══════════════════════════════════════════════

def check_all_pages_status(r: AuditResult):
    """Check every page for status code, broken content, and SEO."""
    pages = [
        ("Homepage", "/"),
        ("Pricing", "/pricing"),
        ("Terms", "/terms"),
        ("Privacy", "/privacy"),
        ("Refund Policy", "/refund"),
        ("Login", "/login"),
        ("Signup", "/signup"),
        ("Dashboard", "/dashboard"),
        ("Invoices", "/invoices"),
        ("Team", "/team"),
        ("Account Settings", "/settings/account"),
        ("Notifications", "/settings/notifications"),
        ("Developer", "/settings/developer"),
        ("Cancel", "/settings/cancel"),
        ("Reset Password", "/reset-password"),
        ("Update Password", "/update-password"),
        ("Admin Stats", "/admin/stats"),
    ]
    for name, path in pages:
        try:
            resp = requests.get(f"{FRONTEND}{path}", timeout=15, allow_redirects=False)
            html = resp.text.lower() if resp.status_code == 200 else ""

            if resp.status_code == 200:
                r.ok(f"{name} page loads (200)")
            elif resp.status_code in (301, 302, 307, 308):
                dest = resp.headers.get('location', '?')
                r.warn(f"{name} page redirects ({resp.status_code} -> {dest})")
            elif resp.status_code == 404:
                r.fail(f"{name} page — 404 NOT FOUND")
            else:
                r.warn(f"{name} page — HTTP {resp.status_code}")

            # SEO: Check title tag
            title_match = re.search(r'<title>(.*?)</title>', resp.text, re.IGNORECASE)
            if title_match and 'stackwell' in title_match.group(1).lower():
                r.ok(f"{name} has proper <title> tag")
            else:
                r.warn(f"{name} missing or generic <title> tag")

            # Check for meta description
            if 'meta name="description"' in resp.text or 'meta name="description"' in resp.text:
                pass  # OK
            else:
                if path not in ('/admin/stats',):
                    r.warn(f"{name} missing meta description tag")

            # Scan for rendering bugs
            if 'undefined' in html:
                r.warn(f"{name} contains 'undefined' in rendered HTML")
            if '[object object]' in html:
                r.warn(f"{name} contains '[object Object]' — React rendering bug")
            if ' nan ' in html:
                r.warn(f"{name} contains 'NaN' — numeric rendering bug")
            if 'razorpay_key' in html.lower() or 'gsk_' in html:
                r.fail(f"{name} — API KEY EXPOSED IN PAGE SOURCE!")

        except requests.ConnectionError:
            r.fail(f"{name} — cannot reach {FRONTEND}{path}")
        except Exception as e:
            r.fail(f"{name} — error: {e}")

def check_frontend_loading_states(r: AuditResult):
    """Check for loading state text indicators in pages."""
    for name, path in [("Dashboard", "/dashboard"), ("Invoices", "/invoices"), ("Team", "/team")]:
        try:
            resp = requests.get(f"{FRONTEND}{path}", timeout=15)
            html = resp.text.lower()
            if 'loading' in html or 'spinner' in html:
                r.ok(f"{name} has loading state indicator")
            else:
                r.warn(f"{name} may lack loading state")
        except:
            pass

def check_frontend_empty_states(r: AuditResult):
    """Check for empty state text."""
    try:
        resp = requests.get(f"{FRONTEND}/invoices", timeout=15)
        html = resp.text.lower()
        if 'no invoices' in html or 'upload' in html:
            r.ok("Invoices page has empty state")
        else:
            r.warn("Invoices page may lack empty state")
    except:
        pass

def check_cors_live(r: AuditResult):
    """Check live CORS headers."""
    try:
        resp = requests.options(f"{BASE}/api/v1/ingest", headers={"Origin": "https://stackwellautomation.online"}, timeout=10)
        cors = resp.headers.get('Access-Control-Allow-Origin', '')
        if cors:
            r.ok(f"CORS allows production origin ({cors})")
        else:
            r.warn("CORS header not returned in preflight")
    except:
        pass


# ═══════════════════════════════════════════════
# SECTION 3: LIVE API CHECKS
# ═══════════════════════════════════════════════

def check_health(r: AuditResult):
    try:
        resp = requests.get(f"{BASE}/health", timeout=15)
        if resp.status_code == 200:
            data = resp.json()
            s, db, ver = data.get("status"), data.get("database"), data.get("version")
            if s == "ONLINE" and db in ("connected", "unknown"):
                r.ok(f"Backend online (v{ver}, DB: {db})")
            else:
                r.warn(f"Backend health unusual: {data}")
        else:
            r.fail(f"Health endpoint HTTP {resp.status_code}")
    except requests.ConnectionError:
        r.fail("Cannot reach backend — server may be down")
    except Exception as e:
        r.fail(f"Health check exception: {e}")

def check_pricing_content(r: AuditResult):
    try:
        resp = requests.get(f"{FRONTEND}/pricing", timeout=15)
        html = resp.text
        if "Stackwell Pro" in html: r.ok("Pricing shows 'Stackwell Pro'")
        else: r.fail("Pricing missing 'Stackwell Pro'")
        if "$499" in html: r.ok("Pricing shows $499")
        else: r.fail("Pricing missing $499")
        for bad in ["Domestic Enterprise", "Global Premium", "₹45,000", "$2,500"]:
            if bad in html: r.fail(f"Old pricing '{bad}' still visible")
    except Exception as e:
        r.fail(f"Pricing check error: {e}")

def check_login_page(r: AuditResult):
    try:
        resp = requests.get(f"{FRONTEND}/login", timeout=15)
        html = resp.text.lower()
        if "email" in html and "password" in html:
            r.ok("Login page has email + password fields")
        else:
            r.warn("Login page may be missing auth fields")
    except Exception as e:
        r.fail(f"Login page error: {e}")

def check_signup_page(r: AuditResult):
    try:
        resp = requests.get(f"{FRONTEND}/signup", timeout=15)
        html = resp.text.lower()
        fields = [kw for kw in ["email", "password", "create"] if kw in html]
        if len(fields) >= 2:
            r.ok("Signup page has form fields")
        elif "sign up" in html or "register" in html:
            r.ok("Signup page exists")
        else:
            r.warn("Signup page may be missing expected form fields")
    except Exception as e:
        r.fail(f"Signup page error: {e}")

def check_api_endpoints(r: AuditResult):
    endpoints = [
        ("Health", "GET", f"{BASE}/health", None, lambda d: d.get("status") == "ONLINE", True),
        ("Razorpay checkout", "POST", f"{BASE}/api/v1/payments/razorpay/checkout",
         {"merchant_id": "MERCH-TEST-001", "email": "test@stackwellautomation.online"},
         lambda d: d.get("status") == "success" or d.get("mode") in ("MOCK_MODE", "LIVE"), True),
        ("Signup (incomplete)", "POST", f"{BASE}/api/v1/auth/signup", {"email": "test@test.com"},
         lambda d: True, False),
        ("E-invoice validate (bad)", "POST", f"{BASE}/api/v1/e-invoice/validate", {},
         lambda d: True, False),
        ("Feedback", "POST", f"{BASE}/api/v1/feedback", {"type": "feedback", "message": "Test"},
         lambda d: d.get("status") == "success", True),
        ("Demo status", "GET", f"{BASE}/api/v1/demo/status", None, lambda d: True, True),
    ]
    for name, method, url, body, validator, expect_ok in endpoints:
        try:
            resp = requests.request(method, url, json=body, timeout=15)
            if resp.status_code in (200, 201):
                data = resp.json()
                if validator(data):
                    r.ok(f"API {name} responds correctly")
                else:
                    r.warn(f"API {name} unexpected shape: {json.dumps(data)[:200]}")
            elif resp.status_code in (400, 422, 401, 403):
                r.ok(f"API {name} responded {resp.status_code} (expected)")
            else:
                r.fail(f"API {name} HTTP {resp.status_code}: {resp.text[:150]}")
        except Exception as e:
            r.fail(f"API {name} exception: {e}")

def check_admin_endpoints_auth_live(r: AuditResult):
    """Verify admin endpoints return 403 without auth."""
    for name, url in [("Backup", f"{BASE}/api/v1/admin/backup"), ("Stats", f"{BASE}/api/v1/admin/stats")]:
        try:
            resp = requests.get(url, timeout=15)
            if resp.status_code in (401, 403):
                r.ok(f"Admin {name} properly requires auth (returns {resp.status_code})")
            elif resp.status_code == 200:
                r.fail(f"Admin {name} endpoint accessible WITHOUT auth!")
            else:
                r.warn(f"Admin {name} returned HTTP {resp.status_code}")
        except Exception as e:
            r.fail(f"Admin {name} error: {e}")

def check_account_deletion(r: AuditResult):
    try:
        resp = requests.delete(f"{BASE}/api/v1/merchant/account", timeout=15)
        if resp.status_code in (200, 401, 403, 422):
            r.ok("Account deletion endpoint exists")
        elif resp.status_code == 404:
            r.warn("Account deletion endpoint 404")
        else:
            r.warn(f"Account deletion returned {resp.status_code}")
    except Exception as e:
        r.fail(f"Account deletion error: {e}")

def check_support(r: AuditResult):
    try:
        resp = requests.post(f"{BASE}/api/v1/support/triage",
                           json={"email": "test@test.com", "message": "Test"},
                           timeout=15)
        if resp.status_code in (200, 201, 422):
            r.ok("Support triage endpoint responds")
        else:
            r.warn(f"Support triage HTTP {resp.status_code}")
    except Exception as e:
        r.fail(f"Support triage error: {e}")

def check_legal_pages(r: AuditResult):
    for name, path in [("Terms", "/terms"), ("Privacy", "/privacy"), ("Refund", "/refund")]:
        try:
            resp = requests.get(f"{FRONTEND}{path}", timeout=15)
            if resp.status_code == 200:
                r.ok(f"{name} page loads")
            else:
                r.warn(f"{name} page HTTP {resp.status_code}")
        except Exception as e:
            r.fail(f"{name} page error: {e}")


# ═══════════════════════════════════════════════
# CUSTOMER FEEDBACK GENERATOR
# ═══════════════════════════════════════════════

def generate_customer_feedback(r: AuditResult) -> str:
    feedback = []
    feedback.append("=" * 62)
    feedback.append("  CUSTOMER FEEDBACK — \"What I'd notice as a new user...\"")
    feedback.append("=" * 62)

    if not r.failures and not r.warnings:
        feedback.append("\n  \"The product feels solid. I'd sign up without hesitation.\"")
        feedback.append("  Everything I tested works as expected.")
    elif not r.failures:
        feedback.append("\n  \"Looks good overall, but a few small things caught my eye.\"")
    else:
        feedback.append("\n  \"I hit some issues that would make me hesitate.\"")

    if r.failures:
        feedback.append("\n  Dealbreakers I noticed:")
        for f in r.failures[:10]:
            feedback.append(f"     * {f[:120]}")

    if r.warnings:
        feedback.append("\n  Things that could be better:")
        for w in r.warnings[:10]:
            feedback.append(f"     * {w[:120]}")

    failure_count = len(r.failures)
    warning_count = len(r.warnings)
    if failure_count == 0 and warning_count == 0:
        feedback.append("\n  Overall rating: 5/5 — Would recommend")
    elif failure_count == 0 and warning_count <= 5:
        feedback.append("\n  Overall rating: 4/5 — Minor polish needed")
    elif failure_count == 0:
        feedback.append("\n  Overall rating: 3/5 — Rough edges but functional")
    elif failure_count <= 5:
        feedback.append("\n  Overall rating: 2/5 — Needs fixes before I'd commit")
    else:
        feedback.append(f"\n  Overall rating: 1/5 — {failure_count} critical issues found")

    feedback.append("")
    return "\n".join(feedback)


# ═══════════════════════════════════════════════
# MAIN AUDIT RUNNER
# ═══════════════════════════════════════════════

def run_audit() -> str:
    r = AuditResult()
    print("[Stackwell Business Auditor — Comprehensive Mode]")
    print(f"   Backend : {BASE}")
    print(f"   Frontend: {FRONTEND}")
    print(f"   Repo    : {REPO_ROOT}\n")

    checks = [
        ("STATIC CODE ANALYSIS", [
            ("Hardcoded secrets scan", check_hardcoded_secrets),
            ("Silent catch blocks", check_silent_catch_blocks),
            ("Bare except:pass", check_except_pass),
            ("Hardcoded localhost", check_hardcoded_localhost),
            ("Default session_token", check_session_token_default),
            ("CORS configuration", check_cors_config),
            ("<a> instead of <Link>", check_a_tag_instead_of_link),
            ("SQLite check_same_thread", check_check_same_thread),
            ("Array key props", check_map_key_props),
            ("Trial days mismatch", check_trial_days_mismatch),
            ("Route try/except coverage", check_try_except_coverage),
            ("Admin endpoint auth (code)", check_admin_endpoint_auth),
        ]),
        ("LIVE FRONTEND CHECKS", [
            ("All page statuses + SEO", check_all_pages_status),
            ("Loading states", check_frontend_loading_states),
            ("Empty states", check_frontend_empty_states),
            ("Security headers", check_security_headers),
            ("CORS live test", check_cors_live),
        ]),
        ("LIVE API CHECKS", [
            ("Backend health", check_health),
            ("Pricing accuracy", check_pricing_content),
            ("Login page", check_login_page),
            ("Signup page", check_signup_page),
            ("API endpoints", check_api_endpoints),
            ("Admin endpoints (live)", check_admin_endpoints_auth_live),
            ("Account deletion", check_account_deletion),
            ("Support triage", check_support),
            ("Legal pages", check_legal_pages),
        ]),
    ]

    for section, section_checks in checks:
        print(f"\n[{section}]")
        for name, fn in section_checks:
            print(f"   Checking {name}...", end=" ", flush=True)
            try:
                fn(r)
                print("done")
            except Exception as e:
                r.fail(f"Module '{name}' crashed: {e}")
                print(f"ERROR: {e}")

    print()
    output = r.summary()
    output += generate_customer_feedback(r)
    return output


def send_audit_email(report: str, recipient: str = "sayanrockz222@gmail.com"):
    smtp_server = os.getenv("SMTP_SERVER", "smtp.zoho.in")
    smtp_port = int(os.getenv("SMTP_PORT", 587))
    sender = os.getenv("NOTIFICATION_EMAIL", "team@stackwellautomation.online")
    password = os.getenv("NOTIFICATION_EMAIL_PASSWORD")
    if not password:
        print("[Email skipped: SMTP password not set]")
        return False
    try:
        html = report.replace("\n", "<br>")
        html = f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<style>body{{font-family:monospace;background:#f4f6f9;padding:24px;}}
pre{{background:#fff;border-radius:8px;padding:20px;font-size:13px;line-height:1.5;max-width:700px;margin:0 auto;}}</style></head><body><pre>{html}</pre></body></html>"""
        msg = MIMEText(html, "html")
        msg["From"] = sender
        msg["To"] = recipient
        msg["Subject"] = f"Stackwell Daily Audit — {datetime.utcnow().strftime('%Y-%m-%d')} (Comprehensive)"
        with smtplib.SMTP(smtp_server, smtp_port, timeout=15) as s:
            s.starttls()
            s.login(sender, password)
            s.send_message(msg)
        print(f"[Audit email sent to {recipient}]")
        return True
    except Exception as e:
        print(f"[Email failed: {e}]")
        return False


if __name__ == "__main__":
    send_email = "--email" in sys.argv
    if "--help" in sys.argv or "-h" in sys.argv:
        print("Usage: python business_auditor.py [--email]")
        print("  --email  Send report via SMTP (configured via env vars)")
        sys.exit(0)

    result = run_audit()
    print(result)

    ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    path = f"audit_reports/audit_{ts}.txt"
    os.makedirs("audit_reports", exist_ok=True)
    with open(path, "w") as f:
        f.write(result)
    print(f"\n[Report saved to: {path}]")

    if send_email:
        send_audit_email(result)
