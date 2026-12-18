"""Generate the fake provider's fixtures from the real schemas (so they always validate).
Run: uv run python scripts/make_fake_fixtures.py"""

from __future__ import annotations

import json
from pathlib import Path

from cv_agent.agent import schemas as S

OUT = Path(__file__).resolve().parents[1] / "src" / "cv_agent" / "llm" / "fake_fixtures"

profile = S.CandidateProfile(
    headline="Senior backend engineer specialising in Python services for HR tech and fintech",
    detected_language="en",
    total_years_experience=7.5,
    seniority="senior",
    primary_domain="backend software engineering",
    experience=[
        S.ExperienceItem(
            title="Senior Software Engineer",
            company="Nimbus HR Systems",
            industry="HR technology",
            start="2021",
            end="present",
            is_current=True,
            duration_months=58,
            responsibilities=["Designed a multi-tenant payroll API", "Mentored four engineers"],
            achievements=[
                "Cut API latency by 45%",
                "Reduced monthly reporting from 6 hours to 20 minutes",
            ],
            technologies=[
                "Python",
                "FastAPI",
                "PostgreSQL",
                "Redis",
                "Docker",
                "Kubernetes",
                "AWS",
                "Terraform",
            ],
        ),
        S.ExperienceItem(
            title="Software Engineer",
            company="Levant Payments",
            industry="fintech",
            start="2018",
            end="2021",
            duration_months=36,
            responsibilities=["Built reconciliation services processing 2 million records per day"],
            achievements=["Migrated a Django monolith to containerised services on AWS ECS"],
            technologies=["Python", "Django", "Celery", "RabbitMQ", "MySQL", "AWS"],
        ),
        S.ExperienceItem(
            title="Junior Developer",
            company="Petra Digital Agency",
            industry="digital agency",
            start="2017",
            end="2018",
            duration_months=12,
            responsibilities=["Developed client websites and internal tools"],
            technologies=["PHP", "JavaScript"],
        ),
    ],
    education=[
        S.EducationItem(
            degree="BSc", field="Computer Science", institution="University of Jordan", year=2017
        )
    ],
    skills=[
        S.SkillItem(
            name="Python",
            category="technical",
            proficiency="expert",
            years_used=7,
            last_used_year=2026,
            evidence="all three roles",
        ),
        S.SkillItem(
            name="FastAPI",
            category="tool",
            proficiency="proficient",
            years_used=4,
            last_used_year=2026,
        ),
        S.SkillItem(
            name="PostgreSQL",
            category="tool",
            proficiency="proficient",
            years_used=5,
            last_used_year=2026,
        ),
        S.SkillItem(
            name="Kubernetes",
            category="tool",
            proficiency="working",
            years_used=3,
            last_used_year=2026,
        ),
        S.SkillItem(
            name="System design", category="technical", proficiency="proficient", years_used=5
        ),
        S.SkillItem(name="Mentoring", category="soft", proficiency="proficient", years_used=4),
        S.SkillItem(
            name="Payroll and HR domain", category="domain", proficiency="working", years_used=4
        ),
        S.SkillItem(name="Arabic", category="language", proficiency="expert"),
        S.SkillItem(name="English", category="language", proficiency="expert"),
    ],
    certifications=["AWS Certified Solutions Architect - Associate (2022)"],
    languages=[
        S.LanguageItem(name="Arabic", level="native"),
        S.LanguageItem(name="English", level="fluent"),
    ],
    projects=[],
    publications=[],
    gaps_and_inconsistencies=[],
    extraction_confidence=0.92,
)

