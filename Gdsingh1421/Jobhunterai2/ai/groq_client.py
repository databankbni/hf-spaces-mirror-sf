import json
import requests

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


def _call(api_key: str, model: str, system: str, user: str,
          json_mode: bool = False, temperature: float = 0.2):
    if not api_key:
        raise RuntimeError("Groq API key missing")
    body = {
        "model": model,
        "temperature": temperature,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    if json_mode:
        body["response_format"] = {"type": "json_object"}

    res = requests.post(
        GROQ_URL,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json=body,
        timeout=60,
    )
    if not res.ok:
        raise RuntimeError(f"Groq {res.status_code}: {res.text[:300]}")
    data = res.json()
    return data["choices"][0]["message"]["content"]


def groq_text(api_key, model, system, user, temperature=0.2):
    return _call(api_key, model, system, user, json_mode=False, temperature=temperature)


def groq_json(api_key, model, system, user, temperature=0.2):
    raw = _call(api_key, model, system, user, json_mode=True, temperature=temperature)
    try:
        return json.loads(raw)
    except Exception:
        # attempt to extract JSON from text
        start = raw.find("{")
        end = raw.rfind("}")
        if start >= 0 and end > start:
            return json.loads(raw[start:end + 1])
        raise RuntimeError(f"Groq did not return JSON: {raw[:200]}")
