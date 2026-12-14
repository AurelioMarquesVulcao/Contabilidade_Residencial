"""End-to-end upload/OCR/Mongo test. Requires explicit TEST_MONGODB_URI."""

import os
import uuid
from datetime import date
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient

from app.main import create_app
from app.processing_repository import MongoProcessingRepository
from app.upload.repository import MongoUploadRepository


@pytest.mark.integration
def test_image_upload_ocr_and_mongo_persistence_are_idempotent(tmp_path):
    uri = os.getenv("TEST_MONGODB_URI")
    if not uri:
        pytest.skip("set TEST_MONGODB_URI to a disposable, isolated MongoDB test instance")
    pillow = pytest.importorskip("PIL.Image")
    draw_module = pytest.importorskip("PIL.ImageDraw")

    image = pillow.new("RGB", (1200, 500), "white")
    draw = draw_module.Draw(image)
    font = None
    for font_path in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
    ):
        if os.path.exists(font_path):
            font = pytest.importorskip("PIL.ImageFont").truetype(font_path, 64)
            break
    draw.text((50, 35), "SYNTHETIC MARKET TEST", fill="black", font=font)
    today = date.today()
    draw.text((50, 105), today.strftime("%d/%m/%Y"), fill="black", font=font)
    draw.text((50, 175), "SUBTOTAL R$ 30,00", fill="black", font=font)
    draw.text((50, 245), "DESCONTO R$ 2,10", fill="black", font=font)
    draw.text((50, 315), "TOTAL R$ 27,90", fill="black", font=font)
    draw.text((50, 385), "PIX R$ 27,90", fill="black", font=font)
    stream = BytesIO()
    image.save(stream, format="PNG")

    database_name = f"contabilidade_residencial_test_{uuid.uuid4().hex}"
    client = MongoClient(uri, serverSelectionTimeoutMS=3000)
    database = client[database_name]
    try:
        client.admin.command("ping")
        uploads = database["uploads"]
        processing_repository = MongoProcessingRepository(
            uploads,
            database["documents"],
            database["expenses"],
            database["payments"],
        )
        app = create_app(
            repository=MongoUploadRepository(uploads),
            processing_repository=processing_repository,
            storage_dir=tmp_path,
        )
        with TestClient(app) as web:
            uploaded = web.post(
                "/api/uploads",
                files={"files": ("synthetic-receipt.png", stream.getvalue(), "image/png")},
            )
            assert uploaded.status_code == 201, uploaded.text
            upload_id = uploaded.json()["files"][0]["id"]
            assert uploads.count_documents({"_id": upload_id}) == 1

            first = web.post(f"/api/processing/{upload_id}")
            second = web.post(f"/api/processing/{upload_id}")
            assert first.status_code == second.status_code == 200
            assert first.json()["status"] == "processed"
            assert database["documents"].count_documents({}) == 1
            assert database["expenses"].count_documents({}) == 1
            assert database["payments"].count_documents({}) == 1
            expense = database["expenses"].find_one({})
            document = database["documents"].find_one({})
            payment = database["payments"].find_one({})
            assert expense["amount"] == "27.90"
            assert document["gross_amount"] == "30.00"
            assert document["discount_amount"] == "2.10"
            assert document["discount_validation"] is True
            assert payment["amount"] == "27.90"
            assert payment["document_idempotency_key"] == expense["idempotency_key"]

            records = web.get("/api/expenses").json()["items"]
            assert len(records) == 1
            assert len(records[0]["payments"]) == 1
            insight = web.get(f"/api/insights?month={today:%Y-%m}").json()
            assert insight["count"] == 1
            assert insight["total"] == 27.9
            assert insight["reconciliation"]["matched"] == 1

            statement = pillow.new("RGB", (1200, 300), "white")
            statement_draw = draw_module.Draw(statement)
            statement_draw.text((50, 40), "FATURA DO CARTAO DE CREDITO", fill="black", font=font)
            statement_draw.text((50, 150), "TOTAL DA FATURA R$ 27,90", fill="black", font=font)
            statement_stream = BytesIO()
            statement.save(statement_stream, format="PNG")
            statement_upload = web.post(
                "/api/uploads",
                files={"files": ("synthetic-statement.png", statement_stream.getvalue(), "image/png")},
            )
            statement_id = statement_upload.json()["files"][0]["id"]
            statement_result = web.post(f"/api/processing/{statement_id}").json()
            assert statement_result["document_type"] == "extrato"
            assert statement_result["purchase_amount"] is None
            assert database["expenses"].count_documents({}) == 1
    finally:
        client.drop_database(database_name)
        client.close()
