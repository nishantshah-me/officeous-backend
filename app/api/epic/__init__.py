from fastapi import APIRouter

from .endpoints import router as epic_endpoint

router = APIRouter()
router.include_router(epic_endpoint, prefix="/epic", tags=["Epic"])