summary = S.ProfessionalSummary(
    confidence=0.9,
    evidence=["Cut API latency by 45%", "Led a team of four engineers"],
    headline="Senior Python backend engineer for HR and payments platforms",
    summary=(
        "Jane Doe is a senior backend engineer with over seven years of experience building Python "
        "services for HR technology and fintech products in Amman. At Nimbus HR Systems she designed "
        "a multi-tenant payroll API used by 300 enterprise customers, introduced PostgreSQL "
        "partitioning that reduced monthly reporting from six hours to twenty minutes, and mentored "
        "four engineers. Earlier, at Levant Payments, she built reconciliation services handling two "
        "million records a day and led a migration from a Django monolith to containerised services "
        "on AWS. She combines strong data modelling and system design with hands-on cloud and "
        "infrastructure skills, and holds an AWS Solutions Architect certification."
    ),
    elevator_pitch="A senior Python engineer who turns slow, monolithic HR and payment systems into fast, multi-tenant cloud services and grows the engineers around her.",
    key_strengths=[
        "Backend performance and data modelling",
        "Cloud migration on AWS",
        "Technical leadership and mentoring",
        "HR and payments domain depth",
    ],
    years_experience=7.5,
    seniority_level="senior",
    primary_domain="backend software engineering",
)

career_fields = S.CareerFieldSuggestions(
    confidence=0.85,
    evidence=["multi-tenant payroll API", "PostgreSQL partitioning", "PCI-DSS logging"],
    suggestions=[
        S.CareerFieldSuggestion(
            field="Platform / backend engineering leadership",
            fit_score=92,
            rationale="Seven years of backend delivery plus team leadership and hiring experience.",
            matching_skills=["Python", "system design", "mentoring"],
            missing_skills=["budgeting", "roadmap ownership"],
            example_job_titles=["Staff Engineer", "Engineering Manager", "Platform Lead"],
            transition_difficulty="low",
        ),
        S.CareerFieldSuggestion(
            field="Data engineering",
            fit_score=78,
            rationale="Large-volume reconciliation pipelines and database optimisation work.",
            matching_skills=["PostgreSQL", "Celery", "data modelling"],
            missing_skills=["Spark", "dbt", "streaming systems"],
            example_job_titles=["Senior Data Engineer", "Analytics Engineer"],
            transition_difficulty="medium",
        ),
        S.CareerFieldSuggestion(
            field="Solutions architecture",
            fit_score=74,
            rationale="AWS certification and migration leadership map directly onto architecture roles.",
            matching_skills=["AWS", "Terraform", "system design"],
            missing_skills=["pre-sales communication", "multi-cloud"],
            example_job_titles=["Solutions Architect", "Cloud Architect"],
            transition_difficulty="medium",
        ),
    ],
    best_fit="Platform / backend engineering leadership",
    method_note="Fit was judged on demonstrated outcomes and transferable skills in the CV, weighted toward recent roles.",
)

tips = S.ImprovementTips(
    confidence=0.88,
    evidence=["Developed client websites and internal tools in PHP and JavaScript"],
    overall_cv_score=78,
    tips=[
        S.ImprovementTip(
            category="impact",
            priority="high",
            issue="The Levant Payments role lists activities without business outcomes.",
            recommendation="Add the measurable effect of the reconciliation and migration work.",
            example_before="Built transaction reconciliation services processing 2 million records per day",
            example_after="Built reconciliation services processing 2M records/day, cutting settlement discrepancies by 30% and manual review time by 10 hours a week",
        ),
        S.ImprovementTip(
            category="keywords",
            priority="high",
            issue="No mention of observability, CI/CD or testing practice, which senior backend postings expect.",
            recommendation="Add a short line on testing strategy, monitoring stack and deployment pipeline.",
        ),
        S.ImprovementTip(
            category="structure",
            priority="medium",
            issue="Skills are a flat comma list.",
            recommendation="Group skills into languages, frameworks, data, cloud and leadership to help scanning.",
        ),
        S.ImprovementTip(
            category="content",
            priority="medium",
            issue="The junior role adds little and dilutes the senior narrative.",
            recommendation="Compress it to one line or drop it.",
        ),
        S.ImprovementTip(
            category="formatting",
            priority="low",
            issue="Dates mix formats.",
            recommendation="Use a consistent 'Mon YYYY - Mon YYYY' format throughout.",
        ),
    ],
    ats_keywords_missing=[
        "CI/CD",
        "observability",
        "unit testing",
        "microservices",
        "REST API design",
    ],
)

