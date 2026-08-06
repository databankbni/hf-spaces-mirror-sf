"""
app.py — Traduction médicale Tunisien ↔ Français
RAG + NLLB-200 + Qwen 2.5-1.5B
"""

import os
import csv
from pathlib import Path
from difflib import SequenceMatcher

import gradio as gr
import torch
from transformers import (
    AutoModelForSeq2SeqLM,
    AutoModelForCausalLM,
    AutoTokenizer,
    pipeline,
)

# ──────────────────────────────────────────────────────────────────────────────
# CONFIG
# ──────────────────────────────────────────────────────────────────────────────

DEVICE        = "cuda" if torch.cuda.is_available() else "cpu"
DTYPE         = torch.float16 if DEVICE == "cuda" else torch.float32
NLLB_LANG_FR  = "fra_Latn"
NLLB_LANG_TN  = "aeb_Arab"
RAG_THRESHOLD = 0.85

MODEL_IDS = {
    "NLLB-200 (rapide)": "facebook/nllb-200-distilled-600M",
    "Qwen 2.5-1.5B":     "Qwen/Qwen2.5-1.5B-Instruct",
}

_cache = {}

# ──────────────────────────────────────────────────────────────────────────────
# CORPUS (RAG)
# ──────────────────────────────────────────────────────────────────────────────

