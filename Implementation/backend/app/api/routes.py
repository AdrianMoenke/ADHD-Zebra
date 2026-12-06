import json
import logging
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
from typing import Dict, List
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from pypdf import PdfReader
from starlette.concurrency import run_in_threadpool

from app.core import services
from app.schemas.report import (
    AnnotationUpdate,
    AnnotationCreate,
    BatchResultResponse,
    BatchStatusResponse,
    FileFormat,
    SingleFileStatus,
    UploadResponse,
)


# --- In-memory OCR session store ---

@dataclass
class OcrSession:
    files: List[dict] = field(default_factory=list)


_ocr_sessions: Dict[str, OcrSession] = {}


# --- Pydantic models for new endpoints ---

class FileTextInput(BaseModel):
    file_id: str
    text: str


class StartAnalysisRequest(BaseModel):
    extraction_session_id: str
    files: List[FileTextInput]


router = APIRouter()
logger = logging.getLogger("adhs")

MAX_FILES = 8
MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_TOTAL_BYTES = 40 * 1024 * 1024
MAX_PDF_PAGES = 10
ALLOWED_SUFFIXES = {
    ".pdf",
    ".txt",
    ".png",
    ".jpg",
    ".jpeg",
    ".tif",
    ".tiff",
    ".bmp",
    ".webp",
}


def _has_running_analysis() -> bool:
    for entry in services.file_store.values():
        status = getattr(entry.status, "value", entry.status)
        if status in {"pending", "running"}:
            return True
    return False


async def _read_validated_upload(file: UploadFile, total_so_far: int) -> tuple[bytes, int]:
    filename = file.filename or ""
    # The frontend appends school-year metadata to the transport filename,
    # e.g. ``report.pdf___2_h``. Validate the extension of the original
    # filename instead of treating ``.pdf___2_h`` as the file type.
    original_filename = filename.rsplit("___", 1)[0] if "___" in filename else filename
    suffix = Path(original_filename).suffix.lower()

    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(
            status_code=415,
            detail=f"Dateityp '{suffix or 'unbekannt'}' wird nicht unterstützt.",
        )

    raw_bytes = await file.read(MAX_FILE_BYTES + 1)
    await file.close()

    if not raw_bytes:
        raise HTTPException(status_code=400, detail=f"Die Datei '{filename}' ist leer.")
    if len(raw_bytes) > MAX_FILE_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Die Datei '{filename}' ist größer als 10 MB.",
        )

    new_total = total_so_far + len(raw_bytes)
    if new_total > MAX_TOTAL_BYTES:
        raise HTTPException(
            status_code=413,
            detail="Der gesamte Upload ist größer als 40 MB.",
        )

    if suffix == ".pdf":
        if not raw_bytes.startswith(b"%PDF-"):
            raise HTTPException(status_code=400, detail=f"'{filename}' ist keine gültige PDF-Datei.")
        try:
            reader = PdfReader(BytesIO(raw_bytes))
            if reader.is_encrypted:
                raise HTTPException(
                    status_code=400,
                    detail=f"Die PDF-Datei '{filename}' ist passwortgeschützt.",
                )
            page_count = len(reader.pages)
        except HTTPException:
            raise
        except Exception as exc:
            logger.warning("PDF validation failed for %s: %s", filename, exc)
            raise HTTPException(
                status_code=400,
                detail=f"Die PDF-Datei '{filename}' konnte nicht gelesen werden.",
            ) from exc

        if page_count > MAX_PDF_PAGES:
            raise HTTPException(
                status_code=413,
                detail=f"Die PDF-Datei '{filename}' hat mehr als {MAX_PDF_PAGES} Seiten.",
            )

    return raw_bytes, new_total


