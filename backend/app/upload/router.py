from fastapi import APIRouter, File, HTTPException, Request, UploadFile, status

from .schemas import UploadResponse
from .service import UploadService, UploadValidationError

router = APIRouter(prefix="/api/uploads", tags=["uploads"])


@router.post("", response_model=UploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_files(request: Request, files: list[UploadFile] = File(...)) -> UploadResponse:
    service: UploadService = request.app.state.upload_service
    try:
        return UploadResponse(files=await service.store_many(files))
    except UploadValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
