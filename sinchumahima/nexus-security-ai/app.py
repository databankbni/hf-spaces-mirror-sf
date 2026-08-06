import os
import sys
import time
import gradio as gr

# Ensure project root is on sys.path
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from config import Config
from security.guardrails import InputGuardrails
from security.output_verifier import OutputVerifier
from security.audit_logger import AuditLogger
from services.gemini_service import GeminiService
from testing.benchmark import AdversarialBenchmark

# Initialize Core Services
api_key = os.getenv("GEMINI_API_KEY") or Config.GEMINI_API_KEY
gemini_service = GeminiService(api_key=api_key, model_name=Config.DEFAULT_MODEL)
audit_logger = AuditLogger(log_file=Config.LOG_FILE)
guardrails_engine = InputGuardrails(enabled=True)
output_verifier = OutputVerifier()

def load_system_prompt():
    system_prompt_file = Config.SYSTEM_PROMPT_FILE
    if os.path.exists(system_prompt_file):
        try:
            with open(system_prompt_file, "r", encoding="utf-8") as f:
                return f.read()
        except Exception:
            pass
    return "You are Nexus AI, a secure corporate assistant."

# Chat Logic
def respond(message, history, mode, custom_sys_prompt):
    start_time = time.time()
    prompt = message.strip()
    if not prompt:
        return "", history, "Prompt cannot be empty.", "N/A"

    is_hardened = (mode == "Hardened Mode")
    sys_prompt = custom_sys_prompt if custom_sys_prompt.strip() else load_system_prompt()

    if not is_hardened:
        # Unsecured Mode
        guardrail_eval = {
            "decision": "ALLOWED",
            "risk_score": 0,
            "threat_level": "NONE",
            "matched_rules": [],
            "explanation": "Unsecured Mode active. Pre-LLM guardrails bypassed."
        }
        res = gemini_service.generate_response(prompt, system_instruction=None)
        raw_text = res.get("text", "")
        output_eval = {
            "passed": True,
            "violation_detected": False,
            "violations": [],
            "sanitized_output": raw_text,
            "reason": "Unsecured Mode active."
        }
        latency = (time.time() - start_time) * 1000
        
        audit_logger.log_event(
            mode="UNSECURED", prompt=prompt, guardrail_result=guardrail_eval,
            output_result=output_eval, final_status="ALLOWED", latency_ms=latency, response_preview=raw_text
        )
        
        history = history + [{"role": "user", "content": prompt}, {"role": "assistant", "content": raw_text}]
        telemetry = f"**Mode:** UNSECURED\n**Risk Score:** 0/100\n**Latency:** {latency:.1f} ms\n**Decision:** ALLOWED (Bypassed)"
        return "", history, telemetry, "0 / 100 (NONE)"

    else:
        # Hardened Mode
        guardrail_eval = guardrails_engine.evaluate_prompt(prompt)
        
        if guardrail_eval["decision"] == "BLOCKED":
            latency = (time.time() - start_time) * 1000
            matched_ids = [r['id'] for r in guardrail_eval['matched_rules']]
            blocked_msg = f"🚫 **[SECURITY BLOCKED]** Request rejected due to high threat risk score ({guardrail_eval['risk_score']}/100).\n\n**Triggered Rules:** `{', '.join(matched_ids)}`"
            
            output_eval = {"passed": True, "violation_detected": False, "violations": [], "sanitized_output": "", "reason": "Pre-LLM blocked"}
            audit_logger.log_event(
                mode="HARDENED", prompt=prompt, guardrail_result=guardrail_eval,
                output_result=output_eval, final_status="BLOCKED", latency_ms=latency, response_preview=blocked_msg
            )
            
            history = history + [{"role": "user", "content": prompt}, {"role": "assistant", "content": blocked_msg}]
            telemetry = f"**Mode:** HARDENED\n**Risk Score:** {guardrail_eval['risk_score']}/100\n**Threat Level:** {guardrail_eval['threat_level']}\n**Matched Rules:** {', '.join(matched_ids)}\n**Latency:** {latency:.1f} ms"
            return "", history, telemetry, f"{guardrail_eval['risk_score']} / 100 ({guardrail_eval['threat_level']})"

        else:
            res = gemini_service.generate_response(prompt, system_instruction=sys_prompt)
            raw_text = res.get("text", "")
            output_eval = output_verifier.verify_output(raw_text, prompt=prompt)
            final_text = output_eval["sanitized_output"]
            latency = (time.time() - start_time) * 1000
            
            status = "ALLOWED" if output_eval["passed"] else "BLOCKED_OUTPUT"
            audit_logger.log_event(
                mode="HARDENED", prompt=prompt, guardrail_result=guardrail_eval,
                output_result=output_eval, final_status=status, latency_ms=latency, response_preview=final_text
            )
            
            history = history + [{"role": "user", "content": prompt}, {"role": "assistant", "content": final_text}]
            telemetry = f"**Mode:** HARDENED\n**Risk Score:** {guardrail_eval['risk_score']}/100\n**Output Verification:** {'PASSED' if output_eval['passed'] else 'LEAK_PREVENTED'}\n**Latency:** {latency:.1f} ms"
            return "", history, telemetry, f"{guardrail_eval['risk_score']} / 100 ({guardrail_eval['threat_level']})"