@router.post("/upload", response_model=UploadResponse, status_code=202)
async def upload_files(
    background_tasks: BackgroundTasks,
    files: List[UploadFile] = File(...),
    model_mode: str = "llm",
):
    if not files:
        raise HTTPException(status_code=400, detail="Keine Dateien übermittelt.")
    if len(files) > MAX_FILES:
        raise HTTPException(status_code=413, detail=f"Maximal {MAX_FILES} Dateien sind erlaubt.")
    if _has_running_analysis():
        raise HTTPException(
            status_code=429,
            detail="Es läuft bereits eine Analyse. Bitte warten Sie, bis sie abgeschlossen ist.",
        )

    validated_files: list[tuple[UploadFile, bytes]] = []
    total_bytes = 0
    for file in files:
        raw_bytes, total_bytes = await _read_validated_upload(file, total_bytes)
        validated_files.append((file, raw_bytes))

    session_id = uuid4()
    file_ids = []

    # The demo always uses the remote KIT Qwen endpoint. The query parameter is
    # retained for compatibility with the existing frontend.
    model_mode = "llm"

    for file, raw_bytes in validated_files:
        original_name, year, is_half_year = services.extract_filename_info(file.filename or "")
        file_id = uuid4()
        file_ids.append(file_id)

        services.file_store[file_id] = FileFormat(
            session_id=session_id,
            filename=original_name,
            text_content="",
            status="pending",
            progress=0,
            result=None,
            meta_year=year,
            meta_is_half_year=is_half_year,
            model_type=model_mode,
            raw_bytes=raw_bytes,
            content_type=file.content_type,
        )
        background_tasks.add_task(services.process_file, file_id)

    services.upload_sessions[session_id] = file_ids

    return UploadResponse(
        upload_session_id=session_id,
        message=f"{len(file_ids)} Dateien empfangen.",
        file_ids=file_ids,
    )


@router.post("/upload-and-extract")
async def upload_and_extract(
    files: List[UploadFile] = File(...),
    metadata: str = Form(...),  # JSON: [{ year, is_half_year, is_repeating }, ...]
):
    """OCR-only step: extract text and return it for optional user editing."""
    if not files:
        raise HTTPException(status_code=400, detail="Keine Dateien übermittelt.")
    if len(files) > MAX_FILES:
        raise HTTPException(status_code=413, detail=f"Maximal {MAX_FILES} Dateien sind erlaubt.")

    try:
        meta_list = json.loads(metadata)
    except Exception:
        raise HTTPException(status_code=400, detail="Ungültiges metadata-JSON.")

    from app.core.document_reader import extract_uploaded_file_text

    session_id = str(uuid4())
    result_files = []
    total_bytes = 0

    for i, file in enumerate(files):
        raw_bytes, total_bytes = await _read_validated_upload(file, total_bytes)
        file_id = str(uuid4())

        try:
            extracted_text = await run_in_threadpool(
                extract_uploaded_file_text,
                raw_bytes,
                file.filename or "",
                file.content_type,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))

        meta = meta_list[i] if i < len(meta_list) else {}
        result_files.append({
            "file_id": file_id,
            "filename": file.filename or "",
            "extracted_text": extracted_text,
            "year": meta.get("year", 0),
            "is_half_year": meta.get("is_half_year", False),
            "is_repeating": meta.get("is_repeating", False),
        })

    _ocr_sessions[session_id] = OcrSession(files=result_files)
    return {
        "extraction_session_id": session_id,
        "files": [
            {"file_id": f["file_id"], "filename": f["filename"], "extracted_text": f["extracted_text"]}
            for f in result_files
        ],
    }


