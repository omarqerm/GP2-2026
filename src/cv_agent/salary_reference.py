"""Published Jordan salary figures that the salary_estimate section starts from."""

from __future__ import annotations

import json
import re
from functools import cache
from pathlib import Path
from typing import Any

DATA_FILE = Path(__file__).parent / "data" / "jordan_salaries.json"
MAX_ROLES = 3


@cache
def load() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    return data


@cache
def _pattern(keyword: str) -> re.Pattern[str]:
    return re.compile(r"(?<![a-z0-9ء-ي])" + re.escape(keyword) + r"(?![a-z0-9ء-ي])")


_ARABIC_SPELLING = str.maketrans("أإآىة", "ااايه")


def _plain(text: str) -> str:
    """Lower case, with Arabic spelling differences and the article "ال" taken out."""
    return re.sub(
        r"(?<![ء-ي])(?:ال|لل|وال|بال)(?=[ء-ي]{3})", "", text.lower().translate(_ARABIC_SPELLING)
    )


@cache
def _keywords(title: str) -> list[str]:
    role = next(r for r in load()["roles"] if r["title"] == title)
    return [_plain(k) for k in (*role["keywords"], *role.get("keywords_ar", []))]


def _hits(keywords: list[str], text: str) -> int:
    return sum(len(k.split()) + 1 for k in keywords if _pattern(k).search(text))


def match_roles(profile: dict[str, Any] | None, limit: int = MAX_ROLES) -> list[dict[str, Any]]:
    if not profile:
        return []
    titles = " ".join(str(r.get("title") or "") for r in profile.get("experience") or [])
    about = " ".join(str(profile.get(k) or "") for k in ("headline", "primary_domain"))
    skills = " ".join(str(s.get("name") or "") for s in profile.get("skills") or [])
    titles, about, skills = _plain(titles), _plain(about), _plain(skills)

    scored = []
    for role in load()["roles"]:
        kws = _keywords(role["title"])
        score = 3 * _hits(kws, titles) + 2 * _hits(kws, about) + _hits(kws, skills)
        if score:
            scored.append((score, role))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [role for _, role in scored[:limit]]


def _role_line(role: dict[str, Any]) -> str:
    parts = []
    if "bayt" in role:
        parts.append(f"Bayt.com average {role['bayt']}")
    lv = role.get("levels")
    if lv:
        extra = ", ".join(f"{k} {lv[k]}" for k in ("p25", "p75", "p90") if k in lv)
        parts.append(f"Levels.fyi median {lv['median']}" + (f" ({extra})" if extra else ""))
    gd = role.get("glassdoor")
    if gd:
        parts.append(f"Glassdoor average in Amman {gd['average']} (range {gd['low']}-{gd['high']})")
    us = role.get("university_scale")
    if us:
        parts.append(f"public university scale {us['min']}-{us['max']} before admin allowances")
    return f"- {role['title']}: " + "; ".join(parts)


def reference_block(profile: dict[str, Any] | None) -> str:
    data = load()
    nat = data["national"]
    groups = data["occupation_groups"]
    roles = match_roles(profile)

    lines = [
        "All figures are monthly gross salaries in JOD.",
        f"- National minimum wage: {nat['minimum_wage']} (2025 to 2027).",
        f"- National average wage: {nat['average_all']} ({nat['average_all_year']}); "
        f"public sector {nat['average_public']}, private sector {nat['average_private']} "
        f"({nat['sector_year']}).",
    ]
    if roles:
        lines.append("Closest job titles in published Jordan salary data:")
        lines += [_role_line(r) for r in roles]
        seen = []
        for r in roles:
            if r["group"] not in seen:
                seen.append(r["group"])
        for key in seen:
            g = groups[key]
            lines.append(f"- Official average for {g['label']}: {g['average']} ({g['year']}).")
        if any(r.get("engineer") for r in roles):
            steps = ", ".join(f"{s['years']} yrs: {s['min']}" for s in data["engineer_minimums"])
            lines.append(
                "- Jordan Engineers Association minimum for private-sector engineers by years "
                f"since graduation: {steps}. Managers get at least 20% more."
            )
    else:
        lines.append("No close job title in the data; use the occupation group averages:")
        lines += [f"- {g['label']}: {g['average']} ({g['year']})." for g in groups.values()]
    lines.append(
        "Bayt.com averages mix all experience levels, so treat them as mid-level pay at a local "
        "company. Levels.fyi leans toward international tech firms, so use it for the high end."
    )
    lines.append(
        "Price the candidate's current and highest role, not earlier ones. Senior, lead, head of "
        "department, director and full professor roles sit at or above the top of these ranges; "
        "private universities pay more than the public scale."
    )
    return "\n".join(lines)


def sources_for(profile: dict[str, Any] | None) -> list[dict[str, str]]:
    roles = match_roles(profile)
    keys = ["dos", "dos_sector", "min_wage"]
    if any("bayt" in r for r in roles):
        keys.append("bayt")
    if any("levels" in r for r in roles):
        keys.append("levels")
    if any("glassdoor" in r for r in roles):
        keys.append("glassdoor")
    if any("university_scale" in r for r in roles):
        keys.append("university_scale")
    if any(r.get("engineer") for r in roles):
        keys.append("jea")
    src = load()["sources"]
    return [{"name": src[k]["name"], "url": src[k]["url"]} for k in keys]
