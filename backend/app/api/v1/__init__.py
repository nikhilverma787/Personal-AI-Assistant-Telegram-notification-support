"""Version 1 REST API routers."""

from fastapi import APIRouter

from app.api.v1 import (
    agent_runs,
    auth,
    chat,
    dashboard,
    knowledge,
    memories,
    reminders,
    tasks,
    telegram,
)

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(auth.router)
api_v1_router.include_router(tasks.router)
api_v1_router.include_router(reminders.router)
api_v1_router.include_router(memories.router)
api_v1_router.include_router(knowledge.router)
api_v1_router.include_router(chat.router)
api_v1_router.include_router(dashboard.router)
api_v1_router.include_router(agent_runs.router)
api_v1_router.include_router(telegram.router)
