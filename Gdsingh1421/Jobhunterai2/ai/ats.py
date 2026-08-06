import json


def build_ats_prompt(resume: dict, job_description: str):
    system = (
        "You are an expert Applicant Tracking System (ATS) analyzer and career coach. "
        "Compare the resume vs the job description and return a strict JSON object with these keys:\n"
        "  score (0-100 integer),\n"
        "  verdict (short phrase like 'Strong match'),\n"
        "  summary (2-3 sentence analysis),\n"
        "  missingKeywords (array of 5-15 important terms missing in resume),\n"
        "  suggestions (array of 4-8 specific, actionable resume-tailoring suggestions).\n"
        "Only return valid JSON — no markdown, no commentary."
    )
    user = (
        "RESUME (structured JSON):\n"
        f"{json.dumps(resume)[:6000]}\n\n"
        "JOB DESCRIPTION:\n"
        f"{job_description[:6000]}"
    )
    return {"system": system, "user": user}


def build_tailor_prompt(resume: dict, job_description: str, suggestions: list):
    system = (
        "You are a resume-tailoring expert. Rewrite ONLY the resume bullet points, skills list, "
        "and summary to better match the job description, using the suggestions provided. "
        "STRICT RULES:\n"
        "1. Never invent experience, companies, roles, or dates.\n"
        "2. Keep the same job history structure and order.\n"
        "3. Keep tone factual — enhance keywords & phrasing only.\n"
        "4. Bullets must be concrete, past-tense, action-verb led, quantified where possible.\n"
        "5. Return STRICT JSON with keys: summary (string, 2-3 sentences), skills (array of 8-16 strings), "
        "experience (array; each item = {bullets: [4-6 strings]}). "
        "Same order & count as the input experience array."
    )
    user = (
        "TARGET JOB DESCRIPTION:\n"
        f"{job_description[:5000]}\n\n"
        "ATS SUGGESTIONS TO INCORPORATE:\n"
        f"{json.dumps(suggestions)[:1500]}\n\n"
        "CURRENT RESUME (structured JSON — reuse names/companies/dates verbatim):\n"
        f"{json.dumps(resume)[:6000]}\n\n"
        "Return the tailored JSON now."
    )
    return {"system": system, "user": user}
