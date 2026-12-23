"""Controlled LangGraph workflow node implementations."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from app.agents.budget import (
    accumulate_token_usage,
    estimate_messages_tokens,
    prune_context_to_budget,
)
from app.agents.prompts.system import build_planner_system_prompt
from app.agents.state import AgentGraphState, IntentType
from app.application.interfaces.ai_provider import AIProvider, ChatMessage, ToolCall
from app.application.interfaces.embedding_provider import EmbeddingProvider
from app.application.interfaces.repositories import UnitOfWork
from app.application.services.assistant_tools import (
    READ_ONLY_TOOLS,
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
from app.domain.knowledge.entities import ConversationSummary
from app.infrastructure.ai.embeddings import MockEmbeddingProvider

logger = logging.getLogger("app.agent")

_CLARIFICATION_PATTERNS: tuple[str, ...] = (
    "delete it",
    "remove it",
    "complete it",
    "cancel it",
    "remind me later",
    "do that",
)

_UNVERIFIED_CLAIM_PHRASES: tuple[str, ...] = (
    "i have created",
    "i've created",
    "i created",
    "task has been created",
    "task is created",
    "added the task",
    "i have scheduled",
    "i've scheduled",
    "i scheduled",
    "reminder has been set",
    "reminder has been created",
    "reminder is scheduled",
    "i have set a reminder",
    "i've set a reminder",
    "successfully created",
    "marked as completed",
    "i have completed",
    "i've completed",
    "i have deleted",
    "i have cancelled",
    "saved to memory",
)

_MULTI_STEP_ACTION_KEYWORDS: tuple[str, ...] = (
    "complete",
    "finish",
    "mark",
    "update",
    "change",
    "edit",
    "reschedule",
    "postpone",
    "move",
    "rename",
    "delete",
    "remove",
    "cancel",
    "remind",
    "reminder",
    "schedule",
    "create",
    "link",
    "add",
    "set",
)


class AgentWorkflowNodes:
    """Encapsulates dependency-injected node handlers for the LangGraph workflow."""

    def __init__(
        self,
        *,
        uow: UnitOfWork,
        ai_provider: AIProvider,
        embedding_provider: EmbeddingProvider | None = None,
        tool_timeout_seconds: float = 10.0,
    ) -> None:
        self._uow = uow
        self._ai_provider = ai_provider
        self._embeddings: EmbeddingProvider = embedding_provider or MockEmbeddingProvider()
        self._tool_executor = AssistantToolExecutor(uow, embedding_provider=self._embeddings)
        self._tool_timeout_seconds = tool_timeout_seconds

    @staticmethod
    def _increment_step(state: AgentGraphState) -> int:
        steps = state.get("steps_executed", 0) + 1
        max_steps = state.get("max_steps", 12)
        if steps > max_steps:
            raise ValidationError("Maximum agent workflow steps exceeded.")
        return steps

    async def load_context(self, state: AgentGraphState) -> dict[str, Any]:
        """Load profile, history, episodic summary, hybrid-matched memories, and RAG chunks."""
        steps = self._increment_step(state)
        user_id = state["user_id"]
        conversation_id = state["conversation_id"]
        user_query = state["user_message"].strip()

        query_embedding: list[float] | None = None
        if len(user_query) >= 2:
            try:
                query_embedding = await self._embeddings.embed_query(user_query)
            except Exception:
                query_embedding = None

        async with self._uow:
            user = await self._uow.users.get_by_id(user_id)
            timezone_name = user.timezone if user else "UTC"
            messages = await self._uow.conversations.list_messages(
                conversation_id, user_id, limit=20
            )

            # Query-relevant memories (hybrid RRF) + fallback to most recent preferences
            if user_query:
                relevant_memories = list(
                    await self._uow.memories.hybrid_search_for_user(
                        user_id,
                        query=user_query,
                        query_embedding=query_embedding,
                        limit=6,
                    )
                )
            else:
                relevant_memories = []

            if len(relevant_memories) < 4:
                recent_memories = list(await self._uow.memories.search_for_user(user_id, limit=6))
                seen_ids = {m.id for m in relevant_memories}
                for m in recent_memories:
                    if m.id not in seen_ids:
                        relevant_memories.append(m)
                        seen_ids.add(m.id)
                    if len(relevant_memories) >= 8:
                        break

            knowledge_hits = (
                list(
                    await self._uow.knowledge.hybrid_search_chunks(
                        user_id,
                        query=user_query,
                        query_embedding=query_embedding,
                        limit=4,
                    )
                )
                if user_query
                else []
            )
            conv_summary = await self._uow.knowledge.get_conversation_summary(
                conversation_id, user_id
            )

        history = [
            ChatMessage(
                role="assistant" if m.role == MessageRole.ASSISTANT else "user",
                content=m.content,
            )
            for m in messages
            if m.role in {MessageRole.USER, MessageRole.ASSISTANT}
        ]
        memories_context = [f"[{m.category}] {m.content}" for m in relevant_memories]
        knowledge_context = [
            f"[Source: {hit.document_title} | match={hit.match_type}] {hit.content}"
            for hit in knowledge_hits
        ]

        return {
            "steps_executed": steps,
            "user_timezone": timezone_name,
            "history": history,
            "memories_context": memories_context,
            "knowledge_context": knowledge_context,
            "episodic_summary": conv_summary.summary if conv_summary else None,
            "tool_results": [],
            "tool_executions_log": [],
            "accumulated_tool_results": [],
            "accumulated_tool_executions_log": [],
            "tool_rounds": 0,
            "should_replan": False,
            "fast_path_used": False,
            "hallucination_retried": False,
            "argument_retried": False,
            "validation_feedback": None,
            "all_tools_succeeded": True,
        }

    async def classify_intent(self, state: AgentGraphState) -> dict[str, Any]:
        """Classify user intent into task, reminder, memory, clarification, or general."""
        steps = self._increment_step(state)
        text = state["user_message"].strip().lower()
        history = state.get("history") or []

        if state.get("pending_tool_calls") and state.get("confirmed_action") is not None:
            return {"steps_executed": steps, "intent": "task"}

        if len(text) < 2 or (text in _CLARIFICATION_PATTERNS and len(history) <= 1):
            return {"steps_executed": steps, "intent": "clarification"}

        intent: IntentType = "general"
        if any(k in text for k in ("remind", "reminder", "alarm", "notify", "schedule")):
            intent = "reminder"
        elif any(k in text for k in ("remember", "preference", "memory", "prefer")):
            intent = "memory"
        elif any(
            k in text
            for k in (
                "task",
                "todo",
                "to-do",
                "complete",
                "finish",
                "delete",
                "list",
                "show",
                "reschedule",
                "postpone",
                "cancel",
                "add ",
                "create ",
            )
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
        prior_results = state.get("accumulated_tool_results") or []
        if not prior_results and lowered in {
            "list tasks",
            "show tasks",
            "show my tasks",
            "my tasks",
        }:
            return {
                "steps_executed": steps,
                "planned_tool_calls": [
                    ToolCall(id=str(uuid.uuid4()), name="list_tasks", arguments={})
                ],
                "direct_reply": "",
                "fast_path_used": True,
                "should_replan": False,
            }
        if not prior_results and lowered in {
            "list reminders",
            "show reminders",
            "show my reminders",
            "my reminders",
        }:
            return {
                "steps_executed": steps,
                "planned_tool_calls": [
                    ToolCall(id=str(uuid.uuid4()), name="list_reminders", arguments={})
                ],
                "direct_reply": "",
                "fast_path_used": True,
                "should_replan": False,
            }

        input_tokens = state.get("input_tokens", 0)
        output_tokens = state.get("output_tokens", 0)
        total_tokens = state.get("total_tokens", 0)
        run_budget = state.get("run_token_budget", 12000)
        context_budget = state.get("context_token_budget", 6000)

        if total_tokens >= run_budget:
            if prior_results:
                return {
                    "steps_executed": steps,
                    "planned_tool_calls": [],
                    "direct_reply": "",
                    "should_replan": False,
                }
            return {
                "steps_executed": steps,
                "planned_tool_calls": [],
                "direct_reply": "Token budget reached for this run. Please start a new message.",
                "error_code": "token_budget_exceeded",
                "should_replan": False,
            }

        base_system_prompt = build_planner_system_prompt(
            user_timezone=state.get("user_timezone", "UTC")
        )
        episodic_summary = state.get("episodic_summary")
        if episodic_summary:
            base_system_prompt += (
                "\n\nEarlier conversation summary (episodic memory):\n" + episodic_summary
            )
        combined_rag_items = list(state.get("memories_context") or []) + list(
            state.get("knowledge_context") or []
        )
        pruned = prune_context_to_budget(
            system_prompt=base_system_prompt,
            memories=combined_rag_items,
            history=state.get("history") or [],
            user_message=state["user_message"],
            max_context_tokens=context_budget,
        )

        system_prompt = base_system_prompt
        if pruned.memories:
            system_prompt += "\n\nRetrieved personal memories & knowledge context:\n" + "\n".join(
                f"- {item}" for item in pruned.memories
            )

        messages: list[ChatMessage] = [
            ChatMessage(role="system", content=system_prompt),
            *pruned.history,
        ]
        if (
            not messages
            or messages[-1].role != "user"
            or messages[-1].content != state["user_message"]
        ):
            messages.append(ChatMessage(role="user", content=state["user_message"]))

        if prior_results:
            messages.append(
                ChatMessage(
                    role="user",
                    content=(
                        "Verified tool observations from earlier step(s):\n"
                        f"{json.dumps(prior_results)}\n"
                        "If a follow-up action tool is needed (e.g. complete_task, "
                        "create_reminder, update_task, delete_task, cancel_reminder), invoke it "
                        "now using exact IDs above. Otherwise reply concisely with no tool calls."
                    ),
                )
            )
        if state.get("validation_feedback"):
            messages.append(
                ChatMessage(
                    role="user",
                    content=str(state["validation_feedback"]),
                )
            )

        hallucination_retried = bool(state.get("hallucination_retried", False))
        argument_retried = bool(state.get("argument_retried", False))
        max_calls = state.get("max_tool_calls", 5)

        while True:
            estimated_in = estimate_messages_tokens(messages)
            try:
                response = await self._ai_provider.generate(
                    messages=messages,
                    tools=get_agent_tool_definitions(),
                )
            except ProviderTimeoutError:
                return {
                    "steps_executed": steps,
                    "planned_tool_calls": [],
                    "tool_results": [],
                    "direct_reply": (
                        "The AI service timed out before completing your request. Please try again."
                    ),
                    "error_code": "provider_timeout",
                    "should_replan": False,
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens,
                    "total_tokens": total_tokens,
                }
            except ProviderRateLimitError:
                return {
                    "steps_executed": steps,
                    "planned_tool_calls": [],
                    "tool_results": [],
                    "direct_reply": (
                        "The AI service is temporarily rate-limited. Please try again shortly."
                    ),
                    "error_code": "provider_rate_limit",
                    "should_replan": False,
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens,
                    "total_tokens": total_tokens,
                }
            except (ProviderError, ValidationError) as exc:
                logger.warning(
                    "AI provider error during agent planning",
                    extra={"error_code": exc.code, "agent_run_id": str(state["agent_run_id"])},
                )
                return {
                    "steps_executed": steps,
                    "planned_tool_calls": [],
                    "tool_results": [],
                    "direct_reply": (
                        "I could not process your request right now due to an AI provider error."
                    ),
                    "error_code": exc.code,
                    "should_replan": False,
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens,
                    "total_tokens": total_tokens,
                }

            input_tokens, output_tokens, total_tokens = accumulate_token_usage(
                prior_input=input_tokens,
                prior_output=output_tokens,
                usage=response.usage,
                fallback_input_tokens=estimated_in,
                fallback_output_text=response.content
                or json.dumps([tc.arguments for tc in response.tool_calls]),
            )

            bounded_calls = list(response.tool_calls[:max_calls])
            reply_lower = (response.content or "").lower()
            claimed_action_without_tool = (
                not bounded_calls
                and not prior_results
                and not hallucination_retried
                and any(phrase in reply_lower for phrase in _UNVERIFIED_CLAIM_PHRASES)
                and total_tokens < run_budget
            )
            if claimed_action_without_tool:
                hallucination_retried = True
                messages.append(ChatMessage(role="assistant", content=response.content))
                messages.append(
                    ChatMessage(
                        role="user",
                        content=(
                            "System check: No tool was called, so nothing was saved yet. "
                            "Call the required tool now (e.g. create_task, update_task, "
                            "complete_task, create_reminder, save_memory) instead of claiming "
                            "completion in text."
                        ),
                    )
                )
                continue

            # One-shot self-correction if tool arguments fail local schema validation
            user_tz = state.get("user_timezone", "UTC")
            if bounded_calls and not argument_retried and total_tokens < run_budget:
                per_call_errors: dict[str, str] = {}
                for tc in bounded_calls:
                    if tc.name not in TOOL_INPUT_MODELS:
                        continue
                    try:
                        validate_tool_arguments(tc.name, tc.arguments, user_timezone=user_tz)
                    except ValidationError as exc:
                        per_call_errors[tc.id] = exc.message
                if per_call_errors:
                    argument_retried = True
                    messages.append(
                        ChatMessage(
                            role="assistant",
                            content=response.content or "",
                            tool_calls=tuple(bounded_calls),
                        )
                    )
                    for tc in bounded_calls:
                        if tc.id in per_call_errors:
                            tool_feedback = json.dumps(
                                {
                                    "ok": False,
                                    "error": per_call_errors[tc.id],
                                    "instruction": "Fix the arguments and call the tool again.",
                                }
                            )
                        else:
                            tool_feedback = json.dumps(
                                {
                                    "ok": False,
                                    "error": "Batch deferred until invalid tool call is fixed.",
                                }
                            )
                        messages.append(
                            ChatMessage(
                                role="tool",
                                name=tc.name,
                                tool_call_id=tc.id,
                                content=tool_feedback,
                            )
                        )
                    continue

            return {
                "steps_executed": steps,
                "planned_tool_calls": bounded_calls,
                "tool_results": [] if not bounded_calls else (state.get("tool_results") or []),
                "direct_reply": response.content,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "total_tokens": total_tokens,
                "hallucination_retried": hallucination_retried,
                "argument_retried": argument_retried,
                "validation_feedback": None,
                "should_replan": False,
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

        user_tz = state.get("user_timezone", "UTC")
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
                validate_tool_arguments(tc.name, tc.arguments, user_timezone=user_tz)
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
        summary_parts = [
            f"{tc.name}({', '.join(f'{k}={v}' for k, v in tc.arguments.items())})" for tc in planned
        ]
        tool_summary = "; ".join(summary_parts)
        prompt = (
            f"Confirmation required before executing sensitive action(s): {tool_summary}. "
            "Reply YES to proceed or NO to cancel."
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
        user_tz = state.get("user_timezone", "UTC")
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
                        user_timezone=user_tz,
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

        prior_results = list(state.get("accumulated_tool_results") or [])
        prior_logs = list(state.get("accumulated_tool_executions_log") or [])
        return {
            "steps_executed": steps,
            "tool_results": results,
            "tool_executions_log": prior_logs + exec_logs,
            "accumulated_tool_results": prior_results + results,
            "accumulated_tool_executions_log": prior_logs + exec_logs,
            "tool_rounds": state.get("tool_rounds", 0) + 1,
        }

    async def validate_result(self, state: AgentGraphState) -> dict[str, Any]:
        """Verify execution outcome and decide whether to re-plan a follow-up step."""
        steps = self._increment_step(state)
        results = state.get("tool_results") or []
        all_ok = all(bool(item.get("ok")) for item in results)
        error_code = state.get("error_code")
        if not all_ok and not error_code:
            error_code = "tool_validation_failed"

        executed_names = {str(item.get("tool", "")) for item in results}
        accumulated_names = {
            str(item.get("tool", "")) for item in (state.get("accumulated_tool_results") or results)
        }
        only_read_tools = bool(executed_names) and executed_names.issubset(READ_ONLY_TOOLS)
        user_text_lower = state["user_message"].strip().lower()
        wants_follow_up_action = any(kw in user_text_lower for kw in _MULTI_STEP_ACTION_KEYWORDS)
        needs_task_then_reminder = (
            "create_task" in executed_names
            and "create_reminder" not in accumulated_names
            and any(k in user_text_lower for k in ("remind", "reminder", "alarm", "notify"))
        )
        can_replan = (
            all_ok
            and ((only_read_tools and wants_follow_up_action) or needs_task_then_reminder)
            and not state.get("fast_path_used", False)
            and state.get("tool_rounds", 0) < state.get("max_tool_rounds", 3)
            and state.get("total_tokens", 0) < state.get("run_token_budget", 12000)
        )

        return {
            "steps_executed": steps,
            "all_tools_succeeded": all_ok,
            "error_code": error_code,
            "should_replan": can_replan,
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

        if state.get("error_code") and state.get("direct_reply"):
            return {
                "steps_executed": steps,
                "final_response": _clean_plain_reply(str(state["direct_reply"])),
                "run_status": "failed",
            }

        results = state.get("accumulated_tool_results") or state.get("tool_results") or []
        if not results:
            raw_reply = (
                state.get("direct_reply") or "How can I help you with your tasks or reminders?"
            )
            status_val = "failed" if state.get("error_code") else "completed"
            return {
                "steps_executed": steps,
                "final_response": _clean_plain_reply(raw_reply),
                "run_status": status_val,
            }

        if not state.get("all_tools_succeeded", True):
            failures = [
                f"{item.get('tool', 'tool')}: {item.get('error', 'failed')}"
                for item in (state.get("tool_results") or results)
                if not item.get("ok")
            ]
            return {
                "steps_executed": steps,
                "final_response": "Operation could not be completed: " + "; ".join(failures),
                "run_status": "failed",
            }

        input_tokens = state.get("input_tokens", 0)
        output_tokens = state.get("output_tokens", 0)
        total_tokens = state.get("total_tokens", 0)
        run_budget = state.get("run_token_budget", 12000)

        if state.get("direct_reply") and not state.get("tool_results"):
            return {
                "steps_executed": steps,
                "final_response": _clean_plain_reply(str(state["direct_reply"])),
                "run_status": "completed",
            }

        if total_tokens >= run_budget:
            return {
                "steps_executed": steps,
                "final_response": _fallback_tool_summary(results),
                "run_status": "completed",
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
        summary_system = ChatMessage(
            role="system",
            content=(
                "Summarise verified tool results clearly in clean plain text. "
                f"Display all dates and times in the user's timezone ({user_tz}). "
                "Do NOT use Markdown syntax (no **bold**, *italics*, * bullets, or # headings). "
                "For task or reminder lists, use numbered items (1., 2., ...) with concise "
                "single-line details (Status, Priority, Due/Scheduled) and omit empty/None fields."
            ),
        )
        estimated_in = estimate_messages_tokens([summary_system, summary_msg])
        try:
            composed = await self._ai_provider.generate(
                messages=[summary_system, summary_msg],
                tools=(),
            )
            final_text = _clean_plain_reply(composed.content) or _fallback_tool_summary(results)
            input_tokens, output_tokens, total_tokens = accumulate_token_usage(
                prior_input=input_tokens,
                prior_output=output_tokens,
                usage=composed.usage,
                fallback_input_tokens=estimated_in,
                fallback_output_text=final_text,
            )
        except (ProviderError, ValidationError):
            final_text = _fallback_tool_summary(results)

        return {
            "steps_executed": steps,
            "final_response": final_text,
            "run_status": "completed",
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": total_tokens,
        }

    async def save_execution(self, state: AgentGraphState) -> dict[str, Any]:
        """Persist assistant response message, pending confirmations, and AgentRun audit state."""
        steps = self._increment_step(state)
        conversation_id = state["conversation_id"]
        user_id = state["user_id"]
        agent_run_id = state["agent_run_id"]
        final_response = state.get("final_response") or "Done."
        run_status = state.get("run_status") or "completed"

        pending_serialized: list[dict[str, Any]] | None = None
        if state.get("awaiting_confirmation"):
            pending_serialized = [
                {"id": tc.id, "name": tc.name, "arguments": tc.arguments}
                for tc in (state.get("planned_tool_calls") or [])
            ]

        async with self._uow:
            await self._uow.conversations.add_message(
                Message(
                    id=uuid.uuid4(),
                    conversation_id=conversation_id,
                    role=MessageRole.ASSISTANT,
                    content=final_response,
                )
            )
            await self._uow.conversations.set_pending_confirmation(
                conversation_id,
                user_id,
                pending_serialized,
            )
            get_run_by_id = getattr(self._uow.agent_runs, "get_run_by_id", None)
            if callable(get_run_by_id):
                target_run = await get_run_by_id(agent_run_id, user_id)
            else:
                runs = await self._uow.agent_runs.list_runs_for_user(user_id, limit=20)
                target_run = next((r for r in runs if r.id == agent_run_id), None)
            if target_run is not None:
                target_run.status = run_status
                target_run.finished_at = datetime.now(tz=UTC)
                target_run.error_code = state.get("error_code")
                target_run.input_tokens = state.get("input_tokens", 0)
                target_run.output_tokens = state.get("output_tokens", 0)
                target_run.total_tokens = state.get("total_tokens", 0)
                target_run.token_budget = state.get("run_token_budget", target_run.token_budget)
                await self._uow.agent_runs.update_run(target_run)

            # Maintain rolling episodic summary when a thread grows long
            history_len = len(state.get("history") or [])
            if history_len >= 16:
                summary_text = _build_rolling_episodic_summary(
                    prior_summary=state.get("episodic_summary"),
                    history=state.get("history") or [],
                )
                if summary_text:
                    await self._uow.knowledge.upsert_conversation_summary(
                        ConversationSummary(
                            id=uuid.uuid4(),
                            conversation_id=conversation_id,
                            user_id=user_id,
                            summary=summary_text,
                            messages_covered=history_len,
                        )
                    )
            await self._uow.commit()

        return {"steps_executed": steps}


def _clean_plain_reply(text: str) -> str:
    """Strip raw Markdown formatting so plain-text Telegram and Web chat read cleanly."""
    cleaned = re.sub(r"^#{1,6}\s+", "", text, flags=re.MULTILINE)
    cleaned = re.sub(r"\*\*(.+?)\*\*", r"\1", cleaned)
    cleaned = re.sub(r"^(\s*)\*\s+", r"\1• ", cleaned, flags=re.MULTILINE)
    return cleaned.strip()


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
        elif tool == "search_knowledge":
            parts.append(f"Found {item.get('count', 0)} knowledge match(es).")
        elif "document" in item and isinstance(item["document"], dict):
            parts.append(f"Saved knowledge note '{item['document'].get('title', '')}'.")
        elif "task" in item and isinstance(item["task"], dict):
            parts.append(f"{tool} succeeded for task '{item['task'].get('title', '')}'.")
        elif "reminder" in item and isinstance(item["reminder"], dict):
            parts.append(f"{tool} succeeded for reminder '{item['reminder'].get('title', '')}'.")
        else:
            parts.append(f"{tool} succeeded.")
    return " ".join(parts)


def _build_rolling_episodic_summary(
    *,
    prior_summary: str | None,
    history: Sequence[ChatMessage],
) -> str:
    """Distill older turns outside the active recent window without an extra LLM call."""
    older_turns = list(history[:-8]) if len(history) > 8 else list(history)
    snippets: list[str] = []
    if prior_summary:
        snippets.extend(seg.strip() for seg in prior_summary.split(" | ") if seg.strip())
    existing_text = " | ".join(snippets)
    for msg in older_turns[-6:]:
        prefix = "User" if msg.role == "user" else "Assistant"
        line = " ".join(msg.content.split())[:160]
        entry = f"{prefix}: {line}"
        if line and line not in existing_text:
            snippets.append(entry)
            existing_text = f"{existing_text} | {entry}" if existing_text else entry
    # Drop oldest segments first so recent conversation context is always retained
    while snippets and len(" | ".join(snippets)) > 1500:
        if len(snippets) == 1:
            return snippets[0][-1500:]
        snippets.pop(0)
    return " | ".join(snippets)
