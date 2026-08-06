"""
Healthcare PDF-Grounding Benchmark — saved-run viewer
-----------------------------------------------------
Gradio Space for browsing cached benchmark runs (no live model calls):

  LEFT  : a nav switching between task setup, the grounding document (rendered to
          page images), and the sub-question reference answers
  RIGHT : a selected saved run -- its Reasoning box, Answer box, and the
          per-criterion rubric evaluation

Runs are produced offline (see np_pilot_model_eval.ipynb) and dropped into
runs/. The app only reads tasks.json, the referenced PDFs, and runs/*.json.

Deploy: drop this in a HF Space (sdk: gradio), add requirements.txt, and provide
tasks.json, the referenced PDFs, and the runs/ folder.
"""

import os
import glob
import html
import json
import time
import tempfile

import fitz  # PyMuPDF -- renders PDF pages to images for display
import gradio as gr
# Google Analytics 4 tracking (injected into page <head>)
GA_HEAD = """<script async src="https://www.googletagmanager.com/gtag/js?id=G-W0PWKTFD1G"></script><script>window.dataLayer = window.dataLayer || [];function gtag(){dataLayer.push(arguments);}gtag('js', new Date());gtag('config', 'G-W0PWKTFD1G');</script>"""



# --- Task bank --------------------------------------------------------------
# tasks.json: {
#   "<task_id>": {
#     "occupation": str, "aspect": str, "doc_pid": str, "doc_title": str,
#     "pdf_path": str,            # grounding document the model must read
#     "prompt": str,             # full task prompt (already embeds the sub-questions)
#     "case_setup": str,         # the clinical scenario (prefix of the prompt)
#     "sub_questions": [          # reference material — replaces the old flat rubric
#       {"q_no": int, "question": str, "reference_answer": str,
#        "task_types": [str], "anchors": [str]},  # anchors = grounding premises
#       ...
#     ]
#   }, ...
# }
# Swap this for a Hugging Face Dataset load when you outgrow a local file.
with open("tasks.json") as f:
    TASKS = json.load(f)

# Friendly dropdown: (label, value) so the menu reads as titles, not opaque IDs.
TASK_CHOICES = [
    (f"{tid} · {t.get('doc_title', '')}", tid)
    for tid, t in TASKS.items()
]


# --- PDF rendering ----------------------------------------------------------
# We render each PDF page to a PNG and show them in a gr.Gallery, instead of
# embedding the PDF itself. Two component approaches failed on HF Spaces:
# `gradio_pdf` wouldn't mount under Gradio 6, and a raw <iframe> rendered blank
# (HF's CSP/sandbox blocks nested PDF frames). Page images flow through Gradio's
# native image pipeline, which works regardless of CSP. Rendered pages are
# cached per document so a task is only rasterized once.
_RENDER_DIR = os.path.join(tempfile.gettempdir(), "pdf_pages")
_RENDER_CACHE = {}  # abspath -> [(png_path, "Page N"), ...]
os.makedirs(_RENDER_DIR, exist_ok=True)


def render_pdf_pages(path: str, dpi: int = 150):
    """Rasterize every page of the PDF to a PNG; return (path, caption) tuples."""
    key = os.path.abspath(path)
    if key in _RENDER_CACHE:
        return _RENDER_CACHE[key]
    os.makedirs(_RENDER_DIR, exist_ok=True)
    stem = os.path.splitext(os.path.basename(path))[0]
    mat = fitz.Matrix(dpi / 72, dpi / 72)
    pages = []
    with fitz.open(path) as doc:
        for i in range(doc.page_count):
            fp = os.path.join(_RENDER_DIR, f"{stem}_p{i + 1}.png")
            if not os.path.exists(fp):
                doc.load_page(i).get_pixmap(matrix=mat).save(fp)
            pages.append((fp, f"Page {i + 1}"))
    _RENDER_CACHE[key] = pages
    return pages


def _context_md(t):
    """Header summarizing what this task is and which document grounds it."""
    return (
        f"### {t.get('doc_title', '')}\n\n"
        f"**Persona:** {t.get('persona', '—')}  \n"
        f"**Occupation:** {t.get('occupation', '—')}  \n"
        f"**Aspect:** {t.get('aspect', '—')}  \n"
        f"**Source document:** `{t.get('doc_pid', '—')}`"
    )


def _reference_md(t):
    """Render each sub-question paired with its reference answer.

    This is the benchmark's reference material (shown for inspection, not auto-scored).
    """
    subs = t.get("sub_questions", [])
    if not subs:
        return "### Reference\n\n_No sub-questions for this task._"
    parts = [f"_{len(subs)} sub-questions · shown for inspection, not auto-scored._\n"]
    for sq in subs:
        parts.append(f"**Q{sq.get('q_no')}.** {sq.get('question', '')}\n")
        parts.append(f"**Reference answer.** {sq.get('reference_answer', '')}\n")
        parts.append("\n---\n")
    return "\n".join(parts)


