from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse

from backend.app.schemas import (
    HistoryEntryDetailResponse,
    HistoryEntrySummaryResponse,
    OCRMode,
    JobCreatedResponse,
    JobStatusResponse,
)
from backend.app.services.history import HistoryStore
from backend.app.services.jobs import JobStore
from backend.app.services.ocr import OCRService

router = APIRouter()


def get_job_store(request: Request) -> JobStore:
    return request.app.state.job_store


def get_ocr_service(request: Request) -> OCRService:
    return request.app.state.ocr_service


def get_history_store(request: Request) -> HistoryStore:
    return request.app.state.history_store


def normalize_result_format(file_format: str) -> str:
    normalized_format = file_format.lower()
    if normalized_format not in {"txt", "md"}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="txt または md を指定してください。")
    return normalized_format


def build_result_response(output_path: Path, *, output_name: str, file_format: str) -> FileResponse:
    return FileResponse(
        output_path,
        media_type="text/plain; charset=utf-8",
        filename=f"{output_name}.{file_format}",
    )


@router.get("/health")
async def healthcheck() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/ocr", response_model=JobCreatedResponse, status_code=status.HTTP_202_ACCEPTED)
async def create_ocr_job(
    request: Request,
    file: UploadFile = File(...),
    mode: OCRMode = Form(OCRMode.DEFAULT),
) -> JobCreatedResponse:
    try:
        if not file.filename:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="PDF ファイル名が必要です。")
        if not file.filename.lower().endswith(".pdf"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="PDF ファイルのみアップロードできます。",
            )

        payload = await file.read()
        if not payload:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="空のファイルは処理できません。")

        job = await get_ocr_service(request).start_job(
            file_name=file.filename,
            pdf_bytes=payload,
            mode=mode,
        )
        return JobCreatedResponse(job_id=job.job_id, status=job.status, mode=job.mode)
    finally:
        await file.close()


@router.get("/jobs/{job_id}", response_model=JobStatusResponse)
async def get_job_status(request: Request, job_id: str) -> JobStatusResponse:
    settings = request.app.state.settings
    job = await get_job_store(request).get(job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ジョブが見つかりません。")
    return job.to_response(settings.api_prefix)


@router.get("/history", response_model=list[HistoryEntrySummaryResponse])
async def list_history_entries(request: Request) -> list[HistoryEntrySummaryResponse]:
    settings = request.app.state.settings
    entries = await get_history_store(request).list_entries()
    return [entry.to_summary(settings.api_prefix) for entry in entries]


@router.get("/history/{job_id}", response_model=HistoryEntryDetailResponse)
async def get_history_entry(request: Request, job_id: str) -> HistoryEntryDetailResponse:
    settings = request.app.state.settings
    entry = await get_history_store(request).get(job_id)
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="履歴が見つかりません。")
    return entry.to_detail(settings.api_prefix)


@router.get("/jobs/{job_id}/download/{file_format}")
async def download_result(request: Request, job_id: str, file_format: str) -> FileResponse:
    normalized_format = normalize_result_format(file_format)
    job = await get_job_store(request).get(job_id)
    if job is not None:
        output_path = job.result_files.get(normalized_format)
        if output_path is not None and Path(output_path).exists():
            return build_result_response(
                Path(output_path),
                output_name=job.output_name,
                file_format=normalized_format,
            )

    entry = await get_history_store(request).get(job_id)
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ジョブが見つかりません。")

    output_path = entry.get_result_file(normalized_format)
    if not output_path.exists():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="出力ファイルがまだ作成されていません。",
        )

    return build_result_response(
        output_path,
        output_name=entry.output_name,
        file_format=normalized_format,
    )
