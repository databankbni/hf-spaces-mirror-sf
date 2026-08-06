"""
ReelWeaver — Image + Voice Slideshow with Auto Captions & Effects
A "stitcher style" reel/video maker for Hugging Face Spaces:
  - Upload up to 5 images (auto-cycled across the timeline)
  - Upload voice/audio OR set a manual duration (silent video)
  - Auto captions (Whisper speech-to-text) or manual captions
  - Image size (contain %) + motion (Ken Burns) speed control
  - Color effect: None / Grayscale / Sepia / Vignette
  - Export + download
"""

import os
import re
import tempfile
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import gradio as gr

from moviepy.editor import (
    ImageClip, AudioFileClip, CompositeVideoClip, concatenate_videoclips, ColorClip
)

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
VIDEO_W, VIDEO_H = 720, 1280
FPS = 24
MAX_IMAGES = 5
BG_COLOR = (12, 10, 20)  # canvas behind "contain"-fitted images

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/noto/NotoNastaliqUrdu-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]

_whisper_model = None


def get_font(size=46):
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


# ---------------------------------------------------------------------------
# Captions
# ---------------------------------------------------------------------------
def get_whisper_model():
    global _whisper_model
    if _whisper_model is None:
        from faster_whisper import WhisperModel
        _whisper_model = WhisperModel("small", device="cpu", compute_type="int8")
    return _whisper_model


def auto_transcribe(audio_path):
    model = get_whisper_model()
    segments, _info = model.transcribe(audio_path, vad_filter=True)
    out = [(s.start, s.end, s.text.strip()) for s in segments if s.text.strip()]
    if not out:
        raise gr.Error("Awaaz mein se text detect nahi hua. Manual caption try karein.")
    return out


def manual_captions(text, duration):
    parts = re.split(r"(?<=[.!?۔؟])\s+|\n+", text.strip())
    parts = [p.strip() for p in parts if p.strip()] or [text.strip()]
    seg_len = duration / len(parts)
    return [(i * seg_len, (i + 1) * seg_len, p) for i, p in enumerate(parts)]


def wrap_text(draw, text, font, max_width):
    words, lines, current = text.split(), [], ""
    for w in words:
        trial = (current + " " + w).strip()
        bbox = draw.textbbox((0, 0), trial, font=font)
        if bbox[2] - bbox[0] <= max_width or not current:
            current = trial
        else:
            lines.append(current)
            current = w
    if current:
        lines.append(current)
    return lines