def load_task(task_id):
    """Populate the left pane, clear the right pane, and fill the per-task
    leaderboard + per-model failure tabs when a task is picked.

    Outputs: context, setup, reference, pdf pages, reasoning box, answer box,
    saved-runs picker, leaderboard, per-model failure markdowns, report reset.
    """
    lb = task_leaderboard_md(task_id)
    fails = [task_failure_md(task_id, m) for m in MODEL_LIST]
    # Reset the detailed-report header + body (a single CSS-only tabbed block).
    report_reset = [gr.update(value="<em>Load a saved run to see its detailed "
                              "rubric report.</em>"),
                    gr.update(value="")]
    if not task_id:
        return ([gr.update(), gr.update(), gr.update(), None, [], [],
                 gr.update(choices=[], value=None), lb] + fails + report_reset)
    t = TASKS[task_id]
    setup_md = t.get("case_setup") or t["prompt"]  # scenario only (display)
    return ([_context_md(t), setup_md, _reference_md(t),
             render_pdf_pages(t["pdf_path"]), [], [],
             gr.update(choices=list_saved_runs(task_id), value=None), lb]
            + fails + report_reset)


# Reasoning and answer live in two SEPARATE chat boxes (separate components), so
# they never share a bubble. The reasoning box shows the latest turn's thinking.
NO_REASONING = "_Reasoning unavailable for this model._"


def _reasoning_box(reasoning):
    """One assistant bubble with the reasoning text, or an 'unavailable' note."""
    text = (reasoning or "").strip() or NO_REASONING
    return [{"role": "assistant", "content": text}]


# Most sub-questions across the task bank; fixes how many evaluation tabs to build.
N_MAX = max((len(t["sub_questions"]) for t in TASKS.values()), default=8)


def _load_all_runs():
    """Load every cached run JSON in RUNS_DIR (used for the leaderboard)."""
    runs = []
    for fp in sorted(glob.glob(os.path.join(RUNS_DIR, "*.json"))):
        try:
            runs.append(json.load(open(fp)))
        except Exception:  # noqa: BLE001 -- skip unreadable files
            continue
    return runs


def _short_model(m):
    return (m or "?").split("/")[-1]


def _task_runs(task_id):
    """All cached runs for one task, newest first."""
    runs = [r for r in _load_all_runs() if r.get("task_id") == task_id]
    return sorted(runs, key=lambda r: r.get("saved_at", ""), reverse=True)


_DOT_OK, _DOT_BAD = "#22c55e", "#ef4444"
_COL_PARTIAL, _COL_WRONG = "#f59e0b", "#ef4444"   # amber = partial, red = incorrect
_MEDAL = {1: "🥇", 2: "🥈", 3: "🥉"}


def _model_accent(model):
    """A stable brand-ish accent colour per model family."""
    s = _short_model(model).lower()
    if any(k in s for k in ("claude", "opus", "sonnet", "haiku")):
        return "#e8833a"   # orange
    if any(k in s for k in ("gemini", "google")):
        return "#4f8cff"   # blue
    if any(k in s for k in ("gpt", "openai")):
        return "#22c55e"   # green
    return "#8b8b8b"


def _stat_box(big, label):
    """shadcn-style stat: big number + small uppercase muted label."""
    return (
        '<div style="flex:1;min-width:66px;text-align:center;'
        'border:1px solid var(--border-color-primary);border-radius:10px;padding:8px 6px;">'
        f'<div style="font-size:1.22rem;font-weight:700;line-height:1.1;">{big}</div>'
        '<div style="font-size:0.6rem;letter-spacing:0.07em;text-transform:uppercase;'
        f'color:var(--body-text-color-subdued);margin-top:3px;">{label}</div></div>'
    )


