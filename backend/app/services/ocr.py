import asyncio
import logging
import re
import shutil
import tempfile
from pathlib import Path

import fitz

from backend.app.core.config import Settings
from backend.app.core.errors import AppError
from backend.app.schemas import OCRMode
from backend.app.services.history import HistoryStore
from backend.app.services.jobs import JobRecord, JobStore
from backend.app.services.ollama import OllamaClient

logger = logging.getLogger(__name__)
FOOTNOTE_MARKER_PATTERN = re.compile(r"^(?:\(?\d+\)?[.)]?|\[\d+\]|[*\u2020\u2021]+)\s+\S")


def build_markdown_result(file_name: str, page_texts: list[str]) -> str:
    page_sections = [
        f"## Page {index}\n\n{text.strip()}"
        for index, text in enumerate(page_texts, start=1)
        if text.strip()
    ]
    sections = "\n\n".join(page_sections)
    return f"# OCR Result\n\nSource: `{file_name}`\n\n{sections}\n"


def strip_paper_annotations(page_text: str) -> str:
    paragraphs = [paragraph.strip() for paragraph in page_text.split("\n\n") if paragraph.strip()]
    while len(paragraphs) > 1 and is_annotation_paragraph(paragraphs[-1]):
        paragraphs.pop()
    return "\n\n".join(paragraphs)


def is_annotation_paragraph(paragraph: str) -> bool:
    normalized = " ".join(line.strip() for line in paragraph.splitlines() if line.strip())
    if not normalized:
        return False
    if normalized.isdigit() and len(normalized) <= 6:
        return True
    if len(normalized) > 280:
        return False
    return bool(FOOTNOTE_MARKER_PATTERN.match(normalized))


class OCRService:
    def __init__(
        self,
        *,
        settings: Settings,
        job_store: JobStore,
        history_store: HistoryStore,
        ollama_client: OllamaClient,
    ) -> None:
        self._settings = settings
        self._job_store = job_store
        self._history_store = history_store
        self._ollama_client = ollama_client
        self._tasks: set[asyncio.Task[None]] = set()

    async def start_job(self, *, file_name: str, pdf_bytes: bytes, mode: OCRMode) -> JobRecord:
        job = await self._job_store.create(file_name, mode)
        task = asyncio.create_task(
            self._process_document(
                job_id=job.job_id,
                file_name=file_name,
                output_name=job.output_name,
                mode=mode,
                pdf_bytes=pdf_bytes,
            )
        )
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return job

    async def _process_document(
        self,
        *,
        job_id: str,
        file_name: str,
        output_name: str,
        mode: OCRMode,
        pdf_bytes: bytes,
    ) -> None:
        temp_dir = Path(tempfile.mkdtemp(prefix=f"{job_id}-", dir=self._settings.temp_root))
        pdf_path = temp_dir / "source.pdf"
        document: fitz.Document | None = None

        try:
            pdf_path.write_bytes(pdf_bytes)
            document = fitz.open(pdf_path)
            total_pages = document.page_count
            if total_pages == 0:
                raise AppError("PDF にページがありません。")

            await self._job_store.mark_running(
                job_id,
                message="PDF を解析しています。",
                total_pages=total_pages,
            )

            page_texts: list[str] = []
            for page_index in range(total_pages):
                await self._job_store.update_progress(
                    job_id,
                    current=page_index,
                    message=f"{page_index + 1}/{total_pages} ページを {mode.value} モードで OCR しています。",
                )
                page_text = await self._extract_page_text(
                    document=document,
                    page_index=page_index,
                    total_pages=total_pages,
                    mode=mode,
                )
                if mode == OCRMode.PAPER:
                    page_text = strip_paper_annotations(page_text)
                page_texts.append(page_text.strip())
                await self._job_store.update_progress(
                    job_id,
                    current=page_index + 1,
                    message=f"{page_index + 1}/{total_pages} ページを処理しました。",
                )

            full_text = "\n\n".join(filter(None, page_texts))
            output_dir = self._settings.output_root / output_name
            output_dir.mkdir(parents=True, exist_ok=True)

            txt_path = output_dir / "result.txt"
            md_path = output_dir / "result.md"
            txt_path.write_text(full_text, encoding="utf-8")
            md_path.write_text(build_markdown_result(file_name, page_texts), encoding="utf-8")
            await self._history_store.save(
                job_id=job_id,
                file_name=file_name,
                output_name=output_name,
                mode=mode,
                output_dir=output_dir,
                txt_path=txt_path,
                md_path=md_path,
                result_text=full_text,
            )

            await self._job_store.complete(
                job_id,
                result_text=full_text,
                output_dir=output_dir,
                result_files={"txt": txt_path, "md": md_path},
            )
        except AppError as exc:
            logger.exception(exc.log_message)
            await self._job_store.fail(job_id, user_message=exc.user_message)
        except Exception as exc:  # pragma: no cover - fallback path
            logger.exception("Unexpected OCR failure for job %s", job_id)
            await self._job_store.fail(
                job_id,
                user_message="OCR の実行に失敗しました。入力ファイルとログを確認してください。",
            )
        finally:
            if document is not None:
                document.close()
            shutil.rmtree(temp_dir, ignore_errors=True)

    async def _extract_page_text(
        self,
        *,
        document: fitz.Document,
        page_index: int,
        total_pages: int,
        mode: OCRMode,
    ) -> str:
        fallback_limits = [self._settings.pdf_max_image_dimension, 1280, 1024, 768, 512]

        for attempt_index, max_dimension_limit in enumerate(dict.fromkeys(fallback_limits), start=1):
            image_bytes = self._render_page(
                document=document,
                page_index=page_index,
                max_dimension_limit=max_dimension_limit,
            )
            try:
                return await self._ollama_client.extract_text(
                    image_bytes=image_bytes,
                    page_number=page_index + 1,
                    total_pages=total_pages,
                    mode=mode,
                )
            except AppError as exc:
                is_runner_assertion = "GGML_ASSERT" in exc.log_message
                is_last_attempt = attempt_index == len(dict.fromkeys(fallback_limits))
                if not is_runner_assertion or is_last_attempt:
                    raise
                logger.warning(
                    "Retrying page %s with smaller OCR input after Ollama runner failure: %s",
                    page_index + 1,
                    exc.log_message,
                )

        raise AppError("OCR の実行に失敗しました。入力ファイルとログを確認してください。")

    def _render_page(
        self,
        *,
        document: fitz.Document,
        page_index: int,
        max_dimension_limit: int | None = None,
    ) -> bytes:
        page = document.load_page(page_index)
        page_width = float(page.rect.width)
        page_height = float(page.rect.height)
        target_scale = self._settings.pdf_render_scale
        max_dimension = max(page_width, page_height) * target_scale
        max_dimension_limit = max_dimension_limit or self._settings.pdf_max_image_dimension

        if max_dimension > max_dimension_limit:
            target_scale = max_dimension_limit / max(page_width, page_height)
            logger.info(
                "Reducing OCR render scale for page %s from %.2f to %.2f to stay within %spx",
                page_index + 1,
                self._settings.pdf_render_scale,
                target_scale,
                max_dimension_limit,
            )

        matrix = fitz.Matrix(target_scale, target_scale)
        pixmap = page.get_pixmap(matrix=matrix, alpha=False)
        return pixmap.tobytes("png")
