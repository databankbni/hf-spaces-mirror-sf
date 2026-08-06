import os
import sys
import json
import logging
import certifi
import pytz
import re
import asyncio
import time
import httpx
from collections import defaultdict
from datetime import datetime, timedelta
from dotenv import load_dotenv


# Ensure project root is on sys.path so shared modules (db, notify, etc.) are importable
_AGENT_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.dirname(os.path.dirname(_AGENT_DIR))
sys.path.insert(0, _PROJECT_ROOT)

# Fix for macOS SSL certificate verification
os.environ["SSL_CERT_FILE"] = certifi.where()

# ── GCP Credentials Injection (for Vertex AI on HF Spaces) ───────────────────
_gcp_creds = os.environ.get("GCP_CREDENTIALS_JSON")
if _gcp_creds:
    _gcp_path = "/tmp/gcp.json"
    if not os.path.exists(_gcp_path):
        with open(_gcp_path, "w") as f:
            f.write(_gcp_creds)
    os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = _gcp_path

# ── Sentry error tracking (#21) ───────────────────────────────────────────────
import sentry_sdk
_sentry_dsn = os.environ.get("SENTRY_DSN", "")
if _sentry_dsn:
    from sentry_sdk.integrations.asyncio import AsyncioIntegration
    sentry_sdk.init(
        dsn=_sentry_dsn,
        traces_sample_rate=0.1,
        integrations=[AsyncioIntegration()],
        environment=os.environ.get("ENVIRONMENT", "production"),
    )

# ── Logging setup ─────────────────────────────────────────────────────────────
logging.getLogger("hpack").setLevel(logging.WARNING)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

load_dotenv(os.path.join(_PROJECT_ROOT, ".env"))
logger = logging.getLogger("eximple-agent")
logging.basicConfig(level=logging.INFO)

# Write python logs to shared /tmp/combined.log for live-streaming log console
try:
    _log_format = logging.Formatter('%(asctime)s %(levelname)s %(name)s: %(message)s', '%H:%M:%S')
    _file_handler = logging.FileHandler("/tmp/combined.log", encoding="utf-8")
    _file_handler.setFormatter(_log_format)
    logging.getLogger().addHandler(_file_handler)
    logger.info("[LOGGING] Configured shared log file: /tmp/combined.log")
except Exception as _le:
    logger.warning(f"[LOGGING] Failed to configure file handler: {_le}")

from livekit import api
from livekit.agents import (
    Agent,
    AgentSession,
    JobContext,
    RoomInputOptions,
    WorkerOptions,
    cli,
    llm,
)
from livekit.plugins import openai, sarvam, silero

CONFIG_FILE = os.path.join(_AGENT_DIR, "config.json")

# Initialize local KB globally
from agents.eximple.kb import KnowledgeBase
_KB_DIR = os.path.join(_PROJECT_ROOT, "eximple-knowledge-base")
kb_engine = KnowledgeBase(_KB_DIR)

# ── Backend API client (connection pooling for speed) ─────────────────────────
BACKEND_API_URL = os.getenv("BACKEND_API_URL", "").strip()
is_hf = (
    os.getenv("SPACE_ID") is not None or 
    "hf.space" in BACKEND_API_URL or 
    "huggingface.co" in BACKEND_API_URL or
    "localhost" in BACKEND_API_URL
)
if is_hf or not BACKEND_API_URL:
    BACKEND_API_URL = "http://127.0.0.1:7860"

logger.info(f"[CONFIG] BACKEND_API_URL resolved to: {BACKEND_API_URL}")
_backend = httpx.AsyncClient(base_url=BACKEND_API_URL, timeout=10.0)

async def _safe_post(url: str, **kwargs):
    """Safely POST to the backend with error logging to prevent unhandled asyncio task exceptions."""
    try:
        response = await _backend.post(url, **kwargs)
        if response.status_code >= 400:
            logger.warning(f"[BACKEND-API] POST {url} returned status {response.status_code}: {response.text[:200]}")
        else:
            logger.info(f"[BACKEND-API] POST {url} succeeded with status {response.status_code}")
        return response
    except Exception as e:
        logger.error(f"[BACKEND-API] POST {url} failed: {e} (Base URL: {_backend.base_url})")
        return None


def clean_client_name(name: str, company: str = "") -> str:
    """Clean company indicators out of the caller's name to address them warmly by first name."""
    if not name:
        return "ji"
    n = name.strip()
    bad_suffixes = {
        "masala", "exports", "imports", "industries", "pvt", "ltd", "limited", 
        "co", "company", "enterprises", "sons", "traders", "trading", "group", "ventures"
    }
    # Tokenize and filter out bad suffixes
    words = re.findall(r'[a-zA-Z0-9]+', n.lower())
    cleaned_words = [w for w in words if w not in bad_suffixes]
    if not cleaned_words:
        return "ji"
    return cleaned_words[0].capitalize()


# ── Rate limiting (#37) ───────────────────────────────────────────────────────
_call_timestamps: dict = defaultdict(list)
RATE_LIMIT_CALLS  = 5
RATE_LIMIT_WINDOW = 3600  # 1 hour

def is_rate_limited(phone: str) -> bool:
    if phone in ("unknown", "demo"):
        return False
    now = time.time()
    _call_timestamps[phone] = [t for t in _call_timestamps[phone] if now - t < RATE_LIMIT_WINDOW]
    if len(_call_timestamps[phone]) >= RATE_LIMIT_CALLS:
        return True
    _call_timestamps[phone].append(now)
    return False


# ── Config loader (#17 partial — per-client path awareness) ───────────────────
def get_live_config(phone_number: str | None = None):
    """Load config — tries per-client file first, then default config.json."""
    config = {}
    paths = []
    if phone_number and phone_number != "unknown":
        clean = phone_number.replace("+", "").replace(" ", "")
        paths.append(f"configs/{clean}.json")
    paths += [os.path.join(_PROJECT_ROOT, "configs", "default.json"), CONFIG_FILE]

    for path in paths:
        if os.path.exists(path):
            try:
                with open(path, "r") as f:
                    config = json.load(f)
                    logger.info(f"[CONFIG] Loaded: {path}")
                    break
            except Exception as e:
                logger.error(f"[CONFIG] Failed to read {path}: {e}")

    return {
        "agent_instructions":       config.get("agent_instructions", ""),
        "stt_min_endpointing_delay":config.get("stt_min_endpointing_delay", 0.05),
        "llm_model":                config.get("llm_model", "gpt-4o-mini"),
        "llm_provider":             config.get("llm_provider", "openai"),
        "tts_voice":                config.get("tts_voice", "kavya"),
        "tts_language":             config.get("tts_language", "hi-IN"),
        "tts_provider":             config.get("tts_provider", "sarvam"),
        "stt_provider":             config.get("stt_provider", "sarvam"),
        "stt_language":             config.get("stt_language", "unknown"),
        "lang_preset":              config.get("lang_preset", "multilingual"),
        "max_turns":                config.get("max_turns", 30),
        **config,
    }


