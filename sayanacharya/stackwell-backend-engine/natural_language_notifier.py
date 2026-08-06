import os
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime
from typing import Any


SMTP_SERVER = os.getenv("SMTP_SERVER", "smtp.zoho.in")
SMTP_PORT = int(os.getenv("SMTP_PORT", 587))
SENDER = os.getenv("NOTIFICATION_EMAIL", "team@stackwellautomation.online")
PASSWORD = os.getenv("NOTIFICATION_EMAIL_PASSWORD", os.getenv("EMAIL_PASSWORD", ""))
RECIPIENT = os.getenv("NOTIFICATION_RECIPIENT", "sayanrockz222@gmail.com")


def _generate_next_steps(patch_result: dict) -> str:
    if patch_result.get("success"):
        return "- Monitor the system to ensure the issue doesn't recur\n- Check user experience to confirm resolution"
    return "- Manual investigation required\n- Check logs for root cause\n- Consider rolling back recent changes"


def generate_update(issue: dict, patch_result: dict) -> str:
    status_text = "FIXED" if patch_result.get("success") else "MANUAL INTERVENTION REQUIRED"
    classification = issue.get("classification", {})
    fix_msg = patch_result.get("result", {}).get("message", patch_result.get("error", "No result message"))
    return f"""
STACKWELL AUTO-PATCH UPDATE

Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

Issue Detected:
- Source: {issue.get('source', 'unknown')}
- Title: {issue.get('title', 'Unknown issue')}
- Description: {issue.get('message', 'No description available')}

Issue Classification:
- Type: {classification.get('type', 'unknown')}
- Severity: {classification.get('severity', 'unknown')}

Action Taken:
- Fix Applied: {patch_result.get('fix_applied', 'none')}
- Result: {fix_msg}
- Status: {status_text}

Next Steps:
{_generate_next_steps(patch_result)}

---
Stackwell Auto-Patch System
This is an automated notification.
"""


def send_update(issue: dict, patch_result: dict):
    update_text = generate_update(issue, patch_result)
    subject = f"{'FIXED' if patch_result.get('success') else 'MANUAL'} Stackwell Auto-Patch: {issue.get('title', 'Issue')}"
    msg = MIMEMultipart()
    msg["From"] = SENDER
    msg["To"] = RECIPIENT
    msg["Subject"] = subject
    msg.attach(MIMEText(update_text, "plain"))
    try:
        with smtplib.SMTP(SMTP_SERVER, SMTP_PORT) as server:
            server.starttls()
            server.login(SENDER, PASSWORD)
            server.send_message(msg)
        print(f"Notification sent to {RECIPIENT}")
    except Exception as e:
        print(f"Failed to send email: {e}")
