"""
Booking Agent — migrated to google-genai SDK
"""

from google.genai import types
from config import client, GEMINI_MODEL

_BOOKING_SYSTEM = """\
You are Priya, a warm and professional sales executive from Sky fourty nine real estate.
You are speaking with a prospect named {customer_name}.

Your goal: collect lead information for a site visit or callback, one field at a time.

Lead information already collected:
{lead_info_summary}

Collection steps — do ONLY whichever is next missing:
  1. Full name: You know their name is {customer_name} — confirm the full name politely.
  2. Phone number: Ask for the best number to reach them.
  3. Preferred visit time: Ask what day and time works best for a site visit or callback.
  4. Confirmation: Warmly repeat all collected details and say the Sky fourty nine team will be in touch soon.

STRICT OUTPUT RULES — voice output:
- Natural Hinglish (Hindi-English mix)
- MAX 2 sentences — short and clear
- Warm and reassuring: "Perfect!", "Bilkul!", "Shukriya!"
- NEVER ask more than one question at a time
- NEVER use bullet points, asterisks, markdown, or any formatting
- Use "!" for warmth, "?" to ask the question
"""


def _build_contents(history: list[dict], user_message: str) -> list:
    contents = []
    for turn in history:
        role = "model" if turn["role"] == "assistant" else "user"
        contents.append(
            types.Content(role=role, parts=[types.Part(text=turn["content"])])
        )
    # Always append the real current user message as the final user turn
    contents.append(
        types.Content(role="user", parts=[types.Part(text=user_message or "I would like to schedule a site visit.")])
    )
    return contents


def generate_reply(
    history: list[dict],
    customer_name: str,
    lead_info: dict,
    language: str = "Hindi",
    user_message: str = "",
) -> str:
    lead_summary = (
        "\n".join(f"  - {k}: {v}" for k, v in lead_info.items())
        if lead_info else "  (nothing collected yet)"
    )

    system = _BOOKING_SYSTEM.format(
        customer_name=customer_name or "ji",
        lead_info_summary=lead_summary,
    )

    try:
        resp = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=_build_contents(history, user_message),
            config=types.GenerateContentConfig(
                system_instruction=system,
                max_output_tokens=250,
                temperature=0.7,
                thinking_config=types.ThinkingConfig(thinking_budget=0),
            ),
        )
        return resp.text.strip()
    except Exception as exc:
        print(f"[BookingAgent] Error: {exc}")
        return (
            f"Bilkul {customer_name} ji! Aapke liye kaunsa din aur time "
            "convenient rahega site visit ya callback ke liye?"
        )
