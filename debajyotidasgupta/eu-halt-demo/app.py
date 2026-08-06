"""Gradio HF Space: visualize EU-Halt token-level uncertainty.

The Space spins up on CPU by default; the demo defaults to Qwen3-0.6B so the
cold-load fits in 4 GB. Switch the dropdown for larger trunks (needs a GPU
upgrade on the Space).
"""

from __future__ import annotations

import os

import gradio as gr
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

from eu_halt import attach


MODELS = {
    "Qwen3-0.6B  (smallest, fits on CPU)": (
        "Qwen/Qwen3-0.6B", "debajyotidasgupta/eu-halt-qwen3-0.6b", 128,
    ),
    "Qwen3-1.7B": (
        "Qwen/Qwen3-1.7B", "debajyotidasgupta/eu-halt-qwen3-1.7b", 128,
    ),
    "Qwen3-4B  (K=4 mid=256)": (
        "Qwen/Qwen3-4B", "debajyotidasgupta/eu-halt-qwen3-4b", 256,
    ),
    "Qwen3-4B  (Pareto knee: K=2 mid=16 quiet, 4.9M head params)": (
        "Qwen/Qwen3-4B", "debajyotidasgupta/eu-halt-qwen3-4b-k2-mid16-quiet", 16,
    ),
    "Llama-3.2-3B": (
        "meta-llama/Llama-3.2-3B", "debajyotidasgupta/eu-halt-llama-3.2-3b", 128,
    ),
    "Phi-3.5-mini-instruct  (instruction-tuned)": (
        "microsoft/Phi-3.5-mini-instruct", "debajyotidasgupta/eu-halt-phi-3.5-mini-instruct", 128,
    ),
    "Gemma-2-2B": (
        "google/gemma-2-2b", "debajyotidasgupta/eu-halt-gemma-2-2b", 96,
    ),
}

# Quintile buckets rendered in the project palette (sky -> coral).
BUCKETS = ["lowest", "low", "mid", "high", "highest"]
COLOR_MAP = {
    "lowest": "#A6C5D4",
    "low": "#CBDCE4",
    "mid": "#F0EAD8",
    "high": "#F2C9C0",
    "highest": "#E8A4A4",
}

_loaded: dict[str, tuple] = {}


def _load(model_label: str):
    if model_label in _loaded:
        return _loaded[model_label]
    model_id, heads_repo, mid_dim = MODELS[model_label]
    device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype = torch.bfloat16 if device == "cuda" else torch.float32
    token = os.environ.get("HF_TOKEN") or None
    tok = AutoTokenizer.from_pretrained(model_id, token=token)
    model = AutoModelForCausalLM.from_pretrained(model_id, torch_dtype=dtype, token=token).to(device).eval()
    unc = attach(model, heads_repo=heads_repo, mid_dim=mid_dim,
                 token=token, device=device, max_input_tokens=256)
    _loaded[model_label] = (tok, unc)
    return _loaded[model_label]


def score(text: str, model_label: str):
    tok, unc = _load(model_label)
    scalar = unc(text, tok)
    trace = unc.per_token(text, tok)
    toks = tok.tokenize(text)
    trace = trace[-len(toks):] if len(trace) > len(toks) else trace
    if not trace:
        return f"{scalar:.4f}", []
    lo, hi = min(trace), max(trace)
    chunks = []
    for tok_s, v in zip(toks, trace, strict=False):
        q = (float(v) - lo) / (hi - lo + 1e-9)
        label = BUCKETS[min(int(q * 5), 4)]
        chunks.append((tok_s.replace("Ġ", " "), label))
    return f"{scalar:.4f}", chunks


with gr.Blocks(title="EU-Halt: internal disagreement for frozen LLMs") as demo:
    gr.Markdown(
        """
        # EU-Halt — per-token internal disagreement for frozen LLMs

        Paste any text and see where the model's own layers disagree.
        Coral = most disagreement, blue = least (scaled per input).

        The signal is the **pairwise JSD across K small heads** reading
        different depths of the frozen trunk: one extra forward pass, no
        fine-tuning, no labels. The paper behind this demo, *When Uncertainty
        Lies* (oral, CAISc 2026), shows the signal's **direction is
        model-family-specific**: the small trunks in this demo behave as
        ensemble intuition predicts, but on Llama-70B-class and gpt-oss-120B
        the same signal inverts. Calibrate the sign per trunk before using the
        score in production. The Pareto-knee configuration here needs only
        4.9M head parameters (0.12% of its trunk).

        [Code + paper + the 13-trunk panel](https://github.com/debajyotidasgupta/eu-halt)
        """
    )
    with gr.Row():
        text_in = gr.Textbox(label="Text", lines=5,
                             value="Who founded Quora in 2008? The answer is Adam D'Angelo.")
        model_pick = gr.Dropdown(choices=list(MODELS.keys()),
                                 value=list(MODELS.keys())[0], label="Model")
    submit = gr.Button("Score", variant="primary")
    scalar_out = gr.Textbox(label="Mean disagreement (raw scalar; see sign note above)")
    trace_out = gr.HighlightedText(label="Per-token disagreement",
                                   color_map=COLOR_MAP, show_legend=True)
    submit.click(score, inputs=[text_in, model_pick],
                 outputs=[scalar_out, trace_out])

if __name__ == "__main__":
    demo.launch()
