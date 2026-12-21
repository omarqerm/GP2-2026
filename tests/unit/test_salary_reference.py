from cv_agent import salary_reference as sr


def profile(title: str, skills: tuple[str, ...] = ()) -> dict:
    return {
        "headline": title,
        "experience": [{"title": title}],
        "skills": [{"name": s} for s in skills],
    }


def test_data_file_is_consistent() -> None:
    data = sr.load()
    assert data["national"]["minimum_wage"] == 290
    for role in data["roles"]:
        assert role["group"] in data["occupation_groups"]
        assert {"bayt", "levels", "glassdoor", "university_scale"} & set(role)
        assert role["keywords"]


def test_matches_the_closest_titles() -> None:
    assert sr.match_roles(profile("Senior Accountant"))[0]["title"] == "Senior Accountant"
    assert sr.match_roles(profile("Civil Engineer"))[0]["title"] == "Civil Engineer"
    top = [r["title"] for r in sr.match_roles(profile("Backend Developer", ("Python",)))]
    assert "Software Engineer" in top
    assert sr.match_roles(profile("HR Officer"))[0]["title"] == "HR Specialist"


def test_short_keywords_need_whole_words() -> None:
    assert all(r["title"] != "HR Specialist" for r in sr.match_roles(profile("Three-year chrome")))


def test_reference_block_and_sources() -> None:
    p = profile("Civil Engineer")
    block = sr.reference_block(p)
    assert "Bayt.com average 913" in block and "Engineers Association" in block
    names = [s["name"] for s in sr.sources_for(p)]
    assert any("Bayt" in n for n in names) and any("Engineers" in n for n in names)
    assert "No close job title" in sr.reference_block(None)
    assert all(s["url"].startswith("https://") for s in sr.sources_for(None))


def test_professors_get_university_pay() -> None:
    p = {
        "headline": "Full Professor of Software Engineering",
        "experience": [
            {"title": "Head of Software Engineering Department"},
            {"title": "Full Professor"},
            {"title": "Associate Professor"},
            {"title": "Software Quality Assurance Consultant"},
        ],
        "skills": [{"name": "Selenium"}],
    }
    assert sr.match_roles(p)[0]["title"] == "Professor (university)"
    block = sr.reference_block(p)
    assert "Glassdoor average in Amman 3000" in block and "public university scale" in block
    names = [s["name"] for s in sr.sources_for(p)]
    assert any("Professor salaries" in n for n in names)
