from fastapi import APIRouter

from .endpoints import router as project_endpoint

# Create a router for policy-related endpoints
router = APIRouter()

# Include policy-related endpoints
router.include_router(project_endpoint, prefix="/project", tags=["Project"])

