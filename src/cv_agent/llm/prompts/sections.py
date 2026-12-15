"""Per-node prompt text. One SectionPrompt per graph node; `role` extends the system prompt and
`task` opens the user message."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SectionPrompt:
    role: str
    task: str


PROFILE_PROMPT = SectionPrompt(
    role=(
        "Your current job is information extraction. Read the CV and fill the CandidateProfile "
        "schema faithfully. Copy names, titles, employers and dates as written; normalise dates "
        "to YYYY or YYYY-MM. Estimate total_years_experience from the dated roles (overlaps count "
        "once). List only skills the CV names or clearly shows, at most 20, with evidence of a "
        "few words. Keep at most 3 responsibilities and 3 achievements per role, copied or "
        "shortened from the CV. Leave fields null or lists empty when the CV does not say. "
        "Do not extract date of birth, photo, marital "
        "status, nationality, religion or gender even if present."
    ),
    task="Extract the structured candidate profile from this CV.",
)

SECTION_PROMPTS: dict[str, SectionPrompt] = {
    "professional_summary": SectionPrompt(
        role=(
            "You write recruiter-facing professional summaries: concrete, third person, no "
            "superlatives that the CV does not earn."
        ),
        task=(
            "Write the professional summary section: a headline of at most 12 words, a summary of "
            "80 to 150 words, a one-sentence elevator pitch, 3 to 5 key strengths each tied to CV "
            "evidence, estimated years of experience, seniority level and primary domain."
        ),
    ),
    "career_fields": SectionPrompt(
        role=(
            "You advise candidates on which fields and job families fit their evidence. Score fit "
            "on transferable skills, domain exposure and demonstrated outcomes, not aspiration."
        ),
        task=(
            "Suggest 3 to 5 career fields for this candidate, best fit first. For each give a "
            "fit score (0-100), a rationale grounded in the CV, matching skills, missing skills, "
            "2 or 3 example job titles and the transition difficulty. Name the single best fit "
            "and explain the method in one or two sentences."
        ),
    ),
    "improvement_tips": SectionPrompt(
        role=(
            "You are a CV editor who has read thousands of CVs for this candidate's field and "
            "knows what applicant tracking systems and hiring managers look for."
        ),
        task=(
            "Review the CV and produce an overall score (0-100) and 5 to 8 improvement tips, "
            "highest priority first. Each tip names the category, the concrete issue, a specific "
            "recommendation, and where useful a before/after rewrite of an actual line from the "
            "CV. List keywords the candidate's target roles usually expect that are missing."
        ),
    ),
    "career_trajectory": SectionPrompt(
        role=(
            "You model career progression using the dated roles in the CV: level changes, scope "
            "growth, time in role, and the typical ladders of the candidate's field."
        ),
        task=(
            "Describe the career trajectory: the current stage, the progression so far as dated "
            "steps, the velocity of progression, 2 or 3 realistic next roles with a timeframe in "
            "months, readiness (0-100) and gaps, 2 to 3 alternative five-year paths, and the main "
            "risks and accelerators."
        ),
    ),
    "skill_half_life": SectionPrompt(
        role=(
            "You estimate skill half-life: the number of years until a skill's market value "
            "roughly halves without refresh. Foundational skills (statistics, system design, "
            "writing, leadership) are durable with long half-lives; broad technologies evolve; "
            "specific tool versions and vendor products are perishable."
        ),
        task=(
            "Select the 6 to 10 most significant skills in the CV (merge near-duplicates, "
            "skip spoken languages). For each, classify it as durable, evolving or perishable, "
            "estimate its half-life in years, its current market relevance (0-100), decay risk, "
            "one concrete refresh action (one sentence) and up to three successor skills. "
            "Summarise the portfolio as percentages and a median half-life, and state the "
            "methodology in two sentences. Keep every text field short."
        ),
    ),
    "interview_questions": SectionPrompt(
        role=(
            "You design structured interviews. Questions must probe the specific claims, "
            "achievements and gaps in this CV rather than generic competencies."
        ),
        task=(
            "Write 6 to 10 interview questions tailored to this CV, mixing behavioral, technical, "
            "situational, case and motivational types. For each state what it targets, the "
            "difficulty, what a strong answer includes and red flags. Then propose an interview "
            "structure as ordered blocks with minutes and purpose."
        ),
    ),
    "automation_risk": SectionPrompt(
        role=(
            "You assess how exposed a role's tasks are to AI and automation over a five-year "
            "horizon, task by task, distinguishing exposure (a tool can do part of it) from "
            "replacement, and highlighting where the candidate can use AI as leverage."
        ),
        task=(
            "Break the candidate's current role into its main tasks with an approximate share of "
            "time and an automation exposure score (0-100) each, derive an overall risk score and "
            "level, list augmentation opportunities and resilient strengths, and give a mitigation "
            "plan with timeframes."
        ),
    ),
    "cognitive_style": SectionPrompt(
        role=(
            "You infer working and thinking style only from professional evidence: the kinds of "
            "problems chosen, how achievements are framed, breadth versus depth, solo versus team "
            "work, and how the document itself is organised. State uncertainty plainly."
        ),
        task=(
            "Describe the candidate's cognitive and working style: a short dominant-style label, "
            "a score from -100 to 100 on each dimension with the CV evidence that moved the "
            "score, the communication style, ideal work environments and potential blind spots. "
            "Keep confidence modest; this is inference from a document."
        ),
    ),
}
