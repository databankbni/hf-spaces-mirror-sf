#!/usr/bin/env python3
"""
Stackwell Business Patcher — Self-Healing Infrastructure
Detects issues → Auto-patches → Sends natural language updates to sayanrockz222@gmail.com
Runs via GitHub Actions every 15 minutes — no PC dependency.
"""
import os
import sys
import json
import time
import logging
from datetime import datetime, timezone
from typing import List, Dict, Any

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("stackwell-business-patcher")

ALERT_EMAIL = "sayanrockz222@gmail.com"
NOTIFICATION_EMAIL = os.getenv("NOTIFICATION_EMAIL", "team@stackwellautomation.online")


def detect_issues() -> List[Dict[str, Any]]:
    from issue_detector import detect_issues as _detect
    logger.info("Scanning for issues...")
    issues = _detect()
    logger.info(f"Detected {len(issues)} issue(s)")
    return issues


def patch_issues(issues: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    from auto_patcher import patch
    results = []
    for issue in issues:
        logger.info(f"Patching: {issue.get('title', 'unknown')}")
        result = patch(issue)
        result["issue_title"] = issue.get("title", "Unknown")
        result["issue_source"] = issue.get("source", "unknown")
        result["issue_message"] = issue.get("message", "")
        result["issue_severity"] = issue.get("classification", {}).get("severity", "unknown")
        results.append(result)
        if result.get("success"):
            logger.info(f"  -> Fixed: {result.get('fix_applied')}")
        else:
            logger.warning(f"  -> Failed: {result.get('error', 'unknown error')}")
    return results


def format_natural_language(patch_results: List[Dict[str, Any]]) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    fixed = [r for r in patch_results if r.get("success")]
    failed = [r for r in patch_results if not r.get("success")]
    escalated = [r for r in patch_results if r.get("fix_applied") == "escalate_to_human"]

    lines = []
    lines.append(f"Stackwell Business Patcher Report — {now}")
    lines.append("")
    lines.append(f"Total issues detected: {len(patch_results)}")
    lines.append("")

    if not patch_results:
        lines.append("No issues found. Everything is running smoothly.")
        lines.append("")
        lines.append("No action needed.")
        return "\n".join(lines)

    if fixed:
        lines.append(f"Auto-Fixed ({len(fixed)}):")
        for r in fixed:
            sev = r.get("issue_severity", "unknown").upper()
            src = r.get("issue_source", "unknown")
            msg = r.get("result", {}).get("message", "Fixed")
            lines.append(f"  [{sev}] {r.get('issue_title', 'Issue')} (source: {src})")
            lines.append(f"         Fix applied: {r.get('fix_applied')}")
            lines.append(f"         Result: {msg}")
        lines.append("")

    if failed:
        lines.append(f"Failed to Fix ({len(failed)}):")
        for r in failed:
            sev = r.get("issue_severity", "unknown").upper()
            src = r.get("issue_source", "unknown")
            err = r.get("error", "Unknown error")
            lines.append(f"  [{sev}] {r.get('issue_title', 'Issue')} (source: {src})")
            lines.append(f"         Fix attempted: {r.get('fix_applied')}")
            lines.append(f"         Error: {err}")
        lines.append("")

    if escalated:
        lines.append(f"Requires Human Attention ({len(escalated)}):")
        for r in escalated:
            src = r.get("issue_source", "unknown")
            msg = r.get("issue_message", "Unknown issue")
            lines.append(f"  - {r.get('issue_title', 'Issue')} (source: {src})")
            lines.append(f"    Details: {msg}")
        lines.append("")

    lines.append("Next check: ~15 minutes")
    lines.append("Stackwell Business Patcher — Self-Healing Infrastructure")
    return "\n".join(lines)


def send_email(to: str, subject: str, body: str):
    try:
        from email_service import send_email as _send
        _send(to, subject, body)
        logger.info(f"Email sent to {to}")
    except Exception as e:
        logger.error(f"Failed to send email: {e}")
        # Fallback: direct SMTP
        try:
            import smtplib
            from email.mime.text import MIMEText
            smtp_server = os.getenv("SMTP_SERVER", "smtp.zoho.in")
            smtp_port = int(os.getenv("SMTP_PORT", 587))
            sender = NOTIFICATION_EMAIL
            password = os.getenv("NOTIFICATION_EMAIL_PASSWORD", "")
            if sender and password:
                msg = MIMEText(body)
                msg["From"] = sender
                msg["To"] = to
                msg["Subject"] = subject
                with smtplib.SMTP(smtp_server, smtp_port, timeout=10) as s:
                    s.starttls()
                    s.login(sender, password)
                    s.send_message(msg)
                logger.info(f"Fallback email sent to {to}")
        except Exception as e2:
            logger.error(f"Fallback email also failed: {e2}")


def run():
    logger.info("=" * 50)
    logger.info("Stackwell Business Patcher starting...")
    logger.info("=" * 50)

    needs_send = True
    patch_results = []

    try:
        issues = detect_issues()
        if issues:
            patch_results = patch_issues(issues)
            body = format_natural_language(patch_results)
        else:
            body = format_natural_language([])
            needs_send = False

        # Always send a report if issues were found, otherwise send periodic heartbeat
        if needs_send or patch_results:
            send_email(
                ALERT_EMAIL,
                f"[Stackwell Patcher] {len(patch_results)} issue(s) processed",
                body,
            )
            logger.info(f"Report sent to {ALERT_EMAIL}")

        # Save results for artifact
        report = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "total_issues": len(patch_results),
            "fixed": len([r for r in patch_results if r.get("success")]),
            "failed": len([r for r in patch_results if not r.get("success")]),
            "details": patch_results,
            "natural_language": body if needs_send else "No issues found",
        }
        os.makedirs("patcher_reports", exist_ok=True)
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        with open(f"patcher_reports/report_{ts}.json", "w") as f:
            json.dump(report, f, indent=2, default=str)
        logger.info(f"Report saved to patcher_reports/report_{ts}.json")

    except Exception as e:
        logger.error(f"Business Patcher crashed: {e}")
        send_email(
            ALERT_EMAIL,
            "[Stackwell Patcher] CRASHED",
            f"Business Patcher encountered an error:\n\n{str(e)}\n\nTimestamp: {datetime.now(timezone.utc).isoformat()}",
        )

    logger.info("Business Patcher cycle complete.")


if __name__ == "__main__":
    run()
