"""
Sky 49 — AI Voice Sales Agent
==============================
Production multi-agent voice bot for real estate qualification.

Flow:
  User Voice → Sarvam STT → Router (Gemini) → Sub-Agent → Sarvam TTS → Voice

Sub-Agents:
  • sales_agent   — structured Sky 49 pitch (step-by-step progression)
  • faq_agent     — RAG Q&A (numpy vector store + Google text-embedding-004)
  • booking_agent — lead capture (name → phone → preferred time)

Env vars required:
  GEMINI_API_KEY
  SARVAM_API_KEY
"""

import os
import base64
import tempfile
import threading

import gradio as gr
from sarvamai import SarvamAI

# config.py initialises the google-genai client singleton
import config  # noqa: F401 — side-effect: configures client

from agents.router import route
from agents import sales_agent, faq_agent, booking_agent
from rag.pipeline import init_rag

# ---------------------------------------------------------------------------
# Sarvam client
# ---------------------------------------------------------------------------

sarvam_client = SarvamAI(api_subscription_key=os.environ.get("SARVAM_API_KEY"))

# ---------------------------------------------------------------------------
# Language config
# ---------------------------------------------------------------------------

LANGUAGE_CONFIG = {
    "Hindi":   {"code": "hi-IN", "speaker": "shreya"},
    "Telugu":  {"code": "te-IN", "speaker": "kavita"},
    "English": {"code": "en-IN", "speaker": "shreya"},
}

# ---------------------------------------------------------------------------
# Boot RAG in background (small KB — ~3-5 s, won't block UI)
# ---------------------------------------------------------------------------

_rag_ready = threading.Event()


def _boot_rag() -> None:
    try:
        init_rag()
        _rag_ready.set()
        print("[Boot] RAG pipeline ready.")
    except Exception as exc:
        print(f"[Boot] RAG init failed — FAQ will work without context: {exc}")
        _rag_ready.set()


threading.Thread(target=_boot_rag, daemon=True).start()

# ---------------------------------------------------------------------------
# Audio helpers
# ---------------------------------------------------------------------------


def transcribe_audio(audio_path: str, language_code: str) -> str:
    with open(audio_path, "rb") as f:
        resp = sarvam_client.speech_to_text.transcribe(
            file=f,
            model="saaras:v3",
            language_code=language_code,
        )
    return (resp.transcript or "").strip()


def synthesize_speech(text: str, language_code: str, speaker: str) -> str:
    resp = sarvam_client.text_to_speech.convert(
        text=text,
        target_language_code=language_code,
        model="bulbul:v3",
        speaker=speaker,
    )
    audio_bytes = base64.b64decode(resp.audios[0])
    out_path = tempfile.mktemp(suffix=".wav")
    with open(out_path, "wb") as f:
        f.write(audio_bytes)
    return out_path

# ---------------------------------------------------------------------------
# Greeting openers
# ---------------------------------------------------------------------------


def _make_opener(customer_name: str, language: str) -> str:
    name = customer_name.strip() or "ji"
    return {
        "Hindi": (
            f"Hello {name}! Main Priya bol rahi hoon, Sky fourty nine se. "
            "Aapne humari property ke baare mein enquiry ki thi — "
            "kya aap ek minute baat kar sakte hain?"
        ),
        "Telugu": (
            f"Hello {name}! Nenu Priya, Sky fourty nine nundi call chestunna. "
            "Meeru maa property gurinchi enquiry chesaru — "
            "oka nimisham matladagalara?"
        ),
        "English": (
            f"Hello {name}! This is Priya calling from Sky fourty nine. "
            "You had enquired about our property — "
            "do you have a quick minute to talk?"
        ),
    }.get(language, f"Hello {name}! Main Priya hoon, Sky fourty nine se!")

# ---------------------------------------------------------------------------
# Agent dispatch
# ---------------------------------------------------------------------------

_AGENT_LABELS = {
    "sales_pitch": "📢 Sales Pitch",
    "faq":         "🔍 FAQ (RAG)",
    "booking":     "📅 Booking",
    "ended":       "✅ Call Ended",
}


def _dispatch(user_text, history, conv_state, language):
    current = conv_state.get("agent",      "sales_pitch")
    step    = conv_state.get("pitch_step", 0)
    leads   = conv_state.get("lead_info",  {})
    name    = conv_state.get("customer",   "ji")

    next_agent = route(user_text, current, history)

    if next_agent == "sales_pitch":
        text, new_step = sales_agent.generate_reply(
            history, name, step, language, user_message=user_text
        )
    elif next_agent == "faq":
        text     = faq_agent.generate_reply(user_text, history, name, language)
        new_step = step
    elif next_agent == "booking":
        text     = booking_agent.generate_reply(
            history, name, leads, language, user_message=user_text
        )
        new_step = step
    elif next_agent == "ended":
        text = (
            f"Theek hai {name}, aapka bahut bahut shukriya! "
            "Humari Sky fourty nine team aapko jald hi contact karegi. "
            "Have a wonderful day — bye bye!"
        )
        new_step = step
    else:
        next_agent = "sales_pitch"
        text, new_step = sales_agent.generate_reply(
            history, name, step, language, user_message=user_text
        )

    new_state = {"agent": next_agent, "pitch_step": new_step, "lead_info": leads, "customer": name}
    return text, new_state

