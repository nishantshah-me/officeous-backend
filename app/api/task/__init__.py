from fastapi import APIRouter

from .endpoints import router as task_endpoint

# Create a router for policy-related endpoints
router = APIRouter()

# Include policy-related endpoints
router.include_router(task_endpoint, prefix="/task", tags=["Task"])

