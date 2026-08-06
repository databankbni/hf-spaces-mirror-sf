import os
import time
from collections import defaultdict

import requests
from flask import Flask, render_template, request, jsonify
from apscheduler.schedulers.background import BackgroundScheduler

app = Flask(__name__)

rate_limit_store = defaultdict(list)
RATE_LIMIT = 5
RATE_WINDOW = 3600


def get_client_ip():
    return request.headers.get("X-Forwarded-For", request.remote_addr)


def is_rate_limited(ip):
    now = time.time()
    rate_limit_store[ip] = [t for t in rate_limit_store[ip] if now - t < RATE_WINDOW]
    if len(rate_limit_store[ip]) >= RATE_LIMIT:
        return True
    rate_limit_store[ip].append(now)
    return False


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/health")
def health():
    return jsonify({"status": "ok"}), 200


@app.route("/api/contact", methods=["POST"])
def contact():
    ip = get_client_ip()
    if is_rate_limited(ip):
        return jsonify({"error": "Too many requests. Please try again later."}), 429

    data = request.get_json()
    if not data:
        return jsonify({"error": "Invalid request."}), 400

    name = data.get("name", "").strip()
    email = data.get("email", "").strip()
    message = data.get("message", "").strip()

    if not name or not email or not message:
        return jsonify({"error": "All fields are required."}), 400

    contact_email = os.environ.get("CONTACT_EMAIL")
    resend_key = os.environ.get("RESEND_API_KEY")

    if not contact_email or not resend_key:
        print("[CONTACT] ERROR: CONTACT_EMAIL or RESEND_API_KEY not set in secrets")
        return jsonify({"error": "Contact service is not configured."}), 500

    try:
        print(f"[CONTACT] Sending email from {name} ({email})...")
        response = requests.post(
            "https://api.resend.com/emails",
            headers={
                "Authorization": f"Bearer {resend_key}",
                "Content-Type": "application/json",
            },
            json={
                "from": "Portfolio Contact <onboarding@resend.dev>",
                "to": [contact_email],
                "subject": f"Portfolio Contact: {name}",
                "text": f"Name: {name}\nEmail: {email}\n\nMessage:\n{message}",
                "reply_to": email,
            },
            timeout=10,
        )

        if response.status_code == 200:
            print(f"[CONTACT] SUCCESS: Email sent from {name} ({email})")
            return jsonify({"success": "Message sent successfully!"}), 200
        else:
            print(f"[CONTACT] FAILED: {response.status_code} {response.text}")
            return jsonify({"error": f"Failed: {response.text}"}), 500
    except Exception as e:
        import traceback
        print(f"[CONTACT] FAILED: {str(e)}")
        traceback.print_exc()
        return jsonify({"error": f"Failed: {str(e)}"}), 500


def keep_alive():
    space_url = os.environ.get("SPACE_URL", "http://localhost:7860")
    try:
        requests.get(f"{space_url}/health", timeout=10)
    except Exception:
        pass


scheduler = BackgroundScheduler()
scheduler.add_job(keep_alive, "interval", hours=23)
scheduler.start()


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(line_buffering=True)
    app.run(host="0.0.0.0", port=7860)
