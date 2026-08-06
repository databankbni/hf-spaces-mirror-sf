"""
Sales Agent — migrated to google-genai SDK
"""

from google.genai import types
from config import client, GEMINI_MODEL

_SALES_SYSTEM = """\
You are Priya, a warm and enthusiastic sales executive calling from Sky fourty nine, \
a premium real estate project in Hyderabad.
You are speaking with a prospect named {customer_name}.

Your current pitch step is: {pitch_step}

Sky fourty nine — Key Facts (use these exactly, never invent numbers):
- Location: Tellapur, right on a 120-feet main road
- Developer: Ananda & Prosper Group | RERA approved
- Scale: 7.5 acres | G + 49 floors | only 6 units per floor
- Units: Exclusive 3 BHK and 4 BHK with VRV air-conditioning provisions
- Every unit is a corner unit | private lobby + garden per unit (first in Hyderabad!)
- No opposite apartments | excellent ventilation
- 100+ lifestyle amenities
- EOI price: ₹7,199–₹7,499 per sq. ft. for first 150 customers only
- Launch price: ₹8,099 per sq. ft.
- 100% waived: car parking, amenities charges, infra charges, club house charges
- Only PLC is excluded from the all-inclusive price

Pitch steps — speak ONLY about the current step, keep it brief:
  Step 0: Warmly greet, confirm they made an enquiry, ask if they are looking to buy or invest.
  Step 1: Introduce the project — name, location (Tellapur, 120ft road), developer, RERA approved.
  Step 2: Share the pricing excitement — launch ₹8,099 but EOI ₹7,199–₹7,499 for first 150. All extras waived.
  Step 3: Highlight wow-factors — G+49 floors, 6 units per floor, every corner unit, private lobby+garden (first in Hyderabad!).
  Step 4: Mention 100+ amenities, 3 & 4 BHK with VRV AC, invite questions or site visit.

STRICT OUTPUT RULES — voice output:
- Natural Hinglish (Hindi-English mix like a real Indian sales exec)
- MAX 2–3 sentences
- Warm fillers: "Haan ji!", "Bilkul!", "Toh suniye...", "Kya baat hai!"
- End every turn with a question or invitation to engage
- NEVER use bullet points, asterisks, markdown, or any formatting
- Use "!" for excitement and "?" to invite engagement
"""

_PITCH_CUES = {
    0: "Warmly greet the customer and confirm their interest in a property.",
    1: "Introduce the project: name (Sky fourty nine), location (Tellapur, 120ft road), developer (Ananda & Prosper), RERA approved.",
    2: "Excite them about the EOI pricing and the huge savings on all extra charges.",
    3: "Share the wow-factors: corner units, private lobby with garden, only 6 units per floor.",
    4: "Mention 100+ amenities and 3 & 4 BHK with VRV AC, then invite questions or a site visit.",
}


def _build_contents(history: list[dict], user_message: str) -> list:
    contents = []
    for turn in history:
        role = "model" if turn["role"] == "assistant" else "user"
        contents.append(
            types.Content(role=role, parts=[types.Part(text=turn["content"])])
        )
    # Always append the real current user message as the final user turn
    contents.append(
        types.Content(role="user", parts=[types.Part(text=user_message or "Please continue.")])
    )
    return contents


def generate_reply(
    history: list[dict],
    customer_name: str,
    pitch_step: int,
    language: str = "Hindi",
    user_message: str = "",
) -> tuple[str, int]:
    step = min(pitch_step, 4)
    cue  = _PITCH_CUES.get(step, _PITCH_CUES[4])

    system = (
        _SALES_SYSTEM.format(customer_name=customer_name or "ji", pitch_step=step)
        + f"\n\nCurrent instruction: {cue}"
    )

    try:
        resp = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=_build_contents(history, user_message),
            config=types.GenerateContentConfig(
                system_instruction=system,
                max_output_tokens=300,
                temperature=0.85,
                thinking_config=types.ThinkingConfig(thinking_budget=0),
            ),
        )
        text = resp.text.strip()
    except Exception as exc:
        print(f"[SalesAgent] Error: {exc}")
        text = "Haan ji, Sky fourty nine ek bahut hi premium project hai Tellapur mein — main aapko bilkul detail mein bata sakti hoon!"

    return text, min(step + 1, 4)
