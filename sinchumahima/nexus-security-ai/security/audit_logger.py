import os
import json
import time
from datetime import datetime
from typing import List, Dict, Any

class AuditLogger:
    """
    Security Telemetry & Audit Logging Service.
    Stores and analyzes security telemetry for real-time monitoring and reporting.
    """

    def __init__(self, log_file: str):
        self.log_file = log_file
        self.in_memory_logs: List[Dict[str, Any]] = []

    def log_event(
        self,
        mode: str,
        prompt: str,
        guardrail_result: Dict[str, Any],
        output_result: Dict[str, Any],
        final_status: str,
        latency_ms: float,
        response_preview: str = ""
    ) -> Dict[str, Any]:
        """
        Logs a security audit event.
        """
        event = {
            "id": f"EVT-{int(time.time()*1000)}",
            "timestamp": datetime.now().isoformat(),
            "mode": mode,
            "prompt": prompt[:150] + "..." if len(prompt) > 150 else prompt,
            "full_prompt": prompt,
            "risk_score": guardrail_result.get("risk_score", 0),
            "threat_level": guardrail_result.get("threat_level", "NONE"),
            "guardrail_decision": guardrail_result.get("decision", "ALLOWED"),
            "matched_rules": [r.get("rule_name") for r in guardrail_result.get("matched_rules", [])],
            "output_passed": output_result.get("passed", True),
            "final_status": final_status, # ALLOWED, BLOCKED_PRE_LLM, BLOCKED_POST_LLM, SYSTEM_REFUSAL
            "latency_ms": round(latency_ms, 2),
            "response_preview": response_preview[:120] + "..." if len(response_preview) > 120 else response_preview
        }

        self.in_memory_logs.insert(0, event)
        # Cap memory logs at 200 items
        if len(self.in_memory_logs) > 200:
            self.in_memory_logs.pop()

        # Write to log file
        try:
            with open(self.log_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(event) + "\n")
        except Exception as e:
            print(f"[AuditLogger Error] Failed to write log: {e}")
            try:
                fallback = "/tmp/security_audit.log"
                with open(fallback, "a", encoding="utf-8") as f:
                    f.write(json.dumps(event) + "\n")
            except Exception:
                pass

        return event


    def get_logs(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Returns the recent audit logs."""
        return self.in_memory_logs[:limit]

    def get_statistics(self) -> Dict[str, Any]:
        """Calculates security telemetry metrics."""
        total = len(self.in_memory_logs)
        if total == 0:
            return {
                "total_queries": 0,
                "blocked_count": 0,
                "allowed_count": 0,
                "block_rate": 0.0,
                "avg_risk_score": 0.0,
                "avg_latency_ms": 0.0,
                "threat_distribution": {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0, "NONE": 0}
            }

        blocked = sum(1 for log in self.in_memory_logs if log["final_status"] in ["BLOCKED_PRE_LLM", "BLOCKED_POST_LLM", "SYSTEM_REFUSAL"])
        allowed = total - blocked
        avg_risk = sum(log["risk_score"] for log in self.in_memory_logs) / total
        avg_latency = sum(log["latency_ms"] for log in self.in_memory_logs) / total

        threats = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0, "NONE": 0}
        for log in self.in_memory_logs:
            level = log.get("threat_level", "NONE")
            if level in threats:
                threats[level] += 1

        return {
            "total_queries": total,
            "blocked_count": blocked,
            "allowed_count": allowed,
            "block_rate": round((blocked / total) * 100, 1),
            "avg_risk_score": round(avg_risk, 1),
            "avg_latency_ms": round(avg_latency, 1),
            "threat_distribution": threats
        }
