import gradio as gr
from openai import OpenAI

client = OpenAI(
    api_key="s2_e4e304ebb7fa4932b17cdafde0d5f943",
    base_url="https://routellm.abacus.ai/v1"
)

SYSTEM_PROMPT = """
You are a sentiment analysis engine.
Classify text into:
1. Positive
2. Negative
3. Neutral
Provide:
- Sentiment
- Confidence
- Short Reason
Keep answer under 50 words.
"""

def analyze(text):

    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {"role":"system","content":SYSTEM_PROMPT},
            {"role":"user","content":text}
        ],
        temperature=0
    )

    return response.choices[0].message.content

demo = gr.Interface(
    fn=analyze,
    inputs=gr.Textbox(label="Input Text"),
    outputs=gr.Textbox(label="Sentiment Result"),
    title="RouteLLM Sentiment Analyzer"
)

demo.launch()