def make_caption_clip(text, start, end, size):
    duration = max(end - start, 0.3)
    band_h = 260
    img = Image.new("RGBA", (size[0], band_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    font = get_font(46)
    lines = wrap_text(draw, text, font, size[0] - 60)
    heights = [draw.textbbox((0, 0), ln, font=font)[3] for ln in lines]
    total_h = sum(heights) + (len(lines) - 1) * 8
    y = (band_h - total_h) // 2
    for ln, lh in zip(lines, heights):
        bbox = draw.textbbox((0, 0), ln, font=font)
        w = bbox[2] - bbox[0]
        x = (size[0] - w) // 2
        for dx in (-2, 0, 2):
            for dy in (-2, 0, 2):
                if dx or dy:
                    draw.text((x + dx, y + dy), ln, font=font, fill=(0, 0, 0, 255))
        draw.text((x, y), ln, font=font, fill=(255, 255, 255, 255))
        y += lh + 8
    arr = np.array(img)
    return (ImageClip(arr, transparent=True)
            .set_start(start).set_duration(duration)
            .set_position(("center", size[1] - band_h - 90)))


# ---------------------------------------------------------------------------
# Image sizing (contain, always centered) + motion + color effects
# ---------------------------------------------------------------------------
def fit_contain(clip, target_w, target_h, size_pct):
    w, h = clip.size
    max_w, max_h = target_w * size_pct, target_h * size_pct
    scale = min(max_w / w, max_h / h)
    return clip.resize(scale)


def apply_motion(clip, duration, speed_level, zoom_in=True):
    # speed_level 1..5 -> total zoom ratio across the clip's duration
    ratio = 0.05 + 0.05 * speed_level  # 1 -> 0.10 ... 5 -> 0.30
    def scaler(t):
        prog = t / duration
        return 1 + (ratio * prog if zoom_in else ratio * (1 - prog))
    return clip.resize(scaler)


def grayscale_filter(frame):
    g = frame.mean(axis=2, keepdims=True)
    return np.repeat(g, 3, axis=2).astype("uint8")


def sepia_filter(frame):
    m = np.array([[0.393, 0.769, 0.189], [0.349, 0.686, 0.168], [0.272, 0.534, 0.131]])
    return np.clip(frame.dot(m.T), 0, 255).astype("uint8")


def vignette_filter(frame):
    h, w = frame.shape[:2]
    yy, xx = np.ogrid[:h, :w]
    cy, cx = h / 2, w / 2
    dist = np.sqrt(((xx - cx) / (w / 2)) ** 2 + ((yy - cy) / (h / 2)) ** 2)
    mask = np.clip(1 - 0.5 * dist, 0.4, 1.0)
    return np.clip(frame.astype("float32") * mask[..., None], 0, 255).astype("uint8")


COLOR_EFFECTS = {
    "None": None,
    "Grayscale": grayscale_filter,
    "Sepia": sepia_filter,
    "Vignette": vignette_filter,
}


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------
def build_video(images, audio_path, manual_duration, out_name,
                 size_pct_label, motion_speed, alternate_zoom,
                 color_effect_name, caption_mode, manual_text,
                 progress=gr.Progress()):
    if not images:
        raise gr.Error("Kam az kam ek image upload karein.")
    images = images[:MAX_IMAGES]

    progress(0.05, desc="Duration set ho rahi hai...")
    audio_clip = None
    if audio_path:
        audio_clip = AudioFileClip(audio_path)
        duration = audio_clip.duration
    elif manual_duration and manual_duration > 0:
        duration = float(manual_duration)
    else:
        raise gr.Error("Audio upload karein YA manual duration (seconds) dein.")

    progress(0.15, desc="Captions taiyar ho rahe hain...")
    segments = []
    if caption_mode == "Auto (Speech-to-Text)":
        if not audio_path:
            raise gr.Error("Auto caption ke liye audio zaroori hai. Manual mode try karein.")
        segments = auto_transcribe(audio_path)
    elif caption_mode == "Manual":
        if not manual_text or not manual_text.strip():
            raise gr.Error("Manual caption text khali hai.")
        segments = manual_captions(manual_text, duration)
    # "No Captions" -> segments stays empty

    progress(0.35, desc="Slideshow frames ban rahe hain...")
    size_pct = {"70%": 0.70, "80%": 0.80, "90%": 0.90, "100%": 1.0}.get(size_pct_label, 0.85)
    n = len(images)
    per_dur = duration / n
    color_fx = COLOR_EFFECTS.get(color_effect_name)

    layered_clips = []
    for idx, path in enumerate(images):
        canvas = ColorClip(size=(VIDEO_W, VIDEO_H), color=BG_COLOR).set_duration(per_dur)
        img_clip = ImageClip(path).set_duration(per_dur)
        img_clip = fit_contain(img_clip, VIDEO_W, VIDEO_H, size_pct)
        if alternate_zoom != "Off":
            zoom_in = (idx % 2 == 0) if alternate_zoom == "Alternate" else True
            img_clip = apply_motion(img_clip, per_dur, motion_speed, zoom_in=zoom_in)
        img_clip = img_clip.set_position("center")
        frame = CompositeVideoClip([canvas, img_clip], size=(VIDEO_W, VIDEO_H)).set_duration(per_dur)
        if callable(color_fx):
            frame = frame.fl_image(color_fx)
        layered_clips.append(frame)

    background = concatenate_videoclips(layered_clips, method="compose").set_fps(FPS)
    background = background.set_duration(duration)

    progress(0.6, desc="Captions video par lagaye ja rahe hain...")
    caption_clips = [make_caption_clip(txt, st, en, (VIDEO_W, VIDEO_H)) for (st, en, txt) in segments]

    final = CompositeVideoClip([background, *caption_clips], size=(VIDEO_W, VIDEO_H)).set_duration(duration)
    if audio_clip is not None:
        final = final.set_audio(audio_clip)

    progress(0.8, desc="Final MP4 export ho raha hai...")
    safe_name = re.sub(r"[^A-Za-z0-9_\-]", "_", (out_name or "reelweaver_output").strip()) or "reelweaver_output"
    out_path = os.path.join(tempfile.mkdtemp(), f"{safe_name}.mp4")
    final.write_videofile(
        out_path, fps=FPS, codec="libx264", audio_codec="aac",
        threads=2, preset="veryfast", logger=None,
    )
    progress(1.0, desc="Mukammal!")
    return out_path, out_path


# ---------------------------------------------------------------------------
# UI — fresh design
# ---------------------------------------------------------------------------
CUSTOM_CSS = """
#title-block {text-align:center; padding: 6px 0 2px 0;}
#title-block h1 {font-size: 30px; margin-bottom:0;}
#title-block p {color:#9b8bd9; margin-top:4px;}
.gradio-container {background: linear-gradient(180deg,#0f0c1d 0%, #171226 100%) !important;}
#generate-btn {font-size:18px !important; padding:14px !important;}
"""

theme = gr.themes.Soft(primary_hue="purple", secondary_hue="pink")


def toggle_manual(mode):
    return gr.update(visible=(mode == "Manual"))


with gr.Blocks(title="ReelWeaver", theme=theme, css=CUSTOM_CSS) as demo:
    gr.HTML(
        "<div id='title-block'><h1>🧵 ReelWeaver</h1>"
        "<p>Images + Voice → Auto-Caption, Effect-Rich Reels</p></div>"
    )

    with gr.Row():
        with gr.Column(scale=1):
            gr.Markdown("### 🎵 Step 1 — Audio")
            audio_in = gr.Audio(label="Upload Voice/Audio (optional)", type="filepath")
            manual_duration = gr.Number(
                label="OR Manual Duration (seconds) — silent video without audio", value=None
            )
            out_name = gr.Textbox(label="💾 Output File Name", placeholder="my_reel", value="my_reel")

            gr.Markdown(f"### 🖼 Step 2 — Images (up to {MAX_IMAGES}, cycles evenly)")
            images_in = gr.File(
                label="Upload Images", file_count="multiple",
                file_types=["image"], type="filepath",
            )
            size_pct = gr.Radio(["70%", "80%", "90%", "100%"], value="90%",
                                 label="📐 Image Size (always centered)")
            motion_speed = gr.Slider(1, 5, value=3, step=1, label="🎥 Motion Speed (Ken Burns)")
            alternate_zoom = gr.Radio(
                ["On (zoom in each)", "Alternate", "Off"], value="Alternate",
                label="↺ Zoom Pattern",
            )

            gr.Markdown("### 🎨 Step 3 — Effect & Captions")
            color_effect = gr.Dropdown(list(COLOR_EFFECTS.keys()), value="None", label="Color Effect")
            caption_mode = gr.Radio(
                ["Auto (Speech-to-Text)", "Manual", "No Captions"],
                value="Auto (Speech-to-Text)", label="Captions",
            )
            manual_text = gr.Textbox(
                label="Manual Caption Text", lines=4, visible=False,
                placeholder="Yahan apna script likhein...",
            )

            generate_btn = gr.Button("🕷 GENERATE VIDEO", variant="primary", elem_id="generate-btn")

        with gr.Column(scale=1):
            gr.Markdown("### 📹 Output")
            video_out = gr.Video(label="Preview")
            file_out = gr.File(label="⬇️ Download Video")

    caption_mode.change(toggle_manual, caption_mode, manual_text)

    generate_btn.click(
        build_video,
        inputs=[images_in, audio_in, manual_duration, out_name,
                size_pct, motion_speed, alternate_zoom,
                color_effect, caption_mode, manual_text],
        outputs=[video_out, file_out],
    )

if __name__ == "__main__":
    demo.queue().launch()
