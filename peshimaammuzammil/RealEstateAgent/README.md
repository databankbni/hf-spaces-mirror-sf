---
title: Real Estate Voice Agent Demo
emoji: 🏠
colorFrom: blue
colorTo: green
sdk: gradio
sdk_version: 5.9.1
python_version: 3.11
app_file: app.py
pinned: false
---

# Real Estate Voice Qualification Bot — Demo

A push-to-talk voice demo: you speak, it transcribes (Sarvam), thinks of a reply
(Claude Haiku), and speaks back (Sarvam). Supports English, Hindi, and Telugu.

## 1. Get your API keys

- **Gemini**: https://aistudio.google.com/apikey → Create API key (free tier, no credit card needed)
- **Sarvam**: https://dashboard.sarvam.ai → API Keys (free ₹1,000 credit on signup)

Note: on Gemini's free tier, Google may use your prompts/responses to improve their
products. Fine for test conversations; keep that in mind before running real client
lead data through the free tier — switch to a paid Gemini billing account first if so.

## 2. Run locally first (recommended before deploying)

```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt

export GEMINI_API_KEY="AIza..."
export SARVAM_API_KEY="sk_..."

python app.py
```

Open the local URL it prints (usually http://127.0.0.1:7860), click **Start Call**,
then record your reply after each response.

## 3. Deploy to Hugging Face Spaces

1. Go to https://huggingface.co/new-space
2. Name it (e.g. `realestate-voice-demo`), choose **Gradio** as the SDK, pick **Public** or **Private**
3. Once created, go to the Space's **Settings → Variables and secrets** and add:
   - `GEMINI_API_KEY`
   - `SARVAM_API_KEY`
   (Add these as **Secrets**, not public variables — keeps your keys hidden from viewers)
4. Push these three files (`app.py`, `requirements.txt`, `README.md`) to the Space repo:
   ```bash
   git clone https://huggingface.co/spaces/<your-username>/realestate-voice-demo
   cd realestate-voice-demo
   cp /path/to/app.py /path/to/requirements.txt /path/to/README.md .
   git add .
   git commit -m "Initial demo"
   git push
   ```
5. Wait ~1-2 minutes for the Space to build. Share the Space URL with your client —
   works straight in the browser, no install needed on their end.

## Notes

- No GPU needed — all the heavy lifting (STT/TTS/LLM) happens via API calls, so the
  free CPU tier on HF Spaces is enough for a demo.
- This is a **turn-based** demo (record → wait → hear reply), not the full real-time
  phone pipeline. That's intentional — it's simpler to build and is enough to prove
  language quality and qualification logic to a client. Production phone calls will
  use the Pipecat + Exotel real-time pipeline separately.
- If a reply sounds cut off or the STT mishears something, that's usually a mic/audio
  format quirk — test locally first before blaming the models.