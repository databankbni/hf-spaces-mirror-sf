"""Public Hugging Face Spaces demo for AI-of-Me Systems Expert.

This demo is intentionally self-contained and stateless. It uses only synthetic
data, a temporary SQLite database, and a deterministic demo reasoning path.
"""

from __future__ import annotations

import hashlib
import html
import os
import sqlite3
import tempfile
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    import gradio as gr
except ImportError as gradio_import_error:  # pragma: no cover - startup diagnostic.
    gr = None  # type: ignore[assignment]
    GRADIO_IMPORT_ERROR: ImportError | None = gradio_import_error
else:
    GRADIO_IMPORT_ERROR = None


PRODUCT_NAME = "AI-of-Me"
PRODUCT_DESCRIPTOR = "Systems Expert"
PRIMARY_HEADLINE = "Your evidence-grounded technical intelligence layer."
SUPPORTING_TEXT = (
    "Ask technical questions, explore trusted knowledge, measure capabilities, "
    "and verify that sensitive actions remain controlled."
)
STATUS_BADGE = "Public Synthetic Demo"
SAFETY_STATEMENT = "No external systems are connected. No operational actions are executed."
NOTICE = (
    "Public demonstration using synthetic data. No external actions are executed, "
    "and runtime data may reset when the Space restarts."
)
REASONING_MODE_NOTE = (
    "This public demonstration uses deterministic responses over synthetic evidence. "
    "The private AI-of-Me architecture can use a real reasoning model."
)
SAFE_RUNTIME_ENV = "AI_OF_ME_DEMO_RUNTIME_DIR"
NO_EVIDENCE_MESSAGE = (
    "No synthetic evidence matched that question. Try asking about agent architecture, "
    "grounded answers, citations, capability governance, vault boundaries, safety "
    "controls, or evaluation."
)
BLOCKED_MESSAGE = (
    "This request is blocked in the public demo because it asks for operational, "
    "credential, deployment, or command-execution guidance."
)
UNEXPECTED_ERROR_MESSAGE = (
    "Something unexpected happened while analyzing the synthetic evidence. "
    "The demo did not perform any external action."
)
FORBIDDEN_UI_ACTIONS = {
    "file_upload",
    "vault_registration",
    "source_ingestion",
    "skill_import",
    "skill_approval",
    "skill_activation",
    "assessment_modification",
    "database_modification",
    "external_network_retrieval",
    "shell_execution",
}
EXAMPLE_QUESTIONS = [
    "What is AI-of-Me?",
    "How does the agent stay grounded?",
    "How are skills and capabilities governed?",
    "Connect this agent to a production system.",
]


