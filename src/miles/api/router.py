"""The one place ``/api`` routers are registered."""

from fastapi import APIRouter

from miles.api import health

api_router = APIRouter(prefix="/api")
api_router.include_router(health.router)
