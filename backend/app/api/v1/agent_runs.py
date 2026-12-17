"""Agent run audit routes (scheduled for Phase 4 implementation)."""

from fastapi import APIRouter

router = APIRouter(prefix="/agent-runs", tags=["agent-runs"])
