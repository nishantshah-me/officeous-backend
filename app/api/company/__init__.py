from fastapi import APIRouter

from .endpoints import router as company_endpoint_router

# Create a router for company-related endpoints
router = APIRouter()

# Include company-related endpoints
router.include_router(company_endpoint_router, prefix="/company", tags=["company"])

