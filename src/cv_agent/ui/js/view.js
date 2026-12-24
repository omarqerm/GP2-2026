import { TERMINAL } from './api.js';
import { icon } from './components.js';
import { each, esc, fmtPercent, when } from './html.js';
import { parsePartialJson } from './partial-json.js';
import { isArabic, setReportLanguage, t, term } from './report-text.js';
import { SECTIONS, sectionCard, shell } from './sections.js';

const labelOf = (key, sections = SECTIONS) =>
  key === 'profile' ? 'Profile' : (sections.find((s) => s.key === key)?.label ?? key);

export function duration(ms) {
  const s = Math.round(ms / 1000);
  return s < 60 ? t('{s}s', { s }) : t('{m}m {s}s', { m: Math.floor(s / 60), s: s % 60 });
}

const STATUS_TEXT = {
  pending: 'Waiting to start',
  running: 'Reading and analysing',
  completed: 'Analysis complete',
  partial: 'Finished with some sections missing',
  failed: 'Analysis failed',
};

// Grey placeholder lines shown until the first words of a section arrive.
const skeleton = `<div class="skeleton"><span></span><span></span><span></span></div>`;

// Worker timeline, kept for the curious inside "Technical details".
function lanes(ordered, timings) {
  const keys = ['profile', ...ordered.map((s) => s.key)].filter((k) => k in timings);
  if (keys.length === 0) return '';
  const now = Date.now();
  const start = Math.min(...keys.map((k) => timings[k].startedAt));
  const span = Math.max(1, Math.max(now, ...keys.map((k) => timings[k].endedAt ?? now)) - start);
  return `<div class="lanes">${each(keys, (k) => {
    const w = timings[k];
    const stop = w.endedAt ?? now;
    return `<div class="lane">
      <span class="lane__label">${esc(labelOf(k, ordered))}</span>
      <div class="lane__track"><div class="lane__bar ${w.failed ? 'is-failed' : ''}"
        style="margin-inline-start:${((w.startedAt - start) / span) * 100}%;width:${Math.max(0.5, ((stop - w.startedAt) / span) * 100)}%"></div></div>
      <span class="lane__time">${Math.round((stop - w.startedAt) / 100) / 10}s</span>
    </div>`;
  })}</div>`;
}

