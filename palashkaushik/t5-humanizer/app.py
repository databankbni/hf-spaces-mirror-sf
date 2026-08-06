import torch
from transformers import T5ForConditionalGeneration, T5Tokenizer
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import uvicorn
import sys

sys.path.append(".")
from pipeline import full_pipeline

MODEL_ID = "palashkaushik/t5-humanizer-final"
device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

print(f"Loading model on {device}...")
model = T5ForConditionalGeneration.from_pretrained(MODEL_ID).to(device)
tokenizer = T5Tokenizer.from_pretrained(MODEL_ID, legacy=False)
model.eval()

import pipeline as pipe_mod
pipe_mod.model = model
pipe_mod.tokenizer = tokenizer
pipe_mod.device = device
print("Model loaded.")

app = FastAPI()

class HumanizeRequest(BaseModel):
    text: str

@app.post("/humanize")
def humanize(req: HumanizeRequest):
    if not req.text or len(req.text.strip()) < 20:
        raise HTTPException(400, "Text too short")
    if len(req.text) > 3000:
        raise HTTPException(400, "Text too long")

    result = full_pipeline(req.text.strip(), mode="aggressive")
    return {
        "humanized": result,
        "original_length": len(req.text),
        "humanized_length": len(result),
        "engine": "t5",
    }

@app.get("/health")
def health():
    return {"status": "ok", "device": str(device)}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=7860)
