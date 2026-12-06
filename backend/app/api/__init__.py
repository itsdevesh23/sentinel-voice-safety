"""API router registry."""

from fastapi import APIRouter

from backend.app.api.routes_analytics import router as analytics_router
from backend.app.api.routes_conversations import router as conversations_router
from backend.app.api.routes_policies import router as policies_router
from backend.app.api.routes_system import router as system_router
from backend.app.api.routes_violations import router as violations_router

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(system_router)
api_router.include_router(conversations_router)
api_router.include_router(violations_router)
api_router.include_router(policies_router)
api_router.include_router(analytics_router)
