from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import subprocess
import json
import re
import os

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

import threading
import time
import urllib.request

def keep_awake():
    """Background thread to ping the Hugging Face space every 9 minutes to prevent it from sleeping."""
    url = "https://onerajsingh2321-solmates-job-backend.hf.space/health"
    while True:
        try:
            time.sleep(9 * 60) # Sleep for 9 minutes
            urllib.request.urlopen(url, timeout=10)
            print("Self-ping successful. Space kept awake.")
        except Exception as e:
            print(f"Self-ping failed: {e}")

# Start the keep-awake thread
threading.Thread(target=keep_awake, daemon=True).start()

@app.get("/health")
def health():
    return {"status": "ok", "version": "v1.3-playwright-all"}

@app.get("/")
def home():
    return {"status": "ok", "message": "Job Aggregator API running on Hugging Face Spaces! 🚀 v1.3", "scrapers": 11}

@app.get("/api/jobs/search")
def search_jobs(query: str = "", location: str = "", exp: str = "", sal: str = "", shift: str = ""):
    try:
        result = subprocess.run(
            ["python3", "scraper.py", query, location, exp, sal, shift],
            capture_output=True,
            text=True,
            timeout=200,  # 11 scrapers x ~18s avg, 4 parallel batches
            cwd=os.path.dirname(os.path.abspath(__file__))
        )

        stdout: str = result.stdout.strip()
        stderr: str = result.stderr.strip()

        if not stdout:
            if stderr:
                return {"error": "Scraper returned no data", "stderr": stderr[:500]}
            return []

        # Robust JSON extraction — find last [...] array in output
        match = re.search(r'(\[.*\])', stdout, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1))
            except json.JSONDecodeError:
                pass

        # Fallback: parse whole stdout
        try:
            return json.loads(stdout)
        except:
            debug_info = stderr[:300] if stderr else stdout[:300]
            return {"error": "Failed to parse scraper output", "raw": debug_info}

    except subprocess.TimeoutExpired:
        print(f"Scraper timed out: query={query}, location={location}")
        return {"error": "Scraper timed out after 200s. Try a more specific query."}
    except Exception as e:
        print(f"Search API Exception: {str(e)}")
        return {"error": str(e), "trace": "Check server logs for details"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=7860, log_level="info")
