from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from app.config import load_config
from app.engine import VisionEngine
from app.state import StateStore


logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
config = load_config()
store = StateStore(config.initial_occupancy)
engine = VisionEngine(config, store)


@asynccontextmanager
async def lifespan(_: FastAPI):
    loop = asyncio.get_running_loop()
    await loop.run_in_executor(None, engine.start)
    yield
    engine.stop()


app = FastAPI(title="Marhaba AI Engine", version="0.1.0", lifespan=lifespan)
origins = [item.strip() for item in os.getenv("ALLOWED_ORIGINS", "http://localhost:3000").split(",") if item.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=False, allow_methods=["GET"], allow_headers=["*"])


@app.get("/health")
def health() -> dict:
    state = store.snapshot()
    online = sum(1 for camera in state["cameras"].values() if camera.get("status") == "online")
    return {"status": "ok", "model": state["model"], "online_cameras": online, "configured_cameras": len(config.cameras)}


@app.get("/api/state")
def state() -> dict:
    return store.snapshot()


@app.get("/api/cameras")
def cameras() -> list[dict]:
    snapshot = store.snapshot()["cameras"]
    return [{"id": camera.id, "name": camera.name, "zone": camera.zone, **snapshot.get(camera.id, {"status": "starting"})} for camera in config.cameras]


@app.websocket("/ws/live")
async def live(websocket: WebSocket) -> None:
    await websocket.accept()
    try:
        while True:
            await websocket.send_json(store.snapshot())
            await asyncio.sleep(0.5)
    except WebSocketDisconnect:
        return


@app.get("/api/cameras/{camera_id}/mjpeg")
async def mjpeg(camera_id: str) -> StreamingResponse:
    if camera_id not in engine.processors:
        raise HTTPException(status_code=404, detail="Unknown or disabled camera")

    async def frames():
        while True:
            jpeg = engine.get_jpeg(camera_id)
            if jpeg:
                yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpeg + b"\r\n"
            await asyncio.sleep(0.08)

    return StreamingResponse(frames(), media_type="multipart/x-mixed-replace; boundary=frame")
