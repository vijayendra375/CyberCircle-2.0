"""API v1 router aggregation."""

from fastapi import APIRouter

from app.api.v1 import (
    academy,
    activity,
    auth,
    community,
    dashboard,
    health,
    moderation,
    privacy,
    profile,
    safety_assistant,
    scans,
    search,
    threats,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(dashboard.router)
api_router.include_router(profile.router)
api_router.include_router(activity.router)
api_router.include_router(search.router)
api_router.include_router(privacy.router)
api_router.include_router(scans.router)
api_router.include_router(academy.router)
api_router.include_router(community.router)
api_router.include_router(moderation.router)
api_router.include_router(threats.router)
api_router.include_router(safety_assistant.router)
