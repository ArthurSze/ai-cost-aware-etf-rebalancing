"""Data endpoints: sample data and CSV upload."""
from __future__ import annotations

from fastapi import APIRouter, File, UploadFile

from backend.app.core.config import ALLOWED_UPLOAD_EXTENSIONS
from backend.app.core.errors import APIError
from backend.app.core.responses import ok
from backend.app.services.data_service import get_sample_summary, parse_price_csv

router = APIRouter(tags=["data"])


@router.get("/api/data/sample")
def data_sample() -> dict:
    return ok(
        get_sample_summary(),
        message="Sample summary loaded (synthetic data, UI testing only).",
    )


@router.post("/api/data/upload")
async def data_upload(file: UploadFile = File(...)) -> dict:
    if not file.filename:
        raise APIError("No file provided.", code="MISSING_FILE")
    ext = "." + (file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else "")
    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        raise APIError(
            f"Unsupported file type '{ext}'. Only {sorted(ALLOWED_UPLOAD_EXTENSIONS)} is accepted.",
            code="UNSUPPORTED_TYPE",
        )

    content = await file.read()
    summary = parse_price_csv(content, file.filename)
    return ok(
        summary,
        message=f"Uploaded and parsed '{file.filename}' successfully.",
    )