def task_leaderboard_md(task_id):
    """Per-task model ranking, rendered as accent cards with stat boxes (HTML)."""
    if not task_id:
        return "<em>Select a task to see how the models compare on it.</em>"
    runs = _task_runs(task_id)
    if not runs:
        return "<em>No cached runs for this task yet.</em>"

    rows, seen = [], set()
    for r in runs:                                   # latest run per model
        m = r.get("model", "?")
        if m in seen:
            continue
        seen.add(m)
        st, ev = r.get("stats", {}), r.get("evaluation", [])
        nq = st.get("n_questions", len(ev)) or 1
        rows.append({
            "m": m, "st": st, "ev": ev, "nq": nq,
            "cp": 100 * st.get("n_correct", 0) / nq,
            "rp": 100 * st.get("tot_pass", 0) / st["tot_crit"] if st.get("tot_crit") else 0,
            "partial": sum(1 for e in ev if e.get("correct")
                           and e.get("n_pass", 0) < e.get("n_total", 0)),
            "wrong": sum(1 for e in ev if not e.get("correct")),
        })
    # Rank by sub-question correct rate, then rubric pass rate as the tiebreaker
    # (so among equally-correct models, the one passing more criteria ranks higher).
    rows.sort(key=lambda d: (d["cp"], d["rp"]), reverse=True)

    cards = []
    for rank, d in enumerate(rows, 1):
        acc, st = _model_accent(d["m"]), d["st"]
        dots = "".join(
            f'<span style="display:inline-block;width:9px;height:9px;border-radius:50%;'
            f'margin:0 2px;background:{_DOT_OK if e.get("correct") else _DOT_BAD};"></span>'
            for e in d["ev"])
        boxes = (
            _stat_box(f'{d["cp"]:.0f}%', f'Correct {st.get("n_correct", 0)}/{d["nq"]}')
            + _stat_box(f'{d["rp"]:.0f}%', f'Rubric {st.get("tot_pass", 0)}/{st.get("tot_crit", 0)}')
            + _stat_box(str(d["partial"]), "Partial")
            + _stat_box(str(d["wrong"]), "Wrong")
        )
        cards.append(
            '<div style="display:flex;align-items:center;gap:14px;flex-wrap:wrap;'
            'border:1px solid var(--border-color-primary);'
            f'border-left:4px solid {acc};border-radius:14px;padding:12px 14px;'
            'background:var(--block-background-fill);">'
            f'<div style="min-width:150px;font-weight:700;color:{acc};font-size:1.02rem;">'
            f'{_MEDAL.get(rank, rank)} {html.escape(_short_model(d["m"]))}</div>'
            f'<div style="display:flex;gap:10px;flex:1;min-width:270px;">{boxes}</div>'
            f'<div style="white-space:nowrap;">{dots}</div></div>')
    return '<div style="display:flex;flex-direction:column;gap:10px;">' + "".join(cards) + "</div>"


def task_failure_md(task_id, model):
    """For one (task, model): the sub-questions missed, as coloured boxes (HTML).

    Amber left accent = partial (correct headline, missed criteria); red = incorrect.
    """
    if not task_id:
        return "<em>Select a task.</em>"
    runs = [r for r in _task_runs(task_id) if r.get("model") == model]
    if not runs:
        return f"<em>No cached run for <b>{html.escape(_short_model(model))}</b> on this task.</em>"
    cards = []
    for e in runs[0].get("evaluation", []):
        ok = e.get("correct")
        npass, ntot = e.get("n_pass", 0), e.get("n_total", 0)
        if ok and npass == ntot:                      # fully correct -> not a failure
            continue
        col = _COL_WRONG if not ok else _COL_PARTIAL
        label = "Incorrect" if not ok else "Partial"
        note = (f'<div style="color:var(--body-text-color-subdued);font-style:italic;margin:4px 0;">'
                f'{html.escape(e["note"])}</div>' if e.get("note") else "")
        failed = "".join(
            f'<li style="margin:2px 0;">❌ {html.escape(c)}</li>'
            for i, c in enumerate(e.get("rubric", []))
            if not (i < len(e.get("passed", [])) and e["passed"][i]))
        cards.append(
            '<div style="border:1px solid var(--border-color-primary);'
            f'border-left:4px solid {col};border-radius:12px;padding:10px 12px;margin-bottom:10px;'
            'background:var(--block-background-fill);">'
            f'<div style="font-weight:700;">Q{e.get("q_no")} — '
            f'<span style="color:{col};">{label}</span> '
            '<span style="color:var(--body-text-color-subdued);font-weight:400;">· '
            f'{npass}/{ntot} criteria</span></div>'
            f'{note}<ul style="margin:6px 0 0;padding-left:18px;">{failed}</ul></div>')
    if not cards:
        return (f'<div style="color:{_DOT_OK};font-weight:600;padding:6px 2px;">'
                f'{html.escape(_short_model(model))} answered every sub-question fully correctly.</div>')
    return "".join(cards)


def _report_head_html(rec):
    """Loaded-run summary: model + grader, and correct / rubric-pass stat boxes."""
    st = rec.get("stats", {})
    nq = st.get("n_questions", 0)
    pq = round(100 * st.get("n_correct", 0) / nq) if nq else 0
    pc = round(100 * st.get("tot_pass", 0) / st["tot_crit"]) if st.get("tot_crit") else 0
    acc = _model_accent(rec.get("model", ""))
    stats = (
        _stat_box(f'{st.get("n_correct", 0)}/{nq}', f'Correct · {pq}%')
        + _stat_box(f'{st.get("tot_pass", 0)}/{st.get("tot_crit", 0)}', f'Rubric passed · {pc}%')
    )
    return (
        '<div style="border:1px solid var(--border-color-primary);'
        f'border-left:4px solid {acc};border-radius:12px;padding:10px 12px;margin-bottom:10px;'
        'background:var(--block-background-fill);">'
        '<div style="color:var(--body-text-color-subdued);font-size:0.85rem;">'
        f'Model <b style="color:{acc};">{html.escape(_short_model(rec.get("model", "?")))}</b>'
        f' &nbsp;·&nbsp; Grader <b>{html.escape(_short_model(rec.get("judge_model", "?")))}</b></div>'
        f'<div style="display:flex;gap:10px;margin-top:8px;">{stats}</div></div>'
    )


