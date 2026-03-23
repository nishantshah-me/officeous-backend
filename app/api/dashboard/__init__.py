from fastapi import APIRouter

from .endpoints import router as dashboard_endpoint_router

# Create a router for asset-related endpoints
router = APIRouter()

# Include asset-related endpoints
router.include_router(dashboard_endpoint_router, prefix="/dashboard", tags=["dashboard"])