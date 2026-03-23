from fastapi import APIRouter

from .endpoints import router as policy_endpoint_router

# Create a router for policy-related endpoints
router = APIRouter()

# Include policy-related endpoints
router.include_router(policy_endpoint_router, prefix="/policy", tags=["policy"])

