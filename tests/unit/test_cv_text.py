from cv_agent.agent.cv_text import (
    CONDENSED_NOTE,
    CUT_NOTE,
    add_check_tips,
    cv_excerpt,
    is_academic,
    repeated_lines,
)

DUTIES = [
    f"Prepared {w} plans with the wider department and shared the outcome with every team involved"
    for w in ("lesson", "budget", "travel", "hiring", "safety", "office", "garden", "sports")
]
LONG_CV = "\n".join(
    [
        "SARA HADDAD",
        "Assistant Professor, Example University, Oct 2019 - Sep 2023",
        *DUTIES,
        "Lecturer, Another University, Sep 2012 - Aug 2019",
        *(d.replace("plans", "reports") for d in DUTIES),
        "PUBLICATIONS",
        "Haddad, S. A study of testing. Journal of Examples, 2021.",
        "Research grant worth $50,000, 2022",
    ]
)


def role(title, start=None, end=None, current=False):
    return {"title": title, "start": start, "end": end, "is_current": current}


def test_long_cv_keeps_every_section():
    out = cv_excerpt(LONG_CV, 1200)
    assert len(out) <= 1200
    for part in ("Lecturer, Another University", "Journal of Examples, 2021", "$50,000"):
        assert part in out
    assert out.endswith(CONDENSED_NOTE)


def test_repeated_duty_lines_go_first_but_employers_stay():
    employer = "Example Consulting And Development, Edmonton, Alberta, Canada"
    text = "\n".join([employer, *DUTIES, employer, *DUTIES])
    out = cv_excerpt(text, len(text) - 10)
    assert out.count(employer) == 2
    assert out.count(DUTIES[0]) == 1
    assert CONDENSED_NOTE not in out
    assert repeated_lines(text) == DUTIES


def test_text_without_plain_lines_is_cut_at_the_end():
    text = "\n".join(f"Item {i} from the year 2020" for i in range(200))
    out = cv_excerpt(text, 1000)
    assert out.endswith(CUT_NOTE) and len(out) <= 1000


def test_academic_is_decided_by_the_latest_role():
    professor = role("Assistant Professor", "2022", "2024")
    engineer = role("Backend Engineer", "2018", "present", True)
    assert is_academic({"experience": [role("CEO", "2016", "2019"), professor]})
    assert not is_academic({"experience": [role("Teaching Assistant", "2012", "2014"), engineer]})
    assert not is_academic({"experience": [professor, engineer]})
    assert is_academic({"experience": [role("أستاذ مساعد في هندسة البرمجيات", "2020", None)]})
    assert not is_academic(None)


def tip(issue):
    return {"issue": issue, "recommendation": "Fix it.", "priority": "high", "category": "content"}


def test_check_tips_replace_model_tips_on_the_same_subject():
    text = "\n".join([*DUTIES, *DUTIES])
    profile = {"experience": [role("Assistant Professor", "2022", "2024-09")]}
    mine = [tip("Duties are repeated in two roles"), tip("Grants lack your role")]
    out = add_check_tips(mine, text, profile, "en")
    assert [t["issue"] for t in out] == [
        "The newest role, Assistant Professor, ended 2024-09 and no current role is listed",
        "8 duty lines are repeated word for word",
        "Grants lack your role",
    ]
    assert "2024-09" in add_check_tips([], text, profile, "ar")[0]["issue"]
    current = {"experience": [role("Nurse", "2020", "present")]}
    assert add_check_tips(mine, "short", current, "en") == mine