trajectory = S.CareerTrajectory(
    confidence=0.84,
    evidence=["Junior Developer 2017", "Software Engineer 2018", "Senior Software Engineer 2021"],
    current_stage="Senior individual contributor with informal team leadership",
    progression_so_far=[
        S.ProgressionStep(period="2017-2018", role_level="junior", note="Agency web development"),
        S.ProgressionStep(
            period="2018-2021", role_level="mid", note="Fintech backend, first large-scale systems"
        ),
        S.ProgressionStep(
            period="2021-present", role_level="senior", note="Owns a product API and mentors a team"
        ),
    ],
    velocity="fast",
    next_roles=[
        S.NextRole(
            title="Staff Engineer",
            timeframe_months=12,
            readiness=70,
            gaps=["cross-team technical strategy", "written design reviews at org level"],
        ),
        S.NextRole(
            title="Engineering Manager",
            timeframe_months=18,
            readiness=60,
            gaps=["formal people management", "hiring and performance processes"],
        ),
    ],
    five_year_paths=[
        S.CareerPath(
            path_name="Technical leadership",
            steps=["Staff Engineer", "Principal Engineer"],
            note="Builds on system design strength",
        ),
        S.CareerPath(
            path_name="Management",
            steps=["Engineering Manager", "Senior Engineering Manager"],
            note="Builds on mentoring and hiring experience",
        ),
    ],
    risks=["Staying on one product for too long narrows exposure"],
    accelerators=["Publishing design documents or talks", "Leading a cross-team migration"],
)

half_life = S.SkillHalfLife(
    confidence=0.8,
    evidence=["Python, FastAPI, Django, PostgreSQL, Redis, Docker, Kubernetes, AWS, Terraform"],
    skills=[
        S.SkillHalfLifeItem(
            skill="System design",
            category="durable",
            estimated_half_life_years=12,
            current_relevance=95,
            decay_risk="low",
            refresh_action="Review one large-scale architecture case study per quarter",
            successor_skills=[],
        ),
        S.SkillHalfLifeItem(
            skill="Python",
            category="evolving",
            estimated_half_life_years=7,
            current_relevance=95,
            decay_risk="low",
            refresh_action="Track typing and async ecosystem changes yearly",
            successor_skills=[],
        ),
        S.SkillHalfLifeItem(
            skill="FastAPI",
            category="perishable",
            estimated_half_life_years=3,
            current_relevance=90,
            decay_risk="medium",
            refresh_action="Stay current with release notes; learn one alternative framework",
            successor_skills=["Litestar"],
        ),
        S.SkillHalfLifeItem(
            skill="Kubernetes",
            category="evolving",
            estimated_half_life_years=5,
            current_relevance=85,
            decay_risk="medium",
            refresh_action="Complete a CKA-level refresher",
            successor_skills=["platform engineering tooling"],
        ),
        S.SkillHalfLifeItem(
            skill="Terraform",
            category="perishable",
            estimated_half_life_years=3.5,
            current_relevance=80,
            decay_risk="medium",
            refresh_action="Evaluate OpenTofu and Pulumi",
            successor_skills=["OpenTofu", "Pulumi"],
        ),
        S.SkillHalfLifeItem(
            skill="Mentoring",
            category="durable",
            estimated_half_life_years=20,
            current_relevance=90,
            decay_risk="low",
            refresh_action="Formal coaching training",
            successor_skills=[],
        ),
    ],
    portfolio_summary=S.SkillPortfolioSummary(
        durable_pct=35, evolving_pct=35, perishable_pct=30, median_half_life_years=5.5
    ),
    methodology_note="Half-life is the estimated number of years until a skill's market value halves without refresh. Foundational skills decay slowly; specific tools decay fastest.",
)

