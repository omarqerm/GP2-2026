"""Builds the analysis graph:

START -> validate_input -> extract_profile -> [requested sections, in parallel] -> aggregate -> END
"""

from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph

from cv_agent.agent.nodes import Nodes, route_sections
from cv_agent.agent.state import AgentState
from cv_agent.config import SECTIONS
from cv_agent.llm.structured_call import StructuredCaller


def build_graph(
    caller: StructuredCaller,
    *,
    checkpointer: Any = None,
    interrupt_before: list[str] | None = None,
) -> Any:
    nodes = Nodes(caller)
    builder: StateGraph = StateGraph(AgentState)
    builder.add_node("validate_input", nodes.validate_input)
    builder.add_node("extract_profile", nodes.extract_profile)
    for name in SECTIONS:
        builder.add_node(name, nodes.section_node(name))  # type: ignore[arg-type]
    builder.add_node("aggregate", nodes.aggregate)

    builder.add_edge(START, "validate_input")
    builder.add_edge("validate_input", "extract_profile")
    builder.add_conditional_edges("extract_profile", route_sections, [*SECTIONS, "aggregate"])
    for name in SECTIONS:
        builder.add_edge(name, "aggregate")
    builder.add_edge("aggregate", END)

    return builder.compile(checkpointer=checkpointer, interrupt_before=interrupt_before)


def initial_state(
    *,
    analysis_id: str,
    cv_id: str,
    cv_text: str,
    cv_script: str,
    output_language: str,
    requested_sections: list[str],
    job_description: str | None = None,
) -> AgentState:
    return AgentState(
        analysis_id=analysis_id,
        cv_id=cv_id,
        cv_text=cv_text,
        cv_script=cv_script,
        output_language=output_language,
        requested_sections=list(requested_sections),
        job_description=job_description,
        errors=[],
        usage=[],
    )
