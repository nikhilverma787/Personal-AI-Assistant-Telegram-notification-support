"""User-authorised memory management REST endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Response, status

from app.application.dto.auth import UserDTO
from app.application.dto.memory import MemoryDTO, SaveMemoryInput
from app.application.services.memory_service import MemoryService
from app.core.dependencies import get_current_user, get_memory_service

router = APIRouter(prefix="/memories", tags=["memories"])


@router.get("", response_model=list[MemoryDTO])
async def search_memories(
    query: str | None = Query(default=None, max_length=200),
    category: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: UserDTO = Depends(get_current_user),
    memory_service: MemoryService = Depends(get_memory_service),
) -> list[MemoryDTO]:
    """Search authorised memories belonging to the authenticated user."""
    return await memory_service.search_memory(
        current_user.id,
        query=query,
        category=category,
        limit=limit,
    )


@router.post("", response_model=MemoryDTO, status_code=status.HTTP_201_CREATED)
async def save_memory(
    payload: SaveMemoryInput,
    current_user: UserDTO = Depends(get_current_user),
    memory_service: MemoryService = Depends(get_memory_service),
) -> MemoryDTO:
    """Save a user-authorised memory."""
    return await memory_service.save_memory(current_user.id, payload)


@router.delete("/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_memory(
    memory_id: uuid.UUID,
    current_user: UserDTO = Depends(get_current_user),
    memory_service: MemoryService = Depends(get_memory_service),
) -> Response:
    """Delete a memory owned by the authenticated user."""
    await memory_service.delete_memory(current_user.id, memory_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
