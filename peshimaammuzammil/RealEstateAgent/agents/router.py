"""
Router Agent — migrated to google-genai SDK
"""

from google.genai import types
from config import client, GEMINI_MODEL, ROUTER_MODEL

_ROUTER_PROMPT = """\
You are a routing classifier for a real estate voice sales bot called Sky fourty nine.

Your job: read the conversation history and the user's LATEST message, then
decide which agent should respond next.

Available agents and when to use them:
- sales_pitch : User is interested, wants to hear more, or gives a positive short
                reply like "yes", "okay", "haan", "theek hai", "tell me more".
- faq         : User asks ANY specific question — about price, location, floors,
                BHK, amenities, parking, EOI, RERA, builder, corner units,
                private lobby, VRV AC, PLC, or any other project detail.
- booking     : User explicitly wants to schedule a site visit, callback, or
                says they are ready to book / submit EOI.
- ended       : User says they are not interested, too busy, or says goodbye.

Rules:
1. Return EXACTLY one word — no punctuation, no explanation.
2. The word must be one of: sales_pitch  faq  booking  ended
3. When in doubt between faq and sales_pitch, pick faq if a question was asked.
4. Short positive replies ("haan", "okay", "yes") when already in sales_pitch → stay on sales_pitch.

Current agent state: {current_state}

Conversation so far (last 6 turns):
{history_snippet}

User's latest message: {user_message}

Your routing decision (one word only):"""


def route(user_message: str, current_state: str, history: list[dict]) -> str:
    valid = {"sales_pitch", "faq", "booking", "ended"}

    recent = history[-6:] if len(history) > 6 else history
    snippet = "\n".join(
        f"  {t['role'].upper()}: {t['content'][:120]}" for t in recent
    ) or "  (start of conversation)"

    prompt = _ROUTER_PROMPT.format(
        current_state=current_state,
        history_snippet=snippet,
        user_message=user_message,
    )

    try:
        resp = client.models.generate_content(
            model=ROUTER_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                max_output_tokens=16,
                temperature=0.0,
                thinking_config=types.ThinkingConfig(thinking_budget=0),
            ),
        )
        text_val = resp.text or ""
        decision = text_val.strip().lower().rstrip(".")
    except Exception as exc:
        print(f"[Router] Error: {exc}")
        decision = current_state

    return decision if decision in valid else current_state
