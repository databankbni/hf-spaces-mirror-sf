"""
Heuristic resume structurer. Fast, offline, deterministic. Later we can
optionally re-run this via Groq for better semantic parsing.
"""
import re
from typing import Dict, List

SECTION_HEADS = {
    "summary": ["summary", "objective", "profile", "about"],
    "skills": ["skills", "technical skills", "core competencies", "technologies"],
    "experience": ["experience", "work experience", "professional experience", "employment"],
    "education": ["education", "academics", "qualifications"],
    "projects": ["projects", "personal projects", "notable projects"],
    "certifications": ["certifications", "certificates", "licenses"],
    "achievements": ["achievements", "awards", "honors"],
}

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_RE = re.compile(r"(\+?\d[\d\s\-()]{7,}\d)")
URL_RE = re.compile(r"https?://[^\s)]+")
LINKEDIN_RE = re.compile(r"(https?://(?:www\.)?linkedin\.com/[^\s)]+)", re.I)
GITHUB_RE = re.compile(r"(https?://(?:www\.)?github\.com/[^\s)]+)", re.I)


def _detect_section(line: str):
    low = line.strip().lower().rstrip(":")
    if not (2 <= len(low) <= 40):
        return None
    for key, names in SECTION_HEADS.items():
        if low in names:
            return key
    return None


def _split_sections(text: str) -> Dict[str, List[str]]:
    sections = {"_header": []}
    current = "_header"
    for line in text.splitlines():
        sec = _detect_section(line)
        if sec:
            current = sec
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(line)
    return sections


def _first(text: str, pattern):
    m = pattern.search(text)
    return m.group(0) if m else None


def structure_resume(raw_text: str) -> Dict:
    text = raw_text.replace("\r", "")
    sections = _split_sections(text)
    header_text = "\n".join(sections.get("_header", []))
    all_text = text

    # Name = first non-empty header line that isn't an email/phone/url
    name = ""
    for line in sections.get("_header", []):
        s = line.strip()
        if not s: continue
        if EMAIL_RE.search(s) or PHONE_RE.search(s) or URL_RE.search(s): continue
        if len(s.split()) <= 6 and len(s) <= 60:
            name = s
            break

    email = _first(all_text, EMAIL_RE) or ""
    phone = _first(all_text, PHONE_RE) or ""
    linkedin = _first(all_text, LINKEDIN_RE) or ""
    github = _first(all_text, GITHUB_RE) or ""
    website = ""
    for u in URL_RE.findall(all_text):
        if u not in (linkedin, github):
            website = u
            break

    # summary
    summary = " ".join([l.strip() for l in sections.get("summary", []) if l.strip()])[:1200]

    # skills
    skills_raw = " ".join(sections.get("skills", []))
    skills = [s.strip() for s in re.split(r"[,\u2022•\|\n;/]+", skills_raw) if 1 < len(s.strip()) < 40][:40]

    # experience
    experience = _parse_blocks(sections.get("experience", []))

    # education
    education = _parse_edu(sections.get("education", []))

    # projects
    projects = _parse_projects(sections.get("projects", []))

    return {
        "name": name,
        "email": email,
        "phone": phone,
        "location": _guess_location(header_text),
        "linkedin": linkedin,
        "github": github,
        "website": website,
        "headline": _guess_headline(header_text, name),
        "summary": summary,
        "skills": skills,
        "experience": experience,
        "education": education,
        "projects": projects,
        "certifications": [l.strip("•- ") for l in sections.get("certifications", []) if l.strip()],
        "achievements": [l.strip("•- ") for l in sections.get("achievements", []) if l.strip()],
    }


def _guess_location(header: str) -> str:
    cities = ["Bangalore", "Bengaluru", "Delhi", "Noida", "Gurgaon", "Gurugram",
              "Mumbai", "Pune", "Hyderabad", "Chennai", "Kolkata", "Remote"]
    for c in cities:
        if c.lower() in header.lower():
            return c
    return ""


def _guess_headline(header: str, name: str) -> str:
    lines = [l.strip() for l in header.splitlines() if l.strip()]
    for l in lines:
        if l == name: continue
        if EMAIL_RE.search(l) or PHONE_RE.search(l) or URL_RE.search(l): continue
        if 3 < len(l) < 80:
            return l
    return ""


def _parse_blocks(lines: List[str]) -> List[Dict]:
    entries = []
    current = None
    for line in lines:
        s = line.strip()
        if not s:
            if current: entries.append(current); current = None
            continue
        if s.startswith(("•", "-", "*", "\u2022")):
            if not current: current = {"role": "", "company": "", "duration": "", "bullets": []}
            current["bullets"].append(s.lstrip("•-*\u2022 ").strip())
        else:
            # New role header line
            if current: entries.append(current)
            role, company, duration = _split_role_line(s)
            current = {"role": role, "company": company, "duration": duration, "bullets": []}
    if current: entries.append(current)
    return entries