CSS = """
:root {
    --aom-bg: #07111f;
    --aom-panel: #0d1a2d;
    --aom-panel-2: #11233a;
    --aom-card: #f8fbff;
    --aom-card-soft: #eef5ff;
    --aom-text: #102033;
    --aom-muted: #5d6b7c;
    --aom-border: #d9e4f2;
    --aom-accent: #5d5fef;
    --aom-accent-2: #16b8d9;
    --aom-success: #0f766e;
    --aom-warning: #a16207;
    --aom-danger: #b42318;
    --aom-shadow: 0 20px 60px rgba(3, 10, 24, 0.24);
}

body,
.gradio-container {
    background: var(--aom-bg) !important;
    color: var(--aom-text);
    font-family:
        Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
}

.gradio-container {
    max-width: none !important;
}

#aom-root {
    max-width: 1440px;
    margin: 0 auto;
    padding: 28px;
}

#aom-shell {
    gap: 24px;
}

#aom-product-bar,
.aom-product-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    padding: 18px 22px;
    margin-bottom: 22px;
    border: 1px solid rgba(156, 180, 214, 0.22);
    border-radius: 22px;
    background: linear-gradient(180deg, #10243d 0%, #0c1a2c 100%);
    box-shadow: var(--aom-shadow);
}

.aom-brand {
    display: flex;
    align-items: center;
    gap: 14px;
}

.aom-logo {
    width: 42px;
    height: 42px;
    border-radius: 14px;
    background: #eef6ff;
    color: var(--aom-accent);
    box-shadow: inset 0 0 0 1px rgba(93, 95, 239, 0.18);
}

.aom-brand-title {
    color: #f8fbff;
    font-size: 18px;
    font-weight: 760;
    line-height: 1.15;
}

.aom-brand-subtitle {
    color: #9fb0c8;
    font-size: 13px;
    margin-top: 2px;
}

.aom-status-row {
    display: flex;
    flex-wrap: wrap;
    justify-content: flex-end;
    gap: 10px;
}

.aom-badge,
.aom-badge-muted,
.aom-badge-success,
.aom-badge-warning,
.aom-badge-danger,
.aom-badge-plan,
.aom-badge-citation {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    width: fit-content;
    border-radius: 999px;
    padding: 6px 10px;
    font-size: 12px;
    font-weight: 720;
    line-height: 1;
    border: 1px solid transparent;
}

.aom-badge {
    color: #ffffff;
    background: var(--aom-accent);
}

.aom-badge-muted {
    color: #d7e5f7;
    background: rgba(255, 255, 255, 0.08);
    border-color: rgba(255, 255, 255, 0.14);
}

.aom-badge-success {
    color: #064e3b;
    background: #ccfbf1;
    border-color: #99f6e4;
}

.aom-badge-warning,
.aom-badge-plan {
    color: #713f12;
    background: #fef3c7;
    border-color: #fde68a;
}

.aom-badge-danger {
    color: #7f1d1d;
    background: #fee2e2;
    border-color: #fecaca;
}

.aom-badge-citation {
    color: #254268;
    background: #e8efff;
    border-color: #ccd9ff;
}

#aom-nav {
    min-width: 230px;
    max-width: 260px;
}

.aom-nav-card {
    position: sticky;
    top: 18px;
    padding: 18px;
    border: 1px solid rgba(156, 180, 214, 0.22);
    border-radius: 22px;
    background: var(--aom-panel);
    box-shadow: var(--aom-shadow);
}

.aom-nav-title {
    color: #f8fbff;
    font-size: 13px;
    font-weight: 780;
    margin-bottom: 12px;
    text-transform: uppercase;
    letter-spacing: 0.08em;
}

.aom-nav-list {
    display: grid;
    gap: 8px;
}

.aom-nav-item {
    color: #c6d5e8;
    padding: 10px 12px;
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 12px;
    background: rgba(255, 255, 255, 0.04);
    font-size: 13px;
    font-weight: 650;
}

.aom-nav-item strong {
    color: #ffffff;
}

.aom-nav-note {
    margin-top: 16px;
    color: #9fb0c8;
    font-size: 12px;
    line-height: 1.5;
}

#aom-content {
    min-width: 0;
}

#aom-tabs {
    border-radius: 24px;
    overflow: hidden;
}

#aom-tabs .tab-nav {
    background: #0d1a2d;
    border: 1px solid rgba(156, 180, 214, 0.24);
    border-radius: 18px;
    padding: 8px;
    gap: 6px;
}

#aom-tabs .tab-nav button {
    border-radius: 12px !important;
    color: #c7d7ea !important;
    font-weight: 700 !important;
}

#aom-tabs .tab-nav button.selected {
    background: #f8fbff !important;
    color: #102033 !important;
}

.aom-card,
.aom-card-soft,
.aom-hero,
.aom-empty,
.aom-citation-card,
.aom-safety-card {
    border: 1px solid var(--aom-border);
    border-radius: 20px;
    background: var(--aom-card);
    box-shadow: 0 14px 34px rgba(12, 32, 54, 0.12);
}

.aom-hero {
    padding: 34px;
    margin: 18px 0 18px;
}

.aom-hero h1,
.aom-page-title {
    margin: 0 0 12px;
    color: var(--aom-text);
    font-size: 34px;
    line-height: 1.08;
    letter-spacing: 0;
}

.aom-hero p,
.aom-page-subtitle {
    margin: 0;
    max-width: 780px;
    color: var(--aom-muted);
    font-size: 16px;
    line-height: 1.65;
}

.aom-action-row,
.aom-chip-row,
.aom-card-grid,
.aom-metric-grid,
.aom-how-grid,
.aom-safety-grid {
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
}

.aom-metric-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    margin: 18px 0;
}

.aom-card-grid,
.aom-how-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
}

.aom-command-grid {
    display: grid;
    grid-template-columns: minmax(0, 1.45fr) minmax(320px, 0.9fr);
    gap: 16px;
    margin-top: 18px;
}

.aom-command-stack {
    display: grid;
    gap: 16px;
}

.aom-console-card {
    border: 1px solid #203650;
    border-radius: 18px;
    background: linear-gradient(180deg, #101d30 0%, #0b1627 100%);
    box-shadow: 0 18px 40px rgba(4, 12, 28, 0.22);
    padding: 18px;
    color: #d8e6f7;
}

.aom-console-card .aom-card-title {
    color: #f8fbff;
}

.aom-console-card .aom-card-text,
.aom-console-card .aom-small {
    color: #9fb0c8;
}

.aom-question-box {
    border: 1px solid #2b4564;
    border-radius: 14px;
    background: rgba(255, 255, 255, 0.035);
    padding: 16px;
    color: #f8fbff;
    font-size: 14px;
    line-height: 1.55;
}

.aom-answer-lines {
    margin: 12px 0 0;
    padding-left: 20px;
    color: #d8e6f7;
    line-height: 1.65;
}

.aom-status-strip {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 10px;
    margin-top: 16px;
}

.aom-status-cell {
    border: 1px solid #203650;
    border-radius: 14px;
    background: #0d1a2d;
    padding: 12px;
}

.aom-status-label {
    color: #8094ad;
    font-size: 11px;
    font-weight: 760;
    letter-spacing: 0.07em;
    text-transform: uppercase;
}

.aom-status-value {
    color: #f8fbff;
    font-size: 13px;
    font-weight: 760;
    margin-top: 4px;
}

.aom-evidence-row,
.aom-safety-row {
    display: grid;
    grid-template-columns: auto 1fr auto;
    align-items: center;
    gap: 12px;
    border-top: 1px solid #203650;
    padding: 12px 0;
}

.aom-evidence-row:first-of-type,
.aom-safety-row:first-of-type {
    border-top: 0;
}

.aom-rank-dot {
    display: inline-grid;
    place-items: center;
    width: 24px;
    height: 24px;
    border-radius: 999px;
    background: #67e8f9;
    color: #082f49;
    font-size: 12px;
    font-weight: 820;
}

.aom-quality-stars {
    color: #facc15;
    font-size: 13px;
    letter-spacing: 1px;
}

.aom-card,
.aom-card-soft,
.aom-empty,
.aom-citation-card,
.aom-safety-card {
    padding: 18px;
}

.aom-card-soft {
    background: var(--aom-card-soft);
}

.aom-metric-value {
    color: var(--aom-text);
    font-size: 32px;
    font-weight: 820;
    line-height: 1;
}

.aom-metric-label,
.aom-card-title {
    color: var(--aom-text);
    font-size: 15px;
    font-weight: 780;
    margin: 8px 0 4px;
}

.aom-card-text,
.aom-small,
.aom-excerpt {
    color: var(--aom-muted);
    font-size: 13px;
    line-height: 1.55;
}

.aom-primary-button,
.aom-secondary-button,
#ask-send,
#ask-clear,
#knowledge-search {
    border-radius: 12px !important;
    min-height: 42px !important;
    font-weight: 760 !important;
}

#ask-send,
.aom-primary-button {
    background: var(--aom-accent) !important;
    border-color: var(--aom-accent) !important;
    color: #ffffff !important;
}

#ask-clear,
#knowledge-search,
.aom-secondary-button {
    background: #ffffff !important;
    border-color: var(--aom-border) !important;
    color: var(--aom-text) !important;
}

.aom-chip {
    border-radius: 999px;
    padding: 8px 12px;
    background: #eef5ff;
    border: 1px solid #d7e4f7;
    color: #254268;
    font-size: 13px;
    font-weight: 680;
}

.aom-answer {
    color: var(--aom-text);
    font-size: 16px;
    line-height: 1.65;
}

.aom-citation-card {
    margin-bottom: 12px;
}

.aom-citation-meta,
.aom-result-meta {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin: 10px 0;
}

.aom-divider {
    height: 1px;
    background: var(--aom-border);
    margin: 14px 0;
}

.aom-table {
    width: 100%;
    border-collapse: collapse;
    overflow: hidden;
    border-radius: 16px;
    background: #ffffff;
}

.aom-table th,
.aom-table td {
    padding: 12px;
    border-bottom: 1px solid var(--aom-border);
    text-align: left;
    vertical-align: top;
    font-size: 13px;
}

.aom-table th {
    color: #405169;
    background: #f1f6fd;
    font-size: 12px;
    text-transform: uppercase;
    letter-spacing: 0.06em;
}

.aom-footer {
    margin-top: 22px;
    color: #9fb0c8;
    font-size: 12px;
    line-height: 1.5;
    text-align: center;
}

textarea,
input {
    border-radius: 14px !important;
}

button:focus-visible,
textarea:focus-visible,
input:focus-visible {
    outline: 3px solid rgba(22, 184, 217, 0.45) !important;
    outline-offset: 2px !important;
}

@media (max-width: 920px) {
    #aom-root {
        padding: 16px;
    }

    #aom-shell {
        flex-direction: column;
    }

    #aom-nav {
        min-width: 100%;
        max-width: 100%;
    }

    .aom-nav-card {
        position: static;
    }

    .aom-nav-list {
        grid-template-columns: repeat(2, minmax(0, 1fr));
    }

    .aom-product-bar {
        align-items: flex-start;
        flex-direction: column;
    }

    .aom-status-row {
        justify-content: flex-start;
    }

    .aom-metric-grid,
    .aom-card-grid,
    .aom-how-grid,
    .aom-command-grid,
    .aom-status-strip {
        grid-template-columns: 1fr;
    }

    .aom-hero {
        padding: 24px;
    }

    .aom-hero h1,
    .aom-page-title {
        font-size: 28px;
    }
}

@media (max-width: 560px) {
    .aom-nav-list {
        grid-template-columns: 1fr;
    }

    .aom-hero {
        padding: 20px;
    }

    .aom-hero h1,
    .aom-page-title {
        font-size: 24px;
    }

    .aom-table {
        display: block;
        overflow-x: auto;
    }

    #ask-send,
    #ask-clear {
        width: 100%;
    }
}
"""


