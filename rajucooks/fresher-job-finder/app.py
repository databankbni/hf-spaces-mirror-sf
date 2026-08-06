"""
Fresher Job Finder — for a fresh CSE grad job-hunting in Bangalore / Hyderabad.

Two tools:
  1) Job Search Links — pick role + city -> one-click pre-filtered searches across
     all major India job boards (fresher/entry-level filters applied where possible).
     (No scraping — it just builds the correct search URLs for each site.)
  2) Resume <-> Job Match (AI) — paste a job description + your resume -> match score,
     matching skills, missing keywords, and how to tailor your resume.

Run:  python app.py
"""
import os
import json
import urllib.parse as up

import gradio as gr
from groq import Groq
from dotenv import load_dotenv

load_dotenv()
client = Groq(api_key=os.environ["GROQ_API_KEY"])
MODEL = "llama-3.3-70b-versatile"

ROLES = [
    "Data Analyst", "Machine Learning Engineer", "Python Developer",
    "Data Scientist", "Software Engineer", "Data Engineer",
    "AI/ML Intern", "Business Analyst", "Backend Developer (Python)",
]


def _q(s):
    return up.quote_plus(s)


def build_links(role, city_choice):
    role = (role or "").strip() or "Data Analyst"
    dash = role.lower().replace(" ", "-").replace("/", "-")
    cities = ["Bangalore", "Hyderabad"] if city_choice == "Both" else [city_choice]

    md = [f"## 🔗 Fresher job searches for **{role}**\n",
          "*Click any link — each opens that site pre-filtered for this role, city, and entry-level. "
          "Bookmark the ones that work best.*\n"]
    for c in cities:
        cl = c.lower()
        rows = [
            ("Naukri",              f"https://www.naukri.com/{dash}-jobs-in-{cl}?experience=0"),
            ("Naukri · Freshers",   f"https://www.firstnaukri.com/jobs/{dash}-jobs-in-{cl}"),
            ("LinkedIn Jobs",       f"https://www.linkedin.com/jobs/search/?keywords={_q(role)}&location={_q(c + ', India')}&f_E=2"),
            ("Indeed",              f"https://in.indeed.com/jobs?q={_q(role + ' fresher')}&l={_q(c)}"),
            ("Foundit (Monster)",   f"https://www.foundit.in/srp/results?query={_q(role)}&locations={_q(c)}"),
            ("Instahyre",           f"https://www.instahyre.com/search-jobs/?q={_q(role)}"),
            ("Wellfound · startups", f"https://wellfound.com/jobs?q={_q(role)}&l={_q(c)}"),
            ("Hirist · tech",       f"https://www.hirist.tech/search/{dash}-jobs-in-{cl}.html"),
            ("Cutshort",            f"https://cutshort.io/jobs/{dash}-jobs-in-{cl}"),
            ("Google Jobs",         f"https://www.google.com/search?q={_q(role + ' fresher jobs in ' + c)}&ibp=htl;jobs"),
        ]
        md.append(f"### 📍 {c}")
        for name, url in rows:
            md.append(f"- [{name}]({url})")
        md.append("")
    md.append("---\n**💡 Where freshers actually get hired (don't skip these):**\n"
              "- **Off-campus drive trackers:** PrepInsta, FresherWorld, and Telegram channels "
              "(search *'off campus drive 2026'*) post daily fresher openings.\n"
              "- **Apply on company career pages directly** (many freshers get in this way).\n"
              "- **LinkedIn referrals** — message alumni/employees for a referral; it beats cold applying.\n"
              "- **Campus placement + PPOs** if still available.")
    return "\n".join(md)


MATCH_SYS = """You are a career coach for a fresh CSE graduate in India. Compare the RESUME to the
JOB DESCRIPTION and give honest, practical feedback. Return ONLY valid JSON:
{
  "match_score": <int 0-100>,
  "verdict": "one-line honest take on fit for a fresher",
  "matching_skills": ["skills/keywords present in BOTH"],
  "missing_keywords": ["important JD keywords/skills missing from the resume"],
  "resume_tips": ["specific, actionable edits to better fit this JD (3-6 tips)"],
  "should_apply": "Yes / Maybe / Stretch — with a short reason"
}"""


def match(jd, resume):
    if not (jd or "").strip() or not (resume or "").strip():
        return "### 🙂 Paste both a **job description** and your **resume** to get a match."
    resp = client.chat.completions.create(
        model=MODEL, temperature=0.3,
        response_format={"type": "json_object"},
        messages=[{"role": "system", "content": MATCH_SYS},
                  {"role": "user", "content": f"JOB DESCRIPTION:\n{jd.strip()[:6000]}\n\nRESUME:\n{resume.strip()[:6000]}"}],
    )
    d = json.loads(resp.choices[0].message.content)
    md = [f"# Match score: {d.get('match_score','?')}/100",
          f"**{d.get('verdict','')}**", ""]
    md.append(f"**✅ Should you apply?** {d.get('should_apply','')}\n")
    if d.get("matching_skills"):
        md.append("## ✅ You already match")
        md += [f"- {s}" for s in d["matching_skills"]]
    if d.get("missing_keywords"):
        md.append("\n## ⚠️ Missing from your resume (add if you have them)")
        md += [f"- {s}" for s in d["missing_keywords"]]
    if d.get("resume_tips"):
        md.append("\n## 💡 How to tailor your resume")
        md += [f"- {t}" for t in d["resume_tips"]]
    return "\n".join(md)


with gr.Blocks(title="Fresher Job Finder") as demo:
    gr.Markdown("# 🎓 Fresher Job Finder\n"
                "For a fresh **CSE** grad job-hunting in **Bangalore / Hyderabad** "
                "(Python · Machine Learning · SQL).")
    with gr.Tab("🔗 Find Jobs"):
        with gr.Row():
            role = gr.Dropdown(ROLES, value="Data Analyst", label="Role",
                               allow_custom_value=True, info="Pick or type any role")
            city = gr.Radio(["Bangalore", "Hyderabad", "Both"], value="Both", label="City")
        go = gr.Button("Get job links 🔗", variant="primary")
        links_out = gr.Markdown()
        go.click(build_links, [role, city], links_out)
        demo.load(build_links, [role, city], links_out)
    with gr.Tab("🤖 Resume ↔ Job Match"):
        gr.Markdown("Paste a **job description** and your **resume** → get a match score + how to tailor it.")
        with gr.Row():
            jd = gr.Textbox(label="Job description", lines=12, placeholder="Paste the JD here…")
            resume = gr.Textbox(label="Your resume (paste text)", lines=12, placeholder="Paste resume text…")
        mbtn = gr.Button("Check match 🤖", variant="primary")
        match_out = gr.Markdown()
        mbtn.click(match, [jd, resume], match_out)

if __name__ == "__main__":
    demo.launch(inbrowser=True, theme=gr.themes.Soft(primary_hue="blue"))
