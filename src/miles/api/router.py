"""The one place ``/api`` routers are registered."""

from fastapi import APIRouter

from miles.api import (
    activity,
    ai,
    calendar,
    chat,
    days_off,
    feedback,
    health,
    hours,
    presession,
    questions,
    systems,
    timer,
)

api_router = APIRouter(prefix="/api")
api_router.include_router(health.router)
api_router.include_router(ai.router)
api_router.include_router(chat.router)
api_router.include_router(activity.router)
api_router.include_router(questions.router)
api_router.include_router(calendar.router)
api_router.include_router(hours.router)
api_router.include_router(days_off.router)
api_router.include_router(timer.router)
api_router.include_router(feedback.router)
api_router.include_router(presession.router)
api_router.include_router(systems.router)