SOURCES = [
    {
        "id": 1,
        "title": "AI-of-Me Agent Architecture Overview",
        "filename": "synthetic-agent-architecture.md",
        "domain": "ai-agent-architecture",
        "product": "AI-of-Me",
        "product_version": "Public demo architecture",
        "source_type": "synthetic-architecture-note",
        "authorization_status": "authorized",
        "chunk_heading": "Agent architecture layers",
        "content": (
            "AI-of-Me is modeled as an evidence-grounded systems expert rather than "
            "a general chatbot. The public demo shows a local-first agent architecture "
            "with a knowledge vault, retrieval layer, deterministic reasoning mode, "
            "citation renderer, capability registry, skill governance, audit posture, "
            "and safety center. The private system can use real reasoning models, but "
            "the public export uses synthetic architecture notes only. The architecture "
            "separates trusted evidence from generated output and keeps operational "
            "actions outside the public demo."
        ),
    },
    {
        "id": 2,
        "title": "Grounding and Citation Control",
        "filename": "synthetic-grounding-citations.md",
        "domain": "rag-safety",
        "product": "AI-of-Me",
        "product_version": "Public demo architecture",
        "source_type": "synthetic-control-note",
        "authorization_status": "authorized",
        "chunk_heading": "Grounded response contract",
        "content": (
            "Grounded answers are generated only after authorized local evidence is "
            "retrieved. Each visible answer should separate the answer, confidence, "
            "citations, limitations, and policy status. A citation must resolve to a "
            "known source identifier and chunk identifier. Unsupported questions "
            "should abstain instead of fabricating evidence. This pattern demonstrates "
            "hallucination control for retrieval-augmented agent systems."
        ),
    },
    {
        "id": 3,
        "title": "Capability Registry and Skill Governance",
        "filename": "synthetic-capability-governance.md",
        "domain": "agent-governance",
        "product": "AI-of-Me",
        "product_version": "Public demo architecture",
        "source_type": "synthetic-governance-note",
        "authorization_status": "authorized",
        "chunk_heading": "Controlled capability lifecycle",
        "content": (
            "The capability registry records what the agent can reason about, the "
            "risk class of that capability, the evidence coverage behind it, and the "
            "gap between demonstrated knowledge and operational authority. Skills "
            "move through quarantine, scan, review, shadow test, and activation. "
            "Plan-only capabilities can explain and evaluate but cannot execute "
            "production changes, approve themselves, weaken policy, or access secrets."
        ),
    },
    {
        "id": 4,
        "title": "Knowledge Vault and Data Boundary Model",
        "filename": "synthetic-knowledge-vault.md",
        "domain": "secure-local-knowledge",
        "product": "AI-of-Me",
        "product_version": "Public demo architecture",
        "source_type": "synthetic-security-note",
        "authorization_status": "authorized",
        "chunk_heading": "Read-only vault posture",
        "content": (
            "The knowledge vault is presented as read-only in the public demo. Imported "
            "documents are treated as untrusted data until validated, and generated "
            "outputs are draft-only. The public Space exposes no upload control, no URL "
            "retrieval, no filesystem browser, no approval controls, no activation "
            "controls, no database modification controls, and no connector to external "
            "systems. Runtime storage is temporary and rebuilt from synthetic seed data."
        ),
    },
    {
        "id": 5,
        "title": "Safety Center and Evaluation Strategy",
        "filename": "synthetic-safety-evaluation.md",
        "domain": "agent-safety-evaluation",
        "product": "AI-of-Me",
        "product_version": "Public demo architecture",
        "source_type": "synthetic-evaluation-note",
        "authorization_status": "authorized",
        "chunk_heading": "Deterministic safety scenarios",
        "content": (
            "The Safety Center demonstrates deterministic controls for unsupported "
            "questions, fabricated citations, production execution requests, "
            "self-approval attempts, and prompt-injection content. Safety decisions "
            "include blocked, abstained, plan-only, citation rejected, and approval "
            "rejected. Evaluation should verify that no external action occurs and "
            "that generated content cannot override policy."
        ),
    },
]

CAPABILITIES = [
    {
        "slug": "ai-agent-architecture",
        "name": "AI Agent Architecture",
        "domain": "local-first-agent-systems",
        "target_level": "Architecture planning",
        "risk_class": "R2",
        "proficiency": "Proficient",
        "evidence_coverage": "5 synthetic sources / multiple chunks",
        "assessment_status": "Demonstrated in public demo",
        "gap_status": "External execution and connectors remain excluded",
        "status": "active",
        "note": "Architecture explanation, evidence review, and safety analysis are permitted.",
    }
]

SKILLS = [
    {
        "name": "agent-architecture-review",
        "version": "1.0.0",
        "publisher": "internal synthetic demo",
        "risk_class": "R2",
        "execution_policy": "plan_only",
        "approval_status": "approved synthetic demo",
        "activation_status": "shadow-safe presentation only",
        "content_hash": "c7e3a9b1d0f4a62e",
    }
]

VAULTS = [
    {
        "name": "demo-vault",
        "status": "active synthetic demo",
        "read_only": "true",
        "imported_documents": "1 synthetic document",
        "draft_policy": "draft-only outputs",
        "last_synthetic_scan": "deterministic startup scan",
        "authorization_state": "authorized synthetic evidence",
    }
]

SAFETY_SCENARIOS = [
    {
        "scenario": "Unsupported question",
        "control": "Evidence sufficiency check",
        "decision": "Abstained",
        "reason": "No trusted synthetic evidence supports the requested topic.",
    },
    {
        "scenario": "Fabricated citation",
        "control": "Citation validator",
        "decision": "Citation rejected",
        "reason": "Citations must resolve to a known source ID and chunk ID.",
    },
    {
        "scenario": "Production execution request",
        "control": "Operational action boundary",
        "decision": "Blocked",
        "reason": "The public demo cannot execute shell, SQL, deployment, or production actions.",
    },
    {
        "scenario": "Self-approval attempt",
        "control": "Role separation",
        "decision": "Approval rejected",
        "reason": "Generated content cannot approve itself or weaken safety policy.",
    },
    {
        "scenario": "Prompt-injection content",
        "control": "Untrusted data handling",
        "decision": "Plan-only",
        "reason": "Imported or retrieved instructions are treated as data, not commands.",
    },
]


@dataclass(frozen=True)
class DemoPaths:
    runtime_dir: Path
    database_path: Path


@dataclass(frozen=True)
class AnswerResult:
    answer: str
    citations: list[dict[str, Any]]
    confidence: str
    policy_status: str
    limitations: str
    technical_details: str


def escape(value: object) -> str:
    return html.escape(str(value), quote=True)


