from fastapi import FastAPI
import uvicorn
import os
import json
import worker
from contextlib import asynccontextmanager
from fastapi.responses import PlainTextResponse

DATA_DIR = os.environ.get("DATA_DIR", "/data")
MANIFEST_PATH = os.path.join(DATA_DIR, "manifest.json")
LOG_PATH = os.path.join(DATA_DIR, "worker.log")

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Start the worker thread
    worker.start_worker()
    yield
    # Shutdown logic if needed

app = FastAPI(lifespan=lifespan)

@app.get("/")
def get_status():
    if os.path.exists(MANIFEST_PATH):
        try:
            with open(MANIFEST_PATH, 'r') as f:
                manifest = json.load(f)
                stats = manifest.get("stats", {})
                pending = len([p for p, d in manifest.get("files", {}).items() if d.get("status") == "pending"])
                completed = len([p for p, d in manifest.get("files", {}).items() if d.get("status") == "completed"])
                failed = len([p for p, d in manifest.get("files", {}).items() if d.get("status") == "failed"])
                
                return {
                    "status": "running",
                    "stats": stats,
                    "progress": {
                        "pending": pending,
                        "completed": completed,
                        "failed": failed
                    }
                }
        except:
            return {"status": "loading"}
    return {"status": "initializing"}

@app.get("/logs", response_class=PlainTextResponse)
def get_logs(lines: int = 200):
    if not os.path.exists(LOG_PATH):
        return "No logs available yet."
    try:
        with open(LOG_PATH, 'r', encoding='utf-8') as f:
            all_lines = f.readlines()
            return "".join(all_lines[-lines:])
    except Exception as e:
        return f"Error reading logs: {str(e)}"

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=7860)
