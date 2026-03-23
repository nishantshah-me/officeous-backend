from fastapi import APIRouter

from .endpoints import router as endpoint

# Create a router for policy-related endpoints
router = APIRouter()

# Include policy-related endpoints
router.include_router(endpoint, prefix="/timelog", tags=["Timelog"])

