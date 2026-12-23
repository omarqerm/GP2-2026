import { bar, each, esc, fmtPercent, pct, titleCase, when } from './html.js';
import { icon } from './components.js';

export const SECTIONS = [
  { key: 'professional_summary', label: 'Professional summary', icon: 'user', desc: 'A recruiter-ready summary and elevator pitch.' },
  { key: 'career_fields', label: 'Career field suggestions', icon: 'compass', desc: 'Fields that fit you, with a fit score for each.' },
  { key: 'improvement_tips', label: 'Improvement tips', icon: 'bulb', desc: 'Concrete fixes and an overall CV score.' },
  { key: 'career_trajectory', label: 'Career trajectory', icon: 'trend', desc: 'Your likely next roles and five-year paths.' },
  { key: 'skill_half_life', label: 'Skill half-life', icon: 'hourglass', desc: 'Which of your skills stay valuable longest.' },
  { key: 'interview_questions', label: 'Interview questions', icon: 'chat', desc: 'Questions to practise, with strong answers.' },
  { key: 'automation_risk', label: 'AI automation risk', icon: 'bot', desc: 'How exposed your role is to AI, and what to do.' },
  { key: 'cognitive_style', label: 'Cognitive style', icon: 'brain', desc: 'How you think and the work setting that suits you.' },
  { key: 'ats_score', label: 'ATS match score', icon: 'target', desc: 'How well your CV passes applicant tracking systems.' },
  { key: 'salary_estimate', label: 'Jordan salary estimate', icon: 'coins', desc: 'Expected monthly salary in Jordan, in JOD.' },
];

// HR accounts read the same sections about someone else, so a few get their own names.
const HR_TEXT = {
  professional_summary: ['Candidate summary', 'Who this person is, in a few lines.'],
  ats_score: ['Job match score', 'How well the CV fits the job you are hiring for.'],
  interview_questions: ['Interview guide', 'What to ask, what good answers sound like, red flags.'],
  salary_estimate: ['Salary benchmark', 'What this candidate would expect in Jordan, in JOD.'],
  cognitive_style: ['Work style', 'How they likely work and the team that suits them.'],
  career_trajectory: ['Career direction', 'Where this candidate is likely heading next.'],
  skill_half_life: ['Skill shelf life', 'Which of their skills stay useful and which fade.'],
};

// The sections an account works with, in its own order and wording. Sections outside `keys`
// (from older analyses) are kept at the end so old reports still render.
export function sectionsFor(role, keys) {
  const order = keys?.length ? keys : SECTIONS.map((s) => s.key);
  const rest = SECTIONS.filter((s) => !order.includes(s.key)).map((s) => s.key);
  return [...order, ...rest]
    .map((key) => SECTIONS.find((s) => s.key === key))
    .filter(Boolean)
    .map((s) => {
      const text = role === 'hr_manager' && HR_TEXT[s.key];
      return text ? { ...s, label: text[0], desc: text[1] } : s;
    });
}

const VERDICTS = {
  strong_match: 'Strong match',
  good_match: 'Good match',
  partial_match: 'Partial match',
  weak_match: 'Weak match',
};
const ATS_PARTS = [
  ['keywords', 'Keywords'],
  ['skills', 'Skills'],
  ['experience', 'Experience'],
  ['education', 'Education'],
  ['formatting', 'Formatting'],
];
const jod = (n) => (n == null ? '–' : `${Number(n).toLocaleString('en-US')} JOD`);

// Score ring, same look as the home page's "87 ATS score" ring.
// higherIsBetter=false for risk scores: then a high value is shown in red.
export function ring(value, label, higherIsBetter = true) {
  const v = pct(value);
  const good = higherIsBetter ? v : 100 - v;
  const tone = good >= 70 ? 'good' : good >= 40 ? 'medium' : 'bad';
  return `<div class="ring ring--${tone}">
    <svg viewBox="0 0 80 80" aria-hidden="true">
      <circle cx="40" cy="40" r="34" class="ring__track" />
      <circle cx="40" cy="40" r="34" class="ring__fill" pathLength="100" style="stroke-dashoffset:${100 - v}" />
    </svg>
    <span class="ring__value">${esc(value ?? '–')}</span>
    <span class="ring__label">${esc(label)}</span>
  </div>`;
}