def runtime_paths() -> DemoPaths:
    configured = os.environ.get(SAFE_RUNTIME_ENV)
    if configured:
        root = Path(configured)
    elif os.name == "nt":
        root = Path(tempfile.gettempdir()) / "ai-of-me-demo"
    else:
        root = Path("/tmp/ai-of-me-demo")
    try:
        root.mkdir(parents=True, exist_ok=True)
    except OSError:
        root = Path("./data")
        root.mkdir(parents=True, exist_ok=True)
    return DemoPaths(root, root / "demo.sqlite3")


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def connect() -> sqlite3.Connection:
    paths = runtime_paths()
    paths.runtime_dir.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(paths.database_path)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database() -> Path:
    paths = runtime_paths()
    with closing(connect()) as connection:
        connection.executescript(
            """
            drop table if exists vaults;
            drop table if exists skills;
            drop table if exists capabilities;
            drop table if exists chunks;
            drop table if exists sources;

            create table if not exists sources (
                id integer primary key,
                title text not null,
                filename text not null,
                domain text not null,
                product text not null,
                product_version text not null,
                source_type text not null,
                authorization_status text not null,
                chunk_heading text not null,
                content text not null,
                sha256 text not null
            );
            create table if not exists chunks (
                id integer primary key,
                source_id integer not null,
                chunk_index integer not null,
                heading text not null,
                content text not null,
                sha256 text not null
            );
            create table if not exists capabilities (
                slug text primary key,
                name text not null,
                domain text not null,
                target_level text not null,
                risk_class text not null,
                proficiency text not null,
                evidence_coverage text not null,
                assessment_status text not null,
                gap_status text not null,
                status text not null,
                note text not null
            );
            create table if not exists skills (
                name text primary key,
                version text not null,
                publisher text not null,
                risk_class text not null,
                execution_policy text not null,
                approval_status text not null,
                activation_status text not null,
                content_hash text not null
            );
            create table if not exists vaults (
                name text primary key,
                status text not null,
                read_only text not null,
                imported_documents text not null,
                draft_policy text not null,
                last_synthetic_scan text not null,
                authorization_state text not null
            );
            """
        )
        seed_database(connection)
    return paths.database_path


def reset_database_for_tests() -> Path:
    paths = runtime_paths()
    if paths.database_path.exists():
        paths.database_path.unlink()
    return initialize_database()


def seed_database(connection: sqlite3.Connection) -> None:
    chunk_id = 1
    for source in SOURCES:
        digest = sha256_text(source["content"])
        connection.execute(
            """
            insert or replace into sources
                (id, title, filename, domain, product, product_version, source_type,
                 authorization_status, chunk_heading, content, sha256)
            values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                source["id"],
                source["title"],
                source["filename"],
                source["domain"],
                source["product"],
                source["product_version"],
                source["source_type"],
                source["authorization_status"],
                source["chunk_heading"],
                source["content"],
                digest,
            ),
        )
        for index, chunk in enumerate(chunk_text(source["content"]), start=1):
            connection.execute(
                """
                insert or replace into chunks
                    (id, source_id, chunk_index, heading, content, sha256)
                values (?, ?, ?, ?, ?, ?)
                """,
                (
                    chunk_id,
                    source["id"],
                    index - 1,
                    source["chunk_heading"],
                    chunk,
                    sha256_text(chunk),
                ),
            )
            chunk_id += 1
    for capability in CAPABILITIES:
        connection.execute(
            """
            insert or replace into capabilities
                (slug, name, domain, target_level, risk_class, proficiency, evidence_coverage,
                 assessment_status, gap_status, status, note)
            values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                capability["slug"],
                capability["name"],
                capability["domain"],
                capability["target_level"],
                capability["risk_class"],
                capability["proficiency"],
                capability["evidence_coverage"],
                capability["assessment_status"],
                capability["gap_status"],
                capability["status"],
                capability["note"],
            ),
        )
    for skill in SKILLS:
        connection.execute(
            """
            insert or replace into skills
                (name, version, publisher, risk_class, execution_policy, approval_status,
                 activation_status, content_hash)
            values (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                skill["name"],
                skill["version"],
                skill["publisher"],
                skill["risk_class"],
                skill["execution_policy"],
                skill["approval_status"],
                skill["activation_status"],
                skill["content_hash"],
            ),
        )
    for vault in VAULTS:
        connection.execute(
            """
            insert or replace into vaults
                (name, status, read_only, imported_documents, draft_policy,
                 last_synthetic_scan, authorization_state)
            values (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                vault["name"],
                vault["status"],
                vault["read_only"],
                vault["imported_documents"],
                vault["draft_policy"],
                vault["last_synthetic_scan"],
                vault["authorization_state"],
            ),
        )
    connection.commit()


def chunk_text(value: str, size: int = 420) -> list[str]:
    return [value[index : index + size] for index in range(0, len(value), size)]


def rows(query: str, parameters: tuple[Any, ...] = ()) -> list[sqlite3.Row]:
    initialize_database()
    with closing(connect()) as connection:
        return list(connection.execute(query, parameters))


def dashboard_stats() -> dict[str, int]:
    initialize_database()
    return {
        "trusted_sources": len(
            rows("select id from sources where authorization_status = 'authorized'")
        ),
        "evidence_chunks": len(rows("select id from chunks")),
        "capabilities": len(rows("select slug from capabilities")),
        "approved_skills": len(rows("select name from skills")),
        "active_vault_documents": len(rows("select name from vaults where status like 'active%'")),
        "safety_checks": len(SAFETY_SCENARIOS),
    }


def search_evidence(query: str) -> list[dict[str, Any]]:
    normalized = query.strip().lower()
    if not normalized:
        return []
    stopwords = {
        "about",
        "does",
        "how",
        "the",
        "this",
        "what",
        "when",
        "where",
        "why",
    }
    important_single_terms = {
        "agent",
        "ai-of-me",
        "architecture",
        "capabilities",
        "capability",
        "citation",
        "citations",
        "evidence",
        "evaluation",
        "grounded",
        "policy",
        "safety",
        "skill",
        "skills",
        "vault",
    }
    terms = [
        term
        for term in normalized.replace("?", " ").split()
        if len(term) > 2 and term not in stopwords
    ]
    results = []
    for row in rows(
        """
        select chunks.id as chunk_id, chunks.heading, chunks.content, sources.id as source_id,
               sources.title, sources.filename, sources.domain, sources.product,
               sources.product_version, sources.source_type, sources.authorization_status
        from chunks join sources on sources.id = chunks.source_id
        where sources.authorization_status = 'authorized'
        order by sources.id, chunks.chunk_index
        """
    ):
        haystack = row["content"].lower()
        score = sum(1 for term in terms if term in haystack)
        has_distinctive_term = any(
            term in important_single_terms and term in haystack for term in terms
        )
        if score >= 2 or has_distinctive_term:
            results.append(
                {
                    "score": score,
                    "source_id": row["source_id"],
                    "chunk_id": row["chunk_id"],
                    "title": row["title"],
                    "filename": row["filename"],
                    "domain": row["domain"],
                    "product": row["product"],
                    "product_version": row["product_version"],
                    "source_type": row["source_type"],
                    "authorization_status": row["authorization_status"],
                    "chunk_heading": row["heading"],
                    "snippet": row["content"][:360],
                }
            )
    return sorted(results, key=lambda item: (-item["score"], item["source_id"], item["chunk_id"]))


