import re
from fastapi import APIRouter, HTTPException, Query, Request
from .service import RecordsService

router = APIRouter(prefix="/api", tags=["records"])

@router.get("/expenses")
def expenses(request: Request, limit: int = Query(100, ge=1, le=100)):
    return RecordsService(request.app.state.records_repository).expenses(limit)

@router.get("/insights")
def insights(request: Request, month: str = Query(...)):
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
        raise HTTPException(status_code=422, detail="month deve usar YYYY-MM")
    return RecordsService(request.app.state.records_repository).insights(month)