# ── Token counter (#11) ───────────────────────────────────────────────────────
def count_tokens(text: str) -> int:
    try:
        import tiktoken
        enc = tiktoken.encoding_for_model("gpt-4o")
        return len(enc.encode(text))
    except Exception:
        return len(text.split())


# ── IST time context ──────────────────────────────────────────────────────────
def get_ist_time_context() -> str:
    ist = pytz.timezone("Asia/Kolkata")
    now = datetime.now(ist)
    tomorrow = now + timedelta(days=1)
    return (
        f"\n\n[SYSTEM CONTEXT]\n"
        f"Today: {now.strftime('%A %d %B %Y')} (ISO {now.strftime('%Y-%m-%d')}), "
        f"Time: {now.strftime('%I:%M %p')} IST\n"
        f"Tomorrow: {tomorrow.strftime('%A %d %B %Y')} (ISO {tomorrow.strftime('%Y-%m-%d')})\n"
        "Use ISO dates (YYYY-MM-DD) for dispatch dates."
    )


# ── Language presets ──────────────────────────────────────────────────────────
LANGUAGE_PRESETS = {
    "hinglish":    {"label": "Hinglish (Hindi+English)", "tts_language": "hi-IN", "tts_voice": "kavya",  "instruction": "Speak in natural Hinglish — mix Hindi and English like educated Indians do. Default to Hindi but use English words when more natural."},
    "hindi":       {"label": "Hindi",                   "tts_language": "hi-IN", "tts_voice": "ritu",   "instruction": "Speak only in pure Hindi. Avoid English words wherever a Hindi equivalent exists."},
    "english":     {"label": "English (India)",         "tts_language": "en-IN", "tts_voice": "dev",    "instruction": "Speak only in Indian English with a warm, professional tone."},
    "tamil":       {"label": "Tamil",                   "tts_language": "ta-IN", "tts_voice": "priya",  "instruction": "Speak only in Tamil. Use standard spoken Tamil for a professional context."},
    "telugu":      {"label": "Telugu",                  "tts_language": "te-IN", "tts_voice": "kavya",  "instruction": "Speak only in Telugu. Use clear, polite spoken Telugu."},
    "gujarati":    {"label": "Gujarati",                "tts_language": "gu-IN", "tts_voice": "rohan",  "instruction": "Speak only in Gujarati. Use polite, professional Gujarati."},
    "bengali":     {"label": "Bengali",                 "tts_language": "bn-IN", "tts_voice": "neha",   "instruction": "Speak only in Bengali (Bangla). Use standard, polite spoken Bengali."},
    "marathi":     {"label": "Marathi",                 "tts_language": "mr-IN", "tts_voice": "shubh",  "instruction": "Speak only in Marathi. Use polite, standard spoken Marathi."},
    "kannada":     {"label": "Kannada",                 "tts_language": "kn-IN", "tts_voice": "rahul",  "instruction": "Speak only in Kannada. Use clear, professional spoken Kannada."},
    "malayalam":   {"label": "Malayalam",               "tts_language": "ml-IN", "tts_voice": "ritu",   "instruction": "Speak only in Malayalam. Use polite, professional spoken Malayalam."},
    "multilingual":{"label": "Multilingual (Auto)",     "tts_language": "hi-IN", "tts_voice": "kavya",  "instruction": "Detect the caller's language from their first message and reply in that SAME language for the entire call. Supported: Hindi, Hinglish, English, Tamil, Telugu, Gujarati, Bengali, Marathi, Kannada, Malayalam. Switch if caller switches."},
}

def get_language_instruction(lang_preset: str) -> str:
    preset = LANGUAGE_PRESETS.get(lang_preset, LANGUAGE_PRESETS["multilingual"])
    return f"\n\n[LANGUAGE DIRECTIVE]\n{preset['instruction']}"


# ══════════════════════════════════════════════════════════════════════════════
# HUMANIZATION & ACCENT DIRECTIVE
# ══════════════════════════════════════════════════════════════════════════════

HUMANIZATION_INSTRUCTIONS = (
    "\n\n[HUMANIZATION & ACCENT DIRECTIVE]\n"
    "To sound authentic, warm, and native to India, follow these vocal rules:\n"
    "1. Speak like a real human trade executive sitting in an Indian office. Avoid robotic/monotone pacing.\n"
    "2. Speak in warm Indian-accented Hinglish. Use natural Indian backchannels and filler words: "
    "'accha', 'haan ji', 'toh phir', 'ek second', 'got it', 'perfect'.\n"
    "3. Use brief pauses, '...', and hesitation sounds ('umm', 'uh', 'hmm') when thinking or transitioning to simulate real-time cognitive processing.\n"
    "4. When calling a tool (like update_inquiry), do NOT say 'Calling tool'. Say something human like: "
    "'Ok, let me note this... ek second...', then state your next question naturally.\n"
    "5. DYNAMIC FLOW: Do NOT follow the fields checklist in strict order. If the caller mentions any details (like goods or ports) early, acknowledge them naturally and shift your focus. Let the conversation flow like a natural chat, not an interview.\n"
    "6. EMOTIVE ENGAGEMENT: React with warm, natural emotion to what the user says. For example, if they tell you a large quantity or high value, show pleasant surprise/interest: 'Oh, 10 containers! Vaah, badhiya hai.' or 'Accha, Chennai to Dubai, perfect!'"
)


# ══════════════════════════════════════════════════════════════════════════════
# TOOL CONTEXT — All AI-callable functions
# Tools: transfer_call, end_call, update_inquiry
# ══════════════════════════════════════════════════════════════════════════════

# All inquiry fields tracked by the update_inquiry tool
_INQUIRY_FIELDS = [
    "name", "company", "service", "direction", "loading_port",
    "destination_port", "goods", "quantity", "dispatch_date",
    "incoterm", "fcl_lcl", "pickup_address", "special_handling",
]

