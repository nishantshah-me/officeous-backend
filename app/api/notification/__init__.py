from fastapi import APIRouter

from .endpoints import router as notification_endpoint_router

# Create a router for policy-related endpoints
router = APIRouter()

# Include policy-related endpoints
router.include_router(notification_endpoint_router, prefix="/notifications", tags=["notifications"])

