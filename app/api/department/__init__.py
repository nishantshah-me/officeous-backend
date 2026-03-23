from fastapi import APIRouter

from .endpoints import router as department_endpoint_router

# Create a router for asset-related endpoints
router = APIRouter()

# Include asset-related endpoints
router.include_router(department_endpoint_router, prefix="/department", tags=["department"])