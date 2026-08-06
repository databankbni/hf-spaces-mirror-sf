import os
import re
import json
import torch
import torch.nn as nn
import gradio as gr
from functools import lru_cache
from huggingface_hub import hf_hub_download
from transformers import AutoTokenizer, AutoModel, AutoConfig

try:
    from torch.ao.quantization import quantize_dynamic
except ImportError:  # older torch versions
    from torch.quantization import quantize_dynamic

# --- 0. Config ------------------------------------------------------
REPO_ID = "ArabicNewsAnalyzer/marbert-arabic-propaganda"  # <-- change to your model repo

# Use every CPU core available on the Space (Basic CPU tier = 2 vCPUs)
torch.set_num_threads(os.cpu_count())
torch.set_grad_enabled(False)

# --- 1. Preprocessing (identical to training) ------------------------
def preprocess_arabic_propaganda(text):
    if not isinstance(text, str):
        return ""
    text = re.sub(r'\s+', ' ', text)
    return text.strip()

# --- 2. Model definition (must match training architecture exactly) --
class PropagandaModel(nn.Module):
    def __init__(self, base_model_name, n_propaganda, dropout=0.0):
        super().__init__()
        config = AutoConfig.from_pretrained(base_model_name)
        self.arabert = AutoModel.from_config(config)
        self.hidden_size = self.arabert.config.hidden_size
        self.dropout = nn.Dropout(dropout)
        self.classifier = nn.Linear(self.hidden_size, n_propaganda)

    def forward(self, input_ids, attention_mask):
        outputs = self.arabert(input_ids, attention_mask=attention_mask)
        pooled_output = outputs.pooler_output
        z = self.dropout(pooled_output)
        return self.classifier(z)

# --- 3. Load config + tokenizer + weights ONCE at startup -------------
print("Loading config, tokenizer and weights from the Hub...")

config_path  = hf_hub_download(REPO_ID, "propaganda_config.json")
weights_path = hf_hub_download(REPO_ID, "pytorch_model.bin")

with open(config_path, "r", encoding="utf-8") as f:
    CFG = json.load(f)

MAX_LEN         = CFG["max_len"]
PROP_CLASSES    = CFG["labels"]
PROP_THRESHOLDS = CFG["thresholds"]  # <--- We now load custom threshold boundaries

tokenizer = AutoTokenizer.from_pretrained(REPO_ID)

model = PropagandaModel(CFG["base_model"], n_propaganda=CFG["num_labels"], dropout=CFG["dropout"])
state_dict = torch.load(weights_path, map_location="cpu")
model.load_state_dict(state_dict)
model.eval()

# Dynamic INT8 quantization
model = quantize_dynamic(model, {nn.Linear}, dtype=torch.qint8)

print("Model ready.")

# --- 4. Main Inference Binding Method ---------------------------------
@lru_cache(maxsize=256)
def _predict_cached(clean_text):
    encoded = tokenizer(
        clean_text,
        add_special_tokens=True,
        max_length=MAX_LEN,
        padding=True,       
        truncation=True,     
        return_attention_mask=True, 
        return_tensors='pt',        
    )                               

    with torch.inference_mode():
        logits = model(encoded["input_ids"], encoded["attention_mask"])
        probabilities = (
            torch.sigmoid(logits)
            .squeeze(0)
            .cpu()
            .numpy()
        )

    return tuple(float(p) for p in probabilities)


def predict_propaganda(text):
    if not text.strip():
        return {"Please enter some text.": 0.0}

    clean_text = preprocess_arabic_propaganda(text)
    probabilities = _predict_cached(clean_text)

    # Filtering logic utilizing JSON training thresholds
    result = {}
    for label, prob, threshold in zip(PROP_CLASSES, probabilities, PROP_THRESHOLDS):
        # We only pass values moving above their natively fitted boundaries
        if prob >= threshold:
            result[label] = prob

    # Empty dictionary scenario catch 
    if not result:
        return {"✔️ No Propaganda Techniques Detected": 1.0}

    # Sorting
    sorted_result = {k: v for k, v in sorted(result.items(), key=lambda item: item[1], reverse=True)}
    return sorted_result

# --- 5. Custom Themed Launch Execution Wrapper Setup Gradio V4 UI Setup Layer ---
with gr.Blocks() as app:

    gr.Markdown("# 🛡️ Arabic Propaganda Techniques Detector (MARBERTv2)")
    gr.Markdown(
        "Upload any sample Arabic dialect or modern standard syntax phrasing below."
        # String updated below accurately outlining what defines inference output boundaries.
        f"\n> Model attempts Multi-label inference evaluating {len(PROP_CLASSES)} discrete categorical classes asynchronously mapped above optimized class-specific thresholds evaluated natively during training!"
    )

    with gr.Row():
        with gr.Column(scale=2):
            input_text = gr.Textbox(
                lines=5,
                placeholder="Type Arabic statement text...",
                label="Article Context"
            )
            submit_btn = gr.Button("Analyze Data Context", variant="primary")

        with gr.Column(scale=1):
            # `num_top_classes` acts differently now since we proactively remove things failing checks above
            # Allowed highest bounds explicitly via setting max_length. Gradio will resize appropriately.
            output_labels = gr.Label(num_top_classes=len(PROP_CLASSES), label="Detected Propagandistic Components (%)")

    gr.Examples(
        examples=[
            ["الحكومة لن تتنازل عن قرش واحد، والخونة يريدون هدم الوطن بأكمله."],
            ["لا عذر لمن يقول غير ما نقول وكل من يساند المعارضة أرهابيين، انضم إلى جميع الأحرار واستمر بالمسير!"],
            ["حسبي الله ونعم الوكيل يا ظالم، الله يبيدكم إبادة، مستمرون معكم حتى القبر يا شعب!"],
            ["صرح الرئيس بشكل صريح بناء عدد أضخم من التجمعات المدرسية التربوية العام الماضي، لكن المؤامرات خفية."],
            ["تذكروا تاريخنا المجيد في التصدي لأكبر الدول يا اخوة الايمان! النصر قادم والمجد لنا. #الموت_لهم www.xyz.com"],
            ["@ahmed يقولون اقتصاد قوي وما نشوف الا فقر!! كيف ما نستوعب ان الاجنبي ينهبنا ليلا ونهارا!؟ 🔴"]
        ],
        inputs=input_text
    )

    submit_btn.click(fn=predict_propaganda, inputs=input_text, outputs=output_labels)

if __name__ == "__main__":
    app.launch(ssr_mode=False, show_error=True, theme=gr.themes.Monochrome())