questions = S.InterviewQuestions(
    confidence=0.9,
    evidence=["Introduced PostgreSQL partitioning", "Migrated a Django monolith"],
    questions=[
        S.InterviewQuestion(
            question="Walk me through how you partitioned the reporting tables at Nimbus. What alternatives did you reject?",
            type="technical",
            targets="PostgreSQL partitioning claim",
            difficulty="medium",
            what_strong_answer_includes=[
                "partition key choice",
                "migration strategy",
                "measured before/after",
            ],
            red_flags=["cannot explain trade-offs"],
        ),
        S.InterviewQuestion(
            question="Tell me about a time a mentee disagreed with your technical direction.",
            type="behavioral",
            targets="mentoring and leadership",
            difficulty="medium",
            what_strong_answer_includes=["listening", "concrete resolution", "outcome"],
            red_flags=["blames the mentee"],
        ),
        S.InterviewQuestion(
            question="How would you design multi-tenancy for payroll data with strict isolation requirements?",
            type="case",
            targets="multi-tenant API design",
            difficulty="hard",
            what_strong_answer_includes=[
                "isolation model",
                "noisy-neighbour controls",
                "auditability",
            ],
            red_flags=["ignores compliance"],
        ),
        S.InterviewQuestion(
            question="What broke during the ECS migration and how did you recover?",
            type="situational",
            targets="migration ownership",
            difficulty="medium",
            what_strong_answer_includes=["specific incident", "rollback plan"],
            red_flags=["nothing went wrong"],
        ),
        S.InterviewQuestion(
            question="Why move from fintech to HR technology?",
            type="motivational",
            targets="career narrative",
            difficulty="easy",
            what_strong_answer_includes=["clear reasoning"],
            red_flags=["purely compensation-driven"],
        ),
        S.InterviewQuestion(
            question="How do you decide what to cache and how do you invalidate it?",
            type="technical",
            targets="latency reduction claim",
            difficulty="medium",
            what_strong_answer_includes=["consistency trade-offs"],
            red_flags=["cache everything"],
        ),
        S.InterviewQuestion(
            question="Describe your approach to PCI-DSS logging without leaking sensitive data.",
            type="technical",
            targets="compliance experience",
            difficulty="hard",
            what_strong_answer_includes=["redaction", "retention", "access control"],
            red_flags=["logs raw card data"],
        ),
        S.InterviewQuestion(
            question="How did you run the hiring loop for backend roles and what would you change?",
            type="behavioral",
            targets="hiring experience",
            difficulty="easy",
            what_strong_answer_includes=["structured process", "bias awareness"],
            red_flags=["gut feel only"],
        ),
    ],
    suggested_structure=[
        S.InterviewBlock(
            block="Introductions and career narrative",
            minutes=10,
            purpose="Motivation and communication",
        ),
        S.InterviewBlock(
            block="Deep dive on two achievements", minutes=25, purpose="Validate technical claims"
        ),
        S.InterviewBlock(
            block="System design case", minutes=30, purpose="Assess senior-level design skill"
        ),
        S.InterviewBlock(
            block="Leadership and behavioral", minutes=15, purpose="Mentoring and collaboration"
        ),
        S.InterviewBlock(block="Candidate questions", minutes=10, purpose="Mutual fit"),
    ],
)

risk = S.AIAutomationRisk(
    confidence=0.75,
    evidence=["Designed a multi-tenant payroll API", "Mentored four engineers"],
    overall_risk_score=32,
    risk_level="moderate",
    horizon_years=5,
    task_exposure=[
        S.TaskExposure(
            task="Writing routine CRUD and integration code",
            share_of_role_pct=30,
            automation_exposure=70,
            rationale="Code generation tools handle well-specified service code",
        ),
        S.TaskExposure(
            task="System and data architecture decisions",
            share_of_role_pct=25,
            automation_exposure=20,
            rationale="Requires context, trade-offs and accountability",
        ),
        S.TaskExposure(
            task="Performance investigation and tuning",
            share_of_role_pct=15,
            automation_exposure=40,
            rationale="Tools assist diagnosis; judgement remains human",
        ),
        S.TaskExposure(
            task="Mentoring, hiring and coordination",
            share_of_role_pct=20,
            automation_exposure=10,
            rationale="Interpersonal and organisational work",
        ),
        S.TaskExposure(
            task="Compliance and audit controls",
            share_of_role_pct=10,
            automation_exposure=35,
            rationale="Partially automatable with policy tooling",
        ),
    ],
    augmentation_opportunities=[
        "Use AI assistants for boilerplate and test generation",
        "Automate reporting pipelines further",
    ],
    resilient_strengths=[
        "Architecture ownership",
        "Domain knowledge in payroll",
        "Team leadership",
    ],
    mitigation_plan=[
        S.MitigationAction(
            action="Shift time from routine coding to design and review", timeframe="6 months"
        ),
        S.MitigationAction(
            action="Build fluency with AI-assisted development workflows", timeframe="3 months"
        ),
    ],
)

