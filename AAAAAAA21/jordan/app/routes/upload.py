from __future__ import annotations

import logging

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app.config import settings
from app.services.lab_report_service import lab_report_service
from app.services.phi_service import phi_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["upload"])


@router.post("/upload/lab-report")
async def upload_lab_report(
    file: UploadFile = File(...),
    session_id: str = Form(default="anonymous"),
) -> dict:
    raw_filename = (file.filename or "lab-report").strip()
    logger.info(
        "Lab report upload session=%s filename_len=%d contains_phi=%s",
        session_id,
        len(raw_filename),
        phi_filename.contains_phi,
    )

    try:
        file_bytes = await file.read()
        result = await lab_report_service.process(
            file_bytes,
            raw_filename,
            max_bytes=settings.max_upload_bytes,
        )
        logger.info(
            "Lab report processed session=%s chars=%d contains_phi=%s",
            session_id,
            result.get("chars_extracted", 0),
            result.get("contains_phi", False),
        )
        return result
    except ValueError as e:
        logger.warning("Lab report rejected session=%s: %s", session_id, e)
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        logger.exception("Lab report failed session=%s", session_id)
        raise HTTPException(status_code=500, detail=f"Lab report processing failed: {e}") from e
