import { bar, each, esc, fmtPercent, pct, titleCase, when } from './html.js';
import { icon } from './components.js';
import { isArabic, t, term } from './report-text.js';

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
const jod = (n) => (n == null ? '–' : t('{n} JOD', { n: Number(n).toLocaleString('en-US') }));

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
    <span class="ring__label">${esc(t(label))}</span>
  </div>`;
}

const STATUS_ICON = { done: 'check', failed: 'alert' };
const STATUS_NOTE = { queued: 'Waiting', writing: 'Starting…', failed: 'Failed', skipped: 'Not produced' };

// The most useful line of each finished section, readable without opening it.
// `score` gets a coloured number (higher is better unless `low` is set), `value` a plain one.
const TAKEAWAYS = {
  profile: (p) => ({
    note: [
      term(p.seniority),
      p.total_years_experience != null && t('{n} years', { n: p.total_years_experience }),
      p.primary_domain,
    ],
  }),
  professional_summary: (p) => ({ note: [p.headline] }),
  career_fields: (p) => ({ note: [`${t('Best fit:')} ${p.best_fit}`] }),
  improvement_tips: (p) => ({ score: p.overall_cv_score, note: [t('{n} tips', { n: p.tips?.length ?? 0 }), p.tips?.[0]?.issue] }),
  career_trajectory: (p) => ({ note: [p.next_roles?.[0] && `${t('Next role:')} ${p.next_roles[0].title}`] }),
  skill_half_life: (p) => ({ note: [`${p.portfolio_summary?.durable_pct ?? 0}% ${t('durable')}`] }),
  interview_questions: (p) => ({ note: [t('{n} questions', { n: p.questions?.length ?? 0 })] }),
  automation_risk: (p) => ({ score: p.overall_risk_score, low: true, note: [`${t('Risk level:')} ${term(p.risk_level)}`] }),
  cognitive_style: (p) => ({ note: [titleCase(p.dominant_style)] }),
  ats_score: (p) => ({ score: p.overall_score, note: [t(VERDICTS[p.verdict] ?? ''), p.target_role] }),
  salary_estimate: (p) => ({
    value: jod(p.monthly_gross_typical),
    note: [`${jod(p.monthly_gross_min)} – ${jod(p.monthly_gross_max)}`, t('per month')],
  }),
};

const scoreTone = (value, low) => {
  const v = low ? 100 - pct(value) : pct(value);
  return v >= 70 ? 'good' : v >= 40 ? 'medium' : 'bad';
};

/** The bar of one section while it waits or is being written. */
const sectionBar = (label, percent) => `
  <div class="card__progress">
    <div class="meter ${percent ? '' : 'is-starting'}" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${percent}" aria-label="${esc(label)}">
      <div class="meter__fill" style="width:${percent}%"></div>
    </div>
    <span class="card__percent">${percent}%</span>
  </div>`;

// One row of the report: icon, title, one line about it, and either its progress bar or its result.
// The body opens below the row. `percent` is only used while the section is written.
export function shell(section, status, body, { open = false, percent = 0, note = '', payload = null, actions = '' } = {}) {
  const label = t(section.label);
  const live = status === 'writing';
  const result = (status === 'done' && payload && TAKEAWAYS[section.key]?.(payload)) || {};
  const line = result.note ? result.note.filter(Boolean).join(' · ') : note || t(STATUS_NOTE[status] ?? '');
  return `
  <section class="card card--${status} ${open && body ? 'is-open' : ''}" data-section="${esc(section.key)}">
    <header class="card__head">
      <span class="card__icon">${icon(STATUS_ICON[status] ?? section.icon)}</span>
      <div class="card__text">
        <h3 class="card__title">${esc(label)}</h3>
        <p class="card__note" dir="auto">${esc(line)}</p>
      </div>
      ${when(live, () => sectionBar(label, percent))}
      ${when(result.score != null, () => `<span class="result result--${scoreTone(result.score, result.low)}">${esc(result.score)}<small>/100</small></span>`)}
      ${when(result.value, () => `<span class="result">${esc(result.value)}</span>`)}
      <span class="card__tools">
        ${actions}
        ${when(status === 'done', () => `<button type="button" class="icon-btn card__copy" data-copy="${esc(section.key)}" aria-label="${esc(t('Copy {label}', { label }))}">${icon('copy')}</button>`)}
        ${when(body, () => `<button type="button" class="icon-btn card__toggle" data-toggle="${esc(section.key)}"
          aria-expanded="${open}" aria-label="${esc(t(open ? 'Collapse {label}' : 'Expand {label}', { label }))}">${icon('chevron')}</button>`)}
      </span>
    </header>
    ${when(body, () => `<div class="card__body">${body}</div>`)}
  </section>`;
}

const DIMENSIONS = [
  ['analytical_vs_intuitive', 'Analytical', 'Intuitive'],
  ['structured_vs_exploratory', 'Structured', 'Exploratory'],
  ['detail_vs_big_picture', 'Detail', 'Big picture'],
  ['independent_vs_collaborative', 'Independent', 'Collaborative'],
  ['execution_vs_strategy', 'Execution', 'Strategy'],
];

const chip = (text, attrs = '', cls = '') => `<span class="chip ${cls}" dir="auto" ${attrs}>${esc(text)}</span>`;
const level = (v) => `data-level="${esc(v)}"`;
const list = (items) => `<ul>${each(items, (s) => `<li>${esc(s)}</li>`)}</ul>`;
const twoLists = (a, aItems, b, bItems) => `
  <div class="two">
    <div><h4>${t(a)}</h4>${list(aItems)}</div>
    <div><h4>${t(b)}</h4>${list(bItems)}</div>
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
    : `<div class="ats-part"><span>${t(label)}</span>${bar(v, 'inline')}<span class="num">${esc(v)}</span></div>`;