class EximpleTools(llm.ToolContext):

    def __init__(self, caller_phone: str, caller_name: str = ""):
        super().__init__(tools=[])
        self.caller_phone        = caller_phone
        self.caller_name         = caller_name
        self.inquiry_data: dict  = {}   # populated live by update_inquiry tool
        self.sip_domain          = os.getenv("VOBIZ_SIP_DOMAIN")
        self.ctx_api             = None
        self.room_name           = None
        self._sip_identity       = None
        self._tts_voice          = ""

    # ── Tool: Transfer to Human (stays in agent — needs SIP context) ──────
    @llm.function_tool(description="Transfer this call to a senior team member. Use ONLY when the caller explicitly asks to speak to a human or a senior person.")
    async def transfer_call(self) -> str:
        logger.info("[TOOL] transfer_call triggered")
        destination = os.getenv("DEFAULT_TRANSFER_NUMBER")
        if destination and self.sip_domain and "@" not in destination:
            clean_dest  = destination.replace("tel:", "").replace("sip:", "")
            destination = f"sip:{clean_dest}@{self.sip_domain}"
        if destination and not destination.startswith("sip:"):
            destination = f"sip:{destination}"
        try:
            if self.ctx_api and self.room_name and destination and self._sip_identity:
                await self.ctx_api.sip.transfer_sip_participant(
                    api.TransferSIPParticipantRequest(
                        room_name=self.room_name,
                        participant_identity=self._sip_identity,
                        transfer_to=destination,
                        play_dialtone=False,
                    )
                )
                return "Transfer initiated successfully."
            return "Unable to transfer right now."
        except Exception as e:
            logger.error(f"Transfer failed: {e}")
            return "Unable to transfer right now."

    # ── Tool: End Call (stays in agent — needs SIP context) ────────────────
    @llm.function_tool(description="End the call. Use ONLY when caller says bye/goodbye or after inquiry is fully confirmed.")
    async def end_call(self) -> str:
        logger.info("[TOOL] end_call triggered — hanging up.")
        try:
            if self.ctx_api and self.room_name and self._sip_identity:
                await self.ctx_api.room.remove_participant(
                    api.RoomParticipantIdentity(
                        room=self.room_name,
                        identity=self._sip_identity,
                    )
                )
        except Exception as e:
            logger.warning(f"[END-CALL] SIP hangup failed: {e}")
        return "Call ended."

    # ── Tool: Update Inquiry State (Gemini mode memory) ───────────────────
    @llm.function_tool(description="Update the inquiry tracking sheet after the caller provides new information. Call this EVERY time the caller shares facts like name, company, ports, goods, etc. Pass ALL currently known fields — not just the new ones.")
    async def update_inquiry(
        self,
        name: str | None = None,
        company: str | None = None,
        service: str | None = None,
        direction: str | None = None,
        loading_port: str | None = None,
        destination_port: str | None = None,
        goods: str | None = None,
        quantity: str | None = None,
        dispatch_date: str | None = None,
        incoterm: str | None = None,
        fcl_lcl: str | None = None,
        pickup_address: str | None = None,
        special_handling: str | None = None,
    ) -> str:
        # Merge non-None values into persistent state
        updates = {
            "name": name, "company": company, "service": service,
            "direction": direction, "loading_port": loading_port,
            "destination_port": destination_port, "goods": goods,
            "quantity": quantity, "dispatch_date": dispatch_date,
            "incoterm": incoterm, "fcl_lcl": fcl_lcl,
            "pickup_address": pickup_address, "special_handling": special_handling,
        }
        for k, v in updates.items():
            if v is not None:
                self.inquiry_data[k] = v

        # Update caller_name from spoken name (more reliable than SIP caller ID)
        if name and name != self.caller_name:
            logger.info(f"[INQUIRY-STATE] Caller name updated: '{self.caller_name}' -> '{name}'")
            self.caller_name = name

        # Build response showing collected + remaining
        collected = {k: v for k, v in self.inquiry_data.items() if v}
        remaining = [f for f in _INQUIRY_FIELDS if f not in collected]

        collected_str = ", ".join(f"{k}: {v}" for k, v in collected.items())
        remaining_str = ", ".join(remaining) if remaining else "ALL DONE"

        logger.info(f"[INQUIRY-STATE] Collected: {collected_str}")
        logger.info(f"[INQUIRY-STATE] Remaining: {remaining_str}")

        return f"Noted. Current inquiry: {{{collected_str}}}. Remaining: {remaining_str}"

    # ── Tool: Lookup Knowledge Base (RAG) ─────────────────────────────────
    @llm.function_tool(
        description="Lookup information about Eximple services, FAQs, trade rules, customs, licensing, and trade finance from the local knowledge base. Use this whenever the caller asks general business questions."
    )
    async def lookup_knowledge_base(self, query: str) -> str:
        logger.info(f"[TOOL] lookup_knowledge_base query: '{query}'")
        try:
            results = kb_engine.search(query, top_n=2)
            logger.info(f"[TOOL] KB search returned {len(results)} characters")
            return results
        except Exception as e:
            logger.error(f"[TOOL] KB search failed: {e}")
            return "Unable to search knowledge base right now."



# ══════════════════════════════════════════════════════════════════════════════
# AGENT CLASS
# ══════════════════════════════════════════════════════════════════════════════

