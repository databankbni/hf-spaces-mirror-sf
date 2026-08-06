import os, logging, threading, json
from datetime import datetime
try: import requests
except: requests = None

logger = logging.getLogger("stackwell-backend.email_service")

BREVO_API_KEY = os.getenv("BREVO_API_KEY", "")
SENDER_EMAIL = os.getenv("NOTIFICATION_EMAIL", "team@stackwellautomation.online")
BASE_URL = os.getenv("BASE_URL", "https://stackwellautomation.online")

API_URL = "https://api.brevo.com/v3/smtp/email"

def _send_brevo(to_email: str, subject: str, html: str, reply_to: str = None):
    if not BREVO_API_KEY:
        logger.warning("BREVO_API_KEY not configured, skipping email")
        return False
    if requests is None:
        logger.error("requests library not available")
        return False
    payload = {
        "sender": {"name": "Stackwell", "email": SENDER_EMAIL},
        "to": [{"email": to_email}],
        "subject": subject,
        "htmlContent": html,
    }
    if reply_to:
        payload["replyTo"] = {"email": reply_to, "name": reply_to.split("@")[0]}
    try:
        r = requests.post(API_URL, json=payload, headers={
            "api-key": BREVO_API_KEY, "Content-Type": "application/json",
            "Accept": "application/json"
        }, timeout=15)
        if r.ok:
            logger.info(f"Email sent to {to_email}: {subject}")
            return True
        else:
            logger.error(f"Brevo API error: {r.status_code} {r.text[:200]}")
            return False
    except Exception as e:
        logger.error(f"Failed to send email to {to_email}: {e}")
        return False

def _send_async(to_email: str, subject: str, html: str, reply_to: str = None):
    threading.Thread(target=_send_brevo, args=(to_email, subject, html, reply_to), daemon=True).start()

def send_email(to: str, subject: str, body: str):
    html_body = body.replace("\n", "<br>")
    return _send_async(to, subject, _layout(f"<pre style='font-family:monospace;font-size:13px;line-height:1.5;'>{html_body}</pre>"))

