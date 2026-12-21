"""Scores worked out in code from the parts the model gave, so the same parts always give the
same total."""

from __future__ import annotations

from typing import Any

ATS_WEIGHTS = {
    "keywords": 0.25,
    "skills": 0.25,
    "experience": 0.25,
    "education": 0.15,
    "formatting": 0.10,
}
ATS_VERDICTS = ((80, "strong_match"), (65, "good_match"), (45, "partial_match"))
RISK_LEVELS = ((70, "high"), (50, "elevated"), (30, "moderate"))
MINIMUM_WAGE_JOD = 290


def _band(score: int, bands: tuple[tuple[int, str], ...], lowest: str) -> str:
    return next((label for floor, label in bands if score >= floor), lowest)


def _clamp(value: float) -> int:
    return max(0, min(100, round(value)))


def anchor_ats(payload: dict[str, Any]) -> dict[str, Any]:
    breakdown = dict(payload.get("breakdown") or {})
    job_match = payload.get("mode") == "job_match"
    matched = len(payload.get("matched_keywords") or [])
    missing = len(payload.get("missing_keywords") or [])
    if job_match and matched + missing:
        coverage = 100 * matched / (matched + missing)
        breakdown["keywords"] = _clamp((coverage + int(breakdown.get("keywords") or 0)) / 2)
    overall = _clamp(sum(w * int(breakdown.get(k) or 0) for k, w in ATS_WEIGHTS.items()))
    if job_match and payload.get("knockout_issues"):
        overall = min(overall, 60)
    return {
        **payload,
        "breakdown": breakdown,
        "overall_score": overall,
        "verdict": _band(overall, ATS_VERDICTS, "weak_match"),
    }


def anchor_automation_risk(payload: dict[str, Any]) -> dict[str, Any]:
    tasks = payload.get("task_exposure") or []
    shares = [max(0, int(t.get("share_of_role_pct") or 0)) for t in tasks]
    if not tasks:
        return payload
    if sum(shares) == 0:
        shares = [1] * len(tasks)
    total = sum(shares)
    overall = _clamp(
        sum(s * int(t.get("automation_exposure") or 0) for s, t in zip(shares, tasks, strict=True))
        / total
    )
    return {
        **payload,
        "overall_risk_score": overall,
        "risk_level": _band(overall, RISK_LEVELS, "low"),
    }


def anchor_salary(payload: dict[str, Any]) -> dict[str, Any]:
    low, typical, high = sorted(
        max(MINIMUM_WAGE_JOD, int(payload.get(k) or 0))
        for k in ("monthly_gross_min", "monthly_gross_typical", "monthly_gross_max")
    )
    return {
        **payload,
        "monthly_gross_min": low,
        "monthly_gross_typical": typical,
        "monthly_gross_max": high,
    }


MIN_FIELD_FIT = 30


def anchor_career_fields(payload: dict[str, Any]) -> dict[str, Any]:
    suggestions = sorted(
        (
            s
            for s in payload.get("suggestions") or []
            if int(s.get("fit_score") or 0) >= MIN_FIELD_FIT
        ),
        key=lambda s: -int(s.get("fit_score") or 0),
    )[:4]
    best = suggestions[0].get("field") if suggestions else ""
    return {**payload, "suggestions": suggestions, "best_fit": best}


ANCHORS = {
    "ats_score": anchor_ats,
    "automation_risk": anchor_automation_risk,
    "salary_estimate": anchor_salary,
    "career_fields": anchor_career_fields,
}


def anchor(section: str, payload: dict[str, Any]) -> dict[str, Any]:
    fn = ANCHORS.get(section)
    return fn(payload) if fn else payload
