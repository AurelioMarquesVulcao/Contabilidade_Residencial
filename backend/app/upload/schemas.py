from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class UploadedFileResult(BaseModel):
    id: str
    filename: str
    content_type: str
    size_bytes: int = Field(gt=0)
    status: Literal["stored"] = "stored"
    created_at: datetime


class UploadResponse(BaseModel):
    files: list[UploadedFileResult]