style = S.CognitiveStyle(
    confidence=0.55,
    evidence=["Quantified outcomes throughout", "Chose infrastructure and performance problems"],
    dominant_style="structured analytical builder",
    dimensions=S.CognitiveStyleDimensions(
        analytical_vs_intuitive=S.StyleDimension(
            score=-60, evidence=["Metrics attached to most achievements"]
        ),
        structured_vs_exploratory=S.StyleDimension(
            score=-45, evidence=["Clear chronological CV, certification pursuit"]
        ),
        detail_vs_big_picture=S.StyleDimension(
            score=-20, evidence=["Database-level optimisation alongside architecture work"]
        ),
        independent_vs_collaborative=S.StyleDimension(
            score=35, evidence=["Mentoring, hiring loop ownership"]
        ),
        execution_vs_strategy=S.StyleDimension(
            score=-30, evidence=["Hands-on delivery emphasised over roadmap ownership"]
        ),
    ),
    communication_style="Concise and evidence-led; prefers numbers to adjectives",
    ideal_environment=[
        "Product teams with ownership of backend platforms",
        "Cultures that value measured improvement",
    ],
    potential_blind_spots=[
        "May under-invest in ambiguous, exploratory work",
        "Could under-communicate strategic context",
    ],
)

ats = S.AtsScore(
    confidence=0.75,
    evidence=["Python, FastAPI, PostgreSQL across 7 years", "Cut API latency by 45%"],
    mode="general",
    target_role="Senior Backend Engineer",
    overall_score=81,
    verdict="good_match",
    breakdown=S.AtsScoreBreakdown(
        keywords=78, skills=88, experience=90, education=80, formatting=70
    ),
    matched_keywords=["Python", "FastAPI", "PostgreSQL", "Docker", "Kubernetes", "AWS", "REST API"],
    missing_keywords=["CI/CD", "Microservices", "Observability", "gRPC"],
    knockout_issues=[],
    quick_fixes=[
        "Add a skills section that lists CI/CD and observability tools you used",
        "Use the exact job title 'Senior Backend Engineer' in the headline",
        "Replace the two-column table with plain text so parsers keep the order",
    ],
)

salary = S.SalaryEstimate(
    confidence=0.6,
    evidence=["7.5 years of backend experience", "Senior Software Engineer at Nimbus HR Systems"],
    role_basis="Senior Backend Engineer (Python)",
    seniority_level="senior",
    monthly_gross_min=1400,
    monthly_gross_typical=1900,
    monthly_gross_max=2600,
    by_sector=[
        S.SalaryBySector(sector="Local private company", monthly_min=1200, monthly_max=2000),
        S.SalaryBySector(
            sector="Regional or multinational company", monthly_min=1800, monthly_max=2800
        ),
        S.SalaryBySector(
            sector="Remote work for a foreign company", monthly_min=2200, monthly_max=3500
        ),
    ],
    factors_raising=["Cloud and Kubernetes experience", "Fintech and HR tech domain knowledge"],
    factors_lowering=["No formal cloud certification listed"],
    negotiation_tips=[
        "Lead with the 45% latency improvement and the payroll API you designed",
        "Ask about health insurance and annual bonus, which vary a lot between employers",
    ],
    market_note="Senior Python backend engineers are in steady demand in Amman, "
    "especially in fintech and companies hiring for regional teams.",
)

fixtures = {
    "CandidateProfile": profile,
    "ProfessionalSummary": summary,
    "CareerFieldSuggestions": career_fields,
    "ImprovementTips": tips,
    "CareerTrajectory": trajectory,
    "SkillHalfLife": half_life,
    "InterviewQuestions": questions,
    "AIAutomationRisk": risk,
    "CognitiveStyle": style,
    "AtsScore": ats,
    "SalaryEstimate": salary,
}

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name, obj in fixtures.items():
        (OUT / f"{name}.json").write_text(
            json.dumps(obj.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    print(f"wrote {len(fixtures)} fixtures to {OUT}")
