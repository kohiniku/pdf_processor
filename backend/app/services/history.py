import asyncio
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from backend.app.schemas import HistoryEntryDetailResponse, HistoryEntrySummaryResponse, OCRMode


def build_preview_text(result_text: str, *, limit: int = 240) -> str:
    normalized = " ".join(result_text.split())
    if not normalized:
        return "抽出結果は空でした。"
    if len(normalized) <= limit:
        return normalized
    return f"{normalized[: limit - 1].rstrip()}…"


@dataclass(slots=True)
class HistoryEntry:
    job_id: str
    file_name: str
    output_name: str
    mode: OCRMode
    output_dir: Path
    txt_path: Path
    md_path: Path
    result_text: str
    created_at: str

    def download_urls(self, api_prefix: str) -> dict[str, str]:
        return {
            "txt": f"{api_prefix}/jobs/{self.job_id}/download/txt",
            "md": f"{api_prefix}/jobs/{self.job_id}/download/md",
        }

    def get_result_file(self, file_format: str) -> Path:
        if file_format == "txt":
            return self.txt_path
        return self.md_path

    def to_summary(self, api_prefix: str) -> HistoryEntrySummaryResponse:
        return HistoryEntrySummaryResponse(
            job_id=self.job_id,
            file_name=self.file_name,
            mode=self.mode,
            created_at=self.created_at,
            output_dir=str(self.output_dir),
            preview_text=build_preview_text(self.result_text),
            download_urls=self.download_urls(api_prefix),
        )

    def to_detail(self, api_prefix: str) -> HistoryEntryDetailResponse:
        return HistoryEntryDetailResponse(
            job_id=self.job_id,
            file_name=self.file_name,
            mode=self.mode,
            created_at=self.created_at,
            output_dir=str(self.output_dir),
            preview_text=build_preview_text(self.result_text),
            download_urls=self.download_urls(api_prefix),
            result_text=self.result_text,
        )


class HistoryStore:
    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._lock = asyncio.Lock()

    async def initialize(self) -> None:
        await asyncio.to_thread(self._initialize_sync)

    async def save(
        self,
        *,
        job_id: str,
        file_name: str,
        output_name: str,
        mode: OCRMode,
        output_dir: Path,
        txt_path: Path,
        md_path: Path,
        result_text: str,
    ) -> None:
        entry = HistoryEntry(
            job_id=job_id,
            file_name=file_name,
            output_name=output_name,
            mode=mode,
            output_dir=output_dir,
            txt_path=txt_path,
            md_path=md_path,
            result_text=result_text,
            created_at=datetime.now(UTC).isoformat(),
        )
        async with self._lock:
            await asyncio.to_thread(self._save_sync, entry)

    async def list_entries(self) -> list[HistoryEntry]:
        async with self._lock:
            rows = await asyncio.to_thread(self._list_rows_sync)
        return [self._row_to_entry(row) for row in rows]

    async def get(self, job_id: str) -> HistoryEntry | None:
        async with self._lock:
            row = await asyncio.to_thread(self._get_row_sync, job_id)
        return None if row is None else self._row_to_entry(row)

    def _initialize_sync(self) -> None:
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS ocr_history (
                    job_id TEXT PRIMARY KEY,
                    file_name TEXT NOT NULL,
                    output_name TEXT NOT NULL,
                    mode TEXT NOT NULL DEFAULT 'default',
                    output_dir TEXT NOT NULL,
                    txt_path TEXT NOT NULL,
                    md_path TEXT NOT NULL,
                    result_text TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(ocr_history)").fetchall()
            }
            if "mode" not in columns:
                connection.execute(
                    "ALTER TABLE ocr_history ADD COLUMN mode TEXT NOT NULL DEFAULT 'default'"
                )
            connection.commit()

    def _save_sync(self, entry: HistoryEntry) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO ocr_history (
                    job_id,
                    file_name,
                    output_name,
                    mode,
                    output_dir,
                    txt_path,
                    md_path,
                    result_text,
                    created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(job_id) DO UPDATE SET
                    file_name = excluded.file_name,
                    output_name = excluded.output_name,
                    mode = excluded.mode,
                    output_dir = excluded.output_dir,
                    txt_path = excluded.txt_path,
                    md_path = excluded.md_path,
                    result_text = excluded.result_text,
                    created_at = excluded.created_at
                """,
                (
                    entry.job_id,
                    entry.file_name,
                    entry.output_name,
                    entry.mode.value,
                    str(entry.output_dir),
                    str(entry.txt_path),
                    str(entry.md_path),
                    entry.result_text,
                    entry.created_at,
                ),
            )
            connection.commit()

    def _list_rows_sync(self) -> list[sqlite3.Row]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT
                    job_id,
                    file_name,
                    output_name,
                    mode,
                    output_dir,
                    txt_path,
                    md_path,
                    result_text,
                    created_at
                FROM ocr_history
                ORDER BY created_at DESC
                """
            ).fetchall()
        return rows

    def _get_row_sync(self, job_id: str) -> sqlite3.Row | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT
                    job_id,
                    file_name,
                    output_name,
                    mode,
                    output_dir,
                    txt_path,
                    md_path,
                    result_text,
                    created_at
                FROM ocr_history
                WHERE job_id = ?
                """,
                (job_id,),
            ).fetchone()
        return row

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self._db_path)
        connection.row_factory = sqlite3.Row
        return connection

    def _row_to_entry(self, row: sqlite3.Row) -> HistoryEntry:
        return HistoryEntry(
            job_id=row["job_id"],
            file_name=row["file_name"],
            output_name=row["output_name"],
            mode=OCRMode(row["mode"]),
            output_dir=Path(row["output_dir"]),
            txt_path=Path(row["txt_path"]),
            md_path=Path(row["md_path"]),
            result_text=row["result_text"],
            created_at=row["created_at"],
        )
