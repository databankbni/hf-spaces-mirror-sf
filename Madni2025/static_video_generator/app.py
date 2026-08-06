"""
Static Video Generator (Hugging Face Space)
Script -> Scenes -> AI Images (Pollinations.ai) -> Voiceover (VitsModel) -> ~1 min Video
"""

import os
import re
import tempfile
import time
import requests
import numpy as np
import torch
import soundfile as sf
from PIL import Image
from io import BytesIO

# COMPATIBILITY PATCH for moviepy 1.0.3 + Pillow 10+
if not hasattr(Image, "ANTIALIAS"):
    Image.ANTIALIAS = Image.LANCZOS

import gradio as gr
from transformers import VitsModel, AutoTokenizer
from moviepy.editor import ImageClip, AudioFileClip, concatenate_videoclips, CompositeAudioClip
from moviepy.audio.fx.all import volumex

TARGET_VIDEO_SECONDS = 60
MIN_SCENE_SECONDS    = 3
MAX_SCENES           = 10
IMG_WIDTH, IMG_HEIGHT = 512, 288

DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
_tts_models = {}

LANG_MODEL_MAP = {
    "urd": "facebook/mms-tts-urd-script_arabic",
    "eng": "facebook/mms-tts-eng",
}

def get_tts(lang_code):
    if lang_code not in _tts_models:
        model_name = LANG_MODEL_MAP[lang_code]
        model     = VitsModel.from_pretrained(model_name).to(DEVICE)
        tokenizer = AutoTokenizer.from_pretrained(model_name)
        _tts_models[lang_code] = (model, tokenizer)
    return _tts_models[lang_code]

MIN_WORDS_PER_SCENE = 4

def _merge_short_sentences(sentences, min_words=MIN_WORDS_PER_SCENE):
    if not sentences:
        return sentences
    merged = []
    buffer = ""
    for s in sentences:
        buffer = (buffer + " " + s).strip() if buffer else s
        if len(buffer.split()) >= min_words:
            merged.append(buffer)
            buffer = ""
    if buffer:
        if merged:
            merged[-1] = (merged[-1] + " " + buffer).strip()
        else:
            merged.append(buffer)
    return merged

def split_script_into_scenes(script, max_scenes=MAX_SCENES):
    raw = re.split(r"(?<=[.!?۔])\s+", script.strip())
    raw = [s.strip() for s in raw if s.strip()] or [script.strip()]
    raw = _merge_short_sentences(raw)
    if len(raw) <= max_scenes:
        return raw
    grouped, per = [], int(np.ceil(len(raw) / max_scenes))
    for i in range(0, len(raw), per):
        grouped.append(" ".join(raw[i:i+per]))
    return grouped

# ---------------------------------------------------------------------------
# PRE-DEFINED EDUCATIONAL IMAGE PROMPTS (English) FOR MDCAT ADVERTISEMENT
# Urdu script text directly as image prompt = movie/celebrity images (wrong!)
# In ke bajaye scene number ke hisaab se relevant educational images milti hain
# ---------------------------------------------------------------------------
MDCAT_IMAGE_PROMPTS = [
    "Pakistani student studying at desk with open textbooks, warm lamp light, focused and motivated",
    "Young Pakistani student using smartphone showing AI chat, smiling, modern bedroom",
    "Open biology and chemistry textbooks with colorful diagrams, microscope on study table",
    "Stack of MDCAT past paper booklets with pencil and highlighter on wooden desk",
    "Student uploading photo of exam question on phone, AI response appearing on screen",
    "Pakistani medical student in white coat with stethoscope, university campus background",
    "Mobile phone screen showing step by step MCQ solution from AI tutor, glowing screen",
    "Happy Pakistani student celebrating exam success, books in hand, university gate",
    "Study resources on screen - syllabus, textbooks, past papers organized neatly",
    "WhatsApp subscription message on phone, hand holding phone, clean bright background",
]

