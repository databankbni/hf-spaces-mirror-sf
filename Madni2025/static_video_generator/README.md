---
title: Static Video Generator
emoji: 🎬
colorFrom: blue
colorTo: purple
sdk: gradio
sdk_version: 6.19.0
app_file: app.py
pinned: false
---

# Static Video Generator (Urdu / English)

Script se automatically 1-minute ki video banane wala tool:

1. **Script Input** — user apni script daalta hai (Urdu ya English)
2. **Scene Splitting** — script ko chhote scenes/sentences mein todta hai
3. **Image Generation** — har scene ke liye Stable Diffusion se image banti hai
4. **Voiceover** — Meta ke MMS-TTS model se Urdu ya English voiceover
5. **Video Assembly** — moviepy se images + audio ko jor kar ~60 second ki video

## Files
- `app.py` — poora Gradio app aur pipeline
- `requirements.txt` — dependencies

## Deploy karne ka tareeqa
1. Hugging Face pe naya Space banayein, SDK = **Gradio** select karein
2. `app.py` aur `requirements.txt` upload karein (ya git push karein)
3. Agar free CPU Space hai to image generation slow hogi (har image 1-3 min).
   Behtar/tez performance ke liye **GPU Space** (T4 ya better) use karein.

## Important Notes
- Model `runwayml/stable-diffusion-v1-5` pehli dafa load hote waqt download hoga (~4GB).
- Urdu TTS: `facebook/mms-tts-urd`
- English TTS: `facebook/mms-tts-eng`
- Video ki total length hamesha ~60 seconds rakhi jati hai; agar script bohat lambi/choti ho
  to har scene ka display-time proportionally adjust ho jata hai (audio ki speed change nahi hoti).

Check out the configuration reference at https://huggingface.co/docs/hub/spaces-config-reference
