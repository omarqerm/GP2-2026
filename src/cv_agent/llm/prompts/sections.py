"""Per-node prompt text. One SectionPrompt per graph node; `role` extends the system prompt and
`task` opens the user message."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SectionPrompt:
    role: str
    task: str


SCORE_SCALE = (
    "Score each part on this scale: 90 to 100 fully meets or goes beyond what the role needs, 75 "
    "to 89 meets most of it, 50 to 74 meets part of it, under 50 shows little of it. Give high "
    "scores when the CV clearly earns them; a long CV is not a formatting problem."
)

PROFILE_PROMPT = SectionPrompt(
    role=(
        "Your current job is information extraction. Read the CV and fill the CandidateProfile "
        "schema faithfully. Copy names, titles, employers and dates as written; normalise dates "
        "to YYYY or YYYY-MM. Estimate total_years_experience from the dated roles (overlaps count "
        "once). List only skills the CV names or clearly shows, at most 15, most important "
        "first. Leave fields null or lists empty when the CV does not say. "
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
            "60 to 110 words, a one-sentence elevator pitch, 3 or 4 key strengths each tied to CV "
            "evidence, estimated years of experience, seniority level and primary domain."
        ),
    ),
    "career_fields": SectionPrompt(
        role=(
            "You advise candidates on which fields and job families fit their evidence. Score fit "
            "on transferable skills, domain exposure and demonstrated outcomes, not aspiration."
        ),
        task=(
            "Suggest 3 or 4 career fields for this candidate, best fit first, and only fields "
            "with a fit score of 30 or more. For each give a fit "
            "score (0-100), a one-sentence rationale grounded in the CV, up to 4 matching skills, "
            "up to 4 missing skills, 2 example job titles and the transition difficulty. Name the "
            "single best fit and explain the method in one or two sentences."
        ),
    ),
    "improvement_tips": SectionPrompt(
        role=(
            "You are a CV editor who has read thousands of CVs for this candidate's field and "
            "knows what applicant tracking systems and hiring managers look for."
        ),
        task=(
            "Score the four parts of the CV and give the 3 changes that would help this person "
            "most, highest priority first. Look for: a strong result stated without its figure, an "
            "important achievement that is hard to find, a recent role described only by routine "
            "duties, spelling mistakes, and entries whose status may be out of date. "
            "Judge against people at the same level in the same field. For each tip: the issue in "
            "at most 12 words, naming the exact role, section or line; then what to do in one "
            "sentence of at most 25 words. No general "
            "advice that would fit any CV, and never two tips about the same thing. Add a "
            "before/after only when rewriting a line helps: copy the before line exactly from "
            "the CV, and keep the after line to facts already in the CV, writing [number] where "
            "the person must fill in a figure. A figure written in words is already a figure: "
            "keep it, and do not ask for it. List up to 6 keywords that are missing and that "
            "this person could honestly add. " + SCORE_SCALE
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
            "months, readiness (0-100) and gaps, 2 alternative five-year paths, and up to 3 main "
            "risks and up to 3 accelerators."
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
            "Select the 5 to 8 most significant skills in the CV (merge near-duplicates, "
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
            "Write 5 to 7 interview questions tailored to this CV, mixing behavioral, technical, "
            "situational, case and motivational types. For each state what it targets, the "
            "difficulty, 2 or 3 points a strong answer includes and up to 2 red flags. Then "
            "propose an interview structure as 3 to 5 ordered blocks with minutes and purpose."
        ),
    ),
    "automation_risk": SectionPrompt(
        role=(
            "You assess how exposed a role's tasks are to AI and automation over a five-year "
            "horizon, task by task, distinguishing exposure (a tool can do part of it) from "
            "replacement, and highlighting where the candidate can use AI as leverage."
        ),
        task=(
            "Break the candidate's current role into its 3 to 5 main tasks with an approximate "
            "share of time and an automation exposure score (0-100) each, derive an overall risk "
            "score and level, list up to 3 augmentation opportunities and up to 3 resilient "
            "strengths, and give a mitigation plan of up to 3 actions with timeframes."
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
            "a score from -100 to 100 on each dimension with up to 2 pieces of CV evidence that "
            "moved the score, the communication style, up to 3 ideal work environments and up to "
            "3 potential blind spots. Keep confidence modest; this is inference from a document."
        ),
    ),
    "ats_score": SectionPrompt(
        role=(
            "You simulate an applicant tracking system and the recruiter who reads its result. "
            "You score how well the CV matches a role: keyword coverage, required skills, "
            "relevant experience, education and how cleanly the document can be parsed."
        ),
        task=(
            "Score this CV for applicant tracking systems. If a job description is given below "
            "the CV, set mode to job_match and score the CV against that job only. Otherwise set "
            "mode to general and score it against the role the CV targets most clearly. Give an "
            "overall score (0-100), a verdict, a score for each part of the breakdown, up to 8 "
            "matched and up to 8 missing keywords (1 to 3 words each, no notes), up to 4 "
            "knockout issues and 2 or 3 quick fixes of at most 15 words each. Name the "
            "target role. " + SCORE_SCALE
        ),
    ),
    "salary_estimate": SectionPrompt(
        role=(
            "You are a compensation analyst for the Jordanian job market. You know typical "
            "salaries in Amman and the rest of Jordan by field, seniority and employer type. "
            "Estimate only from experience, skills, education and certifications, never from "
            "personal characteristics."
        ),
        task=(
            "Estimate the expected gross monthly salary in Jordanian dinars (JOD) for this "
            "candidate in Jordan: a low end, a typical value and a high end, with "
            "min <= typical <= max and nothing below the national minimum wage of 290 JOD. "
            "Name the role and level the estimate is for. Give the range for 2 or 3 employer "
            "types (for example local private company, multinational or regional company, "
            "public sector, remote work for a foreign company). List up to 4 factors that "
            "raise and up to 4 that lower the figure, up to 3 negotiation tips, and one or two "
            "sentences on demand for this role in Jordan. Use whole numbers. Start from the "
            "salary reference data given above: pick the closest job title, place the candidate "
            "below its average if junior and above it if senior, and stay within the published "
            "figures unless the CV gives a clear reason."
        ),
    ),
}

# Added to the task when the person's latest role is at a university.
ACADEMIC_STANDARDS = (
    "This person works at a university, so judge the CV as an academic CV. What counts: "
    "doctorate, teaching and supervision, publications, research grants, curriculum and "
    "accreditation work, academic leadership and reviewing. Industry experience and professional "
    "certifications are a plus. Listing every publication and running to many pages is normal."
)
ACADEMIC_GUIDES: dict[str, str] = {
    "ats_score": ACADEMIC_STANDARDS
    + (
        " Score against the academic post at or one step above their latest title, in their own "
        "field, not an industry job. Choose keywords from academic job adverts: teaching, "
        "research and quality assurance terms."
    ),
    "improvement_tips": ACADEMIC_STANDARDS
    + (
        " Good tips add academic detail to a role or entry that lacks it: which courses were "
        "taught, how many students or projects were supervised, what a committee achieved, the "
        "person's part in a grant, citation counts, or the status of a paper under review. "
        "Missing keywords are terms from academic job adverts about teaching, research and "
        "quality assurance."
    ),
    "career_fields": ACADEMIC_STANDARDS
    + (
        " The first field is their own academic field, with university job titles. The others may "
        "be outside the university when the CV supports them."
    ),
    "salary_estimate": ACADEMIC_STANDARDS
    + (
        " Estimate the pay of their latest university post, using the professor figures above, and "
        "name that post as the role. Do not price an industry management job. Use private "
        "university, public university and industry or consulting as the employer types."
    ),
}
