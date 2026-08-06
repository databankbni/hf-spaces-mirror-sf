import torch
import torch.nn.functional as F
import gradio as gr
from transformers import AutoTokenizer, AutoModelForSequenceClassification
from peft import PeftModel

MODEL_NAME = "monologg/koelectra-small-v3-discriminator"
LORA_PATH = "./lora_adapter"
MAX_LEN = 128
device = "cuda" if torch.cuda.is_available() else "cpu"

tokenizer = AutoTokenizer.from_pretrained(LORA_PATH)
base_model = AutoModelForSequenceClassification.from_pretrained(
    MODEL_NAME, num_labels=2, ignore_mismatched_sizes=True
)
try:
    model = PeftModel.from_pretrained(base_model, LORA_PATH)
except:
    model = base_model
model.to(device).eval()


def classify(text):
    if not text.strip():
        return {}, "", ""
    inputs = tokenizer(text, return_tensors="pt", truncation=True,
                       padding="max_length", max_length=MAX_LEN).to(device)
    with torch.no_grad():
        probs = F.softmax(model(**inputs).logits, dim=-1)[0].cpu().numpy()
    pred = int(probs.argmax())
    label_probs = {"🟢 정상": float(probs[0]), "🔴 위험": float(probs[1])}
    if pred == 1:
        verdict = f"🔴 위험 판정 ({probs[1]:.1%})"
        detail = "이 문장은 허위 정보의 특징을 포함할 수 있습니다. 반드시 공신력 있는 출처를 통해 확인하세요."
    else:
        verdict = f"🟢 정상 판정 ({probs[0]:.1%})"
        detail = "명백한 허위 정보 패턴이 감지되지 않았습니다. 그러나 AI가 놓칠 수 있으므로 비판적 사고를 유지하세요."
    return label_probs, verdict, detail


MODEL_CARD = """
# 📄 Model Card — 기후변화 가짜뉴스 판별 AI

## ⚠️ 알려진 한계 (반드시 읽어주세요)
1. **소규모 학습 데이터:** ~70건으로 학습하여 실제 서비스 수준의 정확도를 보장하지 않습니다.
2. **풍자·반어법 취약:** 반어적 표현을 놓칠 수 있습니다.
3. **도메인 한정:** 기후변화 주제로만 학습되어 다른 분야 판별 능력이 제한적입니다.
4. **역공격 취약:** 가짜 논문·기관명 인용 허위 정보에 속을 수 있습니다.
5. **실제 판단 불가:** AI 결과만으로 정보 진위를 최종 판단하지 마세요.

## 윤리적 사용 가이드
- 이 모델은 **교육 목적으로만** 사용해야 합니다.
- 최종 판단은 반드시 사람이 해야 합니다.
"""


HEADER = '''<div style="text-align:center; padding:10px 0;">
  <h1>🐇 래빗홀 탈출 프로젝트</h1>
  <h3>기후변화 가짜뉴스 판별 AI</h3>
  <p style="color:#E74C3C; font-weight:bold;">⚠️ 교육용 데모입니다.</p>
</div>'''  # noqa


EXAMPLES = [
    ["IPCC가 종합보고서를 발표하며 1.5도 목표 달성이 어려워지고 있다고 경고했다."],
    ["기후변화는 글로벌 엘리트들이 경제 통제를 위해 꾸며낸 사기극이다."],
    ["기상청이 올해 폭염 일수가 역대 세 번째로 많았다고 분석했다."],
    ["NASA의 기온 데이터는 의도적으로 왜곡되었으며 실제 지구는 냉각기다."],
]

with gr.Blocks(title="래빗홀 탈출 — 가짜뉴스 판별 AI", theme=gr.themes.Soft()) as demo:
    gr.HTML(HEADER)
    with gr.Tabs():
        with gr.TabItem("🔍 실시간 판별기"):
            gr.Markdown("### 뉴스 문장을 입력하면 AI가 정상/위험을 판별합니다.")
            with gr.Row():
                with gr.Column(scale=3):
                    inp = gr.Textbox(label="📝 판별할 문장", placeholder="문장을 입력하세요…", lines=3)
                    btn = gr.Button("🔍 판별 시작", variant="primary", size="lg")
                with gr.Column(scale=2):
                    out_label = gr.Label(label="📊 결과", num_top_classes=2)
                    out_verdict = gr.Textbox(label="📋 판정", lines=1)
                    out_detail = gr.Textbox(label="💡 안내", lines=2)
            btn.click(classify, inp, [out_label, out_verdict, out_detail])
            gr.Examples(examples=EXAMPLES, inputs=inp)
            gr.Markdown("> ⚠️ **한계 고지:** 소규모 데이터 학습, 풍자·반어법 취약, 도메인 한정. 결과를 맹신하지 마세요.")
        with gr.TabItem("📄 Model Card"):
            gr.Markdown(MODEL_CARD)

demo.launch()
