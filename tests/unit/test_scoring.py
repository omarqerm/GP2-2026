from cv_agent.agent.schemas import SECTION_SCHEMAS, CandidateProfile, CareerFieldSuggestions
from cv_agent.agent.scoring import anchor, without_tools
from cv_agent.config import Settings
from cv_agent.llm.factory import build_chat_model


def _ats(**over):
    base = {
        "mode": "job_match",
        "target_role": "Backend developer",
        "overall_score": 12,
        "verdict": "weak_match",
        "breakdown": {
            "keywords": 75,
            "skills": 80,
            "experience": 70,
            "education": 90,
            "formatting": 100,
        },
        "matched_keywords": ["Python", "SQL", "Docker"],
        "missing_keywords": ["Kubernetes"],
        "knockout_issues": [],
        "quick_fixes": ["x", "y"],
    }
    return {**base, **over}


def test_ats_total_comes_from_the_breakdown():
    out = anchor("ats_score", _ats())
    assert out["breakdown"]["keywords"] == 75
    assert out["overall_score"] == 80
    assert out["verdict"] == "strong_match"
    assert anchor("ats_score", _ats(overall_score=99)) == out


def test_ats_knockout_caps_the_total():
    out = anchor("ats_score", _ats(knockout_issues=["Needs a driving licence"]))
    assert out["overall_score"] == 60
    assert out["verdict"] == "partial_match"
    general = anchor("ats_score", _ats(mode="general", knockout_issues=["x"]))
    assert general["overall_score"] == 80


def test_automation_risk_is_the_time_weighted_exposure():
    payload = {
        "overall_risk_score": 5,
        "risk_level": "low",
        "task_exposure": [
            {"task": "a", "share_of_role_pct": 75, "automation_exposure": 80, "rationale": ""},
            {"task": "b", "share_of_role_pct": 25, "automation_exposure": 20, "rationale": ""},
        ],
    }
    out = anchor("automation_risk", payload)
    assert out["overall_risk_score"] == 65
    assert out["risk_level"] == "elevated"


def test_salary_range_is_ordered_and_above_minimum_wage():
    out = anchor(
        "salary_estimate",
        {"monthly_gross_min": 900, "monthly_gross_typical": 100, "monthly_gross_max": 700},
    )
    assert (out["monthly_gross_min"], out["monthly_gross_typical"], out["monthly_gross_max"]) == (
        290,
        700,
        900,
    )


def test_career_fields_best_fit_is_the_top_score():
    out = anchor(
        "career_fields",
        {
            "best_fit": "Design",
            "suggestions": [
                {"field": "Design", "fit_score": 60},
                {"field": "Data", "fit_score": 85},
                {"field": "Nursing", "fit_score": 29},
            ],
        },
    )
    assert out["best_fit"] == "Data"
    assert [s["field"] for s in out["suggestions"]] == ["Data", "Design"]


def test_career_fields_are_capped_at_four():
    many = [
        {
            "field": f"F{i}",
            "fit_score": 50,
            "rationale": "r",
            "matching_skills": list("abcdef"),
            "transition_difficulty": "low",
        }
        for i in range(9)
    ]
    parsed = CareerFieldSuggestions.model_validate(
        {"suggestions": many, "best_fit": "F0", "method_note": "m", "confidence": 0.8}
    )
    assert len(parsed.suggestions) == 4
    assert len(parsed.suggestions[0].matching_skills) == 4
    schema = CareerFieldSuggestions.model_json_schema()
    assert schema["properties"]["suggestions"]["maxItems"] == 4


def test_ollama_gets_qwen_sampling_and_a_seed_by_default():
    settings = Settings(database_url="postgresql://u:p@localhost/db", llm_provider="ollama")
    chat = build_chat_model(settings).chat_model
    assert chat.temperature == 0.7 and chat.top_p == 0.8 and chat.top_k == 20
    assert chat.seed == 42


CV = "Developed plans for 12 projects. Skills: Machine Learning, Kanban. Taught maths."


def _tips(**tip):
    base = {"category": "impact", "priority": "high", "issue": "i", "recommendation": "r"}
    parts = {"qualifications": 90, "experience": 90, "achievements": 80, "presentation": 60}
    return {
        "score_parts": parts,
        "overall_cv_score": 5,
        "tips": [{**base, "example_before": None, "example_after": None, **tip}],
        "ats_keywords_missing": ["machine learning", "Scopus"],
    }


def test_cv_score_comes_from_its_parts():
    out = anchor("improvement_tips", _tips(), CV)
    assert out["overall_cv_score"] == 83
    assert out["ats_keywords_missing"] == ["Scopus"]


def test_rewrites_with_invented_facts_are_dropped():
    def after(text, before="Developed plans for 12 projects"):
        payload = _tips(example_before=before, example_after=text)
        return anchor("improvement_tips", payload, CV)["tips"][0]["example_after"]

    assert after("Developed plans for 12 projects, saving [number] hours")
    assert after("Developed plans for 12 projects, saving $250,000") is None
    assert after("Developed plans for 12 projects using TensorFlow") is None
    assert after("Developed plans for [number] projects") is None
    assert after("Led 12 projects", before="A line that is not in the CV") is None


def test_ats_keywords_found_in_the_cv_are_not_missing():
    payload = _ats(missing_keywords=["Machine learning", "Kubernetes"], matched_keywords=["SQL"])
    out = anchor("ats_score", payload, CV)
    assert out["matched_keywords"] == ["SQL", "Machine learning"]
    assert out["missing_keywords"] == ["Kubernetes"]


def test_tips_that_only_repeat_a_word_are_dropped():
    assert (
        anchor("improvement_tips", _tips(issue="مهارات المهارات المهارات المهارات"), CV)["tips"]
        == []
    )


def test_general_ats_accepts_other_word_forms():
    cv = "Developed curricula, and recommended revisions."
    payload = _ats(mode="general", missing_keywords=["Curriculum development", "Accreditation"])
    assert anchor("ats_score", payload, cv)["missing_keywords"] == ["Accreditation"]
    job = _ats(missing_keywords=["Curriculum development"])
    assert anchor("ats_score", job, cv)["missing_keywords"] == ["Curriculum development"]


def test_academics_are_not_asked_for_tools_they_never_mention():
    payload = {"missing_keywords": ["Python", "R", "Research supervision", "Kanban"]}
    assert without_tools(payload, CV)["missing_keywords"] == ["Research supervision", "Kanban"]
    tips = {"tips": [{"issue": "Skills", "recommendation": "Add Docker and Git."}]}
    assert without_tools(tips, CV)["tips"] == []
    assert without_tools(tips, "Docker, Git")["tips"]


def test_every_list_the_model_writes_has_a_limit():
    def unlimited(node, path=""):
        if isinstance(node, list):
            return [p for v in node for p in unlimited(v, path)]
        if not isinstance(node, dict):
            return []
        here = [path] if node.get("type") == "array" and "maxItems" not in node else []
        return here + [p for k, v in node.items() for p in unlimited(v, f"{path}/{k}")]

    for schema in (CandidateProfile, *SECTION_SCHEMAS.values()):
        assert unlimited(schema.model_json_schema(), schema.__name__) == []
