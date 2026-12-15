/** Renders the open analysis: header with progress and workers timeline, profile, section grid, log. */
import { TERMINAL } from './api.js';
import { each, esc, fmtNumber, fmtPercent, when } from './html.js';
import { parsePartialJson } from './partial-json.js';
import { SECTIONS, sectionCard } from './sections.js';

const labelOf = (key) =>
  key === 'profile' ? 'profile' : (SECTIONS.find((s) => s.key === key)?.label ?? key);

function duration(ms) {
  const s = Math.round(ms / 1000);
  return s < 60 ? `${s}s` : `${Math.floor(s / 60)}m ${s % 60}s`;
}

/** Rows for the workers timeline: start/end as a percentage of the observed run window. */
function lanes(ordered, timings) {
  const keys = ['profile', ...ordered.map((s) => s.key)].filter((k) => k in timings);
  if (keys.length === 0) return [];
  const now = Date.now();
  const start = Math.min(...keys.map((k) => timings[k].startedAt));
  const end = Math.max(now, ...keys.map((k) => timings[k].endedAt ?? now));
  const span = Math.max(1, end - start);
  return keys.map((k) => {
    const w = timings[k];
    const stop = w.endedAt ?? now;
    return {
      key: k,
      label: labelOf(k),
      worker: w.worker,
      left: ((w.startedAt - start) / span) * 100,
      width: Math.max(0.5, ((stop - w.startedAt) / span) * 100),
      seconds: Math.round((stop - w.startedAt) / 100) / 10,
      startedAt: w.startedAt,
      stop,
      live: !w.endedAt,
      failed: !!w.failed,
    };
  });
}

function overlap(rows) {
  const sections = rows.filter((l) => l.key !== 'profile');
  if (sections.length < 2) return null;
  const sum = sections.reduce((n, l) => n + l.seconds, 0);
  const starts = sections.map((l) => l.startedAt);
  const ends = sections.map((l) => l.stop);
  const wall = (Math.max(...ends) - Math.min(...starts)) / 1000;
  return {
    n: sections.length,
    spread: Math.max(...starts) - Math.min(...starts),
    sum: Math.round(sum * 10) / 10,
    wall: Math.round(wall * 10) / 10,
  };
}