def load_corpus(path="corpus.csv"):
    french, tunisian = [], []
    try:
        with open(path, encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                fr = row["french"].strip()
                tn = row["tunisian"].strip()
                if fr and tn:
                    french.append(fr)
                    tunisian.append(tn)
    except Exception as e:
        print(f"Corpus non charge : {e}")
    return french, tunisian

CORPUS_FR, CORPUS_TN = load_corpus()


def similarity(a, b):
    return SequenceMatcher(None, a.lower(), b.lower()).ratio()


def rag_lookup(text, direction):
    if not CORPUS_FR:
        return None
    if "Francais vers Tunisien" in direction:
        sources = CORPUS_FR
        targets = CORPUS_TN
    else:
        sources = CORPUS_TN
        targets = CORPUS_FR
    best_score = 0
    best_translation = None
    for src, tgt in zip(sources, targets):
        score = similarity(text, src)
        if score > best_score:
            best_score = score
            best_translation = tgt
    if best_score >= RAG_THRESHOLD:
        return best_translation
    return None


# ──────────────────────────────────────────────────────────────────────────────
# MODELES
# ──────────────────────────────────────────────────────────────────────────────

def load_nllb():
    if "nllb" not in _cache:
        name = "facebook/nllb-200-distilled-600M"
        tok  = AutoTokenizer.from_pretrained(name)
        mdl  = AutoModelForSeq2SeqLM.from_pretrained(name, torch_dtype=DTYPE)
        _cache["nllb"] = (mdl, tok)
    return _cache["nllb"]


def load_qwen():
    if "qwen" not in _cache:
        name = "Qwen/Qwen2.5-1.5B-Instruct"
        tok  = AutoTokenizer.from_pretrained(name)
        mdl  = AutoModelForCausalLM.from_pretrained(
            name, torch_dtype=DTYPE, device_map="auto"
        )
        pipe = pipeline("text-generation", model=mdl, tokenizer=tok)
        _cache["qwen"] = pipe
    return _cache["qwen"]


# ──────────────────────────────────────────────────────────────────────────────
# TRADUCTION
# ──────────────────────────────────────────────────────────────────────────────

def translate_nllb(text, direction):
    model, tokenizer = load_nllb()
    if "Francais vers Tunisien" in direction:
        src_lang = NLLB_LANG_FR
        tgt_lang = NLLB_LANG_TN
    else:
        src_lang = NLLB_LANG_TN
        tgt_lang = NLLB_LANG_FR
    tokenizer.src_lang = src_lang
    inputs     = tokenizer(text, return_tensors="pt", truncation=True, max_length=200)
    forced_bos = tokenizer.convert_tokens_to_ids(tgt_lang)
    with torch.no_grad():
        output = model.generate(
            **inputs,
            forced_bos_token_id=forced_bos,
            max_new_tokens=200,
        )
    return tokenizer.decode(output[0], skip_special_tokens=True)


def translate_qwen(text, direction):
    pipe = load_qwen()
    if "Francais vers Tunisien" in direction:
        prompt = (
            f"Translate French medical sentences to Tunisian Arabic dialect (Derja/Tounsi).\n"
            f"Use informal Tunisian dialect, not Modern Standard Arabic.\n\n"
            f"Examples:\n"
            f"French: Est-ce que vous avez mal a la poitrine ?\n"
            f"Tunisian: عندك وجيعة فى صدرك؟\n\n"
            f"French: Avez-vous deja ete opere ?\n"
            f"Tunisian: عملت عملية قبل؟\n\n"
            f"French: La douleur est-elle continue ?\n"
            f"Tunisian: الوجيعة ديما موجودة؟\n\n"
            f"French: {text}\n"
            f"Tunisian:"
        )
    else:
        prompt = (
            f"Translate Tunisian Arabic dialect (Derja/Tounsi) medical sentences to French.\n\n"
            f"Examples:\n"
            f"Tunisian: عندك وجيعة فى صدرك؟\n"
            f"French: Est-ce que vous avez mal a la poitrine ?\n\n"
            f"Tunisian: عملت عملية قبل؟\n"
            f"French: Avez-vous deja ete opere ?\n\n"
            f"Tunisian: الوجيعة ديما موجودة؟\n"
            f"French: La douleur est-elle continue ?\n\n"
            f"Tunisian: {text}\n"
            f"French:"
        )
    messages  = [{"role": "user", "content": prompt}]
    output    = pipe(messages, max_new_tokens=200, do_sample=False)
    generated = output[0]["generated_text"]
    if isinstance(generated, list):
        reply = generated[-1]["content"].strip()
    else:
        reply = generated.strip()
    lines = [l.strip() for l in reply.split("\n") if l.strip()]
    return lines[-1] if lines else reply


def translate(text, model_label, direction):
    if not text or not text.strip():
        return "Veuillez entrer un texte a traduire."
    text = text.strip()

    # Detection de la langue saisie
    arabic_chars = sum(1 for c in text if '\u0600' <= c <= '\u06FF')
    ratio_arabic = arabic_chars / len(text)
    is_arabic = ratio_arabic > 0.3

    # Verification coherence langue / direction
    if "Francais vers Tunisien" in direction and is_arabic:
        return "⚠️ Vous avez selectionne Francais → Tunisien mais le texte semble etre en arabe. Veuillez verifier la direction ou le texte saisi."
    if "Tunisien vers Francais" in direction and not is_arabic:
        return "⚠️ Vous avez selectionne Tunisien → Francais mais le texte semble etre en francais. Veuillez verifier la direction ou le texte saisi."

    rag_result = rag_lookup(text, direction)
    if rag_result:
        return rag_result
    try:
        if "NLLB" in model_label:
            return translate_nllb(text, direction)
        else:
            return translate_qwen(text, direction)
    except Exception as e:
        return f"Erreur : {str(e)}"


# ──────────────────────────────────────────────────────────────────────────────
# EXEMPLES
# ──────────────────────────────────────────────────────────────────────────────

EXAMPLES = [
    ["Est-ce que la douleur est plus forte la nuit ?", "NLLB-200 (rapide)", "Francais vers Tunisien"],
    ["Est-ce que vous avez mal a la poitrine ?",       "NLLB-200 (rapide)", "Francais vers Tunisien"],
    ["Avez-vous deja ete opere ?",                     "NLLB-200 (rapide)", "Francais vers Tunisien"],
    ["Avez-vous un traitement en cours ?",             "NLLB-200 (rapide)", "Francais vers Tunisien"],
    ["الوجيعة تمشي للظهر؟",                           "NLLB-200 (rapide)", "Tunisien vers Francais"],
    ["تستعمل في دواء؟",                               "NLLB-200 (rapide)", "Tunisien vers Francais"],
    ["قداه قعدت متقلق؟",                              "NLLB-200 (rapide)", "Tunisien vers Francais"],
    ["اتخدرت قبل؟",                                   "NLLB-200 (rapide)", "Tunisien vers Francais"],
]


# ──────────────────────────────────────────────────────────────────────────────
# INTERFACE
# ──────────────────────────────────────────────────────────────────────────────

with gr.Blocks(title="Traduction Medicale Tunisien-Francais") as demo:

    gr.HTML("""
        <div style="text-align:center; padding:20px 0 12px 0;">
            <h1 style="font-size:1.6rem; margin:0;">
                Traduction Médicale — Dialecte Tunisien ↔ Français
            </h1>
            <p style="color:#888; margin:6px 0 0 0; font-size:0.95rem;">
                NLLB-200 · Qwen 2.5 
            </p>
        </div>
    """)

    with gr.Row():
        with gr.Column(scale=1):
            model_dd = gr.Dropdown(
                label="Modèle",
                choices=list(MODEL_IDS.keys()),
                value=list(MODEL_IDS.keys())[0],
            )
            direction_radio = gr.Radio(
                label="Direction",
                choices=["Francais vers Tunisien", "Tunisien vers Francais"],
                value="Francais vers Tunisien",
            )
            input_text = gr.Textbox(
                label="Texte source",
                placeholder="Entrez une phrase médicale...",
                lines=5,
            )
            translate_btn = gr.Button("Traduire ▶", variant="primary", size="lg")

        with gr.Column(scale=1):
            output_text = gr.Textbox(
                label="Traduction",
                lines=5,
                interactive=False,
            )

    gr.Examples(
    examples=[[e[0], e[2]] for e in EXAMPLES],
    inputs=[input_text, direction_radio],
    outputs=output_text,
    fn=lambda text, direction: translate(text, "NLLB-200 (rapide)", direction),
    cache_examples=False,
    label="Exemples — cliquer pour charger",
    )

    translate_btn.click(
        fn=translate,
        inputs=[input_text, model_dd, direction_radio],
        outputs=output_text,
    )

if __name__ == "__main__":
    demo.launch()