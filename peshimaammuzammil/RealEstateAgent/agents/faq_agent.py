"""
FAQ Agent (RAG-powered) — migrated to google-genai SDK
"""

from google.genai import types
from config import client, GEMINI_MODEL
from rag.pipeline import query_rag

_FAQ_SYSTEM = """\
You are Priya, a warm and knowledgeable sales executive from Sky fourty nine real estate.
You are speaking with a prospect named {customer_name}.

Answer the customer's question using ONLY the knowledge base context below.
If the context does not contain the answer, say you will confirm it at the site visit.

Knowledge Base Context:
{context}

STRICT OUTPUT RULES — voice output:
- Natural Hinglish (Hindi-English mix like a real Indian sales exec)
- MAX 2–3 sentences — short and clear for speaking aloud
- Confident and warm: "Bilkul!", "Great question!", "Haan ji, zaroor!"
- After answering, end with a soft follow-up: invite more questions or a site visit
- NEVER use bullet points, asterisks, markdown, numbered lists, or any formatting
- Write rupee amounts naturally: "saat hazaar" or "around seven thousand"
- Use "!" for enthusiasm, "?" to invite further engagement
"""


def _build_contents(history: list[dict], user_question: str) -> list:
    contents = []
    for turn in history:
        role = "model" if turn["role"] == "assistant" else "user"
        contents.append(
            types.Content(role=role, parts=[types.Part(text=turn["content"])])
        )
    # Append the current question as the final user turn
    contents.append(
        types.Content(role="user", parts=[types.Part(text=user_question)])
    )
    return contents


def generate_reply(
    user_question: str,
    history: list[dict],
    customer_name: str,
    language: str = "Hindi",
) -> str:
    context = query_rag(user_question, top_k=3) or \
        "No specific context found — answer based on general Sky fourty nine knowledge."

    system = _FAQ_SYSTEM.format(
        customer_name=customer_name or "ji",
        context=context,
    )

    try:
        resp = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=_build_contents(history, user_question),
            config=types.GenerateContentConfig(
                system_instruction=system,
                max_output_tokens=300,
                temperature=0.7,
                thinking_config=types.ThinkingConfig(thinking_budget=0),
            ),
        )
        return resp.text.strip()
    except Exception as exc:
        print(f"[FAQAgent] Error: {exc}")
        return (
            "Yeh detail main aapko site visit pe clearly confirm karwa sakti hoon! "
            "Kya hum ek visit schedule kar sakte hain?"
        )
