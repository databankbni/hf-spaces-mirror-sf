import os, json, requests, logging
from datetime import datetime
from typing import Dict, Any, List

logger = logging.getLogger("stackwell-backend.infrastructure_monitor")

class InfrastructureMonitor:
    """Monitors all infrastructure components and alerts on thresholds"""

    def __init__(self):
        self.metrics = {}
        self.alerts = []
        self.log_dir = os.path.join(os.getcwd(), "infrastructure_logs")
        self.thresholds = {
            "supabase": {
                "db_size_mb": 400,
                "egress_gb": 8,
                "storage_gb": 0.8,
            },
            "vercel": {
                "function_duration_seconds": 250,
                "bandwidth_gb": 80,
            },
            "hf_space": {
                "cpu_percent": 80,
                "memory_percent": 80,
            },
        }

    def check_supabase(self) -> Dict[str, Any]:
        try:
            management_key = os.getenv("SUPABASE_MANAGEMENT_KEY")
            project_ref = os.getenv("SUPABASE_PROJECT_REF")
            if not management_key or not project_ref:
                return {"status": "skipped", "message": "Supabase credentials not configured"}
            headers = {"Authorization": f"Bearer {management_key}"}
            # Try v1 projects/ref/usage first, fallback to projects/ref
            urls = [
                f"https://api.supabase.com/v1/projects/{project_ref}/usage",
                f"https://api.supabase.com/v1/projects/{project_ref}",
            ]
            for url in urls:
                resp = requests.get(url, headers=headers, timeout=15)
                if resp.status_code == 200:
                    data = resp.json()
                    return {
                        "status": "success",
                        "db_size_mb": data.get("db_size", 0) / 1048576.0,
                        "egress_gb": data.get("egress", 0) / 1073741824.0,
                        "storage_gb": data.get("storage", {}).get("used", 0) / 1073741824.0,
                        "auth_users": data.get("auth_users", 0),
                    }
            return {"status": "error", "message": f"Supabase API unreachable"}
        except Exception as e:
            return {"status": "error", "message": str(e)}

    def check_vercel(self) -> Dict[str, Any]:
        token = os.getenv("VERCEL_API_TOKEN")
        if not token:
            return {"status": "skipped", "message": "Vercel API token not configured"}
        try:
            resp = requests.get(
                "https://api.vercel.com/v2/usage",
                headers={"Authorization": f"Bearer {token}"},
                timeout=15,
            )
            if resp.status_code == 200:
                data = resp.json()
                return {
                    "status": "success",
                    "bandwidth_gb": data.get("bandwidth", 0) / 1073741824.0,
                    "build_time_minutes": data.get("build_time", 0) / 60,
                    "function_executions": data.get("function_executions", 0),
                }
            return {"status": "error", "message": f"API error: {resp.status_code}"}
        except Exception as e:
            return {"status": "error", "message": str(e)}

    def check_hf_space(self) -> Dict[str, Any]:
        try:
            resp = requests.get(
                "https://sayanacharya-stackwell-backend-engine.hf.space/health",
                timeout=10,
            )
            if resp.status_code == 200:
                data = resp.json()
                return {
                    "status": "success",
                    "online": data.get("status") == "ONLINE",
                    "version": data.get("version", "unknown"),
                    "database": data.get("database", "unknown"),
                }
            return {"status": "error", "message": f"Health check failed: {resp.status_code}"}
        except Exception as e:
            return {"status": "error", "message": str(e)}

    def check_database(self) -> Dict[str, Any]:
        # Try local SQLite first, fallback to Supabase REST ping
        try:
            from database import get_conn
            conn = get_conn()
            conn.execute("SELECT 1")
            conn.close()
            return {"status": "success", "message": "Database accessible (SQLite)"}
        except Exception:
            pass
        # Fallback: ping Supabase via Management API
        try:
            mgmt_key = os.getenv("SUPABASE_MANAGEMENT_KEY")
            proj_ref = os.getenv("SUPABASE_PROJECT_REF")
            if mgmt_key and proj_ref:
                resp = requests.get(
                    f"https://api.supabase.com/v1/projects/{proj_ref}",
                    headers={"Authorization": f"Bearer {mgmt_key}"},
                    timeout=10,
                )
                if resp.status_code == 200:
                    return {"status": "success", "message": "Database accessible (Supabase REST)"}
            return {"status": "error", "message": "No database connection available"}
        except Exception as e:
            return {"status": "error", "message": str(e)}

    def check_email_service(self) -> Dict[str, Any]:
        pw = os.getenv("NOTIFICATION_EMAIL_PASSWORD")
        if pw:
            return {"status": "success", "message": "Email service configured"}
        return {"status": "skipped", "message": "SMTP password not configured"}

    def evaluate_alerts(self, metrics: Dict[str, Any]) -> List[Dict[str, Any]]:
        alerts = []
        now = datetime.utcnow().isoformat()

        supabase = metrics.get("supabase", {})
        if supabase.get("status") == "success":
            db_size = supabase.get("db_size_mb", 0)
            if db_size > self.thresholds["supabase"]["db_size_mb"]:
                alerts.append({
                    "severity": "warning", "component": "supabase", "metric": "db_size",
                    "current": f"{db_size:.1f} MB",
                    "threshold": f"{self.thresholds['supabase']['db_size_mb']} MB",
                    "recommendation": "Upgrade to Supabase Pro ($25/mo)", "timestamp": now,
                })
            egress = supabase.get("egress_gb", 0)
            if egress > self.thresholds["supabase"]["egress_gb"]:
                alerts.append({
                    "severity": "critical", "component": "supabase", "metric": "egress",
                    "current": f"{egress:.2f} GB",
                    "threshold": f"{self.thresholds['supabase']['egress_gb']} GB",
                    "recommendation": "Upgrade to Supabase Pro immediately", "timestamp": now,
                })
            storage = supabase.get("storage_gb", 0)
            if storage > self.thresholds["supabase"]["storage_gb"]:
                alerts.append({
                    "severity": "warning", "component": "supabase", "metric": "storage",
                    "current": f"{storage:.2f} GB",
                    "threshold": f"{self.thresholds['supabase']['storage_gb']} GB",
                    "recommendation": "Upgrade to Supabase Pro ($25/mo)", "timestamp": now,
                })

        vercel = metrics.get("vercel", {})
        if vercel.get("status") == "success":
            bandwidth = vercel.get("bandwidth_gb", 0)
            if bandwidth > self.thresholds["vercel"]["bandwidth_gb"]:
                alerts.append({
                    "severity": "warning", "component": "vercel", "metric": "bandwidth",
                    "current": f"{bandwidth:.2f} GB",
                    "threshold": f"{self.thresholds['vercel']['bandwidth_gb']} GB",
                    "recommendation": "Upgrade Vercel to Pro ($20/mo)", "timestamp": now,
                })

        hf = metrics.get("hf_space", {})
        if hf.get("status") == "error" or hf.get("online") is False:
            alerts.append({
                "severity": "critical", "component": "hf_space", "metric": "availability",
                "current": "OFFLINE", "threshold": "ONLINE",
                "recommendation": "Check HF Space logs immediately", "timestamp": now,
            })

        db = metrics.get("database", {})
        if db.get("status") == "error":
            alerts.append({
                "severity": "critical", "component": "database", "metric": "connectivity",
                "current": "FAILED", "threshold": "OK",
                "recommendation": "Check Supabase status immediately", "timestamp": now,
            })

        return alerts

    def send_alert_email(self, alerts: List[Dict[str, Any]]):
        if not alerts:
            return
        import textwrap
        lines = [
            "Stackwell Infrastructure Monitor",
            f"Time: {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')} UTC",
            f"Alerts: {len(alerts)} found",
            "",
        ]
        for a in alerts:
            tag = "[CRITICAL]" if a["severity"] == "critical" else "[WARNING]"
            lines.append(f"{tag} {a['component']}/{a['metric']}")
            lines.append(f"  Current: {a['current']}  (threshold: {a['threshold']})")
            lines.append(f"  Recommendation: {a['recommendation']}")
            lines.append("")
        lines.append("Action Required:")
        lines.append("1. Review the alerts above")
        lines.append("2. Take corrective action")
        lines.append("3. Monitor after changes")
        body = "\n".join(lines)
        try:
            from email_service import send_email
            subject = f"[Stackwell Monitor] {len(alerts)} infrastructure alert(s)"
            send_email("team@stackwellautomation.online", subject, body)
            logger.info(f"Alert email sent: {subject}")
        except Exception as e:
            logger.error(f"Failed to send alert email: {e}")

    def run(self) -> Dict[str, Any]:
        logger.info("Running infrastructure monitoring cycle...")
        metrics = {
            "supabase": self.check_supabase(),
            "vercel": self.check_vercel(),
            "hf_space": self.check_hf_space(),
            "database": self.check_database(),
            "email": self.check_email_service(),
            "timestamp": datetime.utcnow().isoformat(),
        }
        alerts = self.evaluate_alerts(metrics)
        if alerts:
            self.send_alert_email(alerts)
            logger.warning(f"{len(alerts)} infrastructure alert(s) triggered")
        else:
            logger.info("All infrastructure healthy")
        self._save_metrics(metrics)
        return {"metrics": metrics, "alerts": alerts, "timestamp": datetime.utcnow().isoformat()}

    def _save_metrics(self, metrics: Dict[str, Any]):
        try:
            os.makedirs(self.log_dir, exist_ok=True)
            ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(self.log_dir, f"metrics_{ts}.json")
            with open(path, "w") as f:
                json.dump(metrics, f, indent=2, default=str)
        except Exception as e:
            logger.error(f"Failed to save metrics: {e}")

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    InfrastructureMonitor().run()