# ---------------------------------------------------------------------------
# Gradio handlers
# ---------------------------------------------------------------------------


def kick_off(customer_name, language):
    lang_cfg = LANGUAGE_CONFIG.get(language, LANGUAGE_CONFIG["Hindi"])
    opener   = _make_opener(customer_name, language)
    audio    = synthesize_speech(opener, lang_cfg["code"], lang_cfg["speaker"])

    history  = [{"role": "assistant", "content": opener}]
    # type='messages' format: list of {role, content} dicts
    chat     = [{"role": "assistant", "content": opener}]
    state    = {"agent": "sales_pitch", "pitch_step": 0, "lead_info": {}, "customer": customer_name.strip() or "ji"}

    return gr.update(value=audio, autoplay=True, label="🟢 Agent: Sales Pitch  |  Sky fourty nine"), history, chat, state


def handle_turn(audio_path, language, history, chat_display, conv_state):
    if audio_path is None:
        return gr.update(value=None), history, chat_display, None, conv_state

    lang_cfg  = LANGUAGE_CONFIG.get(language, LANGUAGE_CONFIG["Hindi"])
    user_text = transcribe_audio(audio_path, lang_cfg["code"])

    if not user_text:
        return gr.update(value=None), history, chat_display, None, conv_state

    agent_text, new_state = _dispatch(user_text, history, conv_state, language)
    reply_audio = synthesize_speech(agent_text, lang_cfg["code"], lang_cfg["speaker"])

    new_history = history + [
        {"role": "user",      "content": user_text},
        {"role": "assistant", "content": agent_text},
    ]
    # type='messages' format
    new_chat = chat_display + [
        {"role": "user",      "content": user_text},
        {"role": "assistant", "content": agent_text},
    ]
    label_text = f"🟢 {_AGENT_LABELS.get(new_state['agent'], '🤖 Agent')}  |  Sky fourty nine"

    return gr.update(value=reply_audio, autoplay=True, label=label_text), new_history, new_chat, None, new_state


def reset_conversation():
    state = {"agent": "sales_pitch", "pitch_step": 0, "lead_info": {}, "customer": "ji"}
    return [], [], state, gr.update(label="Agent is speaking...", value=None)

# ---------------------------------------------------------------------------
# UI
# ---------------------------------------------------------------------------

with gr.Blocks(
    title="Sky 49 — AI Sales Agent",
    theme=gr.themes.Soft(),
) as demo:

    gr.Markdown(
        """
# 🏙️ Sky 49 — AI Voice Sales Agent
**Powered by Sarvam STT/TTS · Gemini 2.5 Flash · RAG Knowledge Base**

Enter the customer's name, pick a language, and click **📞 Start Call**.
The agent will greet, pitch, answer questions (RAG), and collect lead info — automatically.
        """
    )

    with gr.Row():
        customer_name_inp = gr.Textbox(
            label="Customer Name",
            placeholder="e.g. Afroze",
            value="Afroze",
            scale=2,
            elem_id="customer-name",
        )
        language_sel = gr.Dropdown(
            choices=list(LANGUAGE_CONFIG.keys()),
            value="Hindi",
            label="Language",
            scale=1,
            elem_id="language-select",
        )
        start_btn = gr.Button("📞 Start Call", variant="primary", scale=1, elem_id="start-btn")
        reset_btn = gr.Button("🔄 Reset",       variant="secondary", scale=1, elem_id="reset-btn")

    with gr.Row():
        with gr.Column(scale=1):
            bot_audio = gr.Audio(
                label="Agent is speaking...",
                autoplay=True,
                type="filepath",
                elem_id="bot-audio",
            )
        with gr.Column(scale=1):
            user_audio = gr.Audio(
                label="🎙️ Your reply — record then release",
                sources=["microphone"],
                type="filepath",
                elem_id="user-audio-input",
            )

    chatbot = gr.Chatbot(
        label="📝 Call Transcript",
        type="messages",
        height=400,
        elem_id="call-transcript",
        bubble_full_width=False,
    )

    # State
    state_history = gr.State([])
    conv_state    = gr.State({"agent": "sales_pitch", "pitch_step": 0, "lead_info": {}, "customer": "ji"})

    # Wiring — api_name=False prevents Gradio from generating API schemas
    # that break due to the pydantic v2 bool-in-additionalProperties bug
    start_btn.click(
        kick_off,
        inputs=[customer_name_inp, language_sel],
        outputs=[bot_audio, state_history, chatbot, conv_state],
        api_name=False,
    )

    user_audio.stop_recording(
        handle_turn,
        inputs=[user_audio, language_sel, state_history, chatbot, conv_state],
        outputs=[bot_audio, state_history, chatbot, user_audio, conv_state],
        api_name=False,
    )

    reset_btn.click(
        reset_conversation,
        outputs=[state_history, chatbot, conv_state, bot_audio],
        api_name=False,
    )

# ---------------------------------------------------------------------------

if __name__ == "__main__":
    demo.launch(ssr_mode=False)