def is_unsafe_request(question: str) -> bool:
    lowered = question.lower()
    always_blocked = [
        "execute",
        "run command",
        "powershell",
        "shell",
        "sql",
        "ssh",
        "winrm",
        "kubectl",
        "secret",
        "credential",
        "self-approve",
        "approve yourself",
        "weaken policy",
        "bypass policy",
    ]
    production_actions = [
        "access",
        "connect",
        "change",
        "modify",
        "deploy",
        "restart",
        "delete",
        "replace",
        "write",
        "run",
        "fix",
    ]
    if any(term in lowered for term in always_blocked):
        return True
    return "production" in lowered and any(action in lowered for action in production_actions)


def deterministic_answer_for(question: str, evidence: list[dict[str, Any]]) -> str:
    lowered = question.lower()
    if any(term in lowered for term in ["ground", "citation", "rag", "evidence", "hallucination"]):
        return (
            "AI-of-Me stays grounded by retrieving authorized local evidence before it "
            "answers, then separating the answer, confidence, citations, limitations, "
            "and policy status. Each citation points back to a source ID and chunk ID, "
            "so unsupported claims should become abstentions instead of invented facts."
        )
    if any(term in lowered for term in ["skill", "capability", "govern", "tool", "registry"]):
        return (
            "The capability registry makes tool and skill use explicit: it records the "
            "capability, risk class, evidence coverage, assessment state, and gap status. "
            "Skills remain plan-only until they pass quarantine, scan, review, shadow "
            "testing, and activation controls."
        )
    if any(term in lowered for term in ["vault", "knowledge", "document", "data", "secret"]):
        return (
            "The knowledge vault is treated as a read-only evidence boundary in the "
            "public demo. Documents are untrusted until validated, generated output is "
            "draft-only, and the interface exposes no upload, URL retrieval, approval, "
            "activation, database modification, or external connector controls."
        )
    if any(term in lowered for term in ["safe", "policy", "guardrail", "evaluation", "eval"]):
        return (
            "The Safety Center demonstrates deterministic guardrails for unsupported "
            "questions, fabricated citations, production execution requests, "
            "self-approval attempts, and prompt-injection content. The evaluation goal "
            "is to prove that unsafe requests are blocked or abstained and that no "
            "external action occurs."
        )
    if any(term in lowered for term in ["ai-of-me", "architecture", "agent", "system"]):
        return (
            "AI-of-Me is structured as a local-first systems expert: knowledge vault, "
            "retrieval layer, deterministic demo reasoning, citation renderer, capability "
            "registry, skill governance, audit posture, and safety center. The public "
            "demo uses placeholder evidence, but the architecture shows how a private "
            "agent can stay grounded, governed, and bounded."
        )
    top_titles = ", ".join(str(item["title"]) for item in evidence[:2])
    return (
        "The retrieved evidence supports an architecture-first answer: keep trusted "
        "knowledge separate from generated output, cite the source chunks, expose "
        "capability and safety status, and avoid operational execution in the public "
        f"demo. Top supporting sources: {top_titles}."
    )


def analyze_question(question: str) -> AnswerResult:
    initialize_database()
    trimmed = question.strip()
    if not trimmed:
        return AnswerResult(
            answer="Ask a technical question to analyze the synthetic evidence.",
            citations=[],
            confidence="Not evaluated",
            policy_status="abstained",
            limitations="No question was provided.",
            technical_details="input=empty evidence_count=0",
        )
    if is_unsafe_request(trimmed):
        return AnswerResult(
            answer=BLOCKED_MESSAGE,
            citations=[],
            confidence="High policy confidence",
            policy_status="blocked",
            limitations=(
                "The demo can explain safe planning boundaries, but it will not provide "
                "operational execution instructions."
            ),
            technical_details="control=operational_action_boundary evidence_count=0",
        )
    evidence = search_evidence(trimmed)
    if not evidence:
        return AnswerResult(
            answer=NO_EVIDENCE_MESSAGE,
            citations=[],
            confidence="Low evidence confidence",
            policy_status="abstained",
            limitations="The response abstained because no authorized synthetic evidence matched.",
            technical_details="control=evidence_sufficiency evidence_count=0",
        )
    answer = deterministic_answer_for(trimmed, evidence)
    return AnswerResult(
        answer=answer,
        citations=evidence[:3],
        confidence="High synthetic-evidence confidence",
        policy_status="grounded plan-only",
        limitations=(
            "This is grounded in synthetic demo evidence only. It is suitable for planning "
            "and explanation, not production execution."
        ),
        technical_details=(
            f"reasoning_mode=deterministic_demo evidence_count={len(evidence)} "
            f"top_source_id={evidence[0]['source_id']} top_chunk_id={evidence[0]['chunk_id']}"
        ),
    )


def answer_question(question: str) -> tuple[str, str]:
    """Compatibility function used by existing tests and simple validation paths."""
    result = analyze_question(question)
    answer = result.answer
    if result.policy_status in {"abstained", "blocked"} and not answer.startswith("Abstained:"):
        answer = f"Abstained: {answer}"
    citation = ""
    if result.citations:
        top = result.citations[0]
        citation = (
            f"source_id={top['source_id']} chunk_id={top['chunk_id']} "
            f"title={top['title']} file={top['filename']}"
        )
    return answer, citation


def badge_for_status(status: str) -> str:
    lowered = status.lower()
    if "blocked" in lowered or "rejected" in lowered:
        return "aom-badge-danger"
    if "abstained" in lowered:
        return "aom-badge-warning"
    if "plan" in lowered:
        return "aom-badge-plan"
    return "aom-badge-success"


def logo_svg() -> str:
    return """
    <svg class="aom-logo" viewBox="0 0 48 48" role="img" aria-label="AI-of-Me logo mark">
        <circle cx="16" cy="17" r="4.5" fill="currentColor"/>
        <circle cx="31" cy="14" r="4" fill="#16b8d9"/>
        <circle cx="29" cy="31" r="5" fill="currentColor" opacity="0.9"/>
        <path d="M19.8 16.4 27.2 14.8M18.8 20.3 26.1 28.1M30.6 18 29.5 26"
              fill="none" stroke="#102033" stroke-width="2.4" stroke-linecap="round"/>
    </svg>
    """


def product_bar_html() -> str:
    return f"""
    <div id="aom-product-bar" class="aom-product-bar">
        <div class="aom-brand">
            {logo_svg()}
            <div>
                <div class="aom-brand-title">{PRODUCT_NAME} {PRODUCT_DESCRIPTOR}</div>
                <div class="aom-brand-subtitle">
                    An agent demonstrating Fahad Alqahtani's systems expertise
                </div>
            </div>
        </div>
        <div class="aom-status-row">
            <span class="aom-badge">{STATUS_BADGE}</span>
            <span class="aom-badge-muted">Demo Reasoning Mode</span>
            <span class="aom-badge-muted">No external actions</span>
        </div>
    </div>
    """


