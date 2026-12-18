from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


class NodeError(TypedDict):
    node: str
    code: str
    message: str


class NodeUsage(TypedDict):
    node: str
    input_tokens: int
    output_tokens: int
    total_tokens: int
    elapsed_ms: int
    attempts: int


class AgentState(TypedDict, total=False):
    analysis_id: str
    cv_id: str
    cv_text: str
    cv_script: str
    output_language: str
    requested_sections: list[str]
    cv_block: str
    profile: dict[str, Any] | None
    professional_summary: dict[str, Any] | None
    career_fields: dict[str, Any] | None
    improvement_tips: dict[str, Any] | None
    career_trajectory: dict[str, Any] | None
    skill_half_life: dict[str, Any] | None
    interview_questions: dict[str, Any] | None
    automation_risk: dict[str, Any] | None
    cognitive_style: dict[str, Any] | None
    ats_score: dict[str, Any] | None
    salary_estimate: dict[str, Any] | None
    job_description: str | None
    errors: Annotated[list[NodeError], operator.add]
    usage: Annotated[list[NodeUsage], operator.add]
    status: str
    usage_summary: dict[str, Any]
