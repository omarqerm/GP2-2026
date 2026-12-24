"""Scores worked out in code from the parts the model gave, so the same parts always give the
same total."""

from __future__ import annotations

import re
from typing import Any

from cv_agent.agent.cv_text import MANY_REPEATS, repeated_lines

ATS_WEIGHTS = {
    "keywords": 0.25,
    "skills": 0.25,
    "experience": 0.25,
    "education": 0.15,
    "formatting": 0.10,
}
CV_WEIGHTS = {
    "qualifications": 0.30,
    "experience": 0.30,
    "achievements": 0.25,
    "presentation": 0.15,
}
ATS_VERDICTS = ((80, "strong_match"), (65, "good_match"), (45, "partial_match"))
RISK_LEVELS = ((70, "high"), (50, "elevated"), (30, "moderate"))
PRIORITIES = ("high", "medium", "low")
MAX_TIPS = 4
MAX_REPETITIVE = 75  # presentation score of a CV that repeats its duty lines
MINIMUM_WAGE_JOD = 290


def _band(score: int, bands: tuple[tuple[int, str], ...], lowest: str) -> str:
    return next((label for floor, label in bands if score >= floor), lowest)


def _clamp(value: float) -> int:
    return max(0, min(100, round(value)))


def _flat(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.casefold()))


def _in_cv(phrase: str, flat_cv: str) -> bool:
    flat = _flat(phrase)
    return bool(flat) and f" {flat} " in f" {flat_cv} "


def _on_one_line(phrase: str, cv_text: str) -> bool:
    """The words of the phrase share a line, in any form ("curriculum development" is shown by
    "developed curricula")."""
    stems = [w[:5] for w in _flat(phrase).split()]
    return bool(stems) and any(
        all(any(w.startswith(s) if len(s) == 5 else w == s for w in words) for s in stems)
        for words in (_flat(line).split() for line in cv_text.splitlines())
    )


_TOOLS = re.compile(
    r"\b(python|java|javascript|c\+\+|sql|matlab|tensorflow|pytorch|git|github|docker|kubernetes"
    r"|jenkins|jira|aws|azure|cloud computing|ci/cd|devops)(?!\w)|^r$",
    re.IGNORECASE,
)


def without_tools(payload: dict[str, Any], cv_text: str) -> dict[str, Any]:
    """Small models ask every software person for programming tools. For university staff, drop
    advice built on tools that the CV never mentions."""
    flat_cv = _flat(cv_text)

    def asks_for_tool(text: str) -> bool:
        return any(not _in_cv(m.group(), flat_cv) for m in _TOOLS.finditer(text))

    out = dict(payload)
    for key in ("missing_keywords", "ats_keywords_missing", "quick_fixes"):
        if key in out:
            out[key] = [v for v in out[key] if not asks_for_tool(v)]
    if "tips" in out:
        out["tips"] = [
            t for t in out["tips"] if not asks_for_tool(f"{t['issue']} {t['recommendation']}")
        ]
    return out


_CHINESE = re.compile(r"\s*[\u3000-\u30ff\u3400-\u9fff\uff00-\uffef]+")


def without_stray_letters(value: Any) -> Any:
    """Qwen now and then slips a Chinese word into Arabic text; take it out."""
    if isinstance(value, dict):
        return {k: without_stray_letters(v) for k, v in value.items()}
    if isinstance(value, list):
        return [without_stray_letters(v) for v in value]
    return _CHINESE.sub("", value).strip() if isinstance(value, str) else value


def anchor_ats(payload: dict[str, Any], cv_text: str = "") -> dict[str, Any]:
    breakdown = dict(payload.get("breakdown") or {})
    job_match = payload.get("mode") == "job_match"
    flat_cv = _flat(cv_text)
    missing = list(dict.fromkeys(payload.get("missing_keywords") or []))
    present = [
        k for k in missing if _in_cv(k, flat_cv) or (not job_match and _on_one_line(k, cv_text))
    ]
    matched = list(dict.fromkeys([*(payload.get("matched_keywords") or []), *present]))
    missing = [k for k in missing if k not in matched]
    if job_match and matched + missing:
        coverage = 100 * len(matched) / len(matched + missing)
        breakdown["keywords"] = _clamp((coverage + int(breakdown.get("keywords") or 0)) / 2)
    overall = _clamp(sum(w * int(breakdown.get(k) or 0) for k, w in ATS_WEIGHTS.items()))
    if job_match and payload.get("knockout_issues"):
        overall = min(overall, 60)
    return {
        **payload,
        "breakdown": breakdown,
        "matched_keywords": matched,
        "missing_keywords": missing,
        "overall_score": overall,
        "verdict": _band(overall, ATS_VERDICTS, "weak_match"),
    }


def _invents_facts(after: str, cv_text: str) -> bool:
    """True when a rewrite has a figure or a name that the CV does not."""
    known = set(re.findall(r"\w+", cv_text.casefold()))
    for sentence in re.split(r"[.!?:;|\n]\s*", after):
        words = re.findall(r"\w+", sentence)
        for i, word in enumerate(words):
            named = i > 0 and word[0].isupper()
            if (named or any(c.isdigit() for c in word)) and word.casefold() not in known:
                return True
    return False


def _stutters(text: str) -> bool:
    return re.search(r"\b(\w+)(?:\W+\1\b){2}", text.casefold()) is not None


def anchor_tips(payload: dict[str, Any], cv_text: str = "") -> dict[str, Any]:
    flat_cv = _flat(cv_text)
    tips = []
    for tip in payload.get("tips") or []:
        if _stutters(tip["issue"]):
            continue
        before, after = tip.get("example_before"), tip.get("example_after")
        usable = (
            before
            and after
            and _in_cv(before, flat_cv)
            and _flat(before) != _flat(after)
            and not _invents_facts(after, cv_text)
            and set(re.findall(r"\d+", before)) <= set(re.findall(r"\d+", after))
        )
        tips.append(tip if usable else {**tip, "example_before": None, "example_after": None})
    tips.sort(key=lambda tip: PRIORITIES.index(tip["priority"]))
    parts = dict(payload.get("score_parts") or {})
    if len(repeated_lines(cv_text)) >= MANY_REPEATS:
        parts["presentation"] = min(MAX_REPETITIVE, int(parts.get("presentation") or 0))
    missing = payload.get("ats_keywords_missing") or []
    return {
        **payload,
        "overall_cv_score": _clamp(sum(w * int(parts.get(k) or 0) for k, w in CV_WEIGHTS.items())),
        "score_parts": parts,
        "tips": tips[:MAX_TIPS],
        "ats_keywords_missing": [k for k in dict.fromkeys(missing) if not _on_one_line(k, cv_text)],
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
    "automation_risk": anchor_automation_risk,
    "salary_estimate": anchor_salary,
    "career_fields": anchor_career_fields,
}


CV_ANCHORS = {"ats_score": anchor_ats, "improvement_tips": anchor_tips}


def anchor(section: str, payload: dict[str, Any], cv_text: str = "") -> dict[str, Any]:
    if section in CV_ANCHORS:
        return CV_ANCHORS[section](payload, cv_text)
    fn = ANCHORS.get(section)
    return fn(payload) if fn else payload
