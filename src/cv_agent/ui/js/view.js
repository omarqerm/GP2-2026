import { TERMINAL } from './api.js';
import { icon } from './components.js';
import { each, esc, fmtPercent, when } from './html.js';
import { parsePartialJson } from './partial-json.js';
import { percentWritten } from './progress.js';
import { isArabic, setReportLanguage, t } from './report-text.js';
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

const PROFILE = { key: 'profile', label: 'Reading the CV', icon: 'file' };

function profileBody(profile) {
  const skills = Array.isArray(profile.skills) ? profile.skills : [];
  return `
    <p class="headline" dir="auto">${esc(profile.headline)}</p>
    ${when(skills.length, () => `<div class="chips">${each(skills, (s) => `<span class="chip chip--skill" dir="auto">${esc(s.name)}</span>`)}</div>`)}
    ${when(profile.extraction_confidence != null, () => `<p class="muted small">${esc(t('read with {p} confidence', { p: fmtPercent(profile.extraction_confidence) }))}</p>`)}`;
}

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
// `opened` holds the rows the user opened or closed; `chars` how much of each section is written.
export function renderAnalysis(a, { events, drafts, chars, usual, timings, ahead, elapsedMs, opened, sections, hr, technical }) {
  setReportLanguage(a.output_language);
  const running = !TERMINAL.has(a.status);
  const p = a.progress;
  const known = sections ?? SECTIONS;
  // The server writes the sections in the order they were requested, so the page lists them that way.
  const ordered = a.requested_sections.map((key) => known.find((s) => s.key === key)).filter(Boolean);

  // Sections still streaming arrive as partial JSON: parse what we have so far.
  const parsed = {};
  for (const [key, text] of Object.entries(drafts)) {
    const value = parsePartialJson(text);
    if (value && typeof value === 'object' && !Array.isArray(value)) parsed[key] = value;
  }
  const profile = a.profile ?? parsed.profile ?? null;

  const isFinished = (key) => (key === 'profile' ? !!a.profile : !!(a.result?.[key] || a.sections_failed?.[key]));
  const percent = (key) => (isFinished(key) ? 100 : percentWritten(chars[key], usual[key]));
  const steps = ['profile', ...ordered.map((s) => s.key)];
  const total = Math.round(steps.reduce((sum, key) => sum + percent(key), 0) / steps.length);

  // ---- Run header: title, overall progress, actions ----
  const header = `
  <section class="panel run">
    <div class="run__top">
      <div class="run__heading">
        <h2 class="run__title" dir="auto">${esc(profile?.headline || t(hr ? 'Candidate report' : 'Your CV report'))}</h2>
        <p class="muted small">${esc(ahead ? t('Waiting in line, {n} ahead', { n: ahead }) : t(STATUS_TEXT[a.status] ?? a.status))}${when(technical, () => ` · ${esc(a.model)}`)} · ${t(isArabic() ? 'Arabic' : 'English')}</p>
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
    ${when(
      running,
      () => `<div class="run__progress">
      <div class="progress" role="progressbar" aria-valuenow="${total}" aria-valuemin="0" aria-valuemax="100" aria-label="${t('Whole report')}">
        <div class="progress__fill is-live" style="width:${total}%"></div>
      </div>
      <strong class="run__percent">${total}%</strong>
    </div>`,
    )}
    <p class="run__meta small">
      <span><strong>${t('{done} of {total}', { done: p.completed, total: p.total })}</strong> ${t('sections complete')}</span>
      ${when(p.failed, () => `<span class="text-danger">${t('{n} failed', { n: p.failed })}</span>`)}
      <span class="muted">${icon('gauge')} ${t('{time} elapsed', { time: duration(a.duration_ms ?? elapsedMs) })}</span>
    </p>
    ${when(a.error, () => `<p class="form-error">${esc(a.error)}</p>`)}
  </section>`;

  // ---- One row per step, in the order they are written ----
  // The row being written is open by default; finished ones show their result in one line.
  const options = (key, writing = false) => ({
    open: opened.get(key) ?? writing,
    percent: percent(key),
    note: when(writing && chars[key], () => `${t('Writing')} · ${duration(Date.now() - timings[key].startedAt)}`),
  });

  let first = '';
  if (a.profile) {
    const label = hr ? 'Candidate at a glance' : 'Your profile at a glance';
    first = shell({ ...PROFILE, label }, 'done', profileBody(a.profile), { ...options('profile'), payload: a.profile });
  } else if (running) {
    const started = timings.profile || drafts.profile;
    first = shell(PROFILE, started ? 'writing' : 'queued', started ? (parsed.profile ? profileBody(parsed.profile) : skeleton) : '', options('profile', !!started));
  }

  const rows = ordered
    .map((s) => {
      if (a.result?.[s.key]) return sectionCard(s, a.result[s.key], options(s.key));
      const why = a.sections_failed?.[s.key];
      if (why) {
        return shell(s, 'failed', `<p class="muted">${esc(t('This section could not be written ({why}).', { why }))}</p>`, {
          ...options(s.key),
          actions: when(a.cv_id, () => `<button type="button" class="btn btn--secondary btn--sm" data-retry="${esc(s.key)}">${icon('retry')} ${t('Retry')}</button>`),
        });
      }
      if (!running) return shell(s, 'skipped', '');
      if (parsed[s.key]) return sectionCard(s, parsed[s.key], { ...options(s.key, true), status: 'writing' });
      if (timings[s.key]) return shell(s, 'writing', skeleton, options(s.key, true));
      return shell(s, 'queued', '');
    })
    .join('');

  const finished = steps.filter((key) => key === 'profile' ? a.profile : a.result?.[key]);
  const allOpen = finished.length > 0 && finished.every((key) => opened.get(key));
  const report = `
  <div class="report">
    <div class="report__bar">
      <span class="muted small">${t(running ? 'Written from top to bottom' : 'Open a section to read it')}</span>
      ${when(finished.length, () => `<button type="button" class="link-btn small" data-toggle-all="${allOpen ? 'close' : 'open'}">${t(allOpen ? 'Close all' : 'Open all')}</button>`)}
    </div>
    ${first}${rows}
  </div>`;

  const tech = when(
    technical && (events.length || Object.keys(timings).length),
    () => `<details class="panel tech" data-key="tech">
      <summary>Technical details</summary>
      ${lanes(ordered, timings)}
      <ol class="log">${each(events, (e) => `<li>${esc(e)}</li>`)}</ol>
    </details>`,
  );

  return `<article class="analysis" lang="${isArabic() ? 'ar' : 'en'}" dir="${isArabic() ? 'rtl' : 'ltr'}">
    ${header}${report}${tech}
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
