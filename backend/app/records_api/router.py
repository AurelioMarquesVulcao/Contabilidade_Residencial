import re
from fastapi import APIRouter, HTTPException, Query, Request
from .service import RecordsService
from .category_service import CategoryService

router = APIRouter(prefix="/api", tags=["records"])

@router.get("/expenses")
def expenses(
    request: Request,
    limit: int = Query(100, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    return RecordsService(request.app.state.records_repository).expenses(limit, offset)

@router.get("/insights")
def insights(request: Request, month: str = Query(...)):
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
        raise HTTPException(status_code=422, detail="month deve usar YYYY-MM")
    return RecordsService(request.app.state.records_repository).insights(month)

@router.get("/expense-categories")
def expense_categories(request: Request, month: str = Query(...)):
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
        raise HTTPException(status_code=422, detail="month deve usar YYYY-MM")
    return CategoryService(request.app.state.records_repository).summarize(month)
