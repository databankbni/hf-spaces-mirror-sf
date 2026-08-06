from flask import Flask, render_template, request, redirect, url_for, flash, get_flashed_messages
from werkzeug.utils import secure_filename
import os
import uuid
import sys
import importlib.util
from huggingface_hub import hf_hub_download, whoami

# static_url_path="" makes /style.css, /script.js etc. resolve directly to
# the static/ folder, matching the bare relative hrefs used in the templates
# (e.g. <link href="style.css">, <script src="script.js">) since every page
# route below lives at the root level ("/", "/history.html", etc.)
app = Flask(__name__, static_folder="static", static_url_path="", template_folder="templates")
app.secret_key = "peak_accuracy_trustify_key"

PRIVATE_REPO = "sohailkilledar/Trustify_Services"
TOKEN = os.environ.get("HF_TOKEN")
print(f"[*] HF_TOKEN status: {'FOUND, length=' + str(len(TOKEN)) if TOKEN else 'NOT FOUND (empty/None)'}")

try:
    who = whoami(token=TOKEN)
    print(f"[*] Token belongs to account: {who.get('name')}")
    print(f"[*] Token type/auth: {who.get('auth', {})}")
except Exception as e:
    print(f"[*] whoami() failed - token is invalid or malformed: {e}")

def load_private_module(filename, is_service=True):

    try:

        remote_path = f"services/{filename}" if is_service else filename


        path = hf_hub_download(
            repo_id=PRIVATE_REPO,
            filename=remote_path,
            repo_type="space",
            token=TOKEN
        )

        module_name = filename.replace(".py", "")
        spec = importlib.util.spec_from_file_location(module_name, path)
        module = importlib.util.module_from_spec(spec)


        sys.modules[module_name] = module
        if is_service:
            sys.modules[f"services.{module_name}"] = module

        spec.loader.exec_module(module)
        return module
    except Exception as e:
        print(f"[*] Error loading {filename}: {e}")
        return None


print("[*] Loading Root Modules...")
claim_checker = load_private_module("claim_checker.py", is_service=False)

print("[*] Loading Service Modules...")
text_checker = load_private_module("text_checker.py", is_service=True)
image_checker = load_private_module("image_checker.py", is_service=True)
video_checker = load_private_module("video_checker.py", is_service=True)
print("[*] All Private Logic Loaded.")


UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 100 * 1024 * 1024

@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        content_type = request.form.get("type")

        if content_type == "text":
            text = request.form.get("text", "").strip()
            if not text:
                flash("Please enter some text to verify.")
                return redirect(url_for("index"))

            if text_checker:
                result = text_checker.check_text(text)
                return render_template("result.html", result=result)
            else:
                flash("Text Analysis service is currently offline.")
                return redirect(url_for("index"))

        if content_type in ["image", "video"]:
            file = request.files.get("file")
            if not file or file.filename == "":
                flash("No file selected.")
                return redirect(url_for("index"))

            filename = f"{uuid.uuid4()}_{secure_filename(file.filename)}"
            path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
            file.save(path)

            try:
                if content_type == "image" and image_checker:
                    result = image_checker.check_image_hybrid(path)
                elif content_type == "video" and video_checker:
                    result = video_checker.check_video_authenticity(path)
                else:
                    flash("Requested analysis service is unavailable.")
                    return redirect(url_for("index"))
            except Exception as e:
                flash(f"Processing error: {str(e)}")
                return redirect(url_for("index"))
            finally:
                if os.path.exists(path):
                    os.remove(path)

            return render_template("result.html", result=result)

    return render_template("index.html")


# Other pages link to "index.html" as a relative path (not "/"), so that
# exact path needs its own route pointing at the same view function —
# otherwise navigating there from history.html/about.html/login.html 404s.
app.add_url_rule("/index.html", view_func=index, methods=["GET", "POST"])


# --- New pages added by the redesigned frontend ---
# These are plain GET pages: the sidebar in every template links to
# "history.html", "about.html", "login.html" as bare relative paths,
# so the routes must live at these exact root-level paths.

@app.route("/history.html")
def history_page():
    return render_template("history.html")


@app.route("/about.html")
def about_page():
    return render_template("about.html")


@app.route("/login.html")
def login_page():
    return render_template("login.html")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=7860)
