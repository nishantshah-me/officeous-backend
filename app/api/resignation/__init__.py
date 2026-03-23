# app/api/employee/__init__.py

from fastapi import APIRouter

from .endpoints import router as user_endpoints_router

# Create a router for user-related endpoints
router = APIRouter()

# Include user-related endpoints
router.include_router(user_endpoints_router, prefix="/resignations", tags=["Resignations"])
