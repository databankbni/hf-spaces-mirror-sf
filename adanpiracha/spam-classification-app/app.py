import gradio as gr
from transformers import pipeline

# ✅ Emotion Model (best lightweight)
emotion_model = pipeline(
    "text-classification",
    model="j-hartmann/emotion-english-distilroberta-base"
)

# 🎨 Emojis
emoji_map = {
    "joy": "😊",
    "sadness": "😢",
    "anger": "😡",
    "fear": "😨",
    "love": "❤️",
    "surprise": "😲"
}

# 🔮 Prediction
def analyze(text):
    if not text.strip():
        return "⚠️ Please enter text!"

    result = emotion_model(text)[0]
    label = result['label']
    score = round(result['score'] * 100, 2)

    emoji = emoji_map.get(label.lower(), "🤖")

    return f"""
<div style="padding:20px; border-radius:15px; background:#111; color:white">

<h2>📊 Result</h2>

<h3>{emoji} Emotion: {label.upper()}</h3>

<p>Confidence: <b>{score}%</b></p>

</div>
"""

# 🎨 Custom CSS (HEAVY UI)
css = """
body {
    background: linear-gradient(135deg, #141e30, #243b55);
}

textarea {
    font-size: 16px !important;
}

button {
    background: linear-gradient(to right, #ff416c, #ff4b2b) !important;
    color: white !important;
    border-radius: 10px !important;
}

"""

# 🚀 Dashboard
with gr.Blocks(css=css) as demo:

    gr.Markdown("""
# 🤖 Emotion Detection AI
### 🔥 Smart NLP Dashboard
Analyze feelings from text instantly!
""")

    with gr.Row():

        with gr.Column(scale=2):
            text_input = gr.Textbox(
                lines=5,
                placeholder="Type your message here...",
                label="✍️ Enter Text"
            )

            analyze_btn = gr.Button("🚀 Analyze Emotion")

        with gr.Column(scale=1):
            gr.Markdown("### 💡 Examples")
            gr.Examples(
                examples=[
                    ["I am so happy today!"],
                    ["I feel really sad and lonely."],
                    ["This makes me so angry!"],
                    ["I love you so much ❤️"],
                    ["I am scared of this situation."]
                ],
                inputs=text_input
            )

    output = gr.Markdown()

    analyze_btn.click(analyze, inputs=text_input, outputs=output)

    gr.Markdown("""
---
💎 Built with Transformers + Gradio  
""")

# ✅ Spaces Compatible
demo.launch()