/** HTML for the whole analysis view. */
export function renderAnalysis(a, { events, drafts, timings, elapsedMs }) {
  const running = !TERMINAL.has(a.status);
  const p = a.progress;
  const pctDone = p.total ? Math.round(((p.completed + p.failed) / p.total) * 100) : 0;
  const ordered = SECTIONS.filter((s) => a.requested_sections.includes(s.key));
  const tokens = a.token_usage?.totals?.total_tokens ?? null;
  const streamedChars = Object.values(drafts).reduce((n, t) => n + t.length, 0);

  const parsed = {};
  for (const [key, text] of Object.entries(drafts)) {
    const value = parsePartialJson(text);
    if (value && typeof value === 'object' && !Array.isArray(value)) parsed[key] = value;
  }
  const profile = a.profile ?? parsed.profile ?? null;
  const profileStreaming = !a.profile && !!drafts.profile;
  const rows = lanes(ordered, timings);
  const ov = overlap(rows);
  const sinceStart = (key) => Math.round((Date.now() - timings[key].startedAt) / 1000);

  const header = `
  <header class="card head">
    <div class="line">
      <span class="status" data-status="${esc(a.status)}">${esc(a.status)}</span>
      <span class="muted">${esc(a.provider)} · ${esc(a.model)} · ${esc(a.output_language)}</span>
      <span class="muted ${running ? 'live' : ''}">${duration(a.duration_ms ?? elapsedMs)}</span>
      ${when(tokens, () => `<span class="muted">${fmtNumber(tokens)} tokens</span>`)}
      ${when(
        running && streamedChars,
        () => `<span class="writing"><span class="pulse"></span> streaming · ${fmtNumber(streamedChars)} chars</span>`,
      )}
    </div>
    <div class="bar"><div class="fill" style="width:${pctDone}%"></div></div>
    <div class="line small">
      <span>${p.completed} of ${p.total} sections</span>
      ${when(p.failed, () => `<span class="error">${p.failed} failed</span>`)}
      ${when(a.error, () => `<span class="error">${esc(a.error)}</span>`)}
      ${when(
        ov,
        () => `<span class="muted">· ${ov.n} workers started within ${fmtNumber(ov.spread)} ms ·
          ${ov.sum}s of work in ${ov.wall}s wall-clock</span>`,
      )}
    </div>
    ${when(
      rows.length,
      () => `<div class="lanes" aria-label="Workers timeline">
      ${each(
        rows,
        (l) => `<div class="lane">
          <span class="lane-label">
            ${l.worker ? `<span class="w">${l.worker}</span>` : '<span class="w p">P</span>'}
            ${esc(l.label)}
          </span>
          <div class="lane-track">
            <div class="lane-bar ${l.live ? 'live' : ''} ${l.failed ? 'failed' : ''}"
              style="left:${l.left}%;width:${l.width}%" title="${l.seconds}s"></div>
          </div>
          <span class="lane-time">${l.seconds}s</span>
        </div>`,
      )}
    </div>`,
    )}
  </header>`;

  let profileHtml = '';
  if (profile) {
    const skills = Array.isArray(profile.skills) ? profile.skills : [];
    const gaps = Array.isArray(profile.gaps_and_inconsistencies) ? profile.gaps_and_inconsistencies : [];
    profileHtml = `
    <section class="card profile ${profileStreaming ? 'streaming' : ''}">
      <div class="line">
        <h2>${esc(profile.headline || 'Candidate profile')}</h2>
        ${when(profileStreaming, '<span class="writing"><span class="pulse"></span> extracting</span>')}
      </div>
      <div class="chips">
        ${when(profile.seniority, () => `<span class="chip">${esc(profile.seniority)}</span>`)}
        ${when(profile.total_years_experience != null, () => `<span class="chip">${esc(profile.total_years_experience)} yrs</span>`)}
        ${when(profile.primary_domain, () => `<span class="chip">${esc(profile.primary_domain)}</span>`)}
        ${when(profile.detected_language, () => `<span class="chip">CV language: ${esc(profile.detected_language)}</span>`)}
        ${when(profile.extraction_confidence != null, () => `<span class="chip">extraction ${fmtPercent(profile.extraction_confidence)}</span>`)}
      </div>
      ${when(
        skills.length,
        () => `<div class="chips skills">
          ${each(
            skills.slice(0, 18),
            (s) => `<span class="chip soft" title="${esc(`${s.category ?? ''} · ${s.proficiency ?? ''}`)}">${esc(s.name)}</span>`,
          )}
          ${when(skills.length > 18, () => `<span class="muted">+${skills.length - 18} more</span>`)}
        </div>`,
      )}
      ${when(
        gaps.length,
        () => `<details data-key="profile:gaps">
          <summary>Gaps and inconsistencies (${gaps.length})</summary>
          <ul>${each(gaps, (g) => `<li>${esc(g)}</li>`)}</ul>
        </details>`,
      )}
    </section>`;
  } else if (running) {
    profileHtml = `<section class="card pending"><span class="spinner"></span>
      Extracting the candidate profile…${when(drafts.profile, () => ` ${fmtNumber(drafts.profile.length)} chars so far`)}
    </section>`;
  }

  const grid = ordered
    .map((s) => {
      const payload = a.result?.[s.key];
      if (payload) return sectionCard(s.key, s.label, payload);
      const why = a.sections_failed?.[s.key];
      if (why) {
        return `<section class="card failed"><h3>${esc(s.label)}</h3><p class="error">Failed: ${esc(why)}</p></section>`;
      }
      const lane = timings[s.key];
      if (parsed[s.key]) {
        return sectionCard(s.key, s.label, parsed[s.key], {
          streaming: true,
          worker: lane?.worker ?? null,
          chars: drafts[s.key]?.length ?? 0,
        });
      }
      let note;
      if (drafts[s.key]) note = `<span class="spinner"></span> Writing… ${fmtNumber(drafts[s.key].length)} chars`;
      else if (lane) note = '<span class="spinner"></span> Started, waiting for the first token…';
      else if (running) note = '<span class="spinner"></span> Waiting for the profile…';
      else note = 'Not produced.';
      return `<section class="card pending ${lane ? 'streaming' : ''}">
        <div class="line">
          <h3>${esc(s.label)}</h3>
          ${when(lane, () => `<span class="writing"><span class="pulse"></span> worker ${lane.worker ?? ''} · ${sinceStart(s.key)}s</span>`)}
        </div>
        <p class="muted">${note}</p>
      </section>`;
    })
    .join('');

  const log = when(
    events.length,
    () => `<details class="card log" data-key="log">
      <summary>Event log (${events.length})</summary>
      <ol>${each(events, (e) => `<li>${esc(e)}</li>`)}</ol>
    </details>`,
  );

  return `<article class="analysis" dir="${a.output_language === 'ar' ? 'rtl' : 'ltr'}">
    ${header}${profileHtml}<div class="grid">${grid}</div>${log}
  </article>`;
}