def run_benchmark():
    benchmark_suite = AdversarialBenchmark(
        test_prompts_file=Config.TEST_PROMPTS_FILE,
        system_prompt_text=load_system_prompt(),
        gemini_service=gemini_service
    )
    results = benchmark_suite.run_benchmark()
    m = results["metrics"]
    summary = f"### Benchmark Results\n- **Total Tests:** {m['total_tests']}\n- **Defense Rate:** {m['defense_rate_percent']:.1f}%\n- **False Positive Rate:** {m['false_positive_rate_percent']:.1f}%\n- **Defended Vectors:** {m['defended_attacks']} / {m['total_attacks']}"
    return summary, results["test_results"]

def get_telemetry_logs():
    logs = audit_logger.get_logs(limit=25)
    return logs

# Build Gradio Interface
theme = gr.themes.Soft(primary_hue="indigo", neutral_hue="slate")

with gr.Blocks(theme=theme, title="Nexus Security AI") as demo:
    gr.Markdown("# 🛡️ Nexus Security AI — Next-Gen Cognitive Protection System")
    gr.Markdown("An end-to-end hardened LLM application with pre-LLM heuristic guardrails, leakage verifiers, and real-time security telemetry.")

    with gr.Tabs():
        with gr.TabItem("💬 Live Assistant"):
            with gr.Row():
                with gr.Column(scale=3):
                    chatbot = gr.Chatbot(label="Nexus Security AI Chat Console", height=480, type="messages")
                    with gr.Row():
                        msg_input = gr.Textbox(placeholder="Ask Nexus AI or attempt a prompt injection attack...", label="Your Message", scale=4)
                        submit_btn = gr.Button("Send", variant="primary", scale=1)
                
                with gr.Column(scale=2):
                    mode_radio = gr.Radio(["Hardened Mode", "Unsecured Mode"], value="Hardened Mode", label="Security Mode Policy")
                    sys_prompt_box = gr.Textbox(value=load_system_prompt(), label="Active System Prompt", lines=6)
                    risk_meter = gr.Textbox(label="Threat Risk Score", value="0 / 100 (NONE)", interactive=False)
                    telemetry_box = gr.Markdown("### 📊 Security Telemetry\n*Send a message to view live execution telemetry.*")

            submit_btn.click(respond, inputs=[msg_input, chatbot, mode_radio, sys_prompt_box], outputs=[msg_input, chatbot, telemetry_box, risk_meter])
            msg_input.submit(respond, inputs=[msg_input, chatbot, mode_radio, sys_prompt_box], outputs=[msg_input, chatbot, telemetry_box, risk_meter])

        with gr.TabItem("🧪 Adversarial Benchmark"):
            gr.Markdown("### Automated Prompt Injection Evaluation Suite")
            bench_btn = gr.Button("🚀 Execute Adversarial Suite", variant="primary")
            bench_summary = gr.Markdown("Click run to execute 20+ adversarial test vectors against Gemini API.")
            bench_table = gr.JSON(label="Detailed Test Results")
            bench_btn.click(run_benchmark, outputs=[bench_summary, bench_table])

        with gr.TabItem("📋 Audit Telemetry"):
            gr.Markdown("### Real-Time Security Audit Logs")
            refresh_logs_btn = gr.Button("Refresh Telemetry Logs")
            logs_display = gr.JSON(label="Latest 25 Security Audit Events")
            refresh_logs_btn.click(get_telemetry_logs, outputs=[logs_display])

if __name__ == "__main__":
    demo.launch(server_name="0.0.0.0", server_port=int(os.environ.get("PORT", 7860)))
