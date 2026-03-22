import base64
from typing import Any

import httpx

from backend.app.core.config import Settings
from backend.app.core.errors import AppError
from backend.app.schemas import OCRMode


class OllamaClient:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def extract_text(
        self,
        *,
        image_bytes: bytes,
        page_number: int,
        total_pages: int,
        mode: OCRMode,
    ) -> str:
        prompt = self._build_prompt(page_number=page_number, total_pages=total_pages, mode=mode)
        payload: dict[str, Any] = {
            "model": self._settings.ollama_model,
            "prompt": prompt,
            "stream": False,
            "keep_alive": self._settings.ollama_keep_alive,
            "images": [base64.b64encode(image_bytes).decode("utf-8")],
        }

        try:
            async with httpx.AsyncClient(
                base_url=self._settings.ollama_base_url,
                timeout=self._settings.ollama_timeout_seconds,
            ) as client:
                response = await client.post("/api/generate", json=payload)
                response.raise_for_status()
        except httpx.ConnectError as exc:
            raise AppError(
                "Ollama に接続できません。事前に起動し、設定値を確認してください。",
                log_message=f"Failed to connect to Ollama: {exc}",
            ) from exc
        except httpx.HTTPStatusError as exc:
            raise AppError(
                "Ollama からエラーが返されました。モデル設定とログを確認してください。",
                log_message=f"Ollama returned HTTP {exc.response.status_code}: {exc.response.text}",
            ) from exc
        except httpx.HTTPError as exc:
            raise AppError(
                "Ollama 呼び出しに失敗しました。接続設定を確認してください。",
                log_message=f"Unexpected Ollama HTTP error: {exc}",
            ) from exc

        response_body = response.json()
        extracted_text = response_body.get("response", "").strip()
        if not extracted_text:
            raise AppError(
                f"{page_number} ページ目の OCR 結果が空でした。",
                log_message=f"Ollama returned empty OCR text for page {page_number}/{total_pages}",
            )
        return extracted_text

    def _build_prompt(self, *, page_number: int, total_pages: int, mode: OCRMode) -> str:
        if mode == OCRMode.PAPER:
            prompt = self._settings.ocr_prompt_paper
        elif self._settings.enable_layout:
            prompt = self._settings.ocr_prompt_layout
        else:
            prompt = self._settings.ocr_prompt_plain
        return f"{prompt}\n\nPage {page_number} of {total_pages}."
