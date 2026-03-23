from fastapi import APIRouter

from .endpoints import router as daily_report_endpoint

router = APIRouter()
router.include_router(daily_report_endpoint, prefix="/daily-report", tags=["Daily Report"])
