from fastapi import APIRouter

from .endpoints import router as blog_endpoint_router

# Create a router for blog-related endpoints
router = APIRouter()

# Include blog-related endpoints
router.include_router(blog_endpoint_router, prefix="/blog", tags=["blog"])