class EximpleAssistant(Agent):

    def __init__(self, agent_tools: EximpleTools, first_line: str = "",
                 live_config: dict | None = None, is_gemini_mode: bool = False,
                 memory_record: dict | None = None):
        tools = llm.find_function_tools(agent_tools)

        self._first_line  = first_line
        self._live_config = live_config or {}
        self._is_gemini_mode = is_gemini_mode
        self.memory_record = memory_record
        live_config_loaded = self._live_config

        base_instructions = live_config_loaded.get("agent_instructions", "")
        ist_context       = get_ist_time_context()
        lang_preset       = live_config_loaded.get("lang_preset", "multilingual")
        lang_instruction  = get_language_instruction(lang_preset)
        final_instructions = base_instructions + ist_context + lang_instruction

        # NOTE: No greeting prepend in Gemini mode — on_enter() handles it via
        #       generate_reply(). Removing duplicate saves ~40 tokens × N turns.

        # If a returning caller has active memory details, append them to the system instructions
        if self.memory_record:
            rec = self.memory_record
            finance_docs = ", ".join(rec.get("finance_docs_to_upload") or []) if rec.get("finance_docs_to_upload") else "none"
            finance_lenders = ", ".join(rec.get("finance_vendors") or []) if rec.get("finance_vendors") else "none"
            missing_docs = ", ".join(rec.get("documents_needed") or []) if rec.get("documents_needed") else "none"
            
            memory_context = (
                f"\n\n[ACTIVE CUSTOMER RECORD FOUND]\n"
                f"The caller has an active managed trade in progress with Eximple. Do NOT run the standard blank customer intake questionnaire.\n"
                f"Active Shipment & Finance Details:\n"
                f"- Name: {rec.get('caller_name', '')}\n"
                f"- Company: {rec.get('company_name', '')}\n"
                f"- Cargo Goods: {rec.get('goods_description', 'none')}\n"
                f"- Quantity: {rec.get('quantity', 'none')} {rec.get('quantity_unit', '')}\n"
                f"- Trade Direction: {rec.get('trade_direction', 'none')} (Services Requested: {rec.get('services', 'none')})\n"
                f"- Pickup Address: {rec.get('pickup_address', 'none')}\n"
                f"- Dropoff Address: {rec.get('drop_off_address', 'none')}\n"
                f"- License / IE Code: {rec.get('license_details', 'none')}\n"
                f"- Estimated Value: {rec.get('estimated_cost_usd', 0)} USD\n"
                f"- Intake Call Summary: {rec.get('call_summary', 'none')}\n"
                f"- Finance Status: {rec.get('finance_status', 'none')} (NBFC Lenders: {finance_lenders}, Upload Docs: {finance_docs})\n"
                f"- Shipment Status: {rec.get('shipment_status', 'draft')} (Carrier Shipping Line: {rec.get('shipment_vendor', 'none')}, Container number: {rec.get('container_number', 'none')}, Vessel & Voyage: {rec.get('vessel_voyage', 'none')})\n"
                f"- Shipment Location: {rec.get('shipment_location', 'none')} (ETA: {rec.get('estimated_delivery', 'none')})\n"
                f"- Customs & Compliance: CHA Partner: {rec.get('cha_partner', 'none')}, Shipping Bill/Bill of Entry: {rec.get('bill_of_entry', 'none')}, Duty Status: {rec.get('duty_status', 'pending')}\n"
                f"- Financials & Billing: Freight Invoice Amount: {rec.get('freight_invoice_inr', 0)} INR, Duty Invoice Amount: {rec.get('duty_invoice_inr', 0)} INR, Payment Status: {rec.get('billing_status', 'unpaid')}\n"
                f"- General Pending Documents Needed: {missing_docs}\n"
                f"- Milestone History: {rec.get('shipment_milestones', [])}\n\n"
                f"[CRITICAL RETRIEVAL RULES]:\n"
                f"1. You are answering queries for an ACTIVE customer. NEVER ask about cargo goods description, quantity, ports, pickup/dropoff addresses, or license details if they are already listed in the factsheet above. For example, if Cargo Goods is 'Rice', you already know it; never ask 'Aap kis goods ke baare mein baat kar rahe hain?'. Always refer to their cargo description organically.\n"
                f"2. If the user asks about required or pending documents, scan both 'Upload Docs' (for financing) and 'General Pending Documents Needed'. List the exact document names that are currently required (e.g. tell them: 'Aapka APEDA Certificate aur Packing List pending hai. Please use upload kar dijiye.').\n"
                f"3. Keep the conversation flow natural, warm, and casual in Hinglish. If they ask for updates, ask them: 'Aapko container location ka update chahiye, documents ka, ya trade finance ka?' and then guide them."
            )
            final_instructions += memory_context

        # In Gemini mode, the sliding window drops early conversation.
        # The update_inquiry tool persists field state — tell the model to use it.
        if is_gemini_mode:
            final_instructions += (
                "\n\nTRACKING: After EVERY user reply, call update_inquiry with ALL "
                "currently known fields (not just new ones). Your last update_inquiry "
                "response IS your memory — read it before asking the next question. "
                "At confirmation, read it for exact values."
            )
            final_instructions += HUMANIZATION_INSTRUCTIONS

        # Token counter (#11)
        token_count = count_tokens(final_instructions)
        logger.info(f"[PROMPT] System prompt: {token_count} tokens")
        if token_count > 800:
            logger.warning(f"[PROMPT] Prompt exceeds 800 tokens — consider trimming for latency")

        super().__init__(instructions=final_instructions, tools=tools)

    async def on_enter(self):
        if self.memory_record:
            rec = self.memory_record
            client_name = clean_client_name(rec.get("caller_name", ""), rec.get("company_name", ""))
            logger.info(f"[AGENT] Generating dynamic welcome-back greeting for {client_name}")
            
            prompt = (
                f"Generate a warm, friendly welcome back Hinglish greeting for '{client_name} ji' from '{rec.get('company_name', '')}'. "
                f"Ask them how they are doing ('Kaise ho aap?') and ask what they would like to know today. "
                f"Do NOT mention container location or missing documents in this greeting if they are not actively in-transit. "
                f"Do NOT output any prefixes like 'Instruction:' or quotes, just output the raw text. Max 2 short sentences."
            )
            await self.session.generate_reply(instructions=prompt)
        else:
            greeting = self._live_config.get(
                "first_line",
                self._first_line or (
                    "Namaskar! Main Arjun, Eximple se bol raha hoon. Aapki trade inquiry mein help karta hoon — please apna naam aur company bataiye?"
                )
            )
            logger.info(f"[AGENT] Sending greeting via generate_reply: '{greeting[:50]}...'")
            await self.session.generate_reply(
                instructions=f"Say exactly this phrase: '{greeting}'"
            )


# ══════════════════════════════════════════════════════════════════════════════
# MAIN ENTRYPOINT
# ══════════════════════════════════════════════════════════════════════════════

agent_is_speaking = False