def _report_q_html(e):
    """One sub-question's detail card: number, pass/fail (coloured), rubric rate."""
    ok = e.get("correct")
    col = _DOT_OK if ok else _DOT_BAD
    npass, ntot = e.get("n_pass", 0), e.get("n_total", 0)
    pct = round(100 * npass / ntot) if ntot else 0
    rubric, passed = e.get("rubric", []), e.get("passed", [])
    checks = "".join(
        f'<li style="margin:2px 0;">{"✅" if (i < len(passed) and passed[i]) else "❌"} '
        f'{html.escape(c)}</li>' for i, c in enumerate(rubric))
    q = (f'<div style="margin:4px 0 6px;">{html.escape(e["question"])}</div>'
         if e.get("question") else "")
    note = (f'<div style="color:var(--body-text-color-subdued);font-style:italic;margin:4px 0;">'
            f'{html.escape(e["note"])}</div>' if e.get("note") else "")
    return (
        '<div style="border:1px solid var(--border-color-primary);'
        f'border-left:4px solid {col};border-radius:12px;padding:10px 12px;'
        'background:var(--block-background-fill);">'
        f'<div style="font-weight:700;font-size:1.05rem;">Q{e.get("q_no")} — '
        f'<span style="color:{col};">{"CORRECT" if ok else "INCORRECT"}</span></div>'
        '<div style="color:var(--body-text-color-subdued);margin-top:2px;">'
        f'Rubric pass rate: <b>{npass}/{ntot} ({pct}%)</b></div>'
        f'{q}{note}<ul style="margin:8px 0 0;padding-left:18px;">{checks}</ul></div>'
    )


def _report_body_html(rec):
    """Detailed report as CSS-only tabs (no Gradio tab component, so nothing is
    clipped to one row or collapsed into an overflow dropdown). Each sub-question
    is a hidden radio + a stacked label (Q# / status / rubric rate); the matching
    :checked rule reveals its detail panel. All tabs are always visible."""
    ev = rec.get("evaluation", [])
    if not ev:
        return "<em>No sub-question evaluations in this run.</em>"
    radios, tabs, panels = [], [], []
    for i, e in enumerate(ev):
        chk = " checked" if i == 0 else ""
        radios.append(
            f'<input type="radio" class="rpt-radio" name="rptsel" id="rpt-{i}"{chk}>')
        status = "Correct" if e.get("correct") else "Incorrect"
        col = _DOT_OK if e.get("correct") else _DOT_BAD
        npass, ntot = e.get("n_pass", 0), e.get("n_total", 0)
        pct = round(100 * npass / ntot) if ntot else 0
        tabs.append(
            f'<label for="rpt-{i}" class="rpt-tab">'
            f'<span class="rpt-q">Q{e.get("q_no")}</span>'
            f'<span class="rpt-status" style="color:{col};">{status}</span>'
            f'<span class="rpt-rate">{npass}/{ntot} ({pct}%)</span></label>')
        panels.append(f'<div class="rpt-panel rpt-panel-{i}">{_report_q_html(e)}</div>')
    return (f'<div class="rpt">{"".join(radios)}'
            f'<div class="rpt-strip">{"".join(tabs)}</div>'
            f'<div class="rpt-panels">{"".join(panels)}</div></div>')


# --- Saved runs ------------------------------------------------------------
# Runs are produced offline (see np_pilot_model_eval.ipynb) and live in runs/.
# The app only READS them. Prefer an existing runs/ under an explicit RUNS_DIR
# override or HF Persistent Storage (/data), else the committed runs/ next to
# this file.
def _runs_dir():
    for base in (os.environ.get("RUNS_DIR"), "/data",
                 os.path.dirname(os.path.abspath(__file__))):
        if base and os.path.isdir(os.path.join(base, "runs")):
            return os.path.join(base, "runs")
    d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "runs")
    os.makedirs(d, exist_ok=True)
    return d


RUNS_DIR = _runs_dir()

# Distinct models across all cached runs -> one fixed failure-mode tab per model.
MODEL_LIST = sorted({r.get("model", "?") for r in _load_all_runs()}) or ["(no runs)"]


def list_saved_runs(task_id=None):
    """Dropdown choices [(label, filename), ...], newest first.

    When task_id is given, only that task's runs are listed -- the picker stays
    paired with the selected task so the left/right panes never disagree.
    """
    choices = []
    for fp in sorted(glob.glob(os.path.join(RUNS_DIR, "*.json")), reverse=True):
        try:
            rec = json.load(open(fp))
        except Exception:  # noqa: BLE001 -- skip unreadable files
            continue
        if task_id and rec.get("task_id") != task_id:
            continue
        # Task is implied by the selection, so the label only needs model + time.
        label = (f"{rec.get('model', '?')} · {rec.get('saved_at', '')}" if task_id
                 else f"{rec.get('task_id', '?')} · {rec.get('model', '?')} · "
                      f"{rec.get('saved_at', '')}")
        choices.append((label, os.path.basename(fp)))
    return choices


