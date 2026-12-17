import os
import logging
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pymongo import MongoClient
from pymongo.errors import PyMongoError
from dotenv import load_dotenv

from .upload.repository import MongoUploadRepository
from .upload.router import router
from .upload.service import UploadService
from .processing_repository import MongoProcessingRepository
from .processing_router import router as processing_router
from .processing_service import ProcessingService
from .records_api.repository import MongoRecordsRepository
from .records_api.router import router as records_router
from .receipts import router as receipts_router


def create_app(repository=None, storage_dir: Path | None = None, processing_repository=None, records_repository=None) -> FastAPI:
    load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)
    app = FastAPI(title="Contabilidade Residencial API")

    @app.exception_handler(PyMongoError)
    async def handle_database_error(request: Request, exc: PyMongoError) -> JSONResponse:
        return JSONResponse(status_code=503, content={"detail": "Banco de dados indisponível. Confira a configuração do MongoDB."})

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logging.getLogger(__name__).exception(
            "Unhandled API error for %s %s", request.method, request.url.path
        )
        return JSONResponse(
            status_code=500,
            content={"detail": "Erro interno ao processar a solicitação.", "code": "internal_server_error"},
        )

    database = None
    if repository is None or processing_repository is None:
        mongo_uri = (
            os.getenv("MONGODB_URI")
            or os.getenv("CONTABILIDADE_RESIDENCIAL_MONGO_DSN")
            or "mongodb://localhost:27017"
        )
        client = MongoClient(mongo_uri, serverSelectionTimeoutMS=3000)
        database = client[os.getenv("MONGODB_DATABASE", "contabilidade_residencial")]
        if repository is None:
            repository = MongoUploadRepository(database["uploads"])
        if processing_repository is None:
            processing_repository = MongoProcessingRepository(
                database["uploads"], database["documents"], database["expenses"], database["payments"]
            )
        app.state.mongo_client = client
        app.state.database = database
    if records_repository is None:
        if processing_repository is not None and all(
            hasattr(processing_repository, name) for name in ("documents", "expenses", "payments")
        ):
            records_repository = MongoRecordsRepository(
                processing_repository.documents,
                processing_repository.expenses,
                processing_repository.payments,
            )
        elif database is not None:
            records_repository = MongoRecordsRepository(
                database["documents"], database["expenses"], database["payments"]
            )
        else:
            records_repository = _EmptyRecordsRepository()
    directory = storage_dir or Path(os.getenv("UPLOAD_STORAGE_DIR", "./data/uploads"))
    app.state.upload_service = UploadService(repository, directory)
    app.state.processing_service = ProcessingService(processing_repository)
    app.state.records_repository = records_repository
    app.state.receipt_documents = database["documents"] if database is not None else None
    app.state.receipt_expenses = database["expenses"] if database is not None else None
    app.state.inventory = database["inventory"] if database is not None else None
    app.include_router(router)
    app.include_router(processing_router)
    app.include_router(records_router)
    app.include_router(receipts_router)

    @app.get("/api/health")
    def health():
        if database is not None:
            database.list_collection_names()
        return {"status": "ok"}
    return app


class _EmptyRecordsRepository:
    """Safe default for apps constructed with injected test repositories."""

    def list_expenses(self, limit, offset=0):
        return []

    def list_month_expenses(self, start, end):
        return []

    def get_related(self, keys):
        return {}, {}


app = create_app()