STYLE_SUFFIX = {
    "Realistic" : "photorealistic, natural soft lighting, highly detailed, professional photography, stock photo style",
    "Cartoon"   : "flat vector illustration, vibrant education theme, clean modern design, no real people",
    "Cinematic" : "cinematic warm lighting, shallow depth of field, professional photography, educational feel",
}

NEGATIVE_PROMPT = (
    "celebrity, famous person, actor, actress, movie character, film still, "
    "western person, hollywood, bollywood, sci-fi, fantasy, violence, nsfw, "
    "watermark, text overlay, logo, blurry"
)

def generate_image(scene_text, style, scene_index=0):
    """
    Scene-specific educational English prompt use karo, Urdu text nahi.
    Pollinations.ai Urdu nahi samajhta — Urdu text dene par movie/TV jaisi
    generic images banti hain. Pre-defined MDCAT prompts se relevant images aati hain.
    """
    base_prompt = MDCAT_IMAGE_PROMPTS[scene_index % len(MDCAT_IMAGE_PROMPTS)]
    suffix      = STYLE_SUFFIX.get(style, "professional, highly detailed")
    prompt      = f"{base_prompt}, {suffix}, no text, no watermark, original artwork"

    encoded     = requests.utils.quote(prompt)
    neg_encoded = requests.utils.quote(NEGATIVE_PROMPT)
    url = (f"https://image.pollinations.ai/prompt/{encoded}"
           f"?width={IMG_WIDTH}&height={IMG_HEIGHT}&nologo=true&enhance=true"
           f"&model=flux&negative_prompt={neg_encoded}&safe=true")

    for _ in range(3):
        try:
            resp = requests.get(url, timeout=30)
            if resp.status_code == 200:
                img = Image.open(BytesIO(resp.content)).convert("RGB")
                img = img.resize((IMG_WIDTH, IMG_HEIGHT), Image.LANCZOS)
                return img
        except Exception:
            pass
        time.sleep(2)
    return Image.fromarray(np.full((IMG_HEIGHT, IMG_WIDTH, 3), [20, 40, 80], dtype=np.uint8))

MIN_TOKENS_FOR_TTS = 8

def _ensure_safe_tts_text(tokenizer, text, min_tokens=MIN_TOKENS_FOR_TTS, max_repeats=6):
    candidate = text
    for _ in range(max_repeats):
        ids = tokenizer(candidate, return_tensors="pt").input_ids
        if ids.shape[-1] >= min_tokens:
            return candidate
        candidate = (candidate + " " + text).strip()
    return candidate

def generate_voiceover(text, language, out_path, speaking_rate=1.15, volume_boost=1.6):
    lang_code = "urd" if language == "Urdu" else "eng"
    model, tokenizer = get_tts(lang_code)
    text = _ensure_safe_tts_text(tokenizer, text)
    inputs = tokenizer(text, return_tensors="pt").to(DEVICE)
    try:
        with torch.no_grad():
            waveform = model(**inputs, speaking_rate=speaking_rate).waveform
        waveform = waveform.squeeze().cpu().numpy().astype(np.float32)
    except RuntimeError:
        sr_fallback = model.config.sampling_rate
        waveform = np.zeros(int(sr_fallback * 2), dtype=np.float32)
    waveform = waveform * volume_boost
    peak = np.max(np.abs(waveform)) + 1e-9
    if peak > 0.98:
        waveform = waveform * (0.98 / peak)
    sr = model.config.sampling_rate
    sf.write(out_path, waveform, sr)
    return len(waveform) / sr

def generate_background_music(duration_seconds, sr=24000):
    t = np.linspace(0, duration_seconds, int(sr * duration_seconds), endpoint=False)
    freqs = [130.81, 164.81, 196.00, 261.63]
    wave = np.zeros_like(t)
    for f in freqs:
        wave += np.sin(2 * np.pi * f * t)
    wave /= len(freqs)
    envelope = 0.6 + 0.4 * np.sin(2 * np.pi * 0.12 * t)
    wave = wave * envelope
    peak = np.max(np.abs(wave)) + 1e-9
    wave = (wave / peak) * 0.3
    return wave.astype(np.float32), sr

