from __future__ import annotations

import csv
import io
from collections.abc import Iterable
from typing import Any

from cv_agent.db.models import Analysis

CANDIDATE_COLUMNS = [
    "analysis_id",
    "created_at",
    "status",
    "file_name",
    "headline",
    "seniority",
    "years_experience",
    "primary_domain",
    "top_skills",
    "best_career_field",
    "cv_score",
    "ats_score",
    "ats_verdict",
    "ats_target_role",
    "ats_missing_keywords",
    "salary_typical_jod",
    "salary_min_jod",
    "salary_max_jod",
    "automation_risk_score",
    "cognitive_style",
    "output_language",
    "duration_s",
]


def _get(data: dict[str, Any] | None, *path: str) -> Any:
    current: Any = data or {}
    for key in path:
        if not isinstance(current, dict):
            return None
        current = current.get(key)
    return current


def _join(items: Any, limit: int = 8) -> str:
    if not isinstance(items, list):
        return ""
    return "; ".join(str(i) for i in items[:limit] if i not in (None, ""))


def candidate_row(analysis: Analysis, file_name: str | None) -> dict[str, Any]:
    result = analysis.result or {}
    profile = analysis.profile or {}
    skills = [s.get("name") for s in profile.get("skills") or [] if isinstance(s, dict)]
    return {
        "analysis_id": str(analysis.id),
        "created_at": analysis.created_at.isoformat() if analysis.created_at else "",
        "status": analysis.status,
        "file_name": file_name or "",
        "headline": profile.get("headline") or _get(result, "professional_summary", "headline"),
        "seniority": profile.get("seniority"),
        "years_experience": profile.get("total_years_experience"),
        "primary_domain": profile.get("primary_domain"),
        "top_skills": _join(skills),
        "best_career_field": _get(result, "career_fields", "best_fit"),
        "cv_score": _get(result, "improvement_tips", "overall_cv_score"),
        "ats_score": _get(result, "ats_score", "overall_score"),
        "ats_verdict": _get(result, "ats_score", "verdict"),
        "ats_target_role": _get(result, "ats_score", "target_role"),
        "ats_missing_keywords": _join(_get(result, "ats_score", "missing_keywords")),
        "salary_typical_jod": _get(result, "salary_estimate", "monthly_gross_typical"),
        "salary_min_jod": _get(result, "salary_estimate", "monthly_gross_min"),
        "salary_max_jod": _get(result, "salary_estimate", "monthly_gross_max"),
        "automation_risk_score": _get(result, "automation_risk", "overall_risk_score"),
        "cognitive_style": _get(result, "cognitive_style", "dominant_style"),
        "output_language": analysis.output_language,
        "duration_s": round(analysis.duration_ms / 1000, 1) if analysis.duration_ms else None,
    }


def to_csv(rows: Iterable[dict[str, Any]], columns: list[str]) -> bytes:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: "" if row.get(k) is None else row.get(k) for k in columns})
    return ("\ufeff" + buffer.getvalue()).encode("utf-8")


def flatten(value: Any, prefix: str = "") -> list[tuple[str, Any]]:
    if isinstance(value, dict):
        out: list[tuple[str, Any]] = []
        for key, item in value.items():
            out.extend(flatten(item, f"{prefix}.{key}" if prefix else str(key)))
        return out
    if isinstance(value, list):
        if all(not isinstance(i, dict | list) for i in value):
            return [(prefix, "; ".join(str(i) for i in value))]
        out = []
        for index, item in enumerate(value, start=1):
            out.extend(flatten(item, f"{prefix}[{index}]"))
        return out
    return [(prefix, value)]


def analysis_csv(analysis: Analysis) -> bytes:
    rows = [
        {"section": path.split(".", 1)[0], "field": path.split(".", 1)[-1], "value": value}
        for path, value in flatten(analysis.result or {})
    ]
    return to_csv(rows, ["section", "field", "value"])
