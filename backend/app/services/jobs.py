import asyncio
from dataclasses import dataclass, field
from pathlib import Path
from uuid import uuid4

from backend.app.schemas import OCRMode, JobStatus, JobStatusResponse


def sanitize_output_name(file_name: str) -> str:
    stem = Path(file_name).stem.strip().replace("/", "_").replace("\\", "_")
    return stem or "document"


@dataclass(slots=True)
class JobRecord:
    job_id: str
    file_name: str
    output_name: str
    mode: OCRMode
    status: JobStatus
    message: str = "待機中です。"
    progress_current: int = 0
    progress_total: int = 0
    result_text: str | None = None
    output_dir: Path | None = None
    result_files: dict[str, Path] = field(default_factory=dict)
    error_message: str | None = None

    def to_response(self, api_prefix: str) -> JobStatusResponse:
        download_urls = {
            file_format: f"{api_prefix}/jobs/{self.job_id}/download/{file_format}"
            for file_format in self.result_files
        }
        progress_percent = 0
        if self.progress_total:
            progress_percent = int((self.progress_current / self.progress_total) * 100)

        return JobStatusResponse(
            job_id=self.job_id,
            file_name=self.file_name,
            mode=self.mode,
            status=self.status,
            message=self.message,
            progress_current=self.progress_current,
            progress_total=self.progress_total,
            progress_percent=progress_percent,
            result_text=self.result_text,
            output_dir=str(self.output_dir) if self.output_dir else None,
            download_urls=download_urls,
            error_message=self.error_message,
        )


class JobStore:
    def __init__(self) -> None:
        self._jobs: dict[str, JobRecord] = {}
        self._lock = asyncio.Lock()

    async def create(self, file_name: str, mode: OCRMode) -> JobRecord:
        job = JobRecord(
            job_id=uuid4().hex,
            file_name=file_name,
            output_name=sanitize_output_name(file_name),
            mode=mode,
            status=JobStatus.QUEUED,
        )
        async with self._lock:
            self._jobs[job.job_id] = job
        return job

    async def get(self, job_id: str) -> JobRecord | None:
        async with self._lock:
            return self._jobs.get(job_id)

    async def mark_running(self, job_id: str, *, message: str, total_pages: int) -> None:
        async with self._lock:
            job = self._jobs[job_id]
            job.status = JobStatus.RUNNING
            job.message = message
            job.progress_total = total_pages
            job.error_message = None

    async def update_progress(self, job_id: str, *, current: int, message: str) -> None:
        async with self._lock:
            job = self._jobs[job_id]
            job.status = JobStatus.RUNNING
            job.progress_current = current
            job.message = message

    async def complete(
        self,
        job_id: str,
        *,
        result_text: str,
        output_dir: Path,
        result_files: dict[str, Path],
    ) -> None:
        async with self._lock:
            job = self._jobs[job_id]
            job.status = JobStatus.COMPLETED
            job.message = "OCR が完了しました。"
            job.progress_current = job.progress_total
            job.result_text = result_text
            job.output_dir = output_dir
            job.result_files = result_files
            job.error_message = None

    async def fail(self, job_id: str, *, user_message: str) -> None:
        async with self._lock:
            job = self._jobs[job_id]
            job.status = JobStatus.FAILED
            job.message = "OCR に失敗しました。"
            job.error_message = user_message