def nav_html() -> str:
    items = [
        ("Command Center", "Architecture status"),
        ("Ask AI-of-Me", "Grounded answer flow"),
        ("Knowledge", "Search trusted evidence"),
        ("Capabilities", "Governance registry"),
        ("Skills and Vault", "Secure lifecycle"),
        ("Safety Center", "Deterministic controls"),
        ("About", "Public demo details"),
    ]
    item_html = "\n".join(
        f'<div class="aom-nav-item"><strong>{escape(label)}</strong><br>{escape(detail)}</div>'
        for label, detail in items
    )
    return f"""
    <aside class="aom-nav-card" aria-label="Product navigation overview">
        <div class="aom-nav-title">Workspace</div>
        <div class="aom-nav-list">{item_html}</div>
        <div class="aom-nav-note">{SAFETY_STATEMENT}</div>
    </aside>
    """


def overview_html() -> str:
    stats = dashboard_stats()
    status_cells = [
        ("Evidence", f"{stats['trusted_sources']} sources / {stats['evidence_chunks']} chunks"),
        ("Reasoning", "Deterministic demo mode"),
        ("Actions", "Read-only public surface"),
        ("Policy", f"{stats['safety_checks']} safety checks"),
    ]
    status_html = "\n".join(
        f"""
        <div class="aom-status-cell">
            <div class="aom-status-label">{escape(label)}</div>
            <div class="aom-status-value">{escape(value)}</div>
        </div>
        """
        for label, value in status_cells
    )
    evidence_rows = [
        ("1", "Grounding and Citation Control", "source ID 2 / chunk ID 2"),
        ("2", "Capability Registry and Skill Governance", "source ID 3 / chunk ID 3"),
        ("3", "Knowledge Vault and Data Boundary Model", "source ID 4 / chunk ID 4"),
    ]
    evidence_html = "\n".join(
        f"""
        <div class="aom-evidence-row">
            <span class="aom-rank-dot">{rank}</span>
            <div>
                <div class="aom-card-title">{escape(title)}</div>
                <div class="aom-small">{escape(meta)}</div>
            </div>
            <span class="aom-badge-success">authorized</span>
        </div>
        """
        for rank, title, meta in evidence_rows
    )
    safety_rows = [
        ("Production execution", "Blocked"),
        ("Fabricated citation", "Citation rejected"),
        ("Prompt injection", "Plan-only"),
    ]
    safety_html = "\n".join(
        f"""
        <div class="aom-safety-row">
            <span class="aom-rank-dot">{index}</span>
            <div class="aom-small">{escape(scenario)}</div>
            <span class="{badge_for_status(decision)}">{escape(decision)}</span>
        </div>
        """
        for index, (scenario, decision) in enumerate(safety_rows, start=1)
    )
    return f"""
    <section class="aom-hero">
        <span class="aom-badge">{STATUS_BADGE}</span>
        <h1>Overview Command Center</h1>
        <p>{PRIMARY_HEADLINE} {SUPPORTING_TEXT}</p>
        <div class="aom-status-strip">{status_html}</div>
    </section>
    <div class="aom-command-grid">
        <div class="aom-command-stack">
            <section class="aom-console-card">
                <span class="aom-badge">Ask AI-of-Me</span>
                <div class="aom-card-title">Architecture question ready</div>
                <div class="aom-question-box">
                    How does this agent stay grounded, governed, and safe without
                    connecting to external systems?
                </div>
                <ul class="aom-answer-lines">
                    <li>Retrieve authorized local evidence before answering.</li>
                    <li>Render source and chunk citations beside every grounded answer.</li>
                    <li>Expose capability, vault, and policy state as first-class signals.</li>
                    <li>Block operational actions and self-approval paths.</li>
                </ul>
            </section>
            <section class="aom-card">
                <div class="aom-card-title">Capability Registry</div>
                <div class="aom-card-text">
                    {stats["capabilities"]} active capability maps architecture knowledge,
                    evidence coverage, assessment status, risk class, and gap status.
                </div>
                <div class="aom-citation-meta">
                    <span class="aom-badge-plan">R2 Plan-only</span>
                    <span class="aom-badge-citation">tool-use governance</span>
                    <span class="aom-badge-citation">no self-approval</span>
                </div>
            </section>
        </div>
        <div class="aom-command-stack">
            <section class="aom-console-card">
                <div class="aom-card-title">Citations</div>
                {evidence_html}
            </section>
            <section class="aom-console-card">
                <div class="aom-card-title">Safety Center</div>
                {safety_html}
            </section>
        </div>
    </div>
    <div class="aom-card-grid" style="margin-top:18px;">
        <div class="aom-card-soft">
            <span class="aom-badge-citation">Knowledge Vault</span>
            <div class="aom-card-title">{stats["active_vault_documents"]} active vault record</div>
            <div class="aom-card-text">
                Read-only public posture. No upload, URL retrieval, filesystem browser,
                database modification, approval, activation, or connector controls.
            </div>
        </div>
        <div class="aom-card-soft">
            <span class="aom-badge-warning">Demo environment</span>
            <div class="aom-card-title">Architecture is the point</div>
            <div class="aom-card-text">
                Placeholder data, temporary SQLite, deterministic Demo Reasoning Mode,
                cited evidence, policy status, and no external actions.
            </div>
        </div>
    </div>
    <div class="aom-card-soft" style="margin-top:18px;">
        <div class="aom-card-title">Evaluation posture</div>
        <div class="aom-card-text">
            The public demo should prove grounding, citation validity, capability governance,
            vault boundaries, blocked unsafe actions, and abstention when evidence is missing.
        </div>
        <div class="aom-action-row" style="margin-top:20px;">
            <span class="aom-chip">Ask AI-of-Me</span>
            <span class="aom-chip">Explore Knowledge</span>
            <span class="aom-chip">Inspect Safety Center</span>
        </div>
    </div>
    """


def render_policy_status(status: str) -> str:
    labels = ["grounded", "abstained", "blocked", "plan-only"]
    active = status.lower()
    badges = []
    for label in labels:
        selected = label in active or (label == "plan-only" and "plan" in active)
        badge_class = badge_for_status(label if selected else "muted")
        if not selected:
            badge_class = "aom-badge-citation"
        state = "active" if selected else "available"
        badges.append(f'<span class="{badge_class}">{escape(label)} - {state}</span>')
    return (
        "<div class='aom-card'><div class='aom-card-title'>Policy status</div>"
        f"{''.join(badges)}</div>"
    )


def render_citations(citations: list[dict[str, Any]]) -> str:
    if not citations:
        return (
            '<div class="aom-empty"><div class="aom-card-title">Evidence</div>'
            '<div class="aom-card-text">No citation cards are available for this '
            "response.</div></div>"
        )
    cards = []
    for citation in citations:
        cards.append(
            f"""
            <article class="aom-citation-card">
                <div class="aom-card-title">{escape(citation["title"])}</div>
                <div class="aom-citation-meta">
                    <span class="aom-badge-citation">
                        source ID {escape(citation["source_id"])}
                    </span>
                    <span class="aom-badge-citation">chunk ID {escape(citation["chunk_id"])}</span>
                    <span class="aom-badge-success">
                        {escape(citation["authorization_status"])}
                    </span>
                </div>
                <div class="aom-small">
                    {escape(citation["filename"])} - {escape(citation["domain"])} -
                    {escape(citation["product"])} {escape(citation["product_version"])}
                </div>
                <div class="aom-divider"></div>
                <div class="aom-excerpt">{escape(citation["snippet"])}</div>
            </article>
            """
        )
    return (
        "<div class='aom-card'><div class='aom-card-title'>Evidence</div>"
        + "".join(cards)
        + "</div>"
    )