const BADGES = {
  queued: 'Queued',
  writing: 'Writing<span class="dots"></span>',
  done: `${icon('check')} Done`,
  failed: `${icon('alert')} Failed`,
  skipped: 'Not produced',
};

// The frame every section card shares: icon, title, status badge, copy + collapse buttons.
export function shell(section, status, body, { collapsed = false, actions = '' } = {}) {
  const canCopy = status === 'done';
  return `
  <section class="card card--${status} ${collapsed ? 'is-collapsed' : ''}" data-section="${esc(section.key)}">
    <header class="card__head">
      <span class="card__icon">${icon(section.icon)}</span>
      <h3 class="card__title">${esc(section.label)}</h3>
      <span class="badge badge--${status}">${BADGES[status]}</span>
      <span class="card__tools">
        ${actions}
        ${when(canCopy, () => `<button type="button" class="icon-btn" data-copy="${esc(section.key)}" aria-label="Copy ${esc(section.label)}">${icon('copy')}</button>`)}
        <button type="button" class="icon-btn card__toggle" data-collapse="${esc(section.key)}"
          aria-expanded="${!collapsed}" aria-label="${collapsed ? 'Expand' : 'Collapse'} ${esc(section.label)}">${icon('chevron')}</button>
      </span>
    </header>
    <div class="card__body">${body}</div>
  </section>`;
}

const DIMENSIONS = [
  ['analytical_vs_intuitive', 'Analytical', 'Intuitive'],
  ['structured_vs_exploratory', 'Structured', 'Exploratory'],
  ['detail_vs_big_picture', 'Detail', 'Big picture'],
  ['independent_vs_collaborative', 'Independent', 'Collaborative'],
  ['execution_vs_strategy', 'Execution', 'Strategy'],
];

const chip = (text, attrs = '', cls = '') => `<span class="chip ${cls}" ${attrs}>${esc(text)}</span>`;
const level = (v) => `data-level="${esc(v)}"`;
const list = (items) => `<ul>${each(items, (s) => `<li>${esc(s)}</li>`)}</ul>`;
const twoLists = (a, aItems, b, bItems) => `
  <div class="two">
    <div><h4>${a}</h4>${list(aItems)}</div>
    <div><h4>${b}</h4>${list(bItems)}</div>
  </div>`;

const CV_PARTS = [
  ['qualifications', 'Qualifications'],
  ['experience', 'Experience'],
  ['achievements', 'Achievements'],
  ['presentation', 'Presentation'],
];
const part = (label, v) =>
  v == null
    ? ''
    : `<div class="ats-part"><span>${label}</span>${bar(v, 'inline')}<span class="num">${esc(v)}</span></div>`;

