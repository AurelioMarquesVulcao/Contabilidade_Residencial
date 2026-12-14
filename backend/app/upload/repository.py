from datetime import datetime
from typing import Any, Protocol


class UploadRepository(Protocol):
    def create(self, metadata: dict[str, Any]) -> None: ...


class MongoUploadRepository:
    """MongoDB adapter; receives a collection so service/tests stay decoupled."""

    def __init__(self, collection: Any) -> None:
        self._collection = collection

    def create(self, metadata: dict[str, Any]) -> None:
        document = {**metadata, "created_at": metadata["created_at"]}
        self._collection.insert_one(document)


def upload_metadata(
    *, upload_id: str, filename: str, content_type: str, size_bytes: int,
    stored_path: str, created_at: datetime,
) -> dict[str, Any]:
    return {
        "_id": upload_id,
        "filename": filename,
        "content_type": content_type,
        "size_bytes": size_bytes,
        "stored_path": stored_path,
        "status": "stored",
        "created_at": created_at,
    }
