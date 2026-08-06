"""
Scorpion AI - Main FastAPI Application
Handles UI serving, file downloads, and autonomous agent streaming.
"""

import os
import logging
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware

from utils.agent import ScorpionAgent

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("scorpion.app")

# Initialize FastAPI
app = FastAPI(
    title="Scorpion AI",
    description="Autonomous AI Agent with advanced browsing and tool execution",
    version="1.0.0"
)

# Allow all origins for Hugging Face Space compatibility
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Workspace directory for file operations and downloads
WORKSPACE_DIR = "/app/workspace"
os.makedirs(WORKSPACE_DIR, exist_ok=True)
logger.info(f"Workspace initialized at: {WORKSPACE_DIR}")

# Initialize the Autonomous Agent
agent = ScorpionAgent()

# --- ROUTES ---

@app.get("/", response_class=HTMLResponse)
async def serve_ui():
    """Serve the main frontend UI"""
    ui_path = os.path.join(os.path.dirname(__file__), "index.html")
    if not os.path.exists(ui_path):
        raise HTTPException(status_code=404, detail="index.html not found")
    
    with open(ui_path, "r", encoding="utf-8") as f:
        return f.read()

@app.get("/health")
async def health_check():
    """Health check endpoint for Hugging Face"""
    return {"status": "healthy", "workspace": WORKSPACE_DIR}

@app.get("/download/{file_path:path}")
async def download_file(file_path: str):
    """
    Serve files from the workspace directory.
    Includes path traversal protection to prevent directory escape attacks.
    """
    # Normalize path and ensure it stays within the workspace
    safe_path = os.path.normpath(os.path.join(WORKSPACE_DIR, file_path))
    
    if not safe_path.startswith(os.path.normpath(WORKSPACE_DIR)):
        raise HTTPException(status_code=403, detail="Access denied: Invalid path")
        
    if not os.path.exists(safe_path):
        raise HTTPException(status_code=404, detail="File not found")
        
    if not os.path.isfile(safe_path):
        raise HTTPException(status_code=400, detail="Not a file")

    logger.info(f"File download requested: {file_path}")
    return FileResponse(
        safe_path, 
        filename=os.path.basename(safe_path),
        media_type="application/octet-stream"
    )

@app.post("/api/chat")
async def chat_endpoint(request: Request):
    """
    Main chat endpoint. 
    Receives user message and returns a Server-Sent Events (SSE) stream 
    for real-time agent thoughts, tool executions, and final responses.
    """
    try:
        data = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload")

    user_message = data.get("message", "").strip()
    session_id = data.get("session_id", "default")

    if not user_message:
        # Return an empty SSE stream with an error
        async def error_stream():
            yield 'event: error\ndata: Empty message received\n\n'
            yield 'event: done\ndata: \n\n'
        return StreamingResponse(error_stream(), media_type="text/event-stream")

    logger.info(f"New chat request | Session: {session_id} | Message: {user_message[:50]}...")

    # Stream the agent's ReAct loop
    return StreamingResponse(
        agent.run_agent(user_message, session_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no" # Crucial for Nginx/proxies to disable buffering
        }
    )

# --- LIFECYCLE EVENTS ---

@app.on_event("shutdown")
async def shutdown_event():
    """Clean up resources on shutdown"""
    logger.info("Shutting down Scorpion AI...")
    # Playwright browser will be garbage collected, 
    # but we can add explicit cleanup here if needed in the future.