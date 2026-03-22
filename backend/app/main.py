from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.api.routes import router
from backend.app.core.config import get_settings
from backend.app.core.logging import configure_logging
from backend.app.services.history import HistoryStore
from backend.app.services.jobs import JobStore
from backend.app.services.ollama import OllamaClient
from backend.app.services.ocr import OCRService


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    settings.ensure_directories()
    configure_logging()

    job_store = JobStore()
    history_store = HistoryStore(settings.history_db_path)
    await history_store.initialize()
    ollama_client = OllamaClient(settings)
    ocr_service = OCRService(
        settings=settings,
        job_store=job_store,
        history_store=history_store,
        ollama_client=ollama_client,
    )

    app.state.settings = settings
    app.state.job_store = job_store
    app.state.history_store = history_store
    app.state.ocr_service = ocr_service
    yield


app = FastAPI(title="PDF OCR Extractor", lifespan=lifespan)
settings = get_settings()

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router, prefix=settings.api_prefix)
