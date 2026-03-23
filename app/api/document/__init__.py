from fastapi import APIRouter

from .endpoints import router as document_endpoint_router

# Create a router for asset-related endpoints
router = APIRouter()

# Include asset-related endpoints
router.include_router(document_endpoint_router, prefix="/document", tags=["document"])

