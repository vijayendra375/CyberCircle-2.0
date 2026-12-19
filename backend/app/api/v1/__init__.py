"""API v1 router aggregation."""

from fastapi import APIRouter

from app.api.v1 import activity, auth, dashboard, health, privacy, profile, scans, search

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(dashboard.router)
api_router.include_router(profile.router)
api_router.include_router(activity.router)
api_router.include_router(search.router)
api_router.include_router(privacy.router)
api_router.include_router(scans.router)
