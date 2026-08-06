import gradio as gr
from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
import torch
import nltk
from nltk.tokenize import sent_tokenize

# Download NLTK sentence splitter data (Runs safely on HF Space startup)
try:
    nltk.data.find('tokenizers/punkt')
except LookupError:
    nltk.download('punkt')
    try:
        nltk.download('punkt_tab')
    except:
        pass

MODEL_ID = "Priyanshu-i/NotesGravity-Merged"

# Load tokenizer
tokenizer = AutoTokenizer.from_pretrained(MODEL_ID, clean_up_tokenization_spaces=False)

# OPTIMIZED FOR FREE 16GB RAM TIER:
# 1. Removed device_map="cpu" (causes extra memory overhead on purely CPU pods)
# 2. Added low_cpu_mem_usage=True (prevents weight duplication during loading)
# 3. Changed to torch.bfloat16 (cuts RAM footprint in half; fully supported on CPU)
model = AutoModelForSeq2SeqLM.from_pretrained(
    MODEL_ID, 
    torch_dtype=torch.bfloat16,
    low_cpu_mem_usage=True
)

def predict(text, max_new_tokens=150, min_new_tokens=2, num_beams=5, length_penalty=1.0, rep_penalty=1.1):
    if not text.strip():
        return "Please enter some text."

    # 1. Intelligently split large input into sentences
    sentences = sent_tokenize(text)
    all_notes = []

    # 2. Process chunk by chunk
    for sentence in sentences:
        try:
            inputs = tokenizer(sentence, return_tensors="pt", max_length=512, truncation=True)
            
            outputs = model.generate(
                inputs["input_ids"],
                max_new_tokens=max_new_tokens,
                min_new_tokens=min_new_tokens,
                num_beams=num_beams,
                length_penalty=length_penalty,
                repetition_penalty=rep_penalty,
                early_stopping=True,
                do_sample=False,
            )

            note = tokenizer.decode(outputs[0], skip_special_tokens=True).strip()
            if note:
                note = note[0].upper() + note[1:]
                all_notes.append(f"• {note}")
        except Exception as e:
            print(f"Skipped a chunk due to error: {e}")
            continue

    # 3. Stitch together and return
    return "\n\n".join(all_notes)


# We pass the advanced parameters as inputs so the API can use them,
# but we set `visible=False` so they don't clutter the public Gradio web UI.
demo = gr.Interface(
    fn=predict,
    inputs=[
        gr.Textbox(label="Input Text", lines=10),
        gr.Slider(10, 300, value=150, label="Max New Tokens", visible=False),
        gr.Slider(1, 50, value=2, label="Min New Tokens", visible=False),
        gr.Slider(1, 10, value=5, step=1, label="Num Beams", visible=False),
        gr.Slider(0.1, 2.0, value=1.0, label="Length Penalty", visible=False),
        gr.Slider(0.1, 2.0, value=1.1, label="Repetition Penalty", visible=False),
    ],
    outputs=gr.Textbox(label="Generated Notes"),
)

if __name__ == "__main__":
    demo.launch(server_name="0.0.0.0", server_port=7860)