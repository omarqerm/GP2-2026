"""Field descriptions are also instructions to the model, so keep them precise."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

Seniority = Literal[
    "intern", "junior", "mid", "senior", "lead", "manager", "director", "executive", "unknown"
]


class ExperienceItem(BaseModel):
    title: str
    company: str | None = None
    start: str | None = Field(default=None, description="YYYY or YYYY-MM as written in the CV")
    end: str | None = Field(default=None, description="YYYY, YYYY-MM, or 'present'")
    is_current: bool = False


class EducationItem(BaseModel):
    degree: str | None = None
    field: str | None = None
    institution: str | None = None
    year: int | None = None


class SkillItem(BaseModel):
    name: str
    category: Literal["technical", "tool", "domain", "soft", "language"]


class CandidateProfile(BaseModel):
    """Key facts read from the CV. Kept small: every field is generated token by token."""

    headline: str = Field(description="One line: role and specialisation as the CV presents it")
    detected_language: Literal["en", "ar", "other"]
    total_years_experience: float | None = Field(default=None, ge=0)
    seniority: Seniority
    primary_domain: str | None = Field(
        default=None, description="e.g. backend engineering, finance"
    )
    experience: list[ExperienceItem] = Field(default_factory=list)
    education: list[EducationItem] = Field(default_factory=list)
    skills: list[SkillItem] = Field(default_factory=list, description="At most 15")
    certifications: list[str] = Field(default_factory=list)
    extraction_confidence: float = Field(ge=0, le=1)


class SectionBase(BaseModel):
    confidence: float = Field(ge=0, le=1, description="How strongly the CV supports this section")
    evidence: list[str] = Field(
        default_factory=list,
        description="Up to 3 short quotes or pointers from the CV that support the conclusions",
    )


class ProfessionalSummary(SectionBase):
    headline: str = Field(description="At most 12 words")
    summary: str = Field(description="60 to 110 words, third person, grounded in the CV")
    elevator_pitch: str = Field(
        description="One sentence a recruiter could say about the candidate"
    )
    key_strengths: list[str] = Field(description="3 or 4 strengths, each backed by the CV")
    years_experience: float | None = Field(default=None, ge=0)
    seniority_level: Seniority
    primary_domain: str


def _first(items: Any, n: int) -> Any:
    return items[:n] if isinstance(items, list) else items


class CareerFieldSuggestion(BaseModel):
    field: str
    fit_score: int = Field(ge=0, le=100)
    rationale: str
    matching_skills: list[str] = Field(default_factory=list, max_length=4)
    missing_skills: list[str] = Field(default_factory=list, max_length=4)
    example_job_titles: list[str] = Field(default_factory=list, max_length=3)
    transition_difficulty: Literal["low", "medium", "high"]

    @field_validator("matching_skills", "missing_skills", mode="before")
    @classmethod
    def _four(cls, v: Any) -> Any:
        return _first(v, 4)

    @field_validator("example_job_titles", mode="before")
    @classmethod
    def _three(cls, v: Any) -> Any:
        return _first(v, 3)


class CareerFieldSuggestions(SectionBase):
    suggestions: list[CareerFieldSuggestion] = Field(
        description="3 or 4, best fit first", max_length=4
    )
    best_fit: str = Field(description="Name of the single best-fitting field")
    method_note: str = Field(description="One or two sentences on how fit was judged")

    @field_validator("suggestions", mode="before")
    @classmethod
    def _four(cls, v: Any) -> Any:
        return _first(v, 4)


class ImprovementTip(BaseModel):
    category: Literal["content", "structure", "impact", "skills", "keywords", "formatting"]
    priority: Literal["high", "medium", "low"]
    issue: str
    recommendation: str
    example_before: str | None = Field(default=None, description="A line from the CV, if relevant")
    example_after: str | None = Field(default=None, description="The improved version")


class ImprovementTips(SectionBase):
    overall_cv_score: int = Field(ge=0, le=100)
    tips: list[ImprovementTip] = Field(description="4 to 6 tips, highest priority first")
    ats_keywords_missing: list[str] = Field(
        default_factory=list, description="Keywords the target roles expect but the CV lacks"
    )


class ProgressionStep(BaseModel):
    period: str
    role_level: str
    note: str


class NextRole(BaseModel):
    title: str
    timeframe_months: int = Field(ge=0)
    readiness: int = Field(ge=0, le=100)
    gaps: list[str] = Field(default_factory=list)


class CareerPath(BaseModel):
    path_name: str
    steps: list[str]
    note: str


class CareerTrajectory(SectionBase):
    current_stage: str
    progression_so_far: list[ProgressionStep]
    velocity: Literal["slow", "steady", "fast"]
    next_roles: list[NextRole] = Field(description="2 or 3 realistic next roles")
    five_year_paths: list[CareerPath] = Field(description="2 alternative five-year paths")
    risks: list[str] = Field(default_factory=list)
    accelerators: list[str] = Field(default_factory=list)


class SkillHalfLifeItem(BaseModel):
    skill: str
    category: Literal["durable", "evolving", "perishable"]
    estimated_half_life_years: float = Field(ge=0.5, le=40)
    current_relevance: int = Field(ge=0, le=100)
    decay_risk: Literal["low", "medium", "high"]
    refresh_action: str
    successor_skills: list[str] = Field(default_factory=list)


class SkillPortfolioSummary(BaseModel):
    durable_pct: int = Field(ge=0, le=100)
    evolving_pct: int = Field(ge=0, le=100)
    perishable_pct: int = Field(ge=0, le=100)
    median_half_life_years: float = Field(ge=0)


class SkillHalfLife(SectionBase):
    skills: list[SkillHalfLifeItem] = Field(
        description="The 5 to 8 most significant skills from the CV"
    )
    portfolio_summary: SkillPortfolioSummary
    methodology_note: str = Field(
        description="Define half-life as years until the skill's market value roughly halves"
    )


class InterviewQuestion(BaseModel):
    question: str
    type: Literal["behavioral", "technical", "situational", "case", "motivational"]
    targets: str = Field(description="The skill, experience claim or gap this question probes")
    difficulty: Literal["easy", "medium", "hard"]
    what_strong_answer_includes: list[str] = Field(description="2 or 3 points")
    red_flags: list[str] = Field(default_factory=list, description="Up to 2")


class InterviewBlock(BaseModel):
    block: str
    minutes: int = Field(ge=1)
    purpose: str


class InterviewQuestions(SectionBase):
    questions: list[InterviewQuestion] = Field(description="5 to 7 questions tailored to this CV")
    suggested_structure: list[InterviewBlock] = Field(description="3 to 5 ordered interview blocks")


class TaskExposure(BaseModel):
    task: str
    share_of_role_pct: int = Field(ge=0, le=100)
    automation_exposure: int = Field(ge=0, le=100)
    rationale: str


class MitigationAction(BaseModel):
    action: str
    timeframe: str


class AIAutomationRisk(SectionBase):
    overall_risk_score: int = Field(ge=0, le=100)
    risk_level: Literal["low", "moderate", "elevated", "high"]
    horizon_years: int = Field(default=5, ge=1, le=15)
    task_exposure: list[TaskExposure] = Field(
        description="The 3 to 5 main tasks of the current role"
    )
    augmentation_opportunities: list[str]
    resilient_strengths: list[str]
    mitigation_plan: list[MitigationAction]


class StyleDimension(BaseModel):
    score: int = Field(ge=-100, le=100, description="-100 = fully the first pole, +100 = second")
    evidence: list[str] = Field(default_factory=list, description="Up to 2")


class CognitiveStyleDimensions(BaseModel):
    analytical_vs_intuitive: StyleDimension
    structured_vs_exploratory: StyleDimension
    detail_vs_big_picture: StyleDimension
    independent_vs_collaborative: StyleDimension
    execution_vs_strategy: StyleDimension


class CognitiveStyle(SectionBase):
    dominant_style: str = Field(description="Short label, e.g. 'structured analytical builder'")
    dimensions: CognitiveStyleDimensions
    communication_style: str
    ideal_environment: list[str]
    potential_blind_spots: list[str]


class AtsScoreBreakdown(BaseModel):
    keywords: int = Field(ge=0, le=100, description="Coverage of the important keywords")
    skills: int = Field(ge=0, le=100, description="Required skills shown in the CV")
    experience: int = Field(ge=0, le=100, description="Relevance and length of experience")
    education: int = Field(ge=0, le=100, description="Degrees and certifications asked for")
    formatting: int = Field(ge=0, le=100, description="How easily a tracking system can parse it")


class AtsScore(SectionBase):
    mode: Literal["job_match", "general"] = Field(
        description="job_match when a job description was given, otherwise general"
    )
    target_role: str = Field(description="The job title the CV was scored against")
    overall_score: int = Field(ge=0, le=100)
    verdict: Literal["strong_match", "good_match", "partial_match", "weak_match"]
    breakdown: AtsScoreBreakdown
    matched_keywords: list[str] = Field(default_factory=list, description="Up to 8")
    missing_keywords: list[str] = Field(default_factory=list, description="Up to 8")
    knockout_issues: list[str] = Field(
        default_factory=list,
        description="Up to 4 hard requirements the CV does not show, e.g. a required licence",
    )
    quick_fixes: list[str] = Field(description="2 to 4 changes that would raise the score most")


class SalaryBySector(BaseModel):
    sector: str = Field(description="e.g. local private company, multinational, public sector")
    monthly_min: int = Field(ge=0)
    monthly_max: int = Field(ge=0)


class SalaryEstimate(SectionBase):
    currency: Literal["JOD"] = "JOD"
    role_basis: str = Field(description="The job title and level the estimate is for")
    seniority_level: Seniority
    monthly_gross_min: int = Field(ge=0, description="Gross monthly salary in JOD, low end")
    monthly_gross_typical: int = Field(ge=0, description="Most likely gross monthly salary in JOD")
    monthly_gross_max: int = Field(ge=0, description="Gross monthly salary in JOD, high end")
    by_sector: list[SalaryBySector] = Field(description="2 or 3 sectors in Jordan")
    factors_raising: list[str] = Field(default_factory=list, description="Up to 4")
    factors_lowering: list[str] = Field(default_factory=list, description="Up to 4")
    negotiation_tips: list[str] = Field(default_factory=list, description="Up to 3")
    market_note: str = Field(description="One or two sentences on demand for this role in Jordan")


SECTION_SCHEMAS: dict[str, type[SectionBase]] = {
    "professional_summary": ProfessionalSummary,
    "career_fields": CareerFieldSuggestions,
    "improvement_tips": ImprovementTips,
    "career_trajectory": CareerTrajectory,
    "skill_half_life": SkillHalfLife,
    "interview_questions": InterviewQuestions,
    "automation_risk": AIAutomationRisk,
    "cognitive_style": CognitiveStyle,
    "ats_score": AtsScore,
    "salary_estimate": SalaryEstimate,
}

AUTOMATION_RISK_DISCLAIMER = (
    "Estimates of automation exposure are inferences from the tasks described in this CV and "
    "general technology trends. They are not predictions about a specific employer or job and "
    "should inform development planning, not hiring decisions."
)
COGNITIVE_STYLE_DISCLAIMER = (
    "This profile is inferred from how a document is written and what it emphasises. It is not a "
    "psychometric assessment, has not been validated against the person, and must not be used on "
    "its own to make hiring or promotion decisions."
)
SALARY_DISCLAIMER = (
    "Salary figures are estimates for the Jordanian market, based on published salary data "
    "(sources listed above) and the experience shown in this CV. Real offers vary by employer, "
    "so check them against current job postings before relying on them."
)
SECTION_DISCLAIMERS: dict[str, str] = {
    "salary_estimate": SALARY_DISCLAIMER,
    "automation_risk": AUTOMATION_RISK_DISCLAIMER,
    "cognitive_style": COGNITIVE_STYLE_DISCLAIMER,
}
