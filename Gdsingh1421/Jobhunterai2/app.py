"""
JobHunter AI — FastAPI backend for Hugging Face Spaces (Docker).
Endpoints:
  GET  /health
  POST /resume/parse           -> { structured, latex_template, raw_text }
  POST /jobs/search            -> { jobs: [...] }
  POST /jobs/detail            -> { description, ... }
  POST /ats/score              -> { score, verdict, summary, missingKeywords, suggestions }
  POST /resume/tailor          -> { pdfUrl }
"""
import os
import uuid
import base64
import traceback
from typing import List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from parsers.pdf_parser import parse_pdf
from parsers.docx_parser import parse_docx
from parsers.resume_structurer import structure_resume, resume_to_latex_template
from scraper.scraper import scrape_search, scrape_detail
from ai.groq_client import groq_json, groq_text
from ai.ats import build_ats_prompt, build_tailor_prompt
from latex.compiler import compile_latex_to_pdf

PUBLIC_DIR = os.environ.get("PUBLIC_DIR", "/tmp/jobhunter_public")
os.makedirs(PUBLIC_DIR, exist_ok=True)

app = FastAPI(title="JobHunter AI Backend", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/files", StaticFiles(directory=PUBLIC_DIR), name="files")


# ---------------- Models ----------------
class ResumeParseIn(BaseModel):
    fileName: str
    mime: Optional[str] = None
    base64: str


class JobSearchIn(BaseModel):
    site: str
    url: str
    cookies: Optional[str] = ""
    keywords: Optional[str] = ""
    location: Optional[str] = ""
    experience: Optional[str] = ""
    role: Optional[str] = ""


class JobDetailIn(BaseModel):
    url: str
    cookies: Optional[str] = ""


class ATSIn(BaseModel):
    groqKey: str
    groqModel: str = "llama-3.3-70b-versatile"
    resume: dict
    jobDescription: str


class TailorIn(BaseModel):
    groqKey: str
    groqModel: str = "llama-3.3-70b-versatile"
    resume: dict
    latexTemplate: str
    jobDescription: str
    suggestions: Optional[List[str]] = []


# ---------------- Endpoints ----------------
@app.get("/health")
def health():
    return {"status": "ok", "service": "jobhunter-backend"}


@app.post("/resume/parse")
def resume_parse(payload: ResumeParseIn):
    try:
        raw_bytes = base64.b64decode(payload.base64)
        fname = payload.fileName.lower()
        if fname.endswith(".pdf") or (payload.mime and "pdf" in payload.mime):
            raw_text = parse_pdf(raw_bytes)
        elif fname.endswith(".docx") or (payload.mime and "word" in (payload.mime or "")):
            raw_text = parse_docx(raw_bytes)
        elif fname.endswith(".txt"):
            raw_text = raw_bytes.decode("utf-8", errors="ignore")
        else:
            # Best effort: try pdf then docx then txt
            try:
                raw_text = parse_pdf(raw_bytes)
            except Exception:
                try:
                    raw_text = parse_docx(raw_bytes)
                except Exception:
                    raw_text = raw_bytes.decode("utf-8", errors="ignore")

        structured = structure_resume(raw_text)
        template = resume_to_latex_template(structured)

        return {
            "raw_text": raw_text,
            "structured": structured,
            "latex_template": template,
        }
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"parse failed: {e}")


@app.post("/jobs/search")
def jobs_search(payload: JobSearchIn):
    try:
        jobs = scrape_search(
            site=payload.site,
            url=payload.url,
            cookies=payload.cookies or "",
            keywords=payload.keywords or "",
            location=payload.location or "",
            experience=payload.experience or "",
            role=payload.role or "",
        )
        return {"jobs": jobs}
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"scrape failed: {e}")


@app.post("/jobs/detail")
def jobs_detail(payload: JobDetailIn):
    try:
        return scrape_detail(payload.url, payload.cookies or "")
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"detail scrape failed: {e}")


@app.post("/ats/score")
def ats_score(payload: ATSIn):
    try:
        prompt = build_ats_prompt(payload.resume, payload.jobDescription)
        data = groq_json(
            api_key=payload.groqKey,
            model=payload.groqModel,
            system=prompt["system"],
            user=prompt["user"],
        )
        # normalise
        return {
            "score": int(data.get("score", 0)),
            "verdict": data.get("verdict", ""),
            "summary": data.get("summary", ""),
            "missingKeywords": data.get("missingKeywords", [])[:20],
            "suggestions": data.get("suggestions", [])[:8],
        }
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"ats failed: {e}")


@app.post("/resume/tailor")
def resume_tailor(payload: TailorIn, request_url: Optional[str] = None):
    """
    Takes latex template with {{PLACEHOLDERS}}, asks Groq to produce new bullet
    points & skills that fit the job. Then recompiles LaTeX -> PDF and returns URL.
    """
    try:
        prompt = build_tailor_prompt(
            resume=payload.resume,
            job_description=payload.jobDescription,
            suggestions=payload.suggestions or [],
        )
        new_content = groq_json(
            api_key=payload.groqKey,
            model=payload.groqModel,
            system=prompt["system"],
            user=prompt["user"],
        )

        # Fill template placeholders with tailored content (skills + bullets only)
        latex = payload.latexTemplate
        latex = latex.replace("{{TAILORED_SUMMARY}}", _latex_escape(new_content.get("summary", "")))
        latex = latex.replace("{{TAILORED_SKILLS}}", ", ".join(new_content.get("skills", [])))

        # Experience bullets: we support up to 6 roles, 6 bullets each in template
        for i, exp in enumerate(new_content.get("experience", [])[:6]):
            bullets = exp.get("bullets", [])
            bullet_block = "\n".join([f"  \\item {_latex_escape(b)}" for b in bullets[:6]])
            latex = latex.replace(f"{{{{EXP_BULLETS_{i}}}}}", bullet_block)

        # Clear any leftover placeholders
        for i in range(6):
            latex = latex.replace(f"{{{{EXP_BULLETS_{i}}}}}", "")

        # Compile
        pdf_bytes = compile_latex_to_pdf(latex)
        pdf_id = f"{uuid.uuid4().hex}.pdf"
        pdf_path = os.path.join(PUBLIC_DIR, pdf_id)
        with open(pdf_path, "wb") as f:
            f.write(pdf_bytes)

        base = os.environ.get("PUBLIC_BASE_URL", "")
        pdf_url = f"{base}/files/{pdf_id}" if base else f"/files/{pdf_id}"
        return {"pdfUrl": pdf_url}
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"tailor failed: {e}")


def _latex_escape(s: str) -> str:
    if not s:
        return ""
    repl = {
        "\\": r"\textbackslash{}",
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
    }
    return "".join(repl.get(c, c) for c in s)