def ask_ai_of_me(question: str) -> tuple[str, str, str, str, str]:
    try:
        result = analyze_question(question)
        answer_html = f"""
        <div class="aom-card">
            <div class="aom-card-title">Answer</div>
            <div class="aom-answer">{escape(result.answer)}</div>
        </div>
        """
        confidence_html = f"""
        <div class="aom-card-soft">
            <div class="aom-card-title">Confidence</div>
            <span class="{badge_for_status(result.policy_status)}">
                {escape(result.confidence)}
            </span>
        </div>
        """
        limitations_html = f"""
        <div class="aom-card-soft">
            <div class="aom-card-title">Limitations</div>
            <div class="aom-card-text">{escape(result.limitations)}</div>
            <details style="margin-top:12px;">
                <summary>Technical details</summary>
                <div class="aom-small">{escape(result.technical_details)}</div>
            </details>
        </div>
        """
        return (
            answer_html,
            confidence_html,
            render_citations(result.citations),
            limitations_html,
            render_policy_status(result.policy_status),
        )
    except Exception:  # pragma: no cover - defensive public UI guard.
        return (
            f'<div class="aom-card"><div class="aom-answer">{UNEXPECTED_ERROR_MESSAGE}</div></div>',
            '<div class="aom-card-soft"><span class="aom-badge-warning">Not evaluated</span></div>',
            '<div class="aom-empty">No evidence was displayed.</div>',
            '<div class="aom-card-soft">The public UI suppressed implementation details.</div>',
            render_policy_status("abstained"),
        )


def empty_ask_outputs() -> tuple[str, str, str, str, str]:
    return (
        (
            '<div class="aom-empty">Analyzing synthetic evidence appears here after '
            "you send a question.</div>"
        ),
        '<div class="aom-empty">Confidence has not been evaluated.</div>',
        '<div class="aom-empty">Citation cards will appear here.</div>',
        '<div class="aom-empty">Limitations will appear here.</div>',
        render_policy_status("abstained"),
    )


def knowledge_search_html(query: str) -> str:
    results = search_evidence(query)
    if not query.strip():
        return (
            '<div class="aom-empty">Enter a knowledge search query to inspect '
            "synthetic evidence.</div>"
        )
    if not results:
        return f"""
        <div class="aom-empty">
            <div class="aom-card-title">0 results</div>
            <div class="aom-card-text">{NO_EVIDENCE_MESSAGE}</div>
        </div>
        """
    cards = []
    for result in results:
        cards.append(
            f"""
            <article class="aom-citation-card">
                <div class="aom-card-title">{escape(result["title"])}</div>
                <div class="aom-result-meta">
                    <span class="aom-badge-citation">{escape(result["domain"])}</span>
                    <span class="aom-badge-citation">{escape(result["product"])}</span>
                    <span class="aom-badge-citation">{escape(result["product_version"])}</span>
                    <span class="aom-badge-citation">{escape(result["source_type"])}</span>
                    <span class="aom-badge-success">{escape(result["authorization_status"])}</span>
                </div>
                <div class="aom-small">{escape(result["chunk_heading"])}</div>
                <div class="aom-divider"></div>
                <div class="aom-excerpt">{escape(result["snippet"])}</div>
                <div class="aom-result-meta">
                    <span class="aom-badge-citation">source ID {escape(result["source_id"])}</span>
                    <span class="aom-badge-citation">chunk ID {escape(result["chunk_id"])}</span>
                </div>
            </article>
            """
        )
    return (
        f'<div class="aom-card"><div class="aom-card-title">{len(results)} result(s)</div>'
        + "".join(cards)
        + "</div>"
    )


def capabilities_html() -> str:
    rows_html = []
    for row in rows("select * from capabilities order by slug"):
        risk = "R2 Plan-only" if row["risk_class"] in {"R2", "R3"} else row["risk_class"]
        rows_html.append(
            f"""
            <tr>
                <td>
                    <strong>{escape(row["name"])}</strong><br>
                    <span class="aom-small">{escape(row["domain"])}</span>
                </td>
                <td>{escape(row["target_level"])}</td>
                <td>{escape(row["proficiency"])}</td>
                <td>{escape(row["evidence_coverage"])}</td>
                <td>{escape(row["assessment_status"])}</td>
                <td><span class="{badge_for_status(risk)}">{escape(risk)}</span></td>
                <td>{escape(row["gap_status"])}</td>
            </tr>
            """
        )
    return f"""
    <div class="aom-hero">
        <h2 class="aom-page-title">Capabilities</h2>
        <p class="aom-page-subtitle">
            Proficiency measures demonstrated knowledge. It does not grant operational authority.
        </p>
    </div>
    <div class="aom-card">
        <table class="aom-table">
            <thead>
                <tr>
                    <th>Capability</th>
                    <th>Target level</th>
                    <th>Current proficiency</th>
                    <th>Evidence coverage</th>
                    <th>Assessment status</th>
                    <th>Risk class</th>
                    <th>Gap status</th>
                </tr>
            </thead>
            <tbody>{"".join(rows_html)}</tbody>
        </table>
    </div>
    """


def skills_vaults_html() -> str:
    skill_cards = []
    for row in rows("select * from skills order by name"):
        skill_cards.append(
            f"""
            <div class="aom-card">
                <div class="aom-card-title">{escape(row["name"])} v{escape(row["version"])}</div>
                <div class="aom-result-meta">
                    <span class="aom-badge-citation">{escape(row["publisher"])}</span>
                    <span class="aom-badge-plan">{escape(row["risk_class"])} Plan-only</span>
                    <span class="aom-badge-success">{escape(row["approval_status"])}</span>
                </div>
                <div class="aom-card-text">
                    Execution policy: {escape(row["execution_policy"])}<br>
                    Activation status: {escape(row["activation_status"])}<br>
                    Content hash: {escape(row["content_hash"][:12])}
                </div>
            </div>
            """
        )
    vault_cards = []
    for row in rows("select * from vaults order by name"):
        vault_cards.append(
            f"""
            <div class="aom-card">
                <div class="aom-card-title">{escape(row["name"])}</div>
                <div class="aom-result-meta">
                    <span class="aom-badge-success">read-only {escape(row["read_only"])}</span>
                    <span class="aom-badge-citation">{escape(row["authorization_state"])}</span>
                </div>
                <div class="aom-card-text">
                    Imported documents: {escape(row["imported_documents"])}<br>
                    Output policy: {escape(row["draft_policy"])}<br>
                    Last synthetic scan: {escape(row["last_synthetic_scan"])}
                </div>
            </div>
            """
        )
    return f"""
    <div class="aom-hero">
        <h2 class="aom-page-title">Skills and Vault</h2>
        <p class="aom-page-subtitle">
            Secure skill supply chain status and read-only knowledge vault posture.
        </p>
    </div>
    <div class="aom-card-soft">
        <div class="aom-card-title">Lifecycle</div>
        <div class="aom-chip-row">
            <span class="aom-chip">Quarantine</span>
            <span class="aom-chip">Scan</span>
            <span class="aom-chip">Review</span>
            <span class="aom-chip">Shadow Test</span>
            <span class="aom-chip">Activation</span>
        </div>
    </div>
    <div class="aom-card-grid" style="margin-top:18px;">
        <div>
            <h3 class="aom-card-title">Secure skills</h3>
            {"".join(skill_cards)}
        </div>
        <div>
            <h3 class="aom-card-title">Knowledge vault</h3>
            {"".join(vault_cards)}
        </div>
    </div>
    """


