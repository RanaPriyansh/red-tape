from fastapi import APIRouter

from app.api.routes import health, businesses, grants, documents, matching, applications, workflows, rules, templates

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(businesses.router, prefix="/businesses", tags=["businesses"])
api_router.include_router(grants.router, prefix="/grants", tags=["grants"])
api_router.include_router(rules.router, prefix="/rules", tags=["rules"])
api_router.include_router(templates.router, prefix="/templates", tags=["templates"])
api_router.include_router(documents.router, prefix="/documents", tags=["documents"])
api_router.include_router(matching.router, prefix="/matching", tags=["matching"])
api_router.include_router(applications.router, prefix="/applications", tags=["applications"])
api_router.include_router(workflows.router, prefix="/workflows", tags=["workflows"])
