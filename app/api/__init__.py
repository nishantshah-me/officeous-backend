
from fastapi import APIRouter

from .asset import router as asset_router
from .blog import router as blog_router
from .company import router as company_router
from .daily_timelog import router as timelog_router
from .daily_report import router as daily_report_router
from .dashboard import router as dashboard_router
from .department import router as department_router
from .document import router as document_router
from .employee import router as users_router
from .notification import router as notification_router
from .permission import router as permission_router
from .policy import router as policy_router
from .project import router as project_router
from .salary import router as salary_router
from .story import router as story_router
from .epic import router as epic_router
from .task import router as task_router
from .resignation import router as resignation_router
from .workflow import router as workflow_router

api_router = APIRouter()

# Include routers for different features
api_router.include_router(users_router)
api_router.include_router(salary_router)
api_router.include_router(asset_router)
api_router.include_router(dashboard_router)
api_router.include_router(document_router)
api_router.include_router(policy_router)
api_router.include_router(blog_router)
api_router.include_router(company_router)
api_router.include_router(notification_router)
api_router.include_router(permission_router)
api_router.include_router(department_router)
api_router.include_router(project_router)
api_router.include_router(epic_router)
api_router.include_router(story_router)
api_router.include_router(task_router)
api_router.include_router(timelog_router)
api_router.include_router(daily_report_router)
api_router.include_router(resignation_router)
api_router.include_router(workflow_router)