def load_saved_run(fname):
    """Replay a cached run the way it was actually produced: first the reasoning,
    then the answer, then the graded detailed report — each after its own wait.

    Outputs: reasoning_cb, answer_cb, report_head, report_body.
    A generator so each stage streams in, with cancellable no-op chunks between
    stages so the Stop button can interrupt the load at any point.
    """
    n_out = 4
    if not fname:
        yield [gr.update()] * n_out
        return
    try:
        rec = json.load(open(os.path.join(RUNS_DIR, fname)))
    except Exception as e:  # noqa: BLE001
        yield [_reasoning_box(""), [], gr.update(value=f"<em>Could not load: {e}</em>"),
               gr.update(value="")]
        return

    reasoning_box = _reasoning_box(rec.get("reasoning", ""))
    answer_box = [{"role": "assistant", "content": rec.get("answer") or "_(no answer)_"}]
    head = _report_head_html(rec)
    body = _report_body_html(rec)

    def _wait(seconds=1.5, step=0.3):
        """Sleep in small chunks, yielding no-ops so Stop can cancel mid-wait."""
        elapsed = 0.0
        while elapsed < seconds:
            time.sleep(step)
            elapsed += step
            yield [gr.update()] * n_out

    _WAITING = "<em>Waiting for the model…</em>"

    # Stage 1 — the model is "thinking": show a reasoning placeholder, nothing else.
    yield [_reasoning_box("_Thinking…_"), [], gr.update(value=_WAITING),
           gr.update(value="")]
    yield from _wait()

    # Stage 2 — reasoning is ready; the answer is now being written.
    yield [reasoning_box, [{"role": "assistant", "content": "_Writing the answer…_"}],
           gr.update(value=_WAITING), gr.update(value="")]
    yield from _wait()

    # Stage 3 — answer is ready; the rubric grading now runs.
    yield [reasoning_box, answer_box,
           gr.update(value="<em>Grading against the rubric…</em>"), gr.update(value="")]
    yield from _wait()

    # Stage 4 — the graded detailed report is ready.
    yield [reasoning_box, answer_box, gr.update(value=head), gr.update(value=body)]


# Standard, formal UI font: the platform's native professional sans-serif
# (system-ui resolves to San Francisco / Segoe UI / Roboto). No web-font fetch,
# so it renders cleanly and consistently everywhere.
THEME = gr.themes.Soft(
    font=["system-ui", "-apple-system", "Segoe UI", "Roboto",
          "Helvetica Neue", "Arial", "sans-serif"],
    font_mono=["ui-monospace", "SFMono-Regular", "Menlo", "Consolas", "monospace"],
)

# A top nav bar switches which section is shown; the content area below gets the
# full width and scrolls if a section is taller than the fixed viewport.
CSS = """
/* Fixed (not max-) height keeps the content viewport constant across sections,
   so the layout never reflows: short sections leave whitespace, tall ones (the
   document) scroll inside. */
.section-pane {
  height: 74vh; min-height: 74vh; max-height: 74vh;
  overflow-y: auto; padding-right: 10px;
}
/* Full-screen overlay for reading the reasoning/answer (mirrors the document's
   full-screen view). Toggled visible by the Maximize buttons. */
#reader-overlay {
  position: fixed; inset: 0; z-index: 1000;
  background: var(--body-background-fill);
  padding: 12px 28px 28px; overflow-y: auto;
}
#reader-overlay .reader-head {
  position: sticky; top: 0; z-index: 1;
  background: var(--body-background-fill); padding-top: 8px;
}
/* The full-screen chat fills the viewport so the bubbles get room to breathe. */
#reader-overlay .reader-chat { height: 82vh !important; }
/* Smaller font in the reasoning/answer chats so more content fits. */
.compact-chat p, .compact-chat li, .compact-chat td, .compact-chat code {
  font-size: 0.85rem; line-height: 1.45;
}
/* Long reports scroll instead of stretching the page. */
.perf-scroll { max-height: 46vh; overflow-y: auto; padding-right: 8px; }
.fail-tabs { margin-top: 4px; }
/* Underlined active tab (shadcn-style) for the perf/failure tab bars. */
.perf-tabs .tab-nav button.selected,
.fail-tabs .tab-nav button.selected {
  border-bottom: 2px solid var(--body-text-color) !important;
  font-weight: 600;
}
/* Detailed report = CSS-only tabs. Hidden radios drive which panel shows, so
   there is no fixed-height clipping or overflow dropdown. Labels stack the
   three items vertically and the strip wraps, so every sub-question is visible. */
.rpt .rpt-radio { position: absolute; opacity: 0; width: 0; height: 0; pointer-events: none; }
.rpt-strip { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 12px; }
.rpt-tab {
  display: flex; flex-direction: column; align-items: center; gap: 1px;
  cursor: pointer; text-align: center; line-height: 1.3;
  padding: 7px 12px; min-width: 78px; border-radius: 10px;
  border: 1px solid var(--border-color-primary);
  background: var(--block-background-fill);
  color: var(--body-text-color-subdued); user-select: none;
  transition: border-color .15s ease;
}
.rpt-tab:hover { border-color: var(--body-text-color-subdued); }
.rpt-tab .rpt-q { font-weight: 700; font-size: 0.95rem; color: var(--body-text-color); }
.rpt-tab .rpt-status { font-weight: 600; font-size: 0.82rem; }
.rpt-tab .rpt-rate { font-size: 0.8rem; }
.rpt-panel { display: none; }
"""

