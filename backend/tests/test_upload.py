from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app
from app.upload.service import UploadService


class RecordingRepository:
    def __init__(self):
        self.documents = []

    def create(self, metadata):
        self.documents.append(metadata)


PDF = b"%PDF-1.7\nsynthetic test fixture"
PNG = b"\x89PNG\r\n\x1a\nsynthetic fixture"


def test_upload_multiple_files_and_persist_verifiable_metadata(tmp_path):
    repository = RecordingRepository()
    client = TestClient(create_app(repository, tmp_path))

    response = client.post("/api/uploads", files=[
        ("files", ("invoice.pdf", PDF, "application/pdf")),
        ("files", ("receipt.png", PNG, "image/png")),
    ])

    assert response.status_code == 201
    uploaded = response.json()["files"]
    assert len(uploaded) == 2
    assert {item["filename"] for item in uploaded} == {"invoice.pdf", "receipt.png"}
    assert all(item["status"] == "stored" and item["id"] for item in uploaded)
    assert len(repository.documents) == 2
    for item in uploaded:
        metadata = next(doc for doc in repository.documents if doc["_id"] == item["id"])
        stored = Path(metadata["stored_path"])
        assert stored.exists()
        assert stored.read_bytes() in (PDF, PNG)
        assert metadata["size_bytes"] == stored.stat().st_size
        assert metadata["status"] == "stored"


def test_rejects_unsupported_type_and_does_not_persist(tmp_path):
    repository = RecordingRepository()
    response = TestClient(create_app(repository, tmp_path)).post("/api/uploads", files={
        "files": ("notes.txt", b"plain text", "text/plain")
    })
    assert response.status_code == 400
    assert repository.documents == []
    assert list(tmp_path.rglob("*")) == []


def test_rejects_mismatched_signature(tmp_path):
    repository = RecordingRepository()
    response = TestClient(create_app(repository, tmp_path)).post("/api/uploads", files={
        "files": ("fake.pdf", b"not a pdf", "application/pdf")
    })
    assert response.status_code == 400
    assert repository.documents == []
    assert list(tmp_path.rglob("*")) == []


def test_rejects_oversized_file(tmp_path):
    repository = RecordingRepository()
    app = create_app(repository, tmp_path)
    app.state.upload_service = UploadService(repository, tmp_path, max_file_size_bytes=8)
    response = TestClient(app).post("/api/uploads", files={
        "files": ("large.pdf", PDF, "application/pdf")
    })
    assert response.status_code == 400
    assert repository.documents == []
    assert list(tmp_path.rglob("*")) == []


def test_repository_failure_removes_local_file(tmp_path):
    class FailingRepository:
        def create(self, metadata):
            raise RuntimeError("database unavailable")

    response = TestClient(
        create_app(FailingRepository(), tmp_path), raise_server_exceptions=False
    ).post("/api/uploads", files={
        "files": ("invoice.pdf", PDF, "application/pdf")
    })
    assert response.status_code == 500
    assert list(tmp_path.rglob("*.pdf")) == []
