"""Fits a CV into the model's context window and works out plain facts about it."""

from __future__ import annotations

import re
from typing import Any

PROMPT_CV_CHARS = 20_000
# Measured with qwen3.5:4b. The rules, key facts, instructions and schema of the largest section
# take about 2,000 tokens; whatever is left after the answer is for the CV.
PROMPT_OTHER_TOKENS = 2_000
ANSWER_TOKENS = 1_800
MIN_CV_TOKENS = 1_500
CHARS_PER_TOKEN = {"latin": 3.9, "unknown": 3.5, "arabic": 2.8}
MIXED_CHARS_PER_TOKEN = 2.5

SHORT_LINE = 60
REPEAT_MIN_CHARS = 30
MANY_REPEATS = 3
CUT_NOTE = "[the rest of the CV was cut to fit; do not treat it as missing]"
CONDENSED_NOTE = "[some routine duty lines were left out to fit; do not treat them as missing]"


def cv_char_limit(context_tokens: int | None, script: str | None) -> int:
    if not context_tokens:
        return PROMPT_CV_CHARS
    tokens = max(MIN_CV_TOKENS, context_tokens - PROMPT_OTHER_TOKENS - ANSWER_TOKENS)
    return min(PROMPT_CV_CHARS, int(tokens * CHARS_PER_TOKEN.get(script or "", 2.5)))


def _key(line: str) -> str:
    return re.sub(r"[\W_]+", " ", line).strip().casefold()


def _is_prose(line: str) -> bool:
    """A sentence rather than a heading, a job title or an employer's name."""
    words = re.findall(r"[^\W\d_]+", line)
    capitals = sum(w[0].isupper() for w in words)
    return len(words) >= 4 and capitals < len(words) / 2


def repeated_lines(text: str) -> list[str]:
    """Longer lines that appear again later in the CV, in order, once per repeat."""
    seen: set[str] = set()
    repeats = []
    for line in text.splitlines():
        key = _key(line)
        if len(key) < REPEAT_MIN_CHARS or not _is_prose(line):
            continue
        if key in seen:
            repeats.append(line.strip())
        seen.add(key)
    return repeats


def _without_repeats(lines: list[str]) -> list[str]:
    seen: set[str] = set()
    kept = []
    for line in lines:
        key = _key(line)
        if len(key) >= REPEAT_MIN_CHARS and _is_prose(line):
            if key in seen:
                continue
            seen.add(key)
        kept.append(line)
    return kept


def _is_plain(line: str) -> bool:
    """Running text with no date, number or amount: the first thing to give up."""
    return len(line.strip()) > SHORT_LINE and _is_prose(line) and not re.search(r"\d", line)


def _keep_first_of_each_run(lines: list[str], keep: int) -> list[str]:
    kept = []
    run = 0
    for line in lines:
        if not line.strip():
            kept.append(line)
            continue
        run = run + 1 if _is_plain(line) else 0
        if run <= keep:
            kept.append(line)
    return kept


def cv_excerpt(text: str, limit: int) -> str:
    """The CV within `limit` characters. A long CV first loses repeated lines, then the tail of
    long duty lists, so later sections (publications, grants, older roles) still get through."""
    if len(text) <= limit:
        return text
    lines = _without_repeats(text.splitlines())
    if len("\n".join(lines)) <= limit:
        return "\n".join(lines)
    room = limit - len(CONDENSED_NOTE) - 1
    for keep in range(12, 0, -1):
        shorter = "\n".join(_keep_first_of_each_run(lines, keep))
        if len(shorter) <= room:
            return shorter.rstrip() + "\n" + CONDENSED_NOTE
    cut = shorter[: limit - len(CUT_NOTE) - 1]
    newline = cut.rfind("\n")
    if newline > limit * 0.8:
        cut = cut[:newline]
    return cut.rstrip() + "\n" + CUT_NOTE


_ACADEMIC = re.compile(
    r"\b(professor|lecturer|faculty member|dean|postdoc\w*|teaching fellow)\b"
    r"|أستاذ (?:مساعد|مشارك|دكتور|جامعي)|محاضر|عضو هيئة تدريس",
    re.IGNORECASE,
)
# Titles that schools, companies or the army use too; they count only at a university.
_ACADEMIC_AT_UNIVERSITY = re.compile(r"أستاذ|عميد|رئيس قسم")
_UNIVERSITY = re.compile(r"جامع|كلية|universit|college", re.IGNORECASE)
_ONGOING = re.compile(r"present|current|now|حتى الآن|الحالي|الآن", re.IGNORECASE)


