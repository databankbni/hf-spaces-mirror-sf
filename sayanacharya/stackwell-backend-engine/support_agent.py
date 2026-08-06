import os
import groq

client = groq.Groq(api_key=os.getenv("GROQ_API_KEY"))

SUPPORT_KNOWLEDGE_BASE = """
- System Error 403 / Session Block: Free trial accounts allow only 1 concurrent session. Log out of other devices or upgrade to standard Enterprise tiers.
- System Error 429: Anti-spam rate-limit active (Max 5 document uploads per minute). Wait 60 seconds.
- Cancellation Request: Point users directly to the Profile/Billing settings dropdown on their /dashboard page to manage or instantly pause their subscription plan.
"""

def triage_query(email: str, message: str) -> dict:
    prompt = f"""
    You are the Stackwell Support Triaging Agent. An enterprise lead has submitted an inquiry.
    Using the Knowledge Base:
    {SUPPORT_KNOWLEDGE_BASE}

    User Query: "{message}"

    If the issue can be resolved via the Knowledge Base, draft a direct, polite email response.
    If the issue requires a technical patch, reply with exactly one word: "CRITICAL_ESCALATION".
    """

    completion = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[{"role": "user", "content": prompt}]
    )

    agent_decision = completion.choices[0].message.content

    if "CRITICAL_ESCALATION" in agent_decision:
        print(f"CRITICAL ESCALATION: Unique exception from {email}. Action required.")
        return {"status": "escalated", "msg": "Our system engineers have been prioritized. We'll follow up shortly."}

    print(f"AI AGENT AUTO-RESPONDED TO CLIENT: {email}")
    return {"status": "auto_resolved", "reply": agent_decision}
