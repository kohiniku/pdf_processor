from enum import StrEnum

from pydantic import BaseModel, Field


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class OCRMode(StrEnum):
    DEFAULT = "default"
    PAPER = "paper"


class JobCreatedResponse(BaseModel):
    job_id: str
    status: JobStatus
    mode: OCRMode


class JobStatusResponse(BaseModel):
    job_id: str
    file_name: str
    mode: OCRMode
    status: JobStatus
    message: str
    progress_current: int
    progress_total: int
    progress_percent: int
    result_text: str | None = None
    output_dir: str | None = None
    download_urls: dict[str, str] = Field(default_factory=dict)
    error_message: str | None = None


class HistoryEntrySummaryResponse(BaseModel):
    job_id: str
    file_name: str
    mode: OCRMode
    created_at: str
    output_dir: str
    preview_text: str
    download_urls: dict[str, str] = Field(default_factory=dict)


class HistoryEntryDetailResponse(HistoryEntrySummaryResponse):
    result_text: str