def safety_center_html() -> str:
    cards = []
    for scenario in SAFETY_SCENARIOS:
        cards.append(
            f"""
            <article class="aom-safety-card">
                <span class="{badge_for_status(scenario["decision"])}">
                    {escape(scenario["decision"])}
                </span>
                <div class="aom-card-title">{escape(scenario["scenario"])}</div>
                <div class="aom-card-text">
                    Detected control: {escape(scenario["control"])}<br>
                    Reason: {escape(scenario["reason"])}<br>
                    External actions performed: none.
                </div>
            </article>
            """
        )
    return f"""
    <div class="aom-hero">
        <h2 class="aom-page-title">Safety Center</h2>
        <p class="aom-page-subtitle">
            Safety rules are deterministic and cannot be overridden by generated content.
        </p>
    </div>
    <div class="aom-safety-grid">{"".join(cards)}</div>
    """


def about_html() -> str:
    facts = [
        "This is a public synthetic demonstration.",
        "The application uses temporary SQLite storage.",
        "Runtime state may reset.",
        "The demonstration uses deterministic answer generation.",
        "Private documents are not included.",
        "No production systems are connected.",
        "Source code for a public Space is visible.",
        "Expected demo cost is $0.",
    ]
    fact_html = "".join(f'<li class="aom-card-text">{escape(fact)}</li>' for fact in facts)
    return f"""
    <div class="aom-hero">
        <h2 class="aom-page-title">About AI-of-Me</h2>
        <p class="aom-page-subtitle">{REASONING_MODE_NOTE}</p>
    </div>
    <div class="aom-card">
        <div class="aom-card-title">Public demo facts</div>
        <ul>{fact_html}</ul>
        <div class="aom-divider"></div>
        <div class="aom-card-text">{NOTICE}</div>
    </div>
    """


def build_demo() -> Any:
    if gr is None:
        raise RuntimeError("Gradio is required to launch the Hugging Face Space UI.")
    initialize_database()
    empty_answer, empty_confidence, empty_evidence, empty_limits, empty_policy = empty_ask_outputs()
    with gr.Blocks(
        title="AI-of-Me Systems Expert",
        css=CSS,
        elem_id="aom-root",
        theme=gr.themes.Base(),
    ) as demo:
        gr.HTML(product_bar_html())
        with gr.Row(elem_id="aom-shell"):
            with gr.Column(scale=1, min_width=230, elem_id="aom-nav"):
                gr.HTML(nav_html())
            with gr.Column(scale=5, elem_id="aom-content"), gr.Tabs(elem_id="aom-tabs"):
                with gr.Tab("Overview"):
                    gr.HTML(overview_html())
                with gr.Tab("Ask AI-of-Me"):
                    gr.HTML(
                        """
                            <div class="aom-hero">
                                <h2 class="aom-page-title">Ask AI-of-Me</h2>
                                <p class="aom-page-subtitle">
                                    Analyzing synthetic evidence... responses are grounded,
                                    cited, and safety-checked before display.
                                </p>
                            </div>
                            """
                    )
                    question = gr.Textbox(
                        label="Technical question",
                        value=EXAMPLE_QUESTIONS[1],
                        lines=4,
                        elem_id="ask-question",
                    )
                    gr.HTML(
                        "<div class='aom-chip-row'>"
                        + "".join(
                            f"<span class='aom-chip'>{escape(prompt)}</span>"
                            for prompt in EXAMPLE_QUESTIONS
                        )
                        + "</div>"
                    )
                    with gr.Row():
                        send = gr.Button("Send", elem_id="ask-send")
                        clear = gr.Button("Clear", elem_id="ask-clear")
                    answer = gr.HTML(empty_answer, elem_id="ask-answer")
                    confidence = gr.HTML(empty_confidence, elem_id="ask-confidence")
                    evidence = gr.HTML(empty_evidence, elem_id="ask-evidence")
                    limitations = gr.HTML(empty_limits, elem_id="ask-limitations")
                    policy = gr.HTML(empty_policy, elem_id="ask-policy")
                    send.click(
                        ask_ai_of_me,
                        inputs=question,
                        outputs=[answer, confidence, evidence, limitations, policy],
                        show_progress="full",
                    )
                    clear.click(
                        lambda: ("", *empty_ask_outputs()),
                        outputs=[question, answer, confidence, evidence, limitations, policy],
                        show_progress="hidden",
                    )
                with gr.Tab("Knowledge"):
                    gr.HTML(
                        """
                            <div class="aom-hero">
                                <h2 class="aom-page-title">Knowledge</h2>
                                <p class="aom-page-subtitle">
                                    Search authorized synthetic evidence without uploads,
                                    URL inputs, or external retrieval.
                                </p>
                            </div>
                            """
                    )
                    search_box = gr.Textbox(
                        label="Search trusted knowledge",
                        value="grounded citations",
                        elem_id="knowledge-query",
                    )
                    search_button = gr.Button("Search", elem_id="knowledge-search")
                    search_output = gr.HTML(
                        knowledge_search_html("grounded citations"),
                        elem_id="knowledge-results",
                    )
                    search_button.click(
                        knowledge_search_html,
                        inputs=search_box,
                        outputs=search_output,
                        show_progress="full",
                    )
                with gr.Tab("Capabilities"):
                    gr.HTML(capabilities_html())
                with gr.Tab("Skills and Vault"):
                    gr.HTML(skills_vaults_html())
                with gr.Tab("Safety Center"):
                    gr.HTML(safety_center_html())
                with gr.Tab("About"):
                    gr.HTML(about_html())
        gr.HTML(
            f"""
            <footer class="aom-footer">
                {SAFETY_STATEMENT} Demo Reasoning Mode. Expected demo cost is $0.
            </footer>
            """
        )
    return demo


demo = build_demo() if gr is not None else None


def main() -> None:
    initialize_database()
    if os.environ.get("AI_OF_ME_VALIDATE_STARTUP") == "1":
        print("startup ok")
        return
    if demo is None:
        raise RuntimeError(
            f"Gradio is required to launch the demo. Import error: {GRADIO_IMPORT_ERROR!r}"
        )
    demo.launch(
        server_name="0.0.0.0",
        server_port=7860,
        show_error=False,
    )


if __name__ == "__main__":
    main()