const RENDERERS = {
  professional_summary: (p) => `
    <p class="headline">${esc(p.headline)}</p>
    <p>${esc(p.summary)}</p>
    <blockquote>${esc(p.elevator_pitch)}</blockquote>
    <div class="chips">
      ${chip(term(p.seniority_level))}
      ${when(p.years_experience != null, () => chip(t('{n} yrs', { n: p.years_experience })))}
      ${chip(p.primary_domain)}
    </div>
    <h4>${t('Key strengths')}</h4>
    ${list(p.key_strengths)}`,

  career_fields: (p) => `
    <p class="callout">${t('Best fit:')} <strong>${esc(p.best_fit)}</strong></p>
    ${each(
      p.suggestions,
      (f) => `
      <div class="item">
        <div class="line">
          <strong>${esc(f.field)}</strong>
          ${when(f.transition_difficulty, () => chip(t(`${f.transition_difficulty} transition`), level(f.transition_difficulty)))}
          <span class="num">${esc(f.fit_score)}</span>
        </div>
        ${bar(f.fit_score)}
        <p>${esc(f.rationale)}</p>
        <div class="chips">
          ${each(f.matching_skills, (s) => chip(s, '', 'ok'))}
          ${each(f.missing_skills, (s) => chip(s, '', 'warn'))}
        </div>
        ${when(f.example_job_titles?.length, () => `<p class="muted small">${esc(t('e.g. {titles}', { titles: f.example_job_titles.join(isArabic() ? '، ' : ', ') }))}</p>`)}
      </div>`,
    )}
    <p class="muted small">${esc(p.method_note)}</p>`,

  improvement_tips: (p) => `
    <div class="score-row">
      ${ring(p.overall_cv_score, 'CV score')}
      <p class="muted">${t('Your overall CV score out of 100. The most useful changes come first.')}</p>
    </div>
    ${CV_PARTS.map(([key, label]) => part(label, p.score_parts?.[key])).join('')}
    ${each(
      p.tips,
      (tip) => `
      <div class="item">
        <div class="line">${chip(term(tip.priority, 'priority'), level(tip.priority))}${chip(term(tip.category), '', 'soft')}</div>
        <p><strong>${esc(tip.issue)}</strong></p>
        <p>${esc(tip.recommendation)}</p>
        ${when(
          tip.example_before || tip.example_after,
          () => `<div class="diff">
            ${when(tip.example_before, () => `<p class="before" dir="auto">${esc(tip.example_before)}</p>`)}
            ${when(tip.example_after, () => `<p class="after" dir="auto">${esc(tip.example_after)}</p>`)}
          </div>`,
        )}
      </div>`,
    )}
    ${when(
      p.ats_keywords_missing?.length,
      () => `<h4>${t('Missing ATS keywords')}</h4>
        <div class="chips">${each(p.ats_keywords_missing, (k) => chip(k, '', 'warn'))}</div>`,
    )}`,

  career_trajectory: (p) => `
    <p class="callout">${esc(p.current_stage)} · ${when(p.velocity, () => chip(t(`${p.velocity} velocity`)))}</p>
    <h4>${t('Progression so far')}</h4>
    <ol class="timeline">
      ${each(
        p.progression_so_far,
        (s) => `<li><strong>${esc(s.period)}</strong> · ${esc(s.role_level)}<br /><span class="muted">${esc(s.note)}</span></li>`,
      )}
    </ol>
    <h4>${t('Next roles')}</h4>
    ${each(
      p.next_roles,
      (r) => `
      <div class="item">
        <div class="line">
          <strong>${esc(r.title)}</strong>
          <span class="muted">${esc(t('in ~{n} months', { n: r.timeframe_months }))}</span>
          <span class="num">${esc(t('{n}% ready', { n: r.readiness }))}</span>
        </div>
        ${bar(r.readiness)}
        ${when(r.gaps?.length, () => `<div class="chips">${each(r.gaps, (g) => chip(g, '', 'warn'))}</div>`)}
      </div>`,
    )}
    <h4>${t('Five-year paths')}</h4>
    ${each(
      p.five_year_paths,
      (path) => `
      <div class="item">
        <strong>${esc(path.path_name)}</strong>
        <p class="path">${esc((path.steps ?? []).join(isArabic() ? ' ← ' : ' → '))}</p>
        <p class="muted small">${esc(path.note)}</p>
      </div>`,
    )}
    ${twoLists('Risks', p.risks, 'Accelerators', p.accelerators)}`,

  skill_half_life: (p) => {
    const ps = p.portfolio_summary ?? {};
    return `
    <div class="score-row">
      ${ring(ps.durable_pct, 'durable')}
      <p class="muted">${t('Share of skills that stay valuable for years. Median half-life:')}
        <strong>${esc(t('{n} years.', { n: ps.median_half_life_years }))}</strong></p>
    </div>
    <div class="stack">
      <div class="seg durable" style="width:${pct(ps.durable_pct)}%" title="${t('durable')}"></div>
      <div class="seg evolving" style="width:${pct(ps.evolving_pct)}%" title="${t('evolving')}"></div>
      <div class="seg perishable" style="width:${pct(ps.perishable_pct)}%" title="${t('perishable')}"></div>
    </div>
    <p class="muted small">
      ${esc(ps.durable_pct)}% ${t('durable')} · ${esc(ps.evolving_pct)}% ${t('evolving')} · ${esc(ps.perishable_pct)}% ${t('perishable')} ·
      ${esc(t('median half-life {n} years', { n: ps.median_half_life_years }))}
    </p>
    <table>
      <thead>
        <tr><th>${t('Skill')}</th><th>${t('Type')}</th><th>${t('Half-life')}</th><th>${t('Relevance')}</th><th>${t('Decay')}</th><th>${t('Refresh')}</th></tr>
      </thead>
      <tbody>
        ${each(
          p.skills,
          (s) => `<tr>
            <td><strong>${esc(s.skill)}</strong></td>
            <td>${chip(term(s.category), `data-cat="${esc(s.category)}"`)}</td>
            <td>${esc(t('{n} y', { n: s.estimated_half_life_years }))}</td>
            <td>${bar(s.current_relevance, 'inline')}</td>
            <td>${chip(term(s.decay_risk), level(s.decay_risk))}</td>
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
        chip(`${b.block ?? ''} · ${t('{n} min', { n: b.minutes })}`, `title="${esc(b.purpose)}"`, 'soft'),
      )}</div>`,
    )}
    <ol class="questions">
      ${each(
        p.questions,
        (q, i) => `
        <li>
          <p><strong>${esc(q.question)}</strong></p>
          <div class="chips">
            ${chip(term(q.type), '', 'soft')}
            ${chip(term(q.difficulty, 'difficulty'), level(q.difficulty))}
            <span class="muted small">${esc(t('probes: {what}', { what: q.targets }))}</span>
          </div>
          <details data-key="${name}:q${i}">
            <summary>${t('What a strong answer includes')}</summary>
            ${list(q.what_strong_answer_includes)}
            ${when(q.red_flags?.length, () => `<p class="small"><strong>${t('Red flags:')}</strong> ${esc(q.red_flags.join('; '))}</p>`)}
          </details>
        </li>`,
      )}
    </ol>`,

  automation_risk: (p) => `
    <div class="score-row">
      ${ring(p.overall_risk_score, 'risk', false)}
      <p class="muted">${chip(term(p.risk_level), level(p.risk_level))} ${esc(t('risk that AI automates parts of your role over the next {n} years.', { n: p.horizon_years }))}</p>
    </div>
    <h4>${t('Task exposure')}</h4>
    ${each(
      p.task_exposure,
      (task) => `
      <div class="item">
        <div class="line">
          <strong>${esc(task.task)}</strong>
          <span class="muted small">${esc(t('{n}% of role', { n: task.share_of_role_pct }))}</span>
          <span class="num">${esc(task.automation_exposure)}</span>
        </div>
        ${bar(task.automation_exposure, 'risk')}
        <p class="small">${esc(task.rationale)}</p>
      </div>`,
    )}
    ${twoLists('Resilient strengths', p.resilient_strengths, 'Augmentation opportunities', p.augmentation_opportunities)}
    <h4>${t('Mitigation plan')}</h4>
    <ul>${each(p.mitigation_plan, (m) => `<li>${esc(m.action)} <span class="muted small">(${esc(m.timeframe)})</span></li>`)}</ul>`,

  ats_score: (p) => `
    <div class="score-row">
      ${ring(p.overall_score, 'Match score')}
      <p class="muted">${esc(t(VERDICTS[p.verdict] ?? p.verdict ?? ''))} ${t('for')} <strong>${esc(p.target_role)}</strong>.
        ${p.mode === 'job_match' ? t('Scored against the job description you gave.') : t('General score; add a job description to score against a specific job.')}</p>
    </div>
    ${ATS_PARTS.map(([key, label]) => part(label, p.breakdown?.[key])).join('')}
    ${when(
      p.matched_keywords?.length || p.missing_keywords?.length,
      () => `<h4>${t('Keywords')}</h4><div class="chips">
        ${each(p.matched_keywords, (k) => chip(k, '', 'ok'))}
        ${each(p.missing_keywords, (k) => chip(k, '', 'warn'))}
      </div>`,
    )}
    ${when(p.knockout_issues?.length, () => `<h4>${t('Could get the CV rejected')}</h4>${list(p.knockout_issues)}`)}
    ${when(p.quick_fixes?.length, () => `<h4>${t('Quick fixes')}</h4>${list(p.quick_fixes)}`)}`,

  salary_estimate: (p) => `
    <p class="callout">${esc(p.role_basis)} · ${chip(term(p.seniority_level))}</p>
    <div class="salary">
      <div><span class="muted small">${t('Low')}</span><strong>${jod(p.monthly_gross_min)}</strong></div>
      <div class="salary__main"><span class="muted small">${t('Typical')}</span><strong>${jod(p.monthly_gross_typical)}</strong></div>
      <div><span class="muted small">${t('High')}</span><strong>${jod(p.monthly_gross_max)}</strong></div>
    </div>
    <p class="muted small">${t('Gross per month, before tax and social security.')}</p>
    ${when(
      p.by_sector?.length,
      () => `<h4>${t('By employer type')}</h4>
      <table>
        <thead><tr><th>${t('Employer')}</th><th>${t('Monthly range')}</th></tr></thead>
        <tbody>${each(p.by_sector, (s) => `<tr><td>${esc(s.sector)}</td><td>${jod(s.monthly_min)} – ${jod(s.monthly_max)}</td></tr>`)}</tbody>
      </table>`,
    )}
    ${twoLists('Pushes it up', p.factors_raising, 'Holds it down', p.factors_lowering)}
    ${when(p.negotiation_tips?.length, () => `<h4>${t('Negotiation tips')}</h4>${list(p.negotiation_tips)}`)}
    <p class="muted small">${esc(p.market_note)}</p>
    ${when(
      p.sources?.length,
      () => `<h4>${t('Based on')}</h4>
      <ul class="sources small">${each(p.sources, (s) => `<li><a class="link" href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.name)}</a></li>`)}</ul>`,
    )}`,

  cognitive_style: (p) => `
    <p class="callout">${esc(titleCase(p.dominant_style))}</p>
    ${DIMENSIONS.map(([key, left, right]) => {
      const dim = p.dimensions?.[key];
      if (dim?.score == null) return '';
      return `<div class="dimension">
        <span class="pole">${t(left)}</span>
        <div class="track"><span class="marker" style="inset-inline-start:${pct((dim.score + 100) / 2)}%"></span></div>
        <span class="pole end">${t(right)}</span>
      </div>`;
    }).join('')}
    <p>${esc(p.communication_style)}</p>
    ${twoLists('Ideal environment', p.ideal_environment, 'Potential blind spots', p.potential_blind_spots)}`,
};

// One finished (or still streaming) section: its formatted content plus confidence and evidence.
export function sectionCard(section, p, { status = 'done', ...options } = {}) {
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
          <span class="muted">${esc(t('Confidence {p}', { p: fmtPercent(p.confidence) }))}</span>
          ${bar(p.confidence * 100, 'inline')}
        </div>`,
      )}
      ${when(
        p.evidence?.length,
        () => `<details data-key="${section.key}:evidence">
          <summary>${t('Evidence from the CV ({n})', { n: p.evidence.length })}</summary>
          <ul class="evidence">${each(p.evidence, (e) => `<li dir="auto">“${esc(e)}”</li>`)}</ul>
        </details>`,
      )}
      ${when(p.disclaimer, () => `<p class="disclaimer">${esc(p.disclaimer)}</p>`)}
    </footer>`,
    { ...options, payload: p },
  );
}