def _is_ongoing(role: dict[str, Any]) -> bool:
    end = role.get("end")
    return bool(role.get("is_current")) or not end or bool(_ONGOING.search(str(end)))


def latest_roles(profile: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The roles the person holds now, or the one that ended last."""
    roles = (profile or {}).get("experience") or []
    ongoing = [r for r in roles if _is_ongoing(r)]
    return ongoing or sorted(roles, key=lambda r: str(r.get("end")), reverse=True)[:1]


def _is_academic_role(role: dict[str, Any]) -> bool:
    title = str(role.get("title") or "")
    return bool(
        _ACADEMIC.search(title)
        or (
            _ACADEMIC_AT_UNIVERSITY.search(title)
            and _UNIVERSITY.search(f"{title} {role.get('company') or ''}")
        )
    )


def is_academic(profile: dict[str, Any] | None) -> bool:
    return any(_is_academic_role(r) for r in latest_roles(profile))


_CHECK_TIPS = {
    "en": {
        "no_current_role": (
            "The newest role, {title}, ended {end} and no current role is listed",
            "Add the job you hold now with its title, employer and start date. If you are still in "
            "this role, change its end date to Present.",
        ),
        "repeats": (
            "{count} duty lines are repeated word for word",
            'Keep each duty once, starting with "{example}". Use the space for what was different '
            "in each role.",
        ),
    },
    "ar": {
        "no_current_role": (
            "أحدث وظيفة ({title}) انتهت في {end} ولا توجد وظيفة حالية",
            "أضف وظيفتك الحالية مع المسمى وجهة العمل وتاريخ البدء، أو عدّل تاريخ الانتهاء إذا كنت "
            "لا تزال في هذه الوظيفة.",
        ),
        "repeats": (
            "عدد أسطر المهام المكررة حرفيًا: {count}",
            "اذكر كل مهمة مرة واحدة، بدءًا من «{example}»، واستخدم المساحة لتوضيح ما ميّز كل وظيفة.",
        ),
    },
}


# A tip from the model on the same subject is dropped in favour of the one worked out here.
_SAME_SUBJECT = {
    "no_current_role": re.compile(r"current role|end date|الوظيفة الحالية|تاريخ الانتهاء", re.I),
    "repeats": re.compile(r"repeat|duplicat|identical|redundan|مكرر|تكرار", re.I),
}


def _check_tips(
    text: str, profile: dict[str, Any] | None, language: str
) -> dict[str, dict[str, Any]]:
    wording = _CHECK_TIPS.get(language, _CHECK_TIPS["en"])

    def tip(kind: str, category: str, priority: str, **facts: Any) -> dict[str, Any]:
        issue, recommendation = wording[kind]
        return {
            "category": category,
            "priority": priority,
            "issue": issue.format(**facts),
            "recommendation": recommendation.format(**facts),
            "example_before": None,
            "example_after": None,
        }

    tips = {}
    latest = latest_roles(profile)
    if latest and not _is_ongoing(latest[0]):
        role = latest[0]
        tips["no_current_role"] = tip(
            "no_current_role", "content", "high", title=role.get("title"), end=role.get("end")
        )
    repeats = repeated_lines(text)
    if len(repeats) >= MANY_REPEATS:
        example = " ".join(repeats[0].strip(" .-•·").split()[:8])
        tips["repeats"] = tip("repeats", "structure", "high", count=len(repeats), example=example)
    return tips


def add_check_tips(
    tips: list[dict[str, Any]], text: str, profile: dict[str, Any] | None, language: str
) -> list[dict[str, Any]]:
    """Puts tips worked out from the CV itself, which are always right, ahead of the model's."""
    checks = _check_tips(text, profile, language)
    others = [
        t
        for t in tips
        if not any(_SAME_SUBJECT[k].search(f"{t['issue']} {t['recommendation']}") for k in checks)
    ]
    return [*checks.values(), *others]
