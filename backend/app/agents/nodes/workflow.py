"""Controlled LangGraph workflow node implementations."""

from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from app.agents.prompts.system import build_planner_system_prompt
from app.agents.state import AgentGraphState, IntentType
from app.application.interfaces.ai_provider import AIProvider, ChatMessage, ToolCall
from app.application.interfaces.repositories import UnitOfWork
from app.application.services.assistant_tools import (
    SENSITIVE_TOOLS,
    TOOL_INPUT_MODELS,
    AssistantToolExecutor,
    get_agent_tool_definitions,
    validate_tool_arguments,
)
from app.core.exceptions import (
    ApplicationError,
    ProviderError,
    ProviderRateLimitError,
    ProviderTimeoutError,
    ValidationError,
)
from app.domain.conversations.entities import Message, MessageRole, ToolExecution
from app.domain.exceptions import DomainError

logger = logging.getLogger("app.agent")

_CLARIFICATION_PATTERNS: tuple[str, ...] = (
    "delete it",
    "remove it",
    "complete it",
    "cancel it",
    "remind me later",
    "do that",
)


class AgentWorkflowNodes:
    """Encapsulates dependency-injected node handlers for the LangGraph workflow."""

    def __init__(
        self,
        *,
        uow: UnitOfWork,
        ai_provider: AIProvider,
        tool_timeout_seconds: float = 10.0,
    ) -> None:
        self._uow = uow
        self._ai_provider = ai_provider
        self._tool_executor = AssistantToolExecutor(uow)
        self._tool_timeout_seconds = tool_timeout_seconds

    @staticmethod
    def _increment_step(state: AgentGraphState) -> int:
        steps = state.get("steps_executed", 0) + 1
        max_steps = state.get("max_steps", 12)
        if steps > max_steps:
            raise ValidationError("Maximum agent workflow steps exceeded.")
        return steps

    async def load_context(self, state: AgentGraphState) -> dict[str, Any]:
        """Load authenticated user profile, conversation history, and authorised memories."""
        steps = self._increment_step(state)
        user_id = state["user_id"]
        conversation_id = state["conversation_id"]

        async with self._uow:
            user = await self._uow.users.get_by_id(user_id)
            timezone_name = user.timezone if user else "UTC"
            messages = await self._uow.conversations.list_messages(
                conversation_id, user_id, limit=20
            )
            memories = await self._uow.memories.search_for_user(user_id, limit=10)

        history = [
            ChatMessage(
                role="assistant" if m.role == MessageRole.ASSISTANT else "user",
                content=m.content,
            )
            for m in messages
            if m.role in {MessageRole.USER, MessageRole.ASSISTANT}
        ]
        memories_context = [f"[{m.category}] {m.content}" for m in memories]

        return {
            "steps_executed": steps,
            "user_timezone": timezone_name,
            "history": history,
            "memories_context": memories_context,
            "tool_results": [],
            "tool_executions_log": [],
            "all_tools_succeeded": True,
        }

    async def classify_intent(self, state: AgentGraphState) -> dict[str, Any]:
        """Classify user intent into task, reminder, memory, clarification, or general."""
        steps = self._increment_step(state)
        text = state["user_message"].strip().lower()

        if state.get("pending_tool_calls") and state.get("confirmed_action") is not None:
            return {"steps_executed": steps, "intent": "task"}

        if text in _CLARIFICATION_PATTERNS or len(text) < 2:
            return {"steps_executed": steps, "intent": "clarification"}

        intent: IntentType = "general"
        if any(k in text for k in ("remind", "reminder", "alarm", "notify", "schedule")):
            intent = "reminder"
        elif any(k in text for k in ("remember", "preference", "memory", "prefer")):
            intent = "memory"
        elif any(
            k in text
            for k in ("task", "todo", "to-do", "complete", "finish", "delete", "list", "show")
        ):
            intent = "task"

        return {"steps_executed": steps, "intent": intent}

    async def plan_action(self, state: AgentGraphState) -> dict[str, Any]:
        """Produce a bounded tool plan or direct clarification/reply using AIProvider."""
        steps = self._increment_step(state)
        intent = state.get("intent", "general")

        # Handle resumed confirmation decision deterministically without re-planning.
        pending = state.get("pending_tool_calls") or []
        confirmed_action = state.get("confirmed_action")
        if pending and confirmed_action is False:
            return {
                "steps_executed": steps,
                "planned_tool_calls": [],
                "direct_reply": "Action cancelled as requested. No changes were made.",
                "requires_confirmation": False,
                "awaiting_confirmation": False,
            }
        if pending and confirmed_action is True:
            restored = [
                ToolCall(
                    id=str(item.get("id") or uuid.uuid4()),
                    name=str(item["name"]),
                    arguments=dict(item.get("arguments") or {}),
                )
                for item in pending
            ]
            return {
                "steps_executed": steps,
                "planned_tool_calls": restored,
                "direct_reply": "",
            }

        if intent == "clarification":
            return {
                "steps_executed": steps,
                "planned_tool_calls": [],
                "direct_reply": (
                    "Could you clarify which specific task or reminder you would like me to act on?"
                ),
            }

        # Direct read path for simple task/reminder list requests to avoid unnecessary loops
        lowered = state["user_message"].strip().lower()
        if lowered in {"list tasks", "show tasks", "show my tasks", "my tasks"}:
            return {
                "steps_executed": steps,
                "planned_tool_calls": [
                    ToolCall(id=str(uuid.uuid4()), name="list_tasks", arguments={})
                ],
                "direct_reply": "",
            }
        if lowered in {"list reminders", "show reminders", "show my reminders", "my reminders"}:
            return {
                "steps_executed": steps,
                "planned_tool_calls": [
                    ToolCall(id=str(uuid.uuid4()), name="list_reminders", arguments={})
                ],
                "direct_reply": "",
            }

        system_prompt = build_planner_system_prompt(user_timezone=state.get("user_timezone", "UTC"))
        memories_ctx = state.get("memories_context") or []
        if memories_ctx:
            system_prompt += "\n\nAuthorised user memories:\n" + "\n".join(
                f"- {item}" for item in memories_ctx
            )

        messages: list[ChatMessage] = [
            ChatMessage(role="system", content=system_prompt),
            *(state.get("history") or []),
        ]
        if not messages or messages[-1].content != state["user_message"]:
            messages.append(ChatMessage(role="user", content=state["user_message"]))

        try:
            response = await self._ai_provider.generate(
                messages=messages,
                tools=get_agent_tool_definitions(),
            )
        except ProviderTimeoutError:
            return {
                "steps_executed": steps,
                "planned_tool_calls": [],
                "direct_reply": (
                    "The AI service timed out before completing your request. Please try again."
                ),
                "error_code": "provider_timeout",
            }
        except ProviderRateLimitError:
            return {
                "steps_executed": steps,
                "planned_tool_calls": [],
                "direct_reply": (
                    "The AI service is temporarily rate-limited. Please try again shortly."
                ),
                "error_code": "provider_rate_limit",
            }
        except (ProviderError, ValidationError) as exc:
            logger.warning(
                "AI provider error during agent planning",
                extra={"error_code": exc.code, "agent_run_id": str(state["agent_run_id"])},
            )
            return {
                "steps_executed": steps,
                "planned_tool_calls": [],
                "direct_reply": (
                    "I could not process your request right now due to an AI provider error."
                ),
                "error_code": exc.code,
            }

        max_calls = state.get("max_tool_calls", 5)
        bounded_calls = list(response.tool_calls[:max_calls])
        return {
            "steps_executed": steps,
            "planned_tool_calls": bounded_calls,
            "direct_reply": response.content,
        }

    async def check_permissions(self, state: AgentGraphState) -> dict[str, Any]:
        """Validate tool allowlist, Pydantic schemas, and confirmation requirements."""
        steps = self._increment_step(state)
        planned = state.get("planned_tool_calls") or []
        if not planned:
            return {
                "steps_executed": steps,
                "permission_granted": True,
                "requires_confirmation": False,
            }

        for tc in planned:
            if tc.name not in TOOL_INPUT_MODELS:
                return {
                    "steps_executed": steps,
                    "permission_granted": False,
                    "requires_confirmation": False,
                    "direct_reply": f"Blocked unapproved operation: '{tc.name}'.",
                    "error_code": "permission_denied",
                }
            try:
                validate_tool_arguments(tc.name, tc.arguments)
            except ValidationError as exc:
                return {
                    "steps_executed": steps,
                    "permission_granted": False,
                    "requires_confirmation": False,
                    "direct_reply": (
                        f"Rejected invalid tool arguments for '{tc.name}': {exc.message}"
                    ),
                    "error_code": "invalid_tool_arguments",
                }

        needs_confirmation = any(tc.name in SENSITIVE_TOOLS for tc in planned)
        confirmed_action = state.get("confirmed_action")
        if needs_confirmation and confirmed_action is False:
            return {
                "steps_executed": steps,
                "permission_granted": False,
                "requires_confirmation": False,
                "direct_reply": "Sensitive operation was not approved. No changes were made.",
            }

        return {
            "steps_executed": steps,
            "permission_granted": True,
            "requires_confirmation": bool(needs_confirmation and confirmed_action is not True),
        }

    async def request_confirmation(self, state: AgentGraphState) -> dict[str, Any]:
        """Pause before destructive actions and ask user for explicit confirmation."""
        steps = self._increment_step(state)
        planned = state.get("planned_tool_calls") or []
        tool_names = ", ".join(tc.name for tc in planned)
        prompt = (
            f"Confirmation required before executing sensitive action(s): {tool_names}. "
            "Please confirm to proceed."
        )
        return {
            "steps_executed": steps,
            "awaiting_confirmation": True,
            "confirmation_prompt": prompt,
            "final_response": prompt,
            "run_status": "awaiting_confirmation",
        }

    async def execute_tools(self, state: AgentGraphState) -> dict[str, Any]:
        """Execute validated tools through application services with timeout and audit logs."""
        steps = self._increment_step(state)
        user_id = state["user_id"]
        agent_run_id = state["agent_run_id"]
        planned = state.get("planned_tool_calls") or []

        results: list[dict[str, Any]] = []
        exec_logs: list[dict[str, Any]] = []

        for tc in planned[: state.get("max_tool_calls", 5)]:
            started = time.perf_counter()
            status_str = "succeeded"
            error_code: str | None = None
            result_payload: dict[str, Any]

            try:
                async with asyncio.timeout(self._tool_timeout_seconds):
                    result_payload = await self._tool_executor.execute(
                        user_id=user_id,
                        tool_name=tc.name,
                        raw_args=tc.arguments,
                    )
            except TimeoutError:
                status_str = "failed"
                error_code = "tool_timeout"
                result_payload = {
                    "ok": False,
                    "tool": tc.name,
                    "error": "Tool execution timed out.",
                }
            except (ApplicationError, DomainError) as exc:
                status_str = "failed"
                error_code = exc.code
                result_payload = {"ok": False, "tool": tc.name, "error": exc.message}
            except Exception as exc:
                status_str = "failed"
                error_code = "tool_execution_error"
                logger.exception(
                    "Unexpected tool failure",
                    extra={"tool_name": tc.name, "exception_type": type(exc).__name__},
                )
                result_payload = {
                    "ok": False,
                    "tool": tc.name,
                    "error": "Tool execution failed unexpectedly.",
                }

            duration_ms = int((time.perf_counter() - started) * 1000)
            results.append(result_payload)
            exec_logs.append(
                {
                    "tool_name": tc.name,
                    "status": status_str,
                    "duration_ms": duration_ms,
                    "error_code": error_code,
                }
            )

            async with self._uow:
                await self._uow.agent_runs.add_tool_execution(
                    ToolExecution(
                        id=uuid.uuid4(),
                        agent_run_id=agent_run_id,
                        tool_name=tc.name,
                        status=status_str,
                        duration_ms=duration_ms,
                        error_code=error_code,
                    )
                )
                await self._uow.commit()

        return {
            "steps_executed": steps,
            "tool_results": results,
            "tool_executions_log": exec_logs,
        }

    async def validate_result(self, state: AgentGraphState) -> dict[str, Any]:
        """Verify actual execution outcome rather than trusting model assumptions."""
        steps = self._increment_step(state)
        results = state.get("tool_results") or []
        all_ok = all(bool(item.get("ok")) for item in results)
        error_code = state.get("error_code")
        if not all_ok and not error_code:
            error_code = "tool_validation_failed"

        return {
            "steps_executed": steps,
            "all_tools_succeeded": all_ok,
            "error_code": error_code,
        }

    async def compose_response(self, state: AgentGraphState) -> dict[str, Any]:
        """Compose final user-facing response strictly grounded in verified tool results."""
        steps = self._increment_step(state)
        if state.get("awaiting_confirmation"):
            return {
                "steps_executed": steps,
                "final_response": state.get("confirmation_prompt") or "Confirmation required.",
                "run_status": "awaiting_confirmation",
            }

        results = state.get("tool_results") or []
        if not results:
            reply = state.get("direct_reply") or "How can I help you with your tasks or reminders?"
            status_val = "failed" if state.get("error_code") else "completed"
            return {
                "steps_executed": steps,
                "final_response": reply,
                "run_status": status_val,
            }

        if not state.get("all_tools_succeeded", True):
            failures = [
                f"{item.get('tool', 'tool')}: {item.get('error', 'failed')}"
                for item in results
                if not item.get("ok")
            ]
            return {
                "steps_executed": steps,
                "final_response": "Operation could not be completed: " + "; ".join(failures),
                "run_status": "failed",
            }

        # Compose deterministic grounded summary or ask AIProvider to summarise verified JSON
        user_tz = state.get("user_timezone", "UTC")
        summary_msg = ChatMessage(
            role="user",
            content=(
                "Summarise these verified tool execution results concisely for the user without "
                f"inventing any extra actions:\n{json.dumps(results)}"
            ),
        )
        try:
            composed = await self._ai_provider.generate(
                messages=[
                    ChatMessage(
                        role="system",
                        content=(
                            "Summarise verified tool results accurately and concisely. "
                            f"Display all dates and times in the user's timezone ({user_tz})."
                        ),
                    ),
                    summary_msg,
                ],
                tools=(),
            )
            final_text = composed.content or _fallback_tool_summary(results)
        except (ProviderError, ValidationError):
            final_text = _fallback_tool_summary(results)

        return {
            "steps_executed": steps,
            "final_response": final_text,
            "run_status": "completed",
        }

    async def save_execution(self, state: AgentGraphState) -> dict[str, Any]:
        """Persist assistant response message and final AgentRun audit state."""
        steps = self._increment_step(state)
        conversation_id = state["conversation_id"]
        user_id = state["user_id"]
        agent_run_id = state["agent_run_id"]
        final_response = state.get("final_response") or "Done."
        run_status = state.get("run_status") or "completed"

        async with self._uow:
            await self._uow.conversations.add_message(
                Message(
                    id=uuid.uuid4(),
                    conversation_id=conversation_id,
                    role=MessageRole.ASSISTANT,
                    content=final_response,
                )
            )
            runs = await self._uow.agent_runs.list_runs_for_user(user_id, limit=20)
            target_run = next((r for r in runs if r.id == agent_run_id), None)
            if target_run is not None:
                target_run.status = run_status
                target_run.finished_at = datetime.now(tz=UTC)
                target_run.error_code = state.get("error_code")
                await self._uow.agent_runs.update_run(target_run)
            await self._uow.commit()

        return {"steps_executed": steps}


def _fallback_tool_summary(results: Sequence[dict[str, Any]]) -> str:
    parts: list[str] = []
    for item in results:
        tool = item.get("tool", "action")
        if tool == "list_tasks":
            parts.append(f"Found {item.get('count', 0)} task(s).")
        elif tool == "list_reminders":
            parts.append(f"Found {item.get('count', 0)} reminder(s).")
        elif tool == "search_memory":
            parts.append(f"Found {item.get('count', 0)} memory entry(ies).")
        elif "task" in item and isinstance(item["task"], dict):
            parts.append(f"{tool} succeeded for task '{item['task'].get('title', '')}'.")
        elif "reminder" in item and isinstance(item["reminder"], dict):
            parts.append(f"{tool} succeeded for reminder '{item['reminder'].get('title', '')}'.")
        else:
            parts.append(f"{tool} succeeded.")
    return " ".join(parts)