# One pair of rules per possible sub-question index: highlight the checked tab and
# reveal its panel. Generated so it always covers up to N_MAX sub-questions.
CSS += "".join(
    f'#rpt-{i}:checked ~ .rpt-strip label[for="rpt-{i}"]'
    '{border-color:var(--body-text-color);color:var(--body-text-color);'
    'box-shadow:inset 0 -2px 0 var(--body-text-color);}'
    f'#rpt-{i}:checked ~ .rpt-panels .rpt-panel-{i}{{display:block;}}'
    for i in range(N_MAX)
)

# Vertical-nav state: clicking a nav button shows that section, hides the others,
# and highlights the active button.
_SECTIONS = ["setup", "doc", "ref"]


def _nav(which, task_id):
    """Show one section, highlight its button, and (re)set the markdown content.

    Recomputing the shown section's text here -- rather than relying on the value
    load_task set while the section was hidden -- avoids a Gradio quirk where a
    Markdown updated while hidden doesn't render until toggled again (the
    "Sub-Questions & Reference didn't show on first click" bug). It also makes the
    content available even if load_task is still rendering the PDF.
    """
    secs = [gr.update(visible=(s == which)) for s in _SECTIONS]
    btns = [gr.update(variant=("primary" if s == which else "secondary"))
            for s in _SECTIONS]
    t = TASKS.get(task_id) if task_id else None
    setup_v = (t.get("case_setup") or t["prompt"]) if t else "_Select a task._"
    ref_v = _reference_md(t) if t else "_Select a task._"
    # Re-set the document gallery only when showing it (pages are cached, so this
    # is cheap) so it renders on first click -- same hidden-render quirk as the
    # markdown. Leave it untouched otherwise to avoid needless image reloads.
    doc_u = (gr.update(value=render_pdf_pages(t["pdf_path"]))
             if which == "doc" and t else gr.update())
    return secs + btns + [gr.update(value=setup_v), gr.update(value=ref_v), doc_u]


def maximize(messages, title):
    """Open the full-screen reader, copying the box's chat messages verbatim.

    We pass the same message list into a full-size Chatbot so the bubbles keep
    their formatting -- no flattening to plain text.
    """
    return (gr.update(value=f"#### {title} — full screen"),
            messages or [],
            gr.update(visible=True))


def _page(which):
    """Switch the top-level section: the 'approach' explainer vs. the 'demo' page."""
    return [
        gr.update(visible=(which == "approach")),
        gr.update(visible=(which == "demo")),
        gr.update(variant=("primary" if which == "approach" else "secondary")),
        gr.update(variant=("primary" if which == "demo" else "secondary")),
    ]

