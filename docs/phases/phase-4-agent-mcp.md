# Phase 4 — LangGraph Agent and MCP

## Summary

Phase 4 implements the controlled LangGraph assistant workflow, chat and agent-run audit APIs, and the authenticated Streamable HTTP MCP server sharing the same application services.

## Key Components

- **LangGraph Workflow**: [state.py](../../backend/app/agents/state.py), [workflow.py](../../backend/app/agents/nodes/workflow.py), [graph.py](../../backend/app/agents/graph.py)
- **Shared Validated Tools**: [assistant_tools.py](../../backend/app/application/services/assistant_tools.py)
- **Assistant Service & APIs**: [assistant_service.py](../../backend/app/application/services/assistant_service.py), [chat.py](../../backend/app/api/v1/chat.py), [agent_runs.py](../../backend/app/api/v1/agent_runs.py)
- **Authenticated MCP Server**: [server.py](../../backend/app/mcp/server.py), [registry.py](../../backend/app/mcp/tools/registry.py)

## Verification

- Agent unit tests (`tests/unit/test_phase4_agent.py`): verify tool routing, clarification prompts, confirmation pause/deny/approve flow, invalid tool rejection, tool result validation, step limits, and safe provider failure handling.
- MCP contract tests (`tests/contract/test_mcp_contract.py`): verify `list_tools` discovery, input schema validation, Streamable HTTP `ClientSession` tool calls, authentication enforcement, rate limiting, and cross-user isolation.