def assemble_video(img_paths, audio_paths, audio_durations, out_path):
    raw_total = max(sum(audio_durations), 1)
    scale     = TARGET_VIDEO_SECONDS / raw_total
    clips     = []
    for img_path, audio_path, dur in zip(img_paths, audio_paths, audio_durations):
        display_dur = max(dur * scale, MIN_SCENE_SECONDS / max(len(img_paths), 1))
        img_clip    = ImageClip(img_path).set_duration(display_dur).resize(width=IMG_WIDTH)
        img_clip    = img_clip.fadein(0.3).fadeout(0.3)
        audio_clip  = AudioFileClip(audio_path)
        if audio_clip.duration > display_dur:
            audio_clip = audio_clip.subclip(0, display_dur)
        clips.append(img_clip.set_audio(audio_clip))
    final = concatenate_videoclips(clips, method="compose").set_duration(TARGET_VIDEO_SECONDS)
    bg_path = os.path.join(os.path.dirname(out_path), "bg_music.wav")
    bg_wave, bg_sr = generate_background_music(final.duration)
    sf.write(bg_path, bg_wave, bg_sr)
    bg_audio = AudioFileClip(bg_path).fx(volumex, 0.18)
    bg_audio = bg_audio.set_duration(final.duration)
    mixed_audio = CompositeAudioClip([bg_audio, final.audio])
    final = final.set_audio(mixed_audio)
    final.write_videofile(out_path, fps=24, codec="libx264", audio_codec="aac", verbose=False, logger=None)
    return out_path

def generate_video(script_text, language, style, progress=gr.Progress()):
    if not script_text or not script_text.strip():
        raise gr.Error("Pehle script likhein.")
    work_dir = tempfile.mkdtemp()
    progress(0.05, desc="Script ko scenes mein taqseem kiya ja raha hai...")
    scenes = split_script_into_scenes(script_text)
    n = len(scenes)
    img_paths, audio_paths, durations = [], [], []
    for i, scene in enumerate(scenes):
        progress((i/n)*0.8 + 0.05, desc=f"Scene {i+1}/{n}: image ban rahi hai...")
        img = generate_image(scene, style, scene_index=i)   # <-- scene_index pass karo
        p   = os.path.join(work_dir, f"scene_{i}.png")
        img.save(p)
        img_paths.append(p)
        progress((i/n)*0.8 + 0.45/n, desc=f"Scene {i+1}/{n}: voiceover ban raha hai...")
        ap  = os.path.join(work_dir, f"scene_{i}.wav")
        dur = generate_voiceover(scene, language, ap)
        audio_paths.append(ap)
        durations.append(dur)
    progress(0.90, desc="Final video assemble ki ja rahi hai...")
    out = os.path.join(work_dir, "final_video.mp4")
    assemble_video(img_paths, audio_paths, durations, out)
    progress(1.0, desc="Mukammal! ✅")
    return out

with gr.Blocks(title="Static Video Generator") as demo:
    gr.Markdown(
        "# 🎬 Static Video Generator\n"
        "Script daaliye — AI images aur voiceover (Urdu/English) generate hongi "
        "aur ~1 minute ki video ban kar taiyar hogi."
    )
    with gr.Row():
        script_input = gr.Textbox(
            label="Script",
            placeholder="Yahan apni script likhein... (Urdu ya English)",
            lines=8,
        )
    with gr.Row():
        language_choice = gr.Radio(choices=["Urdu","English"], value="Urdu", label="Voiceover Language")
        style_choice    = gr.Radio(choices=["Realistic","Cartoon","Cinematic"], value="Cinematic", label="Image Style")
    generate_btn = gr.Button("🎬 Generate Video", variant="primary")
    video_output = gr.Video(label="Result (~1 minute video)")
    generate_btn.click(fn=generate_video, inputs=[script_input, language_choice, style_choice], outputs=video_output)

if __name__ == "__main__":
    demo.launch()