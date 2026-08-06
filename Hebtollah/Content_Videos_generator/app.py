import gradio as gr
import os
import uuid
import subprocess
import sys
import shutil
import tempfile
import re

# Forces Python to look in the Hugging Face app directory for folders
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

# Font path for arabic videos
arabic_font_path = os.path.join(os.path.dirname(__file__), "fonts", "Amiri-Regular.ttf")
font_dir = os.path.dirname(arabic_font_path)

# 3:4 aspect ratio resolution (width, height)
VIDEO_WIDTH = 1440
VIDEO_HEIGHT = 1080  # 1080 * 4/3 = 1440 -> width:height = 3:4

# --- Images folder setup (lives inside Gradio's cache/temp directory) ---
CACHE_DIR = os.environ.get("GRADIO_TEMP_DIR") or os.path.join(tempfile.gettempdir(), "gradio")
images_folder = os.path.join(CACHE_DIR, "images") + os.sep
os.makedirs(images_folder, exist_ok=True)


def _safe_var_name(filename):
    """Turn 'lemon.jpg' -> 'lemon', sanitized for use as a Python variable name."""
    name = os.path.splitext(filename)[0]
    name = re.sub(r"\W", "_", name)
    if name and name[0].isdigit():
        name = f"_{name}"
    return name or "img"


def upload_images(files):
    """Copy this batch's uploaded files into images_folder and report all of them."""
    if not files:
        return "No files uploaded."

    saved = []
    for f in files:
        filename = os.path.basename(f.name)
        dest = os.path.join(images_folder, filename)
        shutil.copy(f.name, dest)
        saved.append(filename)

    file_list = " , ".join(f"`{name}`" for name in saved)
    path_lines_str = "  ".join(
        f'`file_path_{_safe_var_name(name)} = images_folder + "{name}"`'
        for name in saved
    )

    return (
        f"✅ Uploaded: {file_list}\n\n"
        f"use the following prompt: \n\n"
        f"Use attached images and their file paths as  "
        f"{path_lines_str}  "
        f"where images_folder is already defined, do not define it."
    )


def render_manim(code):
    unique_id = str(uuid.uuid4())[:8]
    work_dir = f"/tmp/manim_{unique_id}"
    os.makedirs(work_dir, exist_ok=True)
    scene_path = os.path.join(work_dir, "scene.py")

    # Inject images_folder variable so user code can use it directly
    full_code = f'images_folder = {images_folder!r}\n\n' + code
    with open(scene_path, "w") as f:
        f.write(full_code)

    cmd = [
        sys.executable, "-m", "manim", scene_path, "MainScene",
        "--media_dir", work_dir,
        "-q", "m",
        "-r", f"{VIDEO_WIDTH},{VIDEO_HEIGHT}",  # force 3:4 aspect ratio
    ]

    # DEBUG: log what we're about to run
    print("=" * 60)
    print(f"[DEBUG] work_dir: {work_dir}")
    print(f"[DEBUG] scene_path: {scene_path}")
    print(f"[DEBUG] cmd: {' '.join(cmd)}")
    print("[DEBUG] --- scene.py contents ---")
    print(full_code)
    print("[DEBUG] --- end scene.py ---")
    print("=" * 60)

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120, cwd=work_dir)
    except subprocess.TimeoutExpired as e:
        # DEBUG
        print("[DEBUG] Rendering timed out.")
        print(f"[DEBUG] partial stdout: {e.stdout}")
        print(f"[DEBUG] partial stderr: {e.stderr}")
        return None, "❌ Rendering timed out."

    # DEBUG: full subprocess output, return code, and work_dir tree
    print(f"[DEBUG] return code: {result.returncode}")
    print("[DEBUG] --- STDOUT ---")
    print(result.stdout)
    print("[DEBUG] --- STDERR ---")
    print(result.stderr)
    print("[DEBUG] --- work_dir tree ---")
    for root, dirs, files in os.walk(work_dir):
        for f in files:
            print(os.path.join(root, f))
    print("[DEBUG] --- end tree ---")

    for root, dirs, files in os.walk(work_dir):
        for f in files:
            if f.endswith(".mp4"):
                return os.path.join(root, f), "✅ Done!"

    # Return full stdout+stderr (not truncated) plus return code so it shows in the UI too
    return None, f"❌ Error (code {result.returncode}):\n\n**stdout:**\n```\n{result.stdout}\n```\n\n**stderr:**\n```\n{result.stderr}\n```"


default_code = """from manim import *
from math import *

class MainScene(Scene):
    def construct(self):
        self.camera.background_color = WHITE
        txt = Text("Hello!", color = BLACK)
        self.play(FadeIn(txt))
        self.wait()
"""

# Clear cache every hour (3600s), remove files older than 1 day (86400s)
with gr.Blocks(title="Manim Renderer", delete_cache=(3600, 43200)) as demo:
    gr.Markdown("# 🎬 Manim Renderer")

    code = gr.Code(
        value=default_code,
        language="python",
        label="Scene code",
        lines=20,       # initial visible height
        max_lines=20,   # cap height here — beyond this, scrolls instead of growing
    )

    btn = gr.Button("Render", variant="primary",scale = 3)
    upload_btn = gr.UploadButton(
        "📁 Upload Images",
        file_count="multiple",
        file_types=["image", ".svg"]
    )

    upload_status = gr.Markdown()
    video = gr.Video(label="Output")
    status = gr.Markdown()

    upload_btn.upload(fn=upload_images, inputs=upload_btn, outputs=upload_status)
    btn.click(fn=render_manim, inputs=[code], outputs=[video, status])

demo.launch()