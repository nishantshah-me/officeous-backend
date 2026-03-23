from fastapi import APIRouter

from .endpoints import router as permission_endpoint_router

router = APIRouter()
router.include_router(permission_endpoint_router, prefix="/permissions", tags=["permissions"])