def _layout(body_html: str) -> str:
    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<style>
  body {{ margin:0; padding:0; background:#f4f6f9; font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif; }}
  .container {{ max-width:600px; margin:0 auto; padding:24px 16px; }}
  .card {{ background:#fff; border-radius:12px; padding:32px; box-shadow:0 1px 3px rgba(0,0,0,0.08); }}
  .logo {{ font-size:22px; font-weight:800; color:#0d9488; letter-spacing:-0.5px; margin-bottom:24px; }}
  h1 {{ font-size:22px; color:#0f172a; margin:0 0 12px; }}
  p {{ font-size:15px; color:#334155; line-height:1.6; margin:0 0 16px; }}
  .btn {{ display:inline-block; background:#0d9488; color:#fff; text-decoration:none; padding:12px 28px; border-radius:8px; font-size:15px; font-weight:600; margin:8px 0; }}
  .btn:hover {{ background:#0f766e; }}
  .details {{ background:#f8fafc; border-radius:8px; padding:16px; margin:16px 0; font-size:14px; }}
  .details td {{ padding:6px 12px; color:#334155; }}
  .details td:first-child {{ color:#94a3b8; font-weight:500; }}
  .footer {{ margin-top:24px; font-size:12px; color:#94a3b8; text-align:center; }}
  hr {{ border:none; border-top:1px solid #e2e8f0; margin:20px 0; }}
</style></head><body>
<div class="container">
  <div class="card">
    <div class="logo">Stackwell</div>
    {body_html}
    <hr>
    <div class="footer">
      Stackwell Automation &bull; Sector 44, Gurugram, India<br>
      <a href="{BASE_URL}" style="color:#0d9488;">{BASE_URL}</a><br>
    </div>
  </div>
</div>
</body></html>"""

def send_welcome_email(email: str, company_name: str, tenant_id: str, trial_expiry: str):
    subject = f"Welcome to Stackwell, {company_name}"
    body = f"""<h1>Welcome to Stackwell!</h1>
    <p>Hi <strong>{company_name}</strong> team,</p>
    <p>Your account is ready. You now have <strong>free trial access</strong> until <strong>{trial_expiry[:10]}</strong> — no credit card needed.</p>
    <div class="details"><table><tr><td>Account ID</td><td>{tenant_id}</td></tr>
    <tr><td>Trial expires</td><td>{trial_expiry[:10]}</td></tr>
    <tr><td>Plan</td><td>Enterprise (Trial)</td></tr></table></div>
    <p>Upload your first invoice and see extraction in action:</p>
    <a class="btn" href="{BASE_URL}/dashboard">Go to Dashboard</a>
    <p style="margin-top:16px;font-size:14px;color:#64748b;">Extract, reconcile, and export to Tally in under 3 seconds.</p>"""
    return _send_async(email, subject, _layout(body))

def send_payment_receipt(email: str, company_name: str, amount: float, currency: str, plan_name: str, payment_id: str):
    symbol = "₹" if currency == "INR" else "$"
    subject = f"Payment Receipt — {company_name}"
    body = f"""<h1>Payment Received</h1>
    <p>Thank you for your payment, <strong>{company_name}</strong>.</p>
    <div class="details"><table><tr><td>Amount</td><td>{symbol}{amount:,.2f} {currency}</td></tr>
    <tr><td>Plan</td><td>{plan_name}</td></tr>
    <tr><td>Payment ID</td><td style="font-family:monospace;font-size:13px;">{payment_id}</td></tr>
    <tr><td>Date</td><td>{datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}</td></tr></table></div>"""
    return _send_async(email, subject, _layout(body))

def send_subscription_confirmation(email: str, company_name: str, plan_name: str, amount: float, currency: str):
    symbol = "₹" if currency == "INR" else "$"
    subject = f"Subscription Confirmed — {plan_name}"
    body = f"""<h1>Subscription Confirmed</h1>
    <p><strong>{company_name}</strong>, your <strong>{plan_name}</strong> plan is now active.</p>
    <div class="details"><table><tr><td>Plan</td><td>{plan_name}</td></tr>
    <tr><td>Amount</td><td>{symbol}{amount:,.2f} {currency}/month</td></tr>
    <tr><td>Status</td><td><span style="color:#0d9488;font-weight:600;">ACTIVE</span></td></tr></table></div>"""
    return _send_async(email, subject, _layout(body))

def send_trial_expiring(email: str, company_name: str, days_left: int):
    subject = f"Your Stackwell trial ends in {days_left} day{'s' if days_left != 1 else ''}"
    body = f"""<h1>Trial Ending Soon</h1>
    <p>Hi <strong>{company_name}</strong>,</p>
    <p>Your free trial expires in <strong>{days_left} day{'s' if days_left != 1 else ''}</strong>.</p>
    <a class="btn" href="{BASE_URL}/pricing">View Plans</a>"""
    return _send_async(email, subject, _layout(body))

def send_team_invite(email: str, inviter_company: str, invite_link: str, role: str):
    subject = f"You've been invited to {inviter_company}'s Stackwell workspace"
    body = f"""<h1>Team Invitation</h1>
    <p>You've been invited to join <strong>{inviter_company}</strong>'s Stackwell workspace as <strong>{role}</strong>.</p>
    <a class="btn" href="{invite_link}">Accept Invitation</a>"""
    return _send_async(email, subject, _layout(body))

def send_subscription_cancelled(email: str, company_name: str):
    subject = f"Stackwell subscription cancelled"
    body = f"""<h1>Subscription Cancelled</h1>
    <p><strong>{company_name}</strong>, your Stackwell subscription has been cancelled.</p>
    <a class="btn" href="{BASE_URL}/pricing">Reactivate</a>"""
    return _send_async(email, subject, _layout(body))

def send_subscription_reactivated(email: str, company_name: str, plan_name: str):
    subject = f"Your Stackwell subscription is back!"
    body = f"""<h1>Subscription Reactivated</h1>
    <p>Welcome back, <strong>{company_name}</strong>! Your <strong>{plan_name}</strong> plan is active again.</p>
    <a class="btn" href="{BASE_URL}/dashboard">Go to Dashboard</a>"""
    return _send_async(email, subject, _layout(body))

def send_payment_failed(email: str, company_name: str):
    subject = "Stackwell payment failed — action needed"
    body = f"""<h1>Payment Failed</h1>
    <p><strong>{company_name}</strong>, we were unable to process your latest payment.</p>
    <a class="btn" href="{BASE_URL}/settings/cancel">Update Payment</a>"""
    return _send_async(email, subject, _layout(body))

# Keep backward compat for modules that import old SMTP vars
SMTP_SERVER = "smtp.brevo.com"
SMTP_PORT = 587
PASSWORD = BREVO_API_KEY

def send_account_deleted(email: str, company_name: str):
    subject = "Stackwell account deleted"
    body = f"""<h1>Account Deleted</h1>
    <p><strong>{company_name}</strong>, your Stackwell account has been permanently deleted.</p>
    <p>If this was a mistake or you'd like to rejoin, you can create a new account anytime:</p>
    <a class="btn" href="{BASE_URL}/signup">Create New Account</a>"""
    return _send_async(email, subject, _layout(body))