def _split_role_line(s: str):
    # Try patterns like "Role - Company (Jan 2022 - Present)" or "Role, Company | 2022-2024"
    duration = ""
    m = re.search(r"(\b\d{4}\b.*?(present|\d{4}))", s, re.I)
    if m: duration = m.group(0); s = s.replace(m.group(0), "").strip(" -|·,")
    parts = re.split(r"\s*[-|,·]\s*", s, maxsplit=1)
    role = parts[0].strip() if parts else s
    company = parts[1].strip() if len(parts) > 1 else ""
    return role, company, duration


def _parse_edu(lines: List[str]) -> List[Dict]:
    entries = []
    for l in lines:
        s = l.strip()
        if not s: continue
        year = ""
        m = re.search(r"\b(19|20)\d{2}\b(\s*[-–]\s*(19|20)?\d{2,4})?", s)
        if m: year = m.group(0)
        entries.append({"degree": s.replace(year, "").strip(" ,-|"), "school": "", "year": year})
    return entries


def _parse_projects(lines: List[str]) -> List[Dict]:
    entries = []
    current = None
    for l in lines:
        s = l.strip()
        if not s:
            if current: entries.append(current); current = None
            continue
        if s.startswith(("•", "-", "*", "\u2022")):
            if not current: current = {"name": "Project", "description": ""}
            current["description"] += (" " + s.lstrip("•-*\u2022 "))
        else:
            if current: entries.append(current)
            current = {"name": s, "description": ""}
    if current: entries.append(current)
    return entries


# ---------------- LaTeX TEMPLATE ----------------
def resume_to_latex_template(structured: Dict) -> str:
    """
    Build a clean LaTeX template that mirrors the user's resume with the SAME
    personal info & links. Skills and per-experience bullets become {{PLACEHOLDERS}}
    so tailoring only overwrites those sections, keeping layout identical.
    """
    def E(x): return _basic_escape(x or "")

    name = E(structured.get("name", ""))
    headline = E(structured.get("headline", ""))
    email = E(structured.get("email", ""))
    phone = E(structured.get("phone", ""))
    location = E(structured.get("location", ""))
    linkedin = structured.get("linkedin", "")
    github = structured.get("github", "")
    website = structured.get("website", "")

    header_links = []
    if email: header_links.append(f"\\href{{mailto:{email}}}{{{email}}}")
    if phone: header_links.append(phone)
    if location: header_links.append(location)
    if linkedin: header_links.append(f"\\href{{{linkedin}}}{{LinkedIn}}")
    if github: header_links.append(f"\\href{{{github}}}{{GitHub}}")
    if website: header_links.append(f"\\href{{{website}}}{{Website}}")

    header_line = " \\;|\\; ".join(header_links)

    exp_blocks = []
    for i, e in enumerate(structured.get("experience", [])[:6]):
        role = E(e.get("role", ""))
        company = E(e.get("company", ""))
        duration = E(e.get("duration", ""))
        exp_blocks.append(f"""
\\textbf{{{role}}} \\hfill \\textit{{{duration}}}\\\\
\\textit{{{company}}}
\\begin{{itemize}}[leftmargin=*, itemsep=1pt]
{{{{EXP_BULLETS_{i}}}}}
\\end{{itemize}}
""")
    exp_section = "\n".join(exp_blocks) if exp_blocks else ""

    edu_blocks = []
    for e in structured.get("education", [])[:4]:
        edu_blocks.append(f"\\item \\textbf{{{E(e.get('degree',''))}}} \\hfill {E(e.get('year',''))}")
    edu_section = "\\begin{itemize}[leftmargin=*, itemsep=1pt]\n" + "\n".join(edu_blocks) + "\n\\end{itemize}" if edu_blocks else ""

    proj_blocks = []
    for p in structured.get("projects", [])[:4]:
        proj_blocks.append(f"\\item \\textbf{{{E(p.get('name',''))}}}: {E(p.get('description',''))}")
    proj_section = "\\begin{itemize}[leftmargin=*, itemsep=1pt]\n" + "\n".join(proj_blocks) + "\n\\end{itemize}" if proj_blocks else ""

    template = r"""\documentclass[10pt,a4paper]{article}
\usepackage[margin=0.7in]{geometry}
\usepackage{enumitem}
\usepackage{hyperref}
\usepackage{titlesec}
\usepackage{xcolor}
\definecolor{accent}{HTML}{6C5CE7}
\hypersetup{colorlinks=true, urlcolor=accent}
\titleformat{\section}{\large\bfseries\color{accent}}{}{0em}{}[\titlerule]
\titlespacing*{\section}{0pt}{10pt}{6pt}
\pagestyle{empty}
\begin{document}

\begin{center}
    {\LARGE \textbf{""" + name + r"""}}\\[2pt]
    """ + headline + r"""\\[2pt]
    """ + header_line + r"""
\end{center}

\section*{Summary}
{{TAILORED_SUMMARY}}

\section*{Skills}
{{TAILORED_SKILLS}}

\section*{Experience}
""" + exp_section + r"""

\section*{Education}
""" + edu_section + r"""

\section*{Projects}
""" + proj_section + r"""

\end{document}
"""
    return template


def _basic_escape(s: str) -> str:
    repl = {"&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_"}
    return "".join(repl.get(c, c) for c in s)