with gr.Blocks(head=GA_HEAD, title="Healthcare PDF-Grounding Benchmark Viewer") as demo:
    gr.Markdown("# Healthcare PDF-Grounding Benchmark Viewer")
    # Stable header: what the benchmark is (always shown above the sections).
    gr.Markdown(
        r"""
        ## What this benchmark is
        A persona-based, **document-grounded** question-answering benchmark for
        evaluating frontier LLMs on real healthcare document work. It doesn't test
        whether a model *knows* clinical facts — it tests whether a model can do the
        document work of a specific healthcare professional: reading a supplied
        clinical document and answering strictly from it.
        It extends the GDP.pdf paradigm — faithful reasoning over
        authentic professional PDFs — into healthcare, with its own construct:
        personas mapped to real occupations, span-grounded sub-questions, and
        rubric-based grading.
        """
    )

    # --- Two switchable sections: read the approach, or run the benchmark ------
    with gr.Row():
        page_approach_btn = gr.Button("The Gap & Our Approach",
                                      variant="primary", scale=1)
        page_demo_btn = gr.Button("Explore Task Samples", variant="secondary", scale=1)

    # Section 1 -- the gap & our approach (placeholder content; more to come).
    # Default landing view.
    with gr.Column(visible=True) as page_approach:
        gr.Markdown(
            r"""
        <span style="font-size:1.15em"><strong>Domain</strong></span><br>
        Healthcare document work, grounded in authentic clinical and public-health documents from sources such as CDC, TCGA-Reports, MTSamples, and MIMIC-IV, with provenance, and access level tracked per document. The task samples currently shown here are grounded in CDC documents.

        <span style="font-size:1.15em"><strong>Taxonomies</strong></span><br>
        The benchmark is organized around two taxonomies: a persona taxonomy that defines *who* does the work, and a task-type taxonomy that defines *what* cognitive operation each item tests.

        <span style="font-size:1.15em"><strong>Persona taxonomy</strong></span><br>
        Thirteen healthcare personas cover the field's document-handling roles — from frontline clinicians and diagnostic interpreters to coders, payer reviewers, public health professionals, and patients. Each persona is mapped to real O\*NET occupations, so tasks reflect what practitioners actually consult on the job rather than editorial guesswork. The persona is the primary axis of variation: the same source document can yield a protocol-extraction item for a nurse and a compliance-threshold item for an administrator.

        <span style="font-size:1.15em"><strong>Task-type taxonomy</strong></span><br>
        Nineteen capability codes classify the cognitive operation each item tests, spanning four tiers:

        - **Foundational** — value extraction, faithful grounding, layout navigation
        - **Structural** — table parsing, conditional flow, chart reading
        - **Advanced** — cross-document reconciliation, temporal reasoning, absence-aware abstention, synthesis
        - **Healthcare-specific** — clinical coding, payer-criteria matching, medication reconciliation, care transitions, safety guardrails
        """
        )

        gr.Markdown(
            r"""
        ### How our approach differs from GDP.PDF

        | GDP.PDF limitation | Why our approach improves on it |
        |---|---|
        | **No occupational grounding**<br>Items are grouped only by domain, and each one comes from whichever expert happened to have done that task. Nothing ties the tasks to the people who actually do the work, and there's no finer level of coverage than the domain. | **Explicit persona–occupation alignment**<br>Each persona is mapped to real occupations and their work activities, so every item carries a persona, occupation, and work aspect. Coverage is driven by workforce data rather than contributor convenience, and is auditable and reproducible. |
        | **Domain-agnostic taxonomy**<br>The capability taxonomy is deliberately built to generalize across all domains, so no category tests an operation that matters only inside one profession. | **Added healthcare-specific tier**<br>We keep the generic tiers and add a healthcare-specific one, capturing operations like clinical coding and medication reconciliation that distinguish skilled healthcare document work and that a cross-domain taxonomy cannot see. |
        | **Per-item rubrics**<br>Every rubric is written from scratch for a single document–question pair, so recurring criteria are re-derived each time, with no reuse and no consistency across items. | **Tiered rubric criteria**<br>Grading criteria are organized into tiers — domain, persona, occupation, and task — and every item draws from each tier. This keeps criteria consistent and reusable across items, and ensures each item is graded from broad grounding down to task-specific requirements. |
        """
        )

    # Section 2 -- browse the tasks and their cached runs.
    with gr.Column(visible=False) as page_demo:
        gr.Markdown(
            "Pick a task to see its setup, grounding document, and reference "
            "answers, then load a saved run to inspect a model's reasoning, "
            "answer, and per-criterion rubric evaluation."
        )

        # Full-screen reader (hidden until "Maximize"): a true full-screen overlay
        # for reading the reasoning or answer, like the document's full-screen view.
        with gr.Column(visible=False, elem_id="reader-overlay") as reader:
            with gr.Row(elem_classes="reader-head"):
                reader_title = gr.Markdown("#### Full-screen view")
                reader_close = gr.Button("Close", variant="secondary", scale=0)
            reader_cb = gr.Chatbot(elem_classes="reader-chat", show_label=False)

        with gr.Row():
            task_dd = gr.Dropdown(choices=TASK_CHOICES, value=None, label="Task",
                                  scale=3)

        # Saved runs: replay a cached run (reasoning + answer + evaluation).
        with gr.Row():
            saved_dd = gr.Dropdown(choices=[], label="Saved runs for the selected task",
                                   scale=3)
            load_btn = gr.Button("Load Run", variant="primary", scale=1)
            stop_load_btn = gr.Button("Stop", variant="stop", scale=1)

        # No equal_height: it would tie the two columns to a shared height, so a
        # right-side change (e.g. switching evaluation tabs of different lengths)
        # would resize the left column and shift the nav buttons. Keep them independent.
        with gr.Row():
            with gr.Column(scale=1):
                context_md = gr.Markdown("_Select a task._")
                # Horizontal nav at the top -> the content below gets the full width.
                with gr.Row():
                    nav_setup = gr.Button("Task Setup", variant="primary", size="sm", scale=1)
                    nav_doc = gr.Button("Grounding Document",
                                        variant="secondary", size="sm", scale=1)
                    nav_ref = gr.Button("Sub-Questions & Reference",
                                        variant="secondary", size="sm", scale=1)
                # Content area (full width): one section visible at a time.
                with gr.Column(elem_classes="section-pane"):
                    with gr.Column(visible=True) as sec_setup:
                        gr.Markdown("### Task Setup")
                        prompt_md = gr.Markdown("_Select a task._")
                    with gr.Column(visible=False) as sec_doc:
                        gr.Markdown("### Grounding Document")
                        pdf_view = gr.Gallery(
                            label="Grounding document (pages)",
                            columns=1, height=620, object_fit="contain",
                            show_label=False, preview=False,
                        )
                    with gr.Column(visible=False) as sec_ref:
                        gr.Markdown("### Sub-Questions & Reference Answers")
                        reference_md = gr.Markdown("_Select a task._")
            with gr.Column(scale=1):
                # Two separate boxes: reasoning and answer never share a bubble.
                # The full-screen "Expand" action lives INSIDE each chatbot's toolbar
                # (Gradio 6 `buttons=`), next to copy -- created render=False so it
                # only appears in the toolbar, not in the page flow.
                reasoning_max = gr.Button("Expand", size="sm", render=False)
                answer_max = gr.Button("Expand", size="sm", render=False)
                # Collapsible, roomier, smaller-font boxes (via .compact-chat CSS).
                with gr.Accordion("Reasoning", open=True):
                    reasoning_cb = gr.Chatbot(height=300, show_label=False,
                                              elem_classes="compact-chat",
                                              buttons=["copy", "copy_all", reasoning_max])
                with gr.Accordion("Answer", open=True):
                    answer_cb = gr.Chatbot(height=460, show_label=False,
                                           elem_classes="compact-chat",
                                           buttons=["copy", "copy_all", answer_max])

                # Per-task performance + the loaded run's report, in two tabs,
                # right under the Answer box.
                with gr.Tabs(elem_classes="perf-tabs"):
                    with gr.Tab("Leaderboard"):
                        gr.Markdown("###### MODEL RANKINGS")
                        leaderboard_md = gr.HTML(
                            "<em>Select a task to see how the models compare on it.</em>")
                        gr.Markdown(
                            '<div style="font-size:1.3rem;font-weight:700;margin-top:8px;">'
                            'Failure Modes</div>'
                            '<div style="color:var(--body-text-color-subdued);font-size:0.85rem;'
                            'margin-bottom:2px;">per model — the sub-questions missed and why</div>')
                        fail_mds = []
                        with gr.Tabs(elem_classes="fail-tabs"):
                            for _m in MODEL_LIST:
                                with gr.Tab(_short_model(_m)):
                                    fail_mds.append(
                                        gr.HTML(elem_classes="perf-scroll"))
                    with gr.Tab("Detailed report"):
                        report_head = gr.HTML(
                            "<em>Load a saved run to see its detailed rubric report.</em>")
                        report_body = gr.HTML(elem_classes="perf-scroll")

    # Nav: each button reveals its section, highlights itself, and refreshes the
    # shown section's content (so it renders reliably on first click).
    _nav_out = [sec_setup, sec_doc, sec_ref, nav_setup, nav_doc, nav_ref,
                prompt_md, reference_md, pdf_view]
    nav_setup.click(lambda tid: _nav("setup", tid), task_dd, _nav_out)
    nav_doc.click(lambda tid: _nav("doc", tid), task_dd, _nav_out)
    nav_ref.click(lambda tid: _nav("ref", tid), task_dd, _nav_out)

    # Toolbar "Expand": copy the box's messages into the full-screen chat (keeps
    # bubbles), driven by the button inside each chatbot's toolbar.
    reasoning_max.click(lambda m: maximize(m, "Reasoning"), reasoning_cb,
                        [reader_title, reader_cb, reader])
    answer_max.click(lambda m: maximize(m, "Answer"), answer_cb,
                     [reader_title, reader_cb, reader])
    reader_close.click(lambda: gr.update(visible=False), None, reader)

    # Picking a task loads the left pane, filters the picker, and fills the
    # per-task leaderboard + per-model failure tabs.
    task_dd.change(
        load_task, task_dd,
        [context_md, prompt_md, reference_md, pdf_view, reasoning_cb, answer_cb,
         saved_dd, leaderboard_md] + fail_mds
        + [report_head, report_body])

    # Load a saved run (with a brief "running" animation); Stop cancels the load.
    _load_out = [reasoning_cb, answer_cb, report_head, report_body]
    load_ev = load_btn.click(load_saved_run, saved_dd, _load_out)
    stop_load_btn.click(fn=None, inputs=None, outputs=None, cancels=[load_ev])

    # Top-level section switch: explainer vs. interactive page.
    _page_out = [page_approach, page_demo, page_approach_btn, page_demo_btn]
    page_approach_btn.click(lambda: _page("approach"), None, _page_out)
    page_demo_btn.click(lambda: _page("demo"), None, _page_out)

if __name__ == "__main__":
    # Gradio 6: theme AND css moved from Blocks() to launch().
    # allowed_paths: Gradio 6 will NOT serve files outside its temp/cache dirs
    # unless whitelisted; allow the rendered page images. Include realpath too:
    # on macOS the temp dir's abs path and symlink-resolved form differ, and
    # Gradio matches the request against the resolved path.
    demo.launch(
        theme=THEME,
        css=CSS,
        allowed_paths=[_RENDER_DIR, os.path.realpath(_RENDER_DIR)],
    )
