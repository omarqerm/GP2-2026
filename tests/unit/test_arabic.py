"""Arabic CVs are read in the right order, and Arabic reports are Arabic throughout."""

from __future__ import annotations

import re
from pathlib import Path
from typing import get_args

import pytest

from cv_agent import salary_reference
from cv_agent.agent.cv_text import is_academic
from cv_agent.agent.schemas import SECTION_DISCLAIMERS, Seniority
from cv_agent.agent.scoring import without_stray_letters
from cv_agent.ingestion import extractors, normalize
from cv_agent.ingestion.rtl import is_backwards, reading_order
from cv_agent.llm.prompts.base import language_note

UI_JS = Path(__file__).parents[2] / "src" / "cv_agent" / "ui" / "js"


@pytest.mark.parametrize("name", ["cv_ar.pdf", "cv_ar_word.pdf", "cv_ar_web.pdf"])
def test_arabic_pdfs_are_read_in_reading_order(fixture_path: Path, name: str) -> None:
    text = normalize.normalize_text(extractors.extract(fixture_path / name, "pdf").text)
    for phrase in (
        "الخبرة العملية",
        "مهندس برمجيات أول، شركة نيمبوس لأنظمة الموارد البشرية",
        "(2021 - حتى الآن)",
        "باستخدام FastAPI تخدم ثلاثمئة عميل",
        "Python, FastAPI, PostgreSQL, Redis, Docker, Kubernetes, AWS",
        "بلاد الشام",
    ):
        assert phrase in text, phrase


def test_backwards_arabic_is_recognised_and_turned_round() -> None:
    logical = "مدير المبيعات في شركة الأردن (2018 - 2021) خبرة 7 سنوات في SAP ERP"
    backwards = ")2021 - 2018( ندرألا ةكرش يف تاعيبملا ريدم"
    assert not is_backwards(logical) and is_backwards(backwards)
    assert reading_order(backwards) == "مدير المبيعات في شركة الأردن (2018 - 2021)"
    assert not is_backwards("Senior Software Engineer, Amman")
    assert reading_order("Python, SQL") == "Python, SQL"


def test_main_language_ignores_english_tool_names(fixture_path: Path) -> None:
    arabic = (fixture_path / "cv_ar.txt").read_text(encoding="utf-8")
    assert normalize.main_language(arabic) == "ar"
    assert normalize.main_language("مهندس برمجيات خبير في تطوير الأنظمة Python SQL") == "ar"
    assert normalize.main_language((fixture_path / "cv_en.txt").read_text()) == "en"


def test_language_note() -> None:
    assert language_note("en", "en", "ats_score") is None
    note = language_note("ar", "en", "ats_score") or ""
    assert "in Modern Standard Arabic" in note
    assert "matched_keywords and missing_keywords are written in English" in note
    assert "Exception" not in (language_note("ar", "ar", "ats_score") or "")
    assert "without translating" in (language_note("ar", "en", "extract_profile") or "")
    assert "in English, even" in (language_note("en", "ar", "career_fields") or "")


def test_stray_chinese_words_are_removed() -> None:
    assert without_stray_letters({"tips": ["تفاوض على包的 تدريب", "C++ وAWS"], "n": 3}) == {
        "tips": ["تفاوض على تدريب", "C++ وAWS"],
        "n": 3,
    }


def test_arabic_titles_match_salary_data() -> None:
    def best(title: str) -> str:
        profile = {"headline": title, "experience": [{"title": title}]}
        return salary_reference.match_roles(profile)[0]["title"]

    assert best("محاسب أول") == "Senior Accountant"
    assert best("مدير الموارد البشرية") == "HR Manager"
    assert best("ممرضة قانونية") == "Nurse"
    assert best("أستاذ مشارك") == "Associate Professor"
    assert all(role.get("keywords_ar") for role in salary_reference.load()["roles"])


def test_arabic_heads_of_department_are_academic_only_at_a_university() -> None:
    def academic(title: str, company: str) -> bool:
        return is_academic({"experience": [{"title": title, "company": company}]})

    assert academic("رئيس قسم علم الحاسوب", "الجامعة الأردنية")
    assert not academic("رئيس قسم المبيعات", "شركة زين")
    assert academic("أستاذ مساعد", "")


def test_every_report_label_has_an_arabic_translation() -> None:
    table = (UI_JS / "report-text.js").read_text(encoding="utf-8").split("let arabic")[0]
    known = {a or b for a, b in re.findall(r"^  (?:'([^']+)'|(\w+)):", table, re.M)}
    used: set[str] = set()
    for name in ("sections.js", "view.js"):
        source = (UI_JS / name).read_text(encoding="utf-8")
        used |= set(re.findall(r"\bt\('([^']+)'", source))
        used |= set(re.findall(r"(?:label: |ring\([^,]+, |twoLists\(|\], )'([^']+)'", source))
    used |= set(get_args(Seniority)) | {"Strong match", "Weak match", "Keywords", "Qualifications"}
    assert len(used) > 80
    assert used - known == set()


def test_disclaimers_exist_in_both_languages() -> None:
    assert SECTION_DISCLAIMERS["ar"].keys() == SECTION_DISCLAIMERS["en"].keys()
