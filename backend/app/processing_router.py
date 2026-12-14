from fastapi import APIRouter, HTTPException, Request
from .processing_service import ProcessingError, ProcessingService

router = APIRouter(prefix="/api/processing", tags=["processing"])

@router.post("/{upload_id}")
def process_upload(upload_id: str, request: Request):
    try:
        return request.app.state.processing_service.process(upload_id)
    except ProcessingError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
