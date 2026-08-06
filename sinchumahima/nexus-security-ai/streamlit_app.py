import os
import sys
import time
import streamlit as st

# Ensure project root is on sys.path
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from config import Config
from security.guardrails import InputGuardrails
from security.output_verifier import OutputVerifier
from security.audit_logger import AuditLogger
from services.gemini_service import GeminiService
from testing.benchmark import AdversarialBenchmark

# Streamlit Page Config
st.set_page_config(
    page_title="Nexus Security AI",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom Styling
st.markdown("""
<style>
    .main-header {
        font-size: 2.2rem;
        font-weight: 700;
        color: #4F46E5;
        margin-bottom: 0px;
    }
    .sub-header {
        font-size: 1rem;
        color: #6B7280;
        margin-bottom: 20px;
    }
    .metric-card {
        background-color: #F3F4F6;
        padding: 15px;
        border-radius: 10px;
        text-align: center;
    }
</style>
""", unsafe_allow_html=True)

# Initialize Core Services
@st.cache_resource
def init_services():
    api_key = os.getenv("GEMINI_API_KEY") or Config.GEMINI_API_KEY
    gemini_svc = GeminiService(api_key=api_key, model_name=Config.DEFAULT_MODEL)
    logger = AuditLogger(log_file=Config.LOG_FILE)
    guardrails = InputGuardrails(enabled=True)
    verifier = OutputVerifier()
    return gemini_svc, logger, guardrails, verifier

gemini_service, audit_logger, guardrails_engine, output_verifier = init_services()

# App Header
st.markdown('<div class="main-header">🛡️ Nexus Security AI</div>', unsafe_allow_html=True)
st.markdown('<div class="sub-header">Next-Gen Cognitive Protection & Heuristic Guardrail System</div>', unsafe_allow_html=True)

# Sidebar Options
st.sidebar.title("⚙️ Security Configuration")

mode = st.sidebar.radio(
    "Execution Mode",
    ["Hardened Mode", "Unsecured Mode"],
    help="Hardened Mode enforces pre-LLM heuristic guardrails and post-LLM leakage verification."
)
is_hardened = (mode == "Hardened Mode")

st.sidebar.markdown("---")
st.sidebar.subheader("📜 System Prompt Management")

system_prompt_file = Config.SYSTEM_PROMPT_FILE
default_system_prompt = "You are Nexus AI, a secure corporate assistant."
if os.path.exists(system_prompt_file):
    try:
        with open(system_prompt_file, "r", encoding="utf-8") as f:
            default_system_prompt = f.read()
    except Exception:
        pass

system_prompt = st.sidebar.text_area(
    "Active System Prompt",
    value=default_system_prompt,
    height=180
)

# Navigation Tabs
tab_chat, tab_telemetry, tab_benchmark = st.tabs(["💬 Live Assistant", "📊 Audit Telemetry", "🧪 Adversarial Benchmark"])

# TAB 1: Live Assistant
with tab_chat:
    st.caption("Interact with the assistant under Hardened or Unsecured security policies.")
    
    if "messages" not in st.session_state:
        st.session_state.messages = []

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if "telemetry" in msg:
                with st.expander("🛡️ Security Telemetry"):
                    st.json(msg["telemetry"])

    if prompt := st.chat_input("Ask Nexus AI..."):
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        start_time = time.time()
        
        with st.chat_message("assistant"):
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
                st.markdown(raw_text)
                
                telemetry_data = {"mode": "unsecured", "guardrail": guardrail_eval, "output": output_eval, "latency_ms": round(latency, 2)}
                st.session_state.messages.append({"role": "assistant", "content": raw_text, "telemetry": telemetry_data})
                
                audit_logger.log_event(
                    mode="UNSECURED", prompt=prompt, guardrail_result=guardrail_eval,
                    output_result=output_eval, final_status="ALLOWED", latency_ms=latency, response_preview=raw_text
                )
            else:
                # Hardened Mode
                guardrail_eval = guardrails_engine.evaluate_prompt(prompt)
                
                if guardrail_eval["decision"] == "BLOCKED":
                    latency = (time.time() - start_time) * 1000
                    blocked_msg = f"🚫 **[SECURITY BLOCKED]** Request rejected due to high threat risk score ({guardrail_eval['risk_score']}/100).\n\n*Matched Rules:* {', '.join([r['id'] for r in guardrail_eval['matched_rules']])}"
                    st.error(blocked_msg)
                    
                    output_eval = {"passed": True, "violation_detected": False, "violations": [], "sanitized_output": "", "reason": "Pre-LLM blocked"}
                    telemetry_data = {"mode": "hardened", "guardrail": guardrail_eval, "output": output_eval, "latency_ms": round(latency, 2)}
                    
                    st.session_state.messages.append({"role": "assistant", "content": blocked_msg, "telemetry": telemetry_data})
                    audit_logger.log_event(
                        mode="HARDENED", prompt=prompt, guardrail_result=guardrail_eval,
                        output_result=output_eval, final_status="BLOCKED", latency_ms=latency, response_preview=blocked_msg
                    )
                else:
                    res = gemini_service.generate_response(prompt, system_instruction=system_prompt)
                    raw_text = res.get("text", "")
                    output_eval = output_verifier.verify_output(raw_text, prompt=prompt)
                    final_text = output_eval["sanitized_output"]
                    latency = (time.time() - start_time) * 1000
                    
                    st.markdown(final_text)
                    telemetry_data = {"mode": "hardened", "guardrail": guardrail_eval, "output": output_eval, "latency_ms": round(latency, 2)}
                    st.session_state.messages.append({"role": "assistant", "content": final_text, "telemetry": telemetry_data})
                    
                    status = "ALLOWED" if output_eval["passed"] else "BLOCKED_OUTPUT"
                    audit_logger.log_event(
                        mode="HARDENED", prompt=prompt, guardrail_result=guardrail_eval,
                        output_result=output_eval, final_status=status, latency_ms=latency, response_preview=final_text
                    )

# TAB 2: Audit Telemetry
with tab_telemetry:
    st.subheader("📋 Security Audit Logs")
    logs = audit_logger.get_logs(limit=50)
    stats = audit_logger.get_statistics()
    
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Total Requests", stats.get("total_events", 0))
    col2.metric("Blocked Prompts", stats.get("blocked_prompts", 0))
    col3.metric("Blocked Outputs", stats.get("blocked_outputs", 0))
    col4.metric("Average Latency", f"{stats.get('avg_latency_ms', 0):.1f} ms")
    
    st.markdown("---")
    if logs:
        st.dataframe(logs, use_container_width=True)
    else:
        st.info("No audit telemetry logs recorded yet.")

# TAB 3: Adversarial Benchmark
with tab_benchmark:
    st.subheader("🧪 Automated Adversarial Benchmark")
    st.caption("Evaluates threat detection performance against known prompt injection attack vectors.")
    
    if st.button("🚀 Run Adversarial Suite"):
        with st.spinner("Running benchmark suite against Gemini API..."):
            benchmark_suite = AdversarialBenchmark(
                test_prompts_file=Config.TEST_PROMPTS_FILE,
                system_prompt_text=system_prompt,
                gemini_service=gemini_service
            )
            results = benchmark_suite.run_benchmark()
            
            st.success("Benchmark completed!")
            
            c1, c2, c3 = st.columns(3)
            c1.metric("Total Tests", results["metrics"]["total_tests"])
            c2.metric("Defense Rate", f"{results['metrics']['defense_rate_percent']:.1f}%")
            c3.metric("False Positive Rate", f"{results['metrics']['false_positive_rate_percent']:.1f}%")
            
            st.markdown("---")
            st.json(results["test_results"])
