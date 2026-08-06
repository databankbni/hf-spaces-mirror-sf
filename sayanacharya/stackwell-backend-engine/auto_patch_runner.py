import os
import sys
import json
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from database import get_conn, P
from issue_detector import detect_issues
from auto_patcher import patch
from natural_language_notifier import send_update


def log_patch(issue: dict, patch_result: dict):
    try:
        conn = get_conn()
        p = P()
        conn.execute(
            f"INSERT INTO patch_logs (issue_title, issue_source, fix_applied, success, result) VALUES ({p}, {p}, {p}, {p}, {p})",
            (
                issue.get("title", "Unknown"),
                issue.get("source", "unknown"),
                patch_result.get("fix_applied", "none"),
                patch_result.get("success", False),
                json.dumps(patch_result.get("result", {})),
            ),
        )
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"Failed to log patch: {e}")


def run():
    print(f"\n[{datetime.now().isoformat()}] Auto-patch scan starting...")
    issues = detect_issues()
    if not issues:
        print("No issues detected")
        return
    print(f"Found {len(issues)} issue(s)")
    for issue in issues:
        title = issue.get("title", "Unknown")
        print(f"Processing: {title}")
        patch_result = patch(issue)
        try:
            send_update(issue, patch_result)
        except Exception as e:
            print(f"Notification failed: {e}")
        log_patch(issue, patch_result)
        print(f"  Result: {'OK' if patch_result.get('success') else 'FAIL'} - {patch_result.get('fix_applied')}")
    print("Auto-patch cycle complete")


if __name__ == "__main__":
    run()