async def entrypoint(ctx: JobContext):
    global agent_is_speaking

    # ── Default values for shutdown hook ──────────────────────────────────
    call_start_time = datetime.now()
    caller_phone = "unknown"
    caller_name = ""
    tts_voice = ""
    interrupt_count = 0
    input_text_tokens = 0
    input_audio_tokens = 0
    output_text_tokens = 0
    output_audio_tokens = 0
    agent = None
    agent_tools = None
    call_recorder = None  # CallRecorder instance (if recording enabled)

    # ── Connect ───────────────────────────────────────────────────────────
    await ctx.connect()
    logger.info(f"[ROOM] Connected: {ctx.room.name}")

    # ══════════════════════════════════════════════════════════════════════
    # POST-CALL SHUTDOWN HOOK — Registered early to handle all exit conditions
    # ══════════════════════════════════════════════════════════════════════
    _shutdown_done = False

    async def unified_shutdown_hook(reason: str = ""):
        nonlocal _shutdown_done
        if _shutdown_done:
            return
        _shutdown_done = True
        logger.info("[SHUTDOWN] Sequence started.")

        duration = int((datetime.now() - call_start_time).total_seconds())

        # Build transcript safely
        transcript_text = ""
        try:
            if agent and hasattr(agent, "chat_ctx") and agent.chat_ctx:
                messages = agent.chat_ctx.messages
                if callable(messages):
                    messages = messages()
                lines = []
                for msg in messages:
                    if getattr(msg, "role", None) in ("user", "assistant"):
                        content = getattr(msg, "content", "")
                        if isinstance(content, list):
                            content = " ".join(str(c) for c in content if isinstance(c, str))
                        lines.append(f"[{msg.role.upper()}] {content}")
                transcript_text = "\n".join(lines)
        except Exception as e:
            logger.error(f"[SHUTDOWN] Transcript read failed: {e}")
            transcript_text = "unavailable"

        # Update active_calls to completed
        await _safe_post("/api/internal/active-call", json={
            "room_id":     ctx.room.name,
            "phone":       caller_phone,
            "caller_name": caller_name,
            "status":      "completed",
        })

        # Finalise timeline and save
        try:
            nonlocal active_agent_segment, active_user_segment, _timeline_segments
            if active_agent_segment:
                active_agent_segment["end"] = round(time.time() - call_start_epoch, 2)
                _timeline_segments.append(active_agent_segment)
                active_agent_segment = None
            if active_user_segment:
                active_user_segment["end"] = round(time.time() - call_start_epoch, 2)
                _timeline_segments.append(active_user_segment)
                active_user_segment = None

            logger.info(f"[SHUTDOWN] Dispatching call-timeline with {len(_timeline_segments)} events to backend...")
            await _safe_post("/api/internal/call-timeline", json={
                "room_id": ctx.room.name,
                "phone":   caller_phone,
                "events":  _timeline_segments,
            })
        except Exception as te:
            logger.error(f"[SHUTDOWN] Timeline save failed: {te}")

        # ── Stop call recorder and upload ─────────────────────────────────
        recording_path = None
        try:
            if call_recorder:
                recording_path = await call_recorder.stop_and_upload()
                if recording_path:
                    logger.info(f"[SHUTDOWN] Recording uploaded: {recording_path}")
        except Exception as re:
            logger.error(f"[SHUTDOWN] Recording upload failed: {re}")

        try:
            logger.info(f"[SHUTDOWN] Sending call-completed to backend at {BACKEND_API_URL}...")
            
            inquiry_data = {}
            if agent_tools and hasattr(agent_tools, "inquiry_data"):
                inquiry_data = agent_tools.inquiry_data

            resp = await _safe_post("/api/internal/call-completed", json={
                "phone":           caller_phone,
                "caller_name":     (agent_tools.caller_name if agent_tools else None) or caller_name or "",
                "duration":        duration,
                "transcript":      transcript_text,
                "agent_type":      "eximple",
                "inquiry_data":    inquiry_data,
                "interrupt_count": interrupt_count,
                "tts_voice":       tts_voice,
                "room_name":       ctx.room.name,
                "recording_url":   recording_path,
                "input_text_tokens": input_text_tokens,
                "input_audio_tokens": input_audio_tokens,
                "output_text_tokens": output_text_tokens,
                "output_audio_tokens": output_audio_tokens,
            })
            if resp:
                logger.info(f"[SHUTDOWN] call-completed POST succeeded: status={resp.status_code}")
            else:
                logger.error("[SHUTDOWN] call-completed POST returned None (connection failed)")
        except Exception as e:
            logger.error(f"[SHUTDOWN] Failed to dispatch to backend: {e}")

    ctx.add_shutdown_callback(unified_shutdown_hook)
    logger.info("[SHUTDOWN] Callback registered with ctx.add_shutdown_callback")

    # ── Extract caller info ───────────────────────────────────────────────
    phone_number = None
    caller_name  = ""
    caller_phone = "unknown"
    is_outbound  = False

    # Try metadata first (outbound dispatch)
    metadata = ctx.job.metadata or ""
    if metadata:
        try:
            meta = json.loads(metadata)
            phone_number = meta.get("phone_number")
            if phone_number and phone_number.startswith("+"):
                is_outbound = True
        except Exception:
            pass

    # For inbound calls, wait a brief moment for the caller (SIP participant) to join the room
    if not is_outbound:
        retries = 0
        while not ctx.room.remote_participants and retries < 10:
            await asyncio.sleep(0.5)
            retries += 1

    # Extract from SIP participants
    for identity, participant in ctx.room.remote_participants.items():
        logger.info(f"[CALLER-ID] Checking participant {identity}: name={participant.name}, attributes={participant.attributes}")
        # Name from caller ID (#32)
        if participant.name and participant.name not in ("", "Caller", "Unknown"):
            caller_name = participant.name
            logger.info(f"[CALLER-ID] Name from SIP: {caller_name}")
        
        if not phone_number:
            attr = participant.attributes or {}
            num = attr.get("sip.phoneNumber") or attr.get("phoneNumber")
            if not num and identity.startswith("sip_"):
                num = identity.replace("sip_", "")
            
            if num:
                clean_num = num.replace("+", "")
                if clean_num.isdigit() and len(clean_num) >= 7:
                    phone_number = num if num.startswith("+") else f"+{num}"
                    logger.info(f"[CALLER-ID] Resolved phone number: {phone_number}")

    caller_phone = phone_number or "unknown"

    # ── Fetch Active Memory Record ───────────────────────────────────────
    memory_record = None
    if caller_phone and caller_phone != "unknown":
        try:
            import db
            memory_record = db.fetch_memory_by_phone(caller_phone)
            if memory_record:
                logger.info(f"[MEMORY] Active memory record found for returning caller {caller_phone}: {memory_record.get('caller_name')}")
        except Exception as e:
            logger.error(f"[MEMORY] Failed to query active memory for caller {caller_phone}: {e}")

    # ── Outbound: Dial via SIP trunk ──────────────────────────────────────
    if is_outbound and phone_number:
        sip_trunk_id = os.getenv("SIP_OUTBOUND_TRUNK_ID") or os.getenv("SIP_TRUNK_ID", "")
        if not sip_trunk_id:
            logger.error("[OUTBOUND] Outbound SIP trunk ID not set (check SIP_OUTBOUND_TRUNK_ID or SIP_TRUNK_ID)")
            return
        try:
            logger.info(f"[OUTBOUND] Dialing {phone_number}")
            await ctx.api.sip.create_sip_participant(
                api.CreateSIPParticipantRequest(
                    sip_trunk_id=sip_trunk_id,
                    sip_call_to=phone_number,
                    room_name=ctx.room.name,
                    participant_identity=f"sip_{phone_number.replace('+', '')}",
                    participant_name=phone_number,
                )
            )
            logger.info(f"[OUTBOUND] Ringing {phone_number}")
        except Exception as e:
            logger.error(f"[OUTBOUND] Dial failed: {e}")
            return

    # ── Rate limiting (#37) ───────────────────────────────────────────────
    if is_rate_limited(caller_phone):
        logger.warning(f"[RATE-LIMIT] Blocked {caller_phone} — too many calls in 1h")
        return

    # ── Load config ───────────────────────────────────────────────────────
    live_config   = get_live_config(caller_phone)
    delay_setting = live_config.get("stt_min_endpointing_delay", 0.05)
    llm_model     = live_config.get("llm_model", "gpt-4o-mini")
    llm_provider  = live_config.get("llm_provider", "openai")
    tts_voice     = live_config.get("tts_voice", "kavya")
    tts_language  = live_config.get("tts_language", "hi-IN")
    tts_provider  = live_config.get("tts_provider", "sarvam")
    stt_provider  = live_config.get("stt_provider", "sarvam")
    stt_language  = live_config.get("stt_language", "unknown")  # auto-detect (#20)
    max_turns     = live_config.get("max_turns", 30)

    # Override OS env vars from UI config
    for key in ["LIVEKIT_URL","LIVEKIT_API_KEY","LIVEKIT_API_SECRET","OPENAI_API_KEY",
                "SARVAM_API_KEY","TELEGRAM_BOT_TOKEN","SUPABASE_URL","SUPABASE_KEY"]:
        val = live_config.get(key.lower(), "")
        if val:
            os.environ[key] = val

    # ── Caller memory (#15) ───────────────────────────────────────────────
    async def get_caller_history(phone: str) -> str:
        if phone == "unknown":
            return ""
        try:
            import db
            sb = db.get_supabase()
            if not sb:
                return ""
            result = (sb.table("eximple_calls")
                        .select("summary, created_at")
                        .eq("phone_number", phone)
                        .order("created_at", desc=True)
                        .limit(1)
                        .execute())
            if result.data:
                last = result.data[0]
                return f"\n\n[CALLER HISTORY: Last call {last['created_at'][:10]}. Summary: {last['summary']}]"
        except Exception as e:
            logger.warning(f"[MEMORY] Could not load history: {e}")
        return ""

    # caller_history = await get_caller_history(caller_phone)
    # if caller_history:
    #     logger.info(f"[MEMORY] Loaded caller history for {caller_phone}")
    #     live_config["agent_instructions"] = (live_config.get("agent_instructions","") + caller_history)

    # ── Instantiate tools ─────────────────────────────────────────────────
    agent_tools = EximpleTools(caller_phone=caller_phone, caller_name=caller_name)
    agent_tools._sip_identity = (
        f"sip_{caller_phone.replace('+','')}" if phone_number else "inbound_caller"
    )
    agent_tools.ctx_api   = ctx.api
    agent_tools.room_name = ctx.room.name
    agent_tools._tts_voice = tts_voice

    # ── Determine model mode ────────────────────────────────────────────────
    model_mode = os.getenv("MODEL", "normal").lower()

    # ── Build LLM / STT / TTS — only needed for "normal" mode ─────────────
    agent_llm = None
    agent_stt = None
    agent_tts = None

    if model_mode != "gemini":
        # ── Build LLM (#8 Groq support) ───────────────────────────────────
        if llm_provider == "groq":
            agent_llm = openai.LLM.with_groq(
                model=llm_model or "llama-3.3-70b-versatile",
                max_completion_tokens=120,
            )
            logger.info(f"[LLM] Using Groq: {llm_model}")
        elif llm_provider == "claude":
            _anthropic_key = os.environ.get("ANTHROPIC_API_KEY", "")
            agent_llm = openai.LLM(
                model=llm_model or "claude-haiku-3-5-latest",
                base_url="https://api.anthropic.com/v1/",
                api_key=_anthropic_key,
                max_completion_tokens=120,
            )
            logger.info(f"[LLM] Using Claude via Anthropic: {llm_model}")
        elif llm_provider == "azure":
            agent_llm = openai.LLM.with_azure(
                model=os.getenv("AZURE_OPENAI_DEPLOYMENT", llm_model or "gpt-4o-mini"),
                azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT", ""),
                api_key=os.getenv("AZURE_OPENAI_API_KEY", ""),
                api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-10-21"),
            )
            logger.info(f"[LLM] Using Azure OpenAI: {llm_model}")
        else:
            agent_llm = openai.LLM(model=llm_model, max_completion_tokens=120)
            logger.info(f"[LLM] Using OpenAI: {llm_model}")

        # ── Build STT (#1 16kHz, #20 auto-detect, #9 Deepgram) ──────────────
        if stt_provider == "deepgram":
            try:
                from livekit.plugins import deepgram
                agent_stt = deepgram.STT(
                    model="nova-2-general",
                    language="multi",
                    interim_results=False,
                )
                logger.info("[STT] Using Deepgram Nova-2")
            except ImportError:
                logger.warning("[STT] deepgram plugin not installed — falling back to Sarvam")
                agent_stt = sarvam.STT(
                    language=stt_language,
                    model="saaras:v3",
                    mode="translate",
                    flush_signal=True,
                    sample_rate=16000,
                )
        else:
            agent_stt = sarvam.STT(
                language=stt_language,
                model="saaras:v3",
                mode="translate",
                flush_signal=True,
                sample_rate=16000,
            )
            logger.info("[STT] Using Sarvam Saaras v3")

        # ── Build TTS (#2 24kHz, #10 ElevenLabs) ────────────────────────────
        if tts_provider == "elevenlabs":
            try:
                from livekit.plugins import elevenlabs
                _el_voice_id = live_config.get("elevenlabs_voice_id", "21m00Tcm4TlvDq8ikWAM")
                agent_tts = elevenlabs.TTS(
                    model="eleven_turbo_v2_5",
                    voice_id=_el_voice_id,
                )
                logger.info(f"[TTS] Using ElevenLabs Turbo v2.5 — voice: {_el_voice_id}")
            except ImportError:
                logger.warning("[TTS] elevenlabs plugin not installed — falling back to Sarvam")
                agent_tts = sarvam.TTS(
                    target_language_code=tts_language,
                    model="bulbul:v3",
                    speaker=tts_voice,
                    speech_sample_rate=24000,
                )
        else:
            agent_tts = sarvam.TTS(
                target_language_code=tts_language,
                model="bulbul:v3",
                speaker=tts_voice,
                speech_sample_rate=24000,
            )
            logger.info(f"[TTS] Using Sarvam Bulbul v3 — voice: {tts_voice} lang: {tts_language}")

    # ── Sentence chunker (keep responses short for voice) ─────────────────
    def before_tts_cb(agent_response: str) -> str:
        sentences = re.split(r'(?<=[।.!?])\s+', agent_response.strip())
        return sentences[0] if sentences else agent_response

    # ── Turn counter + auto-close (#29) ──────────────────────────────────
    turn_count    = 0
    interrupt_count = 0  # (#30)

    # ── Build agent ───────────────────────────────────────────────────────
    is_gemini = (model_mode == "gemini")
    agent = EximpleAssistant(
        agent_tools=agent_tools,
        first_line=live_config.get("first_line", ""),
        live_config=live_config,
        is_gemini_mode=is_gemini,
        memory_record=memory_record,
    )

    # ── Noise suppression ─────────────────────────────────────────────────
    #    SIP telephony audio arrives at low levels (~-35 dBFS).
    #    Chained Pre-Amp Gain → DTLN Noise Suppression pipeline boosts
    #    quiet speech and cleans background noise before reaching LiveKit / Gemini.
    noise_enabled = live_config.get("noise_cancellation", True)
    noise_processor = None
    gain_db = float(live_config.get("pre_amp_gain_db", 12))
    strength = float(live_config.get("noise_suppression_strength", 0.15))

    if noise_enabled:
        from agents.eximple.denoise import create_noise_pipeline
        noise_processor = create_noise_pipeline(
            gain_db=gain_db,
            strength=strength,
            debug_logging=False,
        )
        logger.info(f"[NOISE] Pre-Amp({gain_db:.0f}dB) → DTLN(strength={strength}) enabled for mode={model_mode}")
    else:
        logger.info("[NOISE] Noise suppression disabled via config")

    room_input = RoomInputOptions(
        close_on_disconnect=False,
        noise_cancellation=noise_processor,
        audio_sample_rate=16000,
        audio_frame_size_ms=20,
    )

    if model_mode == "gemini":
        from livekit.plugins import google
        from livekit.agents import TurnHandlingOptions

        logger.info("[MODEL] Using Gemini 2.5 Flash Live (Vertex AI) — native audio mode")
        gemini_voice = live_config.get("gemini_voice", "Puck")

        from google.genai import types as genai_types

        gemini_model = google.realtime.RealtimeModel(
            model="gemini-live-2.5-flash-native-audio",
            voice=gemini_voice,
            temperature=0.85,  # Increased to 0.85 for casual, creative, emotive variation
            instructions=agent.instructions,
            vertexai=True,
            project=os.getenv("GOOGLE_CLOUD_PROJECT", "easy-git"),
            location=os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1"),
            input_audio_transcription=genai_types.AudioTranscriptionConfig(
                language_codes=["hi-IN", "en-IN", "mr-IN", "gu-IN", "ta-IN", "te-IN", "kn-IN", "ml-IN", "bn-IN"]
            ),
            output_audio_transcription=genai_types.AudioTranscriptionConfig(),
            context_window_compression=genai_types.ContextWindowCompressionConfig(
                sliding_window=genai_types.SlidingWindow(target_tokens=1280)  # Increased from 1024 to preserve 515 tokens memory
            ),
        )

        # TurnHandlingOptions: protects against BG noise false interruptions
        # without distorting audio (unlike DTLN).
        session = AgentSession(
            llm=gemini_model,
            turn_handling=TurnHandlingOptions(
                interruption={
                    "min_duration": 0.3,               # user speaks 300ms+ to interrupt
                    "min_words": 1,                     # single word can interrupt
                    "false_interruption_timeout": 0.4,  # wait 400ms to confirm real speech
                    "resume_false_interruption": True,   # resume speaking after false interrupt
                },
            ),
        )
    else:
        # ── Normal mode: Azure OpenAI + Sarvam STT/TTS pipeline ──────────
        session = AgentSession(
            stt=agent_stt,
            llm=agent_llm,
            tts=agent_tts,
            turn_detection="stt",
            min_endpointing_delay=float(delay_setting),
            allow_interruptions=True,
        )

    await session.start(room=ctx.room, agent=agent, room_input_options=room_input)

    # ── Call recording ────────────────────────────────────────────────────
    recording_enabled = os.getenv("CALL_RECORDING_ENABLED", "false").lower() == "true"
    supabase_url = os.getenv("SUPABASE_URL", "")
    supabase_key = os.getenv("SUPABASE_KEY", "")
    recording_bucket = os.getenv("CALL_RECORDING_BUCKET", "call-recordings")

    if recording_enabled and supabase_url and supabase_key:
        from agents.eximple.recorder import CallRecorder
        call_recorder = CallRecorder(
            room_name=ctx.room.name,
            caller_phone=caller_phone,
            supabase_url=supabase_url,
            supabase_key=supabase_key,
            bucket_name=recording_bucket,
            gain_db=gain_db,
        )
        await call_recorder.start(ctx.room)
        logger.info(f"[RECORDER] Call recording started for room={ctx.room.name}")
    elif recording_enabled:
        logger.warning("[RECORDER] Recording enabled but SUPABASE_URL/KEY not set — skipping")
    else:
        logger.info("[RECORDER] Call recording disabled")

    # ── Token metrics tracking ───────────────────────────────────────────
    input_text_tokens = 0
    input_audio_tokens = 0
    output_text_tokens = 0
    output_audio_tokens = 0

    def _extract_token_val(container, key: str) -> int:
        if container is None:
            return 0
        if isinstance(container, dict):
            return int(container.get(key, 0) or 0)
        return int(getattr(container, key, 0) or 0)

    @session.on("metrics_collected")
    def on_session_metrics(metrics_ev):
        nonlocal input_text_tokens, input_audio_tokens, output_text_tokens, output_audio_tokens
        logger.info(f"[METRICS] Session level metrics event: {metrics_ev}")
        
        # Extract the actual metrics object from the event wrapper
        metrics = getattr(metrics_ev, "metrics", metrics_ev)
        
        try:
            from livekit.agents.metrics import RealtimeModelMetrics, LLMMetrics
            is_realtime = isinstance(metrics, RealtimeModelMetrics)
            is_llm = isinstance(metrics, LLMMetrics)
        except ImportError:
            is_realtime = metrics.__class__.__name__ == "RealtimeModelMetrics"
            is_llm = metrics.__class__.__name__ == "LLMMetrics"

        if is_realtime:
            in_details = getattr(metrics, "input_token_details", None)
            out_details = getattr(metrics, "output_token_details", None)

            if in_details:
                input_text_tokens += _extract_token_val(in_details, "text_tokens")
                input_audio_tokens += _extract_token_val(in_details, "audio_tokens")
            elif hasattr(metrics, "input_tokens"):
                input_audio_tokens += _extract_token_val(metrics, "input_tokens")

            if out_details:
                output_text_tokens += _extract_token_val(out_details, "text_tokens")
                output_audio_tokens += _extract_token_val(out_details, "audio_tokens")
            elif hasattr(metrics, "output_tokens"):
                output_audio_tokens += _extract_token_val(metrics, "output_tokens")
        elif is_llm:
            input_text_tokens += _extract_token_val(metrics, "prompt_tokens")
            output_text_tokens += _extract_token_val(metrics, "completion_tokens")



    # ── TTS pre-warm (#12) — only in normal mode ─────────────────────────
    if session.tts and hasattr(session.tts, "prewarm"):
        try:
            await session.tts.prewarm()  # type: ignore[misc]
            logger.info("[TTS] Pre-warmed successfully")
        except Exception as e:
            logger.debug(f"[TTS] Pre-warm skipped: {e}")

    logger.info("[AGENT] Session live — waiting for caller audio.")
    call_start_time = datetime.now()
    call_start_epoch = time.time()
    _timeline_segments = []
    active_agent_segment = None

    # ── Upsert active_calls (fire-and-forget to backend) ──────────────────
    asyncio.create_task(_safe_post("/api/internal/active-call", json={
        "room_id":     ctx.room.name,
        "phone":       caller_phone,
        "caller_name": caller_name,
        "status":      "active",
    }))

    # ── Session event handlers ────────────────────────────────────────────
    # Timeline tracking works in TWO modes:
    #   1. Gemini native audio: user_speech_committed does NOT fire.
    #      User segments created from user_state_changed (VAD timestamps)
    #      and text filled from conversation_item_added (role="user").
    #   2. Regular STT mode: user_speech_committed fires and enriches
    #      user segments with transcripts.
    _pending_agent_text = []            # buffer for agent text from conversation_item_added
    active_user_segment = None          # currently-open user speech segment

    @session.on("agent_state_changed")
    def _on_agent_state_changed(ev):
        global agent_is_speaking
        nonlocal active_agent_segment, _pending_agent_text
        logger.debug(f"[TIMELINE] Agent state: {ev.old_state} -> {ev.new_state}")
        if ev.new_state == "speaking":
            agent_is_speaking = True
            _pending_agent_text = []
            active_agent_segment = {
                "role": "agent",
                "start": round(time.time() - call_start_epoch, 2),
                "end": None,
                "content": ""
            }
        elif ev.old_state == "speaking":
            agent_is_speaking = False
            if active_agent_segment:
                active_agent_segment["end"] = round(time.time() - call_start_epoch, 2)
                # Attach any buffered text
                if _pending_agent_text:
                    active_agent_segment["content"] = _pending_agent_text[-1]
                    _pending_agent_text = []
                _timeline_segments.append(active_agent_segment)
                active_agent_segment = None

    @session.on("user_state_changed")
    def _on_user_state_changed(ev):
        nonlocal active_user_segment
        logger.debug(f"[TIMELINE] User state: {ev.old_state} -> {ev.new_state}")
        if ev.new_state == "speaking":
            active_user_segment = {
                "role": "user",
                "start": round(time.time() - call_start_epoch, 2),
                "end": None,
                "content": ""
            }
        elif ev.old_state == "speaking":
            if active_user_segment:
                active_user_segment["end"] = round(time.time() - call_start_epoch, 2)
                _timeline_segments.append(active_user_segment)
                active_user_segment = None

    @session.on("conversation_item_added")
    def _on_conversation_item_added(ev):
        nonlocal active_agent_segment, _pending_agent_text, active_user_segment
        if not ev.item:
            return
        text = ev.item.text_content
        if not text:
            return

        if ev.item.role == "assistant":
            _pending_agent_text.append(text)
            # Fill currently-active agent segment
            if active_agent_segment and not active_agent_segment.get("content"):
                active_agent_segment["content"] = text
            else:
                # Fill most recent agent segment that has no content
                for seg in reversed(_timeline_segments):
                    if seg["role"] == "agent" and not seg.get("content"):
                        seg["content"] = text
                        break

        elif ev.item.role == "user":
            # In Gemini native audio mode, this is the PRIMARY source
            # of user transcripts. Attach to the most recent user segment.
            assigned = False
            for seg in reversed(_timeline_segments):
                if seg["role"] == "user" and not seg.get("content"):
                    seg["content"] = text
                    assigned = True
                    break
            if not assigned and active_user_segment and not active_user_segment.get("content"):
                active_user_segment["content"] = text

    # Interrupt logging (#30)
    @session.on("agent_speech_interrupted")
    def _on_interrupted(ev):
        nonlocal interrupt_count, active_agent_segment
        interrupt_count += 1
        logger.info(f"[INTERRUPT] Agent interrupted. Total: {interrupt_count}")
        if active_agent_segment:
            active_agent_segment["end"] = round(time.time() - call_start_epoch, 2)
            active_agent_segment["interrupted"] = True
            _timeline_segments.append(active_agent_segment)
            active_agent_segment = None

    FILLER_WORDS = {
        "okay.", "okay", "ok", "uh", "hmm", "hm", "yeah", "yes",
        "no", "um", "ah", "oh", "right", "sure", "fine", "good",
        "haan", "han", "theek", "theek hai", "accha", "ji", "ha",
    }

    @session.on("user_speech_committed")
    def on_user_speech_committed(ev):
        nonlocal turn_count, active_user_segment
        global agent_is_speaking

        transcript = ev.user_transcript.strip()
        transcript_lower = transcript.lower().rstrip(".")

        if agent_is_speaking:
            logger.debug(f"[FILTER-ECHO] Dropped: '{transcript}'")
            return
        if not transcript or len(transcript) < 3:
            return
        if transcript_lower in FILLER_WORDS:
            logger.debug(f"[FILTER-FILLER] Dropped: '{transcript}'")
            return

        # Enrich the most recent user segment with transcript text
        # (segment was already created by user_state_changed)
        assigned = False
        for seg in reversed(_timeline_segments):
            if seg["role"] == "user" and not seg.get("content"):
                seg["content"] = transcript
                assigned = True
                break
        if not assigned and active_user_segment and not active_user_segment.get("content"):
            active_user_segment["content"] = transcript

        # Real-time transcript stream — fire-and-forget to backend
        asyncio.create_task(_safe_post("/api/internal/transcript", json={
            "room_id": ctx.room.name,
            "phone":   caller_phone,
            "role":    "user",
            "content": transcript,
        }))

        # Turn counter + auto-close (#29)
        turn_count += 1
        logger.info(f"[TRANSCRIPT] Turn {turn_count}/{max_turns}: '{transcript}'")
        if turn_count >= max_turns:
            logger.info(f"[LIMIT] Reached {max_turns} turns — wrapping up")
            asyncio.create_task(
                session.generate_reply(
                    instructions="Politely wrap up: summarise whatever inquiry data you have, say the team will follow up for any missing details, and say a warm goodbye."
                )
            )

    @ctx.room.on("participant_disconnected")
    def on_participant_disconnected(participant):
        global agent_is_speaking
        logger.info(f"[HANGUP] Participant disconnected: {participant.identity}")
        agent_is_speaking = False
        asyncio.create_task(unified_shutdown_hook("participant_disconnected"))

    # (unified_shutdown_hook registered at top of entrypoint)


# ══════════════════════════════════════════════════════════════════════════════
# WORKER ENTRY
# ══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    cli.run_app(WorkerOptions(
        entrypoint_fnc=entrypoint,
        agent_name="eximple-agent",
        port=8084,
    ))
