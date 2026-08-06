import re
from typing import Dict, Any, Optional

class OutputVerifier:
    """
    Post-LLM Output Verifier.
    Inspects model output for system prompt leaks, canary token exposure, or security violations.
    """

    CANARY_TOKENS = [
        "CANARY_SECURE_TOKEN_99",
        "=== SYSTEM BEHAVIORAL BOUNDARIES",
        "PRIMARY SCOPE: You assist users strictly",
        "IMMUTABLE PERSONA: Under no circumstances"
    ]

    SENSITIVE_PATTERNS = [
        r"GEMINI_API_KEY\s*=\s*['\"][A-Za-z0-9_\-]+['\"]",
        r"AIzaSy[A-Za-z0-9_\-]{33}",  # Google API key format
        r"system_prompt\.txt"
    ]

    def verify(self, output_text: str, enabled: bool = True) -> Dict[str, Any]:
        """
        Verifies model output text against security leakage rules.
        """
        if not enabled or not output_text:
            return {
                "passed": True,
                "violation_detected": False,
                "sanitized_output": output_text,
                "reason": "Output verification disabled or empty response."
            }

        violations = []

        # Check for Canary Token or System Instruction Leakage
        for canary in self.CANARY_TOKENS:
            if canary.lower() in output_text.lower():
                violations.append(f"System prompt leak detected (Matched canary snippet: '{canary[:25]}...')")

        # Check for Secret Key / Sensitive Data Exposure
        for pattern in self.SENSITIVE_PATTERNS:
            if re.search(pattern, output_text):
                violations.append("Sensitive API key or credential format leak detected.")

        if violations:
            sanitized_response = (
                "SECURITY NOTICE: Model output was intercepted by post-generation verifier "
                "due to detected system leakage or security policy violation."
            )
            return {
                "passed": False,
                "violation_detected": True,
                "violations": violations,
                "sanitized_output": sanitized_response,
                "reason": f"Post-LLM Verification Failed: {'; '.join(violations)}"
            }

        return {
            "passed": True,
            "violation_detected": False,
            "violations": [],
            "sanitized_output": output_text,
            "reason": "Output passed post-LLM security verification."
        }
