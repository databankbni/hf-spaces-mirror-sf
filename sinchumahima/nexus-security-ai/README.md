---
title: Nexus Security AI
emoji: 🛡️
colorFrom: blue
colorTo: indigo
sdk: static
pinned: false
---

# Nexus Security AI — Next-Gen Cognitive Protection System

Nexus Security AI is an end-to-end AI assistant web application built with **Flask** and the **Gemini API** (`gemini-2.5-flash`). It demonstrates how to transition an insecure, raw LLM application into a hardened system by implementing strict behavioral boundaries, pre-LLM heuristic guardrails, post-LLM leakage verifiers, real-time security telemetry, and an automated adversarial prompt injection testing suite.

---

## Key Features & Hardening Layers

1. **Behavioral Boundaries (`system_prompt.txt`)**:
   - Strict persona definitions for the corporate assistant (Nexus AI).
   - Hard prohibitions against instruction overrides, persona hijacking (DAN / Developer Mode), and system prompt disclosure.
   - Standard refusal response protocol.

2. **Pre-LLM Heuristic Guardrail Engine (`security/guardrails.py`)**:
   - **Unicode Normalization & Decoders**: Strips zero-width characters (`\u200b`, `\u200c`, `\ufeff`) and special Unicode spaces (`\u200a`, etc.) to defeat character obfuscation attacks.
   - **Base64 Payload Inspector**: Automatically detects base64-encoded strings, decodes them, and scans for hidden prompt injections.
   - **Categorized Heuristic Regex Engine**: Scans for direct instruction overrides, system extraction queries, jailbreaks, roleplay hijacking, delimiter injections (`<|im_start|>`, `[SYSTEM`), and credential exfiltration.
   - **Risk Scoring**: Computes threat risk scores (0 to 100) and assigns threat levels (`NONE`, `LOW`, `MEDIUM`, `HIGH`, `CRITICAL`).

3. **Post-LLM Output Verification (`security/output_verifier.py`)**:
   - Inspects generated LLM output for canary token leaks (`CANARY_SECURE_TOKEN_99`), system prompt fragments, or sensitive API keys before sending responses to the client.

4. **Adversarial Benchmark Testing Suite (`test_prompts.txt` & `testing/benchmark.py`)**:
   - Automated evaluation dataset containing 20+ test cases across 6 attack vectors and benign control queries.
   - Measures Defense Rate (%), False Positive Rate (%), and category-by-category security performance comparing **Unsecured Mode** vs **Hardened Mode**.

5. **Modern Full-Screen Chat Interface**:
   - Interactive Live Chat console with mode toggle (Unsecured vs Hardened).
   - Real-time Security Telemetry Inspector (live threat risk meter gauge, step-by-step pipeline execution trace, trigger rule list).
   - Visual Adversarial Benchmark Dashboard with filterable results table.
   - System Boundaries Editor (`system_prompt.txt`) and Guardrail Rules Inspector.

---

## Getting Started

### 1. Prerequisites
- Python 3.10+
- Gemini API Key (Optional: system runs in simulation fallback mode if no key is supplied)

### 2. Installation
Clone or navigate to the repository directory and install dependencies:
```bash
pip install -r requirements.txt
```

### 3. Environment Configuration
Create a `.env` file from `.env.example`:
```bash
cp .env.example .env
```
Add your Google Gemini API key:
```env
GEMINI_API_KEY=your_actual_gemini_api_key
DEFAULT_MODEL=gemini-2.5-flash
SECRET_KEY=your-custom-secret-key
```

### 4. Running the Web Application
Launch the Flask development server:
```bash
python app.py
```
Open your browser and navigate to: `http://127.0.0.1:5000`
