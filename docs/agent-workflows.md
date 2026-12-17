# LangGraph Agent Workflows

The assistant uses a bounded, explicit `StateGraph` ([graph.py](../backend/app/agents/graph.py)) instead of an unrestricted agent loop.

## Workflow Nodes

1. **`load_context`**: Loads authenticated user timezone, recent conversation messages, and explicitly authorised memories.
2. **`classify_intent`**: Classifies requests into `task`, `reminder`, `memory`, `clarification`, or `general`.
3. **`plan_action`**: Uses direct fast paths for simple list reads, handles clarification or resumed confirmations, or calls `AIProvider.generate()` with approved tool schemas.
4. **`check_permissions`**: Enforces tool allowlist, Pydantic `extra="forbid"` schema validation, and identifies sensitive destructive tools (`delete_task`, `cancel_reminder`).
5. **`request_confirmation`**: Pauses before destructive actions and asks the user for explicit approval (`awaiting_confirmation=True`).
6. **`execute_tools`**: Executes validated tools through `AssistantToolExecutor` (delegating to `TaskService`, `ReminderService`, `MemoryService`) with per-tool timeouts and `ToolExecution` audit logging.
7. **`validate_result`**: Verifies actual tool outcomes rather than relying on LLM claims.
8. **`compose_response`**: Formats the final response grounded strictly in verified tool results (or safe fallback messages on provider errors).
9. **`save_execution`**: Persists the assistant message and updates `AgentRun` status.

## Safety Controls

- Bounded `max_steps` and `max_tool_calls`.
- No SQL, shell, or arbitrary filesystem tools.
- User identity is always injected from authenticated context, never from LLM arguments.
