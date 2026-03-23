from fastapi import APIRouter

from .endpoints import router as asset_endpoint_router

# Create a router for asset-related endpoints
router = APIRouter()

# Include asset-related endpoints
router.include_router(asset_endpoint_router, prefix="/asset", tags=["asset"])

