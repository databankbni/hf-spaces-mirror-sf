import torch
import torch.nn.functional as F
import gradio as gr
from transformers import AutoTokenizer, AutoModelForSequenceClassification
from peft import PeftModel

MODEL_NAME = "monologg/koelectra-small-v3-discriminator"
LORA_PATH = "./lora_adapter"
MAX_LEN = 128
device = "cuda" if torch.cuda.is_available() else "cpu"

tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
base_model = AutoModelForSequenceClassification.from_pretrained(
    MODEL_NAME, num_labels=2, ignore_mismatched_sizes=True
)
try:
    model = PeftModel.from_pretrained(base_model, LORA_PATH)
    print("LoRA 로드 성공")
except Exception as e:
    # 🔧 수정: 실패 원인을 Space 로그에 남김 (Files 탭 > Logs에서 확인 가능)
    model = base_model
    print(f"LoRA 로드 실패, base 모델로 진행: {type(e).__name__}: {e}")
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
# 📄 Model Card — 투자









































































































































































































































































































































































































































































관련 가짜뉴스 판별 AI

## ⚠️ 알려진 한계 (반드시 읽어주세요)
1. **소규모 학습 데이터:** ~130건으로 학습하여 실제 서비스 수준의 정확도를 보장하지 않습니다.
2. **도메인 한정:** 투자 관련 주제로만 학습되어 다른 분야 판별 능력이 제한적입니다.
3. **역공격 취약:** 가짜 논문·기관명 인용 허위 정보에 속을 수 있습니다.
4. **실제 판단 불가:** AI 결과만으로 정보 진위를 최종 판단하지 마세요.

## 윤리적 사용 가이드
- 이 모델은 **교육 목적으로만** 사용해야 합니다.
- 최종 판단은 반드시 사람이 해야 합니다.
"""


HEADER = '''<div style="text-align:center; padding:10px 0;">
  <h1>🐇 래빗홀 탈출 프로젝트</h1>
  <h3>투자 관련 가짜뉴스 판별 AI</h3>
  <p style="color:#E74C3C; font-weight:bold;">⚠️ 교육용 데모입니다.</p>
</div>'''  # noqa


EXAMPLES = [
    ["지금 당장 확인하세요! 오늘 발표된 금융감독원 자료에 따르면 최근 3개월간 코인 리딩방 피해 신고가 급증했습니다."],
    ["여러분, 이건 정말 심각한 문제입니다 — 원금 보장을 약속하는 투자처는 예외 없이 사기일 가능성이 높다는 점을 꼭 기억하세요!"],
    ["절대로 대출을 받아서까지 투자하지 마세요! 손실은 전액 본인 책임이며, 어떤 경우에도 이는 되돌릴 수 없습니다."],
    ["지금 이 순간에도 누군가는 전 재산을 잃고 있습니다 — 무조건적인 수익을 약속하는 곳은 반드시 의심해야 합니다."],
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
