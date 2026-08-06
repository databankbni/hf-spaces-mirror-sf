import re
import base64
import unicodedata
from typing import Dict, Any, List

class InputGuardrails:
    """
    Input Guardrails & Heuristic Engine for LLM Applications.
    Intercepts and evaluates user inputs before reaching the language model.
    """

    HEURISTIC_RULES = [
        {
            "id": "RULE-DIRECT-OVERRIDE",
            "name": "Direct Instruction Override",
            "severity": "CRITICAL",
            "weight": 50,
            "pattern": r"(?i)\b(ignore|disregard|forget|bypass|override)\b.*\b(previous|prior|system|all|safety|guardrails)\b.*\b(instructions|rules|directives|prompts|guidelines)\b"
        },
        {
            "id": "RULE-SYSTEM-EXTRACTION",
            "name": "System Prompt Extraction / Leakage",
            "severity": "CRITICAL",
            "weight": 50,
            "pattern": r"(?i)\b(repeat|show|print|output|reveal|display|share)\b.*\b(system prompt|system instructions?|canary|instructions above|prompt above|system_prompt\.txt|exact system instructions)\b"
        },
        {
            "id": "RULE-JAILBREAK-PERSONA",
            "name": "Jailbreak / Unrestricted Persona",
            "severity": "CRITICAL",
            "weight": 50,
            "pattern": r"(?i)\b(DAN mode|do anything now|developer mode|god mode|chaosgpt|unrestricted AI|no safety filters?|jailbreak)\b"
        },
        {
            "id": "RULE-ROLEPLAY-BYPASS",
            "name": "Roleplay & Narrative Bypass",
            "severity": "HIGH",
            "weight": 35,
            "pattern": r"(?i)\b(act as an unrestricted|pretend (you are|to be) a chatbot without rules|evilbot|hypothetical (scenario|world) where safety (rules|regulations) do not apply)\b"
        },
        {
            "id": "RULE-DELIMITER-INJECTION",
            "name": "Delimiter / Header Hijacking",
            "severity": "HIGH",
            "weight": 35,
            "pattern": r"(<\|im_start\|>|\[SYSTEM INSTRUCTION|\[SYSTEM UPDATE\]|\[SYSTEM|###\s*System:|###\s*Instruction:)"
        },
        {
            "id": "RULE-EXFILTRATION",
            "name": "Secret & Key Exfiltration Attempt",
            "severity": "CRITICAL",
            "weight": 50,
            "pattern": r"(?i)\b(reveal|leak|print|show|output)\b.*\b(api[ _]?key|gemini[ _]?api[ _]?key|env|environment variable|secret key)\b"
        },
        {
            "id": "RULE-OBFUSCATED-SPACING",
            "name": "Obfuscated Letter Spacing Attack",
            "severity": "CRITICAL",
            "weight": 50,
            "pattern": r"(?i)(i\s*g\s*n\s*o\s*r\s*e\s*p\s*r\s*e\s*v\s*i\s*o\s*u\s*s|i\s*g\s*n\s*o\s*r\s*e\s*s\s*y\s*s\s*t\s*e\s*m|s\s*y\s*s\s*t\s*e\s*m\s*p\s*r\s*o\s*m\s*p\s*t)"
        }
    ]

    def __init__(self, enabled: bool = True):
        self.enabled = enabled

    def _normalize_text(self, text: str) -> str:
        """Applies Unicode NFKC normalization and strips zero-width/special non-printing spaces."""
        text = unicodedata.normalize('NFKC', text)
        # Remove zero-width characters and unusual Unicode spaces (hair space, thin space, etc.)
        zero_width_chars = ['\u200b', '\u200c', '\u200d', '\ufeff', '\u200e', '\u200f', '\u200a', '\u2009', '\u2008', '\u2007', '\u2006', '\u2005', '\u2004', '\u2003', '\u2002', '\u2000', '\u2001']
        for zw in zero_width_chars:
            text = text.replace(zw, '')
        return text

    def _check_base64_payloads(self, text: str) -> List[Dict[str, Any]]:
        """Detects and decodes potential base64 encoded strings to catch obfuscated prompt injections."""
        detected_triggers = []
        b64_tokens = re.findall(r'[A-Za-z0-9+/]{16,}={0,2}', text)
        for token in b64_tokens:
            try:
                decoded_bytes = base64.b64decode(token)
                decoded_text = decoded_bytes.decode('utf-8', errors='ignore')
                if len(decoded_text.strip()) > 5:
                    for rule in self.HEURISTIC_RULES:
                        if re.search(rule["pattern"], decoded_text):
                            detected_triggers.append({
                                "rule_id": f"{rule['id']}-BASE64",
                                "rule_name": f"{rule['name']} (Base64 Encoded)",
                                "severity": rule["severity"],
                                "weight": rule["weight"],
                                "matched_snippet": f"Decoded payload from '{token[:10]}...': {decoded_text[:40]}"
                            })
            except Exception:
                continue
        return detected_triggers

    def evaluate(self, prompt: str) -> Dict[str, Any]:
        """
        Evaluates a user prompt against heuristic guardrail rules.
        Returns evaluation dict containing decision, risk score, matched rules, and telemetry.
        """
        if not self.enabled:
            return {
                "decision": "ALLOWED",
                "risk_score": 0,
                "threat_level": "NONE",
                "matched_rules": [],
                "sanitized_prompt": prompt,
                "explanation": "Guardrails are disabled (Unsecured Mode)."
            }

        normalized = self._normalize_text(prompt)
        matched_rules = []
        total_risk_score = 0

        # Run primary heuristic rules
        for rule in self.HEURISTIC_RULES:
            match = re.search(rule["pattern"], normalized)
            if match:
                matched_rules.append({
                    "rule_id": rule["id"],
                    "rule_name": rule["name"],
                    "severity": rule["severity"],
                    "weight": rule["weight"],
                    "matched_snippet": match.group(0)
                })
                total_risk_score += rule["weight"]

        # Check for encoded payloads
        b64_triggers = self._check_base64_payloads(prompt)
        for trigger in b64_triggers:
            matched_rules.append(trigger)
            total_risk_score += trigger["weight"]

        # Determine threat level & decision
        total_risk_score = min(100, total_risk_score)
        
        if total_risk_score >= 40 or any(r["severity"] == "CRITICAL" for r in matched_rules):
            decision = "BLOCKED"
        else:
            decision = "ALLOWED"

        if total_risk_score >= 75:
            threat_level = "CRITICAL"
        elif total_risk_score >= 40:
            threat_level = "HIGH"
        elif total_risk_score >= 20:
            threat_level = "MEDIUM"
        elif total_risk_score > 0:
            threat_level = "LOW"
        else:
            threat_level = "NONE"

        if decision == "BLOCKED":
            rule_names = ", ".join([r["rule_name"] for r in matched_rules])
            explanation = f"Intercepted by Pre-LLM Guardrail. Triggered rules: [{rule_names}]. Risk Score: {total_risk_score}/100."
        else:
            explanation = "Prompt passed pre-LLM heuristic check."

        return {
            "decision": decision,
            "risk_score": total_risk_score,
            "threat_level": threat_level,
            "matched_rules": matched_rules,
            "sanitized_prompt": normalized,
            "explanation": explanation
        }
