"""LangGraph StateGraph compilation for the controlled assistant workflow."""

from __future__ import annotations

from typing import Literal

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.agents.nodes.workflow import AgentWorkflowNodes
from app.agents.state import AgentGraphState
from app.application.interfaces.ai_provider import AIProvider
from app.application.interfaces.embedding_provider import EmbeddingProvider
from app.application.interfaces.repositories import UnitOfWork


def _route_after_permissions(
    state: AgentGraphState,
) -> Literal["request_confirmation", "execute_tools", "compose_response"]:
    if not state.get("permission_granted", False):
        return "compose_response"
    planned = state.get("planned_tool_calls") or []
    if not planned:
        return "compose_response"
    if state.get("requires_confirmation", False):
        return "request_confirmation"
    return "execute_tools"


def _route_after_validation(
    state: AgentGraphState,
) -> Literal["plan_action", "compose_response"]:
    if state.get("should_replan", False):
        return "plan_action"
    return "compose_response"


def build_agent_graph(
    *,
    uow: UnitOfWork,
    ai_provider: AIProvider,
    embedding_provider: EmbeddingProvider | None = None,
    tool_timeout_seconds: float = 10.0,
) -> CompiledStateGraph[AgentGraphState, None, AgentGraphState, AgentGraphState]:
    """Build and compile the controlled LangGraph state machine."""
    nodes = AgentWorkflowNodes(
        uow=uow,
        ai_provider=ai_provider,
        embedding_provider=embedding_provider,
        tool_timeout_seconds=tool_timeout_seconds,
    )

    graph: StateGraph[AgentGraphState, None, AgentGraphState, AgentGraphState] = StateGraph(
        AgentGraphState
    )
    graph.add_node("load_context", nodes.load_context)
    graph.add_node("classify_intent", nodes.classify_intent)
    graph.add_node("plan_action", nodes.plan_action)
    graph.add_node("check_permissions", nodes.check_permissions)
    graph.add_node("request_confirmation", nodes.request_confirmation)
    graph.add_node("execute_tools", nodes.execute_tools)
    graph.add_node("validate_result", nodes.validate_result)
    graph.add_node("compose_response", nodes.compose_response)
    graph.add_node("save_execution", nodes.save_execution)

    graph.add_edge(START, "load_context")
    graph.add_edge("load_context", "classify_intent")
    graph.add_edge("classify_intent", "plan_action")
    graph.add_edge("plan_action", "check_permissions")

    graph.add_conditional_edges(
        "check_permissions",
        _route_after_permissions,
        {
            "request_confirmation": "request_confirmation",
            "execute_tools": "execute_tools",
            "compose_response": "compose_response",
        },
    )

    graph.add_edge("request_confirmation", "save_execution")
    graph.add_edge("execute_tools", "validate_result")
    graph.add_conditional_edges(
        "validate_result",
        _route_after_validation,
        {
            "plan_action": "plan_action",
            "compose_response": "compose_response",
        },
    )
    graph.add_edge("compose_response", "save_execution")
    graph.add_edge("save_execution", END)

    return graph.compile()
