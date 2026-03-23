from fastapi import APIRouter

from .endpoints import router as workflow_endpoint

# Create a router for policy-related endpoints
router = APIRouter()

# Include policy-related endpoints
router.include_router(workflow_endpoint, prefix="/workflow", tags=["Workflow"])