// `hr` switches the wording to "the candidate"; `technical` adds the model name and timeline.
export function renderAnalysis(a, { events, drafts, timings, elapsedMs, collapsed, sections, hr, technical }) {
  setReportLanguage(a.output_language);
  const running = !TERMINAL.has(a.status);
  const p = a.progress;
  const pctDone = p.total ? Math.round(((p.completed + p.failed) / p.total) * 100) : 0;
  const ordered = (sections ?? SECTIONS).filter((s) => a.requested_sections.includes(s.key));

  // Sections still streaming arrive as partial JSON: parse what we have so far.
  const parsed = {};
  for (const [key, text] of Object.entries(drafts)) {
    const value = parsePartialJson(text);
    if (value && typeof value === 'object' && !Array.isArray(value)) parsed[key] = value;
  }
  const profile = a.profile ?? parsed.profile ?? null;

  // ---- Run header: title, progress, actions ----
  const header = `
  <section class="panel run">
    <div class="run__top">
      <div>
        <h2 class="run__title">${esc(profile?.headline || t(hr ? 'Candidate report' : 'Your CV report'))}</h2>
        <p class="muted small">${esc(t(STATUS_TEXT[a.status] ?? a.status))}${when(technical, () => ` · ${esc(a.model)}`)} · ${t(isArabic() ? 'Arabic' : 'English')}</p>
      </div>
      <div class="run__actions">
        ${
          running
            ? `<button type="button" class="btn btn--secondary btn--sm" data-cancel="${esc(a.id)}">${t('Stop')}</button>`
            : `<button type="button" class="btn btn--secondary btn--sm" data-copy-all>${icon('copy')} ${t('Copy all')}</button>
               <button type="button" class="btn btn--secondary btn--sm" data-export="${esc(a.id)}" data-format="json">${icon('download')} JSON</button>
               <button type="button" class="btn btn--secondary btn--sm" data-export="${esc(a.id)}" data-format="csv">${icon('download')} CSV</button>
               <button type="button" class="btn btn--primary btn--sm" data-print>${icon('download')} ${t('Download PDF report')}</button>`
        }
      </div>
    </div>
    <div class="progress" role="progressbar" aria-valuenow="${pctDone}" aria-valuemin="0" aria-valuemax="100" aria-label="${t('Sections complete')}">
      <div class="progress__fill ${running ? 'is-live' : ''}" style="width:${pctDone}%"></div>
    </div>
    <p class="run__meta small">
      <span><strong>${t('{done} of {total}', { done: p.completed, total: p.total })}</strong> ${t('sections complete')}</span>
      ${when(p.failed, () => `<span class="text-danger">${t('{n} failed', { n: p.failed })}</span>`)}
      <span class="muted">${icon('gauge')} ${t('{time} elapsed', { time: duration(a.duration_ms ?? elapsedMs) })}</span>
    </p>
    ${when(a.error, () => `<p class="form-error">${esc(a.error)}</p>`)}
  </section>`;

  // ---- Candidate profile: headline facts + skill pills ----
  let profileHtml = '';
  if (profile) {
    const skills = Array.isArray(profile.skills) ? profile.skills : [];
    profileHtml = `
    <section class="panel profile">
      <h3 class="profile__title">${t(hr ? 'Candidate at a glance' : 'Your profile at a glance')}</h3>
      <div class="chips">
        ${when(profile.seniority, () => `<span class="chip">${esc(term(profile.seniority))}</span>`)}
        ${when(profile.total_years_experience != null, () => `<span class="chip">${esc(t('{n} years', { n: profile.total_years_experience }))}</span>`)}
        ${when(profile.primary_domain, () => `<span class="chip">${esc(profile.primary_domain)}</span>`)}
        ${when(profile.extraction_confidence != null, () => `<span class="chip">${esc(t('read with {p} confidence', { p: fmtPercent(profile.extraction_confidence) }))}</span>`)}
      </div>
      ${when(skills.length, () => `<div class="chips">${each(skills.slice(0, 18), (s) => `<span class="chip chip--skill" dir="auto">${esc(s.name)}</span>`)}
        ${when(skills.length > 18, () => `<span class="muted small">${t('+{n} more', { n: skills.length - 18 })}</span>`)}</div>`)}
    </section>`;
  } else if (running) {
    profileHtml = `<section class="panel profile"><h3 class="profile__title">${t('Reading the CV…')}</h3>${skeleton}</section>`;
  }

  // ---- One card per requested section ----
  const grid = ordered
    .map((s) => {
      const opts = { collapsed: collapsed.has(s.key) };
      if (a.result?.[s.key]) return sectionCard(s, a.result[s.key], opts);
      const why = a.sections_failed?.[s.key];
      if (why) {
        return shell(s, 'failed', `<p class="muted">${esc(t('This section could not be written ({why}).', { why }))}</p>`, {
          ...opts,
          actions: when(a.cv_id, () => `<button type="button" class="btn btn--secondary btn--sm" data-retry="${esc(s.key)}">${icon('retry')} ${t('Retry')}</button>`),
        });
      }
      if (parsed[s.key]) return sectionCard(s, parsed[s.key], { ...opts, status: 'writing' });
      if (!running) return shell(s, 'skipped', `<p class="muted">${t('This section was not produced.')}</p>`, opts);
      return shell(s, timings[s.key] || drafts[s.key] ? 'writing' : 'queued', skeleton, opts);
    })
    .join('');

  const tech = when(
    technical && (events.length || Object.keys(timings).length),
    () => `<details class="panel tech" data-key="tech">
      <summary>Technical details</summary>
      ${lanes(ordered, timings)}
      <ol class="log">${each(events, (e) => `<li>${esc(e)}</li>`)}</ol>
    </details>`,
  );

  return `<article class="analysis" lang="${isArabic() ? 'ar' : 'en'}" dir="${isArabic() ? 'rtl' : 'ltr'}">
    ${header}${profileHtml}<div class="grid">${grid}</div>${tech}
  </article>`;
}

export function renderEmpty(hr) {
  if (hr) {
    return `<section class="panel empty">
    <span class="empty__icon">${icon('file')}</span>
    <h2>Candidate reports show up here</h2>
    <p class="muted">Paste the job you are hiring for, add up to 10 CVs and each report fills in as it is written.</p>
    <ol class="empty__steps">
      <li><span>1</span>Paste the job</li>
      <li><span>2</span>Add CVs</li>
      <li><span>3</span>Compare in Candidates</li>
    </ol>
  </section>`;
  }
  return `<section class="panel empty">
    <span class="empty__icon">${icon('file')}</span>
    <h2>Your CV report shows up here</h2>
    <p class="muted">Upload your CV on the left. Each part of the report fills in as it is written, usually within a few minutes.</p>
    <ol class="empty__steps">
      <li><span>1</span>Upload your CV</li>
      <li><span>2</span>Pick what you want</li>
      <li><span>3</span>Get your report</li>
    </ol>
  </section>`;
}
