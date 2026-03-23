from fastapi import APIRouter

from .endpoints import router as story_endpoint

router = APIRouter()
router.include_router(story_endpoint, prefix="/story", tags=["Story"])
