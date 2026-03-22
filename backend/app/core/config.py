from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "PDF OCR Extractor"
    api_prefix: str = "/api"
    cors_origins: str = "http://localhost:8080,http://localhost:5173"
    output_root: Path = Path("output")
    temp_root: Path = Path("tmp")
    history_db_path: Path = Path("output/history.sqlite3")
    ollama_base_url: str = "http://host.docker.internal:11434"
    ollama_model: str = "glm-ocr:latest"
    ollama_timeout_seconds: int = 180
    ollama_keep_alive: str = "0s"
    enable_layout: bool = False
    pdf_render_scale: float = 2.0
    pdf_max_image_dimension: int = 1536
    ocr_prompt_plain: str = (
        "You are an OCR engine. Extract all readable text from this page in the source "
        "language. Return only the extracted text. Do not summarize. Do not add notes."
    )
    ocr_prompt_layout: str = (
        "You are an OCR engine. Extract all readable text from this page and preserve "
        "the layout with Markdown when it improves readability. Return only the "
        "extracted content without commentary."
    )
    ocr_prompt_paper: str = (
        "You are an OCR engine for academic papers. Extract only the main body text "
        "from this page. Keep the title, abstract, section headings, paragraphs, and "
        "equation text that are part of the main reading flow. Exclude headers, "
        "footers, page numbers, running heads, line numbers, footnotes, endnotes, "
        "marginal notes, editor annotations, references, bibliography entries, "
        "author affiliations, and figure or table captions unless they are embedded "
        "inside the main paragraph flow. Return only the extracted body text without "
        "commentary."
    )

    def ensure_directories(self) -> None:
        self.output_root.mkdir(parents=True, exist_ok=True)
        self.temp_root.mkdir(parents=True, exist_ok=True)
        self.history_db_path.parent.mkdir(parents=True, exist_ok=True)

    @property
    def cors_origins_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
