"""Agentic token budget estimation, context window pruning, and accounting."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from app.application.interfaces.ai_provider import ChatMessage, TokenUsage


@dataclass(frozen=True, slots=True)
class PrunedContext:
    """Result of budgeting system, memory, and conversation history into a token limit."""

    memories: list[str]
    history: list[ChatMessage]
    estimated_input_tokens: int
    omitted_messages: int


def estimate_text_tokens(text: str) -> int:
    """Approximate token count deterministically (~4 chars per token)."""
    stripped = text.strip()
    if not stripped:
        return 0
    return max(1, (len(stripped) + 3) // 4)


def estimate_messages_tokens(messages: Sequence[ChatMessage]) -> int:
    """Estimate prompt token footprint across normalised ChatMessages."""
    total = 0
    for msg in messages:
        total += 4 + estimate_text_tokens(msg.content)
        for tc in msg.tool_calls:
            total += 8 + estimate_text_tokens(tc.name) + estimate_text_tokens(str(tc.arguments))
    return total


def prune_context_to_budget(
    *,
    system_prompt: str,
    memories: Sequence[str],
    history: Sequence[ChatMessage],
    user_message: str,
    max_context_tokens: int,
    tool_overhead_tokens: int = 450,
) -> PrunedContext:
    """Trim oldest conversation history first so prompt stays within max_context_tokens."""
    # Avoid double-counting the current user_message if load_context already fetched it from DB
    prior_history = list(history)
    if (
        prior_history
        and prior_history[-1].role == "user"
        and prior_history[-1].content == user_message
    ):
        prior_history.pop()

    base_cost = (
        estimate_text_tokens(system_prompt)
        + estimate_text_tokens(user_message)
        + tool_overhead_tokens
    )
    remaining_budget = max(0, max_context_tokens - base_cost)

    memory_budget = min(remaining_budget // 3, 1200)
    kept_memories: list[str] = []
    used_memory_tokens = 0
    for mem in memories:
        mem_cost = estimate_text_tokens(mem) + 2
        if used_memory_tokens + mem_cost > memory_budget:
            continue
        kept_memories.append(mem)
        used_memory_tokens += mem_cost

    history_budget = max(0, remaining_budget - used_memory_tokens)
    kept_reversed: list[ChatMessage] = []
    used_history_tokens = 0

    for msg in reversed(prior_history):
        msg_cost = 4 + estimate_text_tokens(msg.content)
        if used_history_tokens + msg_cost > history_budget:
            break
        kept_reversed.append(msg)
        used_history_tokens += msg_cost

    kept_history = list(reversed(kept_reversed))
    omitted_count = len(prior_history) - len(kept_history)

    if omitted_count > 0 and history_budget >= 32:
        while kept_history:
            marker = ChatMessage(
                role="system",
                content=(
                    f"[{omitted_count} earlier message(s) omitted to stay within token budget.]"
                ),
            )
            marker_cost = 4 + estimate_text_tokens(marker.content)
            if used_history_tokens + marker_cost <= history_budget:
                kept_history = [marker, *kept_history]
                used_history_tokens += marker_cost
                break
            if len(kept_history) <= 1:
                break
            dropped = kept_history.pop(0)
            used_history_tokens -= 4 + estimate_text_tokens(dropped.content)
            omitted_count += 1

    return PrunedContext(
        memories=kept_memories,
        history=kept_history,
        estimated_input_tokens=base_cost + used_memory_tokens + used_history_tokens,
        omitted_messages=omitted_count,
    )


def accumulate_token_usage(
    *,
    prior_input: int,
    prior_output: int,
    usage: TokenUsage,
    fallback_input_tokens: int,
    fallback_output_text: str,
) -> tuple[int, int, int]:
    """Accumulate real provider usage or deterministic fallback token estimates."""
    in_tok = usage.input_tokens if usage.input_tokens > 0 else fallback_input_tokens
    out_tok = (
        usage.output_tokens
        if usage.output_tokens > 0
        else estimate_text_tokens(fallback_output_text)
    )
    new_in = prior_input + max(0, in_tok)
    new_out = prior_output + max(0, out_tok)
    return new_in, new_out, new_in + new_out