const RENDERERS = {
  professional_summary: (p) => `
    <p class="headline">${esc(p.headline)}</p>
    <p>${esc(p.summary)}</p>
    <blockquote>${esc(p.elevator_pitch)}</blockquote>
    <div class="chips">
      ${chip(p.seniority_level)}
      ${when(p.years_experience != null, () => chip(`${p.years_experience} yrs`))}
      ${chip(p.primary_domain)}
    </div>
    <h4>Key strengths</h4>
    ${list(p.key_strengths)}`,

  career_fields: (p) => `
    <p class="callout">Best fit: <strong>${esc(p.best_fit)}</strong></p>
    ${each(
      p.suggestions,
      (f) => `
      <div class="item">
        <div class="line">
          <strong>${esc(f.field)}</strong>
          ${chip(`${f.transition_difficulty ?? ''} transition`, level(f.transition_difficulty))}
          <span class="num">${esc(f.fit_score)}</span>
        </div>
        ${bar(f.fit_score)}
        <p>${esc(f.rationale)}</p>
        <div class="chips">
          ${each(f.matching_skills, (s) => chip(s, '', 'ok'))}
          ${each(f.missing_skills, (s) => chip(s, '', 'warn'))}
        </div>
        ${when(f.example_job_titles?.length, () => `<p class="muted small">e.g. ${esc(f.example_job_titles.join(', '))}</p>`)}
      </div>`,
    )}
    <p class="muted small">${esc(p.method_note)}</p>`,

  improvement_tips: (p) => `
    <div class="score-row">
      ${ring(p.overall_cv_score, 'CV score')}
      <p class="muted">Your overall CV score out of 100. The most useful changes come first.</p>
    </div>
    ${CV_PARTS.map(([key, label]) => part(label, p.score_parts?.[key])).join('')}
    ${each(
      p.tips,
      (t) => `
      <div class="item">
        <div class="line">${chip(t.priority, level(t.priority))}${chip(t.category, '', 'soft')}</div>
        <p><strong>${esc(t.issue)}</strong></p>
        <p>${esc(t.recommendation)}</p>
        ${when(
          t.example_before || t.example_after,
          () => `<div class="diff">
            ${when(t.example_before, () => `<p class="before">${esc(t.example_before)}</p>`)}
            ${when(t.example_after, () => `<p class="after">${esc(t.example_after)}</p>`)}
          </div>`,
        )}
      </div>`,
    )}
    ${when(
      p.ats_keywords_missing?.length,
      () => `<h4>Missing ATS keywords</h4>
        <div class="chips">${each(p.ats_keywords_missing, (k) => chip(k, '', 'warn'))}</div>`,
    )}`,

  career_trajectory: (p) => `
    <p class="callout">${esc(p.current_stage)} · ${chip(`${p.velocity ?? ''} velocity`)}</p>
    <h4>Progression so far</h4>
    <ol class="timeline">
      ${each(
        p.progression_so_far,
        (s) => `<li><strong>${esc(s.period)}</strong> · ${esc(s.role_level)}<br /><span class="muted">${esc(s.note)}</span></li>`,
      )}
    </ol>
    <h4>Next roles</h4>
    ${each(
      p.next_roles,
      (r) => `
      <div class="item">
        <div class="line">
          <strong>${esc(r.title)}</strong>
          <span class="muted">in ~${esc(r.timeframe_months)} months</span>
          <span class="num">${esc(r.readiness)}% ready</span>
        </div>
        ${bar(r.readiness)}
        ${when(r.gaps?.length, () => `<div class="chips">${each(r.gaps, (g) => chip(g, '', 'warn'))}</div>`)}
      </div>`,
    )}
    <h4>Five-year paths</h4>
    ${each(
      p.five_year_paths,
      (path) => `
      <div class="item">
        <strong>${esc(path.path_name)}</strong>
        <p class="path">${esc((path.steps ?? []).join(' → '))}</p>
        <p class="muted small">${esc(path.note)}</p>
      </div>`,
    )}
    ${twoLists('Risks', p.risks, 'Accelerators', p.accelerators)}`,

  skill_half_life: (p) => {
    const ps = p.portfolio_summary ?? {};
    return `
    <div class="score-row">
      ${ring(ps.durable_pct, 'durable')}
      <p class="muted">Share of skills that stay valuable for years. Median half-life:
        <strong>${esc(ps.median_half_life_years)} years</strong>.</p>
    </div>
    <div class="stack">
      <div class="seg durable" style="width:${pct(ps.durable_pct)}%" title="durable"></div>
      <div class="seg evolving" style="width:${pct(ps.evolving_pct)}%" title="evolving"></div>
      <div class="seg perishable" style="width:${pct(ps.perishable_pct)}%" title="perishable"></div>
    </div>
    <p class="muted small">
      ${esc(ps.durable_pct)}% durable · ${esc(ps.evolving_pct)}% evolving · ${esc(ps.perishable_pct)}% perishable ·
      median half-life ${esc(ps.median_half_life_years)} years
    </p>
    <table>
      <thead>
        <tr><th>Skill</th><th>Type</th><th>Half-life</th><th>Relevance</th><th>Decay</th><th>Refresh</th></tr>
      </thead>
      <tbody>
        ${each(
          p.skills,
          (s) => `<tr>
            <td><strong>${esc(s.skill)}</strong></td>
            <td>${chip(s.category, `data-cat="${esc(s.category)}"`)}</td>
            <td>${esc(s.estimated_half_life_years)} y</td>
            <td>${bar(s.current_relevance, 'inline')}</td>
            <td>${chip(s.decay_risk, level(s.decay_risk))}</td>
            <td class="small">${esc(s.refresh_action)}</td>
          </tr>`,
        )}
      </tbody>
    </table>
    <p class="muted small">${esc(p.methodology_note)}</p>`;
  },

  interview_questions: (p, name) => `
    ${when(
      p.suggested_structure?.length,
      () => `<div class="chips">${each(p.suggested_structure, (b) =>
        chip(`${b.block ?? ''} · ${b.minutes ?? ''} min`, `title="${esc(b.purpose)}"`, 'soft'),
      )}</div>`,
    )}
    <ol class="questions">
      ${each(
        p.questions,
        (q, i) => `
        <li>
          <p><strong>${esc(q.question)}</strong></p>
          <div class="chips">
            ${chip(q.type, '', 'soft')}
            ${chip(q.difficulty, level(q.difficulty))}
            <span class="muted small">probes: ${esc(q.targets)}</span>
          </div>
          <details data-key="${name}:q${i}">
            <summary>What a strong answer includes</summary>
            ${list(q.what_strong_answer_includes)}
            ${when(q.red_flags?.length, () => `<p class="small"><strong>Red flags:</strong> ${esc(q.red_flags.join('; '))}</p>`)}
          </details>
        </li>`,
      )}
    </ol>`,

  automation_risk: (p) => `
    <div class="score-row">
      ${ring(p.overall_risk_score, 'risk', false)}
      <p class="muted">${chip(p.risk_level, level(p.risk_level))} risk that AI automates parts of your role
        over the next ${esc(p.horizon_years)} years.</p>
    </div>
    <h4>Task exposure</h4>
    ${each(
      p.task_exposure,
      (t) => `
      <div class="item">
        <div class="line">
          <strong>${esc(t.task)}</strong>
          <span class="muted small">${esc(t.share_of_role_pct)}% of role</span>
          <span class="num">${esc(t.automation_exposure)}</span>
        </div>
        ${bar(t.automation_exposure, 'risk')}
        <p class="small">${esc(t.rationale)}</p>
      </div>`,
    )}
    ${twoLists('Resilient strengths', p.resilient_strengths, 'Augmentation opportunities', p.augmentation_opportunities)}
    <h4>Mitigation plan</h4>
    <ul>${each(p.mitigation_plan, (m) => `<li>${esc(m.action)} <span class="muted small">(${esc(m.timeframe)})</span></li>`)}</ul>`,

  ats_score: (p) => `
    <div class="score-row">
      ${ring(p.overall_score, 'Match score')}
      <p class="muted">${esc(VERDICTS[p.verdict] ?? p.verdict ?? '')} for <strong>${esc(p.target_role)}</strong>.
        ${p.mode === 'job_match' ? 'Scored against the job description you gave.' : 'General score; add a job description to score against a specific job.'}</p>
    </div>
    ${ATS_PARTS.map(([key, label]) => part(label, p.breakdown?.[key])).join('')}
    ${when(
      p.matched_keywords?.length || p.missing_keywords?.length,
      () => `<h4>Keywords</h4><div class="chips">
        ${each(p.matched_keywords, (k) => chip(k, '', 'ok'))}
        ${each(p.missing_keywords, (k) => chip(k, '', 'warn'))}
      </div>`,
    )}
    ${when(p.knockout_issues?.length, () => `<h4>Could get the CV rejected</h4>${list(p.knockout_issues)}`)}
    ${when(p.quick_fixes?.length, () => `<h4>Quick fixes</h4>${list(p.quick_fixes)}`)}`,

  salary_estimate: (p) => `
    <p class="callout">${esc(p.role_basis)} · ${chip(p.seniority_level)}</p>
    <div class="salary">
      <div><span class="muted small">Low</span><strong>${jod(p.monthly_gross_min)}</strong></div>
      <div class="salary__main"><span class="muted small">Typical</span><strong>${jod(p.monthly_gross_typical)}</strong></div>
      <div><span class="muted small">High</span><strong>${jod(p.monthly_gross_max)}</strong></div>
    </div>
    <p class="muted small">Gross per month, before tax and social security.</p>
    ${when(
      p.by_sector?.length,
      () => `<h4>By employer type</h4>
      <table>
        <thead><tr><th>Employer</th><th>Monthly range</th></tr></thead>
        <tbody>${each(p.by_sector, (s) => `<tr><td>${esc(s.sector)}</td><td>${jod(s.monthly_min)} – ${jod(s.monthly_max)}</td></tr>`)}</tbody>
      </table>`,
    )}
    ${twoLists('Pushes it up', p.factors_raising, 'Holds it down', p.factors_lowering)}
    ${when(p.negotiation_tips?.length, () => `<h4>Negotiation tips</h4>${list(p.negotiation_tips)}`)}
    <p class="muted small">${esc(p.market_note)}</p>
    ${when(
      p.sources?.length,
      () => `<h4>Based on</h4>
      <ul class="sources small">${each(p.sources, (s) => `<li><a class="link" href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.name)}</a></li>`)}</ul>`,
    )}`,

  cognitive_style: (p) => `
    <p class="callout">${esc(titleCase(p.dominant_style))}</p>
    ${DIMENSIONS.map(([key, left, right]) => {
      const dim = p.dimensions?.[key];
      if (dim?.score == null) return '';
      return `<div class="dimension">
        <span class="pole">${left}</span>
        <div class="track"><span class="marker" style="left:${pct((dim.score + 100) / 2)}%"></span></div>
        <span class="pole end">${right}</span>
      </div>`;
    }).join('')}
    <p>${esc(p.communication_style)}</p>
    ${twoLists('Ideal environment', p.ideal_environment, 'Potential blind spots', p.potential_blind_spots)}`,
};

// One finished (or still streaming) section: its formatted content plus confidence and evidence.
export function sectionCard(section, p, { status = 'done', collapsed = false } = {}) {
  const render = RENDERERS[section.key];
  const body = render ? render(p, section.key) : `<pre>${esc(JSON.stringify(p, null, 2))}</pre>`;
  return shell(
    section,
    status,
    `${body}
    <footer class="card__foot">
      ${when(
        p.confidence != null,
        () => `<div class="line small">
          <span class="muted">Confidence ${fmtPercent(p.confidence)}</span>
          ${bar(p.confidence * 100, 'inline')}
        </div>`,
      )}
      ${when(
        p.evidence?.length,
        () => `<details data-key="${section.key}:evidence">
          <summary>Evidence from the CV (${p.evidence.length})</summary>
          <ul class="evidence">${each(p.evidence, (e) => `<li>“${esc(e)}”</li>`)}</ul>
        </details>`,
      )}
      ${when(p.disclaimer, () => `<p class="disclaimer">${esc(p.disclaimer)}</p>`)}
    </footer>`,
    { collapsed },
  );
}