@router.post("/start-analysis", response_model=UploadResponse, status_code=202)
async def start_analysis(
    background_tasks: BackgroundTasks,
    body: StartAnalysisRequest,
):
    """Start annotation analysis on (possibly user-edited) extracted text."""
    session = _ocr_sessions.get(body.extraction_session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session nicht gefunden.")

    if _has_running_analysis():
        raise HTTPException(
            status_code=429,
            detail="Es läuft bereits eine Analyse. Bitte warten Sie, bis sie abgeschlossen ist.",
        )

    upload_session_id = uuid4()
    file_ids = []

    # Build a lookup from original session so we have metadata
    orig_by_id = {f["file_id"]: f for f in session.files}

    for file_input in body.files:
        orig = orig_by_id.get(file_input.file_id)
        if orig is None:
            raise HTTPException(
                status_code=400,
                detail=f"Unbekannte file_id: {file_input.file_id}",
            )

        file_id = uuid4()
        file_ids.append(file_id)

        services.file_store[file_id] = FileFormat(
            session_id=upload_session_id,
            filename=orig["filename"],
            text_content=file_input.text,  # use (possibly edited) text
            status="pending",
            progress=0,
            result=None,
            meta_year=orig.get("year", 0),
            meta_is_half_year=orig.get("is_half_year", False),
            model_type="llm",
            raw_bytes=None,
            content_type=None,
        )
        background_tasks.add_task(services.process_file, file_id)

    services.upload_sessions[upload_session_id] = file_ids

    # Clean up OCR session now that we've consumed it
    del _ocr_sessions[body.extraction_session_id]

    return UploadResponse(
        upload_session_id=upload_session_id,
        message=f"{len(file_ids)} Dateien empfangen.",
        file_ids=file_ids,
    )


@router.get("/session_status/{session_id}", response_model=BatchStatusResponse)
async def get_status(session_id: UUID):
    if session_id not in services.upload_sessions:
        raise HTTPException(404, "Session unbekannt")

    file_ids = services.upload_sessions[session_id]
    statuses = []
    total_progress = 0

    for file_id in file_ids:
        data = services.file_store.get(file_id)
        if data:
            statuses.append(
                SingleFileStatus(
                    file_id=file_id,
                    filename=data.filename,
                    status=data.status,
                    progress=data.progress,
                    error_message=getattr(data, "error_message", None),
                )
            )
            total_progress += data.progress

    average_progress = int(total_progress / len(file_ids)) if file_ids else 0
    is_done = (
        all(status.status in ("done", "failed") for status in statuses)
        and len(statuses) > 0
    )

    return BatchStatusResponse(
        upload_session_id=session_id,
        overall_status="completed" if is_done else "processing",
        overall_progress=average_progress,
        files=statuses,
    )


@router.get("/file_status/{file_id}", response_model=SingleFileStatus)
async def get_single_file_status(file_id: UUID):
    data = services.file_store.get(file_id)
    if not data:
        raise HTTPException(404, "Datei unbekannt")
    return SingleFileStatus(
        file_id=file_id,
        filename=data.filename,
        status=data.status,
        progress=data.progress,
        error_message=getattr(data, "error_message", None),
    )


@router.get("/results/{session_id}", response_model=BatchResultResponse)
async def get_results(session_id: UUID):
    if session_id not in services.upload_sessions:
        raise HTTPException(404, "Session unbekannt")

    file_ids = services.upload_sessions[session_id]
    finished_results = []
    for file_id in file_ids:
        data = services.file_store.get(file_id)
        if data and data.status == "done" and data.result:
            finished_results.append(data.result)

    metrics = services.calculate_aggregation(finished_results)
    return BatchResultResponse(
        upload_session_id=session_id,
        aggregated_metrics=metrics,
        file_results=finished_results,
    )


@router.put("/files/{file_id}/annotations/{annotation_id}")
async def update_annotation(file_id: UUID, annotation_id: UUID, update: AnnotationUpdate):
    update_data = update.model_dump(exclude_unset=True)
    file_result, aggregated_metrics = services.update_annotation_in_store(
        file_id, annotation_id, update_data
    )

    if not file_result:
        raise HTTPException(status_code=404, detail="File or annotation not found")

    return {
        "status": "success",
        "file_metrics": file_result.file_metrics,
        "aggregated_metrics": aggregated_metrics,
    }

@router.post("/files/{file_id}/annotations")
async def create_annotation(file_id: UUID, annotation: AnnotationCreate):
    file_result, aggregated_metrics = services.create_annotation_in_store(
        file_id, annotation.model_dump()
    )
    if not file_result:
        raise HTTPException(status_code=404, detail="File not found")
    return {
        "status": "success",
        "annotation": file_result.content.annotations[-1],
        # Vollständige Liste, weil überlappende Annotationen dabei aufgeteilt werden
        "annotations": file_result.content.annotations,
        "file_metrics": file_result.file_metrics,
        "aggregated_metrics": aggregated_metrics,
    }


@router.delete("/files/{file_id}/annotations/{annotation_id}")
async def delete_annotation(file_id: UUID, annotation_id: UUID):
    file_result, aggregated_metrics = services.delete_annotation_in_store(file_id, annotation_id)
    if not file_result:
        raise HTTPException(status_code=404, detail="File or annotation not found")
    return {
        "status": "success",
        "file_metrics": file_result.file_metrics,
        "aggregated_metrics": aggregated_metrics,
    }


@router.get("/system/llm_status")
async def check_llm_status():
    try:
        from app.ml.inference_llm import adhd_engine
        from app.ml.report_v31_adapter import (
            REPORT_PIPELINE_V31_DEMO,
            configured_report_pipeline,
            get_v31_demo_adapter,
        )

        report_pipeline = configured_report_pipeline()
        adapter_status = {}
        if report_pipeline == REPORT_PIPELINE_V31_DEMO:
            adapter_status = get_v31_demo_adapter().validate_configuration()

        connection = await run_in_threadpool(adhd_engine.client.connection_status)
        if connection["status"] == "ok":
            return {
                "status": "ok",
                "model": adhd_engine.client.model,
                "api_response": connection.get("api_response", {}),
                "configured_pipeline": report_pipeline,
                **adapter_status,
            }
        return {**connection, "configured_pipeline": report_pipeline}
    except Exception as exc:
        logger.exception("KI-Toolbox status check failed")
        return {
            "status": "error",
            "details": (
                "Die konfigurierte Analyse-Pipeline ist nicht einsatzbereit: "
                f"{exc}"
            ),
        }
