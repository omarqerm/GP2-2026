import { TERMINAL, api } from './api.js';
import { getRole, getUser, logout, updateUser } from './auth-service.js';
import { icon, renderLogo, setLoading, setupThemeToggle } from './components.js';
import { setupPanels } from './panels.js';

import { each, esc, fmtDate } from './html.js';
import { usualLengths } from './progress.js';
import { SECTIONS as ALL_SECTIONS, sectionsFor } from './sections.js';
import { renderAnalysis, renderEmpty } from './view.js';

const ROLE = getRole();
// HR managers (and admins) can analyse several CVs in one go; everyone else one at a time.
const RECRUITER = ROLE === 'hr_manager' || ROLE === 'admin';
const HR = ROLE === 'hr_manager';
const TECHNICAL = ROLE === 'admin' || ROLE === 'integrator';
const MAX_FILES = RECRUITER ? 10 : 1;
const ROLE_LABELS = { job_seeker: 'Job seeker', hr_manager: 'HR manager', integrator: 'Developer', admin: 'Admin' };

// Wording that differs between the job seeker and the HR dashboard.
const TEXT = HR
  ? {
      tab: 'Screen CVs',
      title: 'Screen candidates',
      start: 'Analyse CV',
      jobLabel: 'Job you are hiring for',
      jobHint: '(recommended)',
      jobPlaceholder: 'Paste the job posting so every candidate is scored against it…',
      paste: "Paste the candidate's CV text…",
      history: 'Recent candidates',
      historyEmpty: 'Candidates you analyse will appear here.',
    }
  : {
      tab: TECHNICAL ? 'Analyses' : 'My CV',
      title: TECHNICAL ? 'New analysis' : 'Check your CV',
      start: TECHNICAL ? 'Analyse CV' : 'Analyse my CV',
      jobLabel: TECHNICAL ? 'Job description' : 'Job you are applying for',
      jobHint: '(optional)',
      jobPlaceholder: TECHNICAL
        ? 'Paste a job posting to score the CV against it…'
        : 'Paste the job posting to see how well your CV matches it…',
      paste: 'Paste the text of your CV…',
      history: TECHNICAL ? 'Recent analyses' : 'My reports',
      historyEmpty: TECHNICAL ? 'Analyses will appear here.' : 'Your reports will appear here.',
    };

let SECTIONS = sectionsFor(ROLE);

const $ = (sel) => document.querySelector(sel);

const state = {
  meta: null,
  history: [],
  current: null,
  events: [],
  /** Partial JSON text per section while it streams. */
  drafts: {},
  /** Characters written per section, counted by the server. */
  chars: {},
  /** Usual length of each section, to turn `chars` into a percentage. */
  usual: {},
  timings: {},
  /** CVs that finish before this one starts. */
  ahead: 0,
  mode: 'file',
  /** Chosen CV files (only ever one for job seekers). */
  files: [],
  /** Sections this account can pick, set from /auth/me. */
  available: SECTIONS,
  selected: new Set(),
  confirmDelete: null,
  /** Report rows the user opened (true) or closed (false). */
  opened: new Map(),
  /** true / false once /readyz and /v1/meta have answered. */
  apiOk: null,
};

let closeStream = null;
let ticker = null;

let frame = 0;
// A redraw replaces every button in the report. One that happens between pressing and releasing
// the mouse would lose the click, so redraws wait until the button is released.
let pressing = false;

function watchPresses() {
  $('#content').addEventListener('pointerdown', () => (pressing = true));
  for (const type of ['pointerup', 'pointercancel']) {
    window.addEventListener(type, () => {
      if (!pressing) return;
      setTimeout(() => {
        pressing = false;
        scheduleRender();
      });
    });
  }
}

function scheduleRender() {
  if (pressing) return;
  if (!frame) frame = requestAnimationFrame(() => {
    frame = 0;
    if (!pressing) renderContent();
  });
}

function renderContent() {
  const host = $('#content');
  const a = state.current;
  updateStart();
  if (!a) {
    host.innerHTML = renderEmpty(HR);
    return;
  }
  // The page is redrawn on every streamed token. This keeps CSS animations (dots, cursor,
  // shimmer) running smoothly instead of restarting on each redraw.
  host.style.setProperty('--phase', `-${Date.now() % 2000}ms`);
  const open = new Set([...host.querySelectorAll('details[open][data-key]')].map((d) => d.dataset.key));
  // Remember which button had keyboard focus so the redraw does not lose it.
  const active = host.contains(document.activeElement) ? document.activeElement : null;
  const focusAttr = active && [...active.attributes].find((at) => at.name.startsWith('data-'));
  host.innerHTML = renderAnalysis(a, {
    events: state.events,
    drafts: state.drafts,
    chars: state.chars,
    usual: state.usual,
    timings: state.timings,
    ahead: state.ahead,
    elapsedMs: elapsed(a),
    opened: state.opened,
    sections: SECTIONS,
    hr: HR,
    technical: TECHNICAL,
  });
  for (const d of host.querySelectorAll('details[data-key]')) {
    if (open.has(d.dataset.key)) d.open = true;
  }
  // The section being written shows its newest lines, in a box that does not grow.
  for (const body of host.querySelectorAll('.card--writing .card__body')) body.scrollTop = body.scrollHeight;
  if (focusAttr) host.querySelector(`[${focusAttr.name}="${CSS.escape(focusAttr.value)}"]`)?.focus();
}

function elapsed(a) {
  const start = new Date(a.started_at ?? a.created_at).getTime();
  const end = a.finished_at ? new Date(a.finished_at).getTime() : Date.now();
  return Math.max(0, end - start);
}

const HISTORY_STATUS = {
  completed: ['done', 'Done'],
  partial: ['medium', 'Partial'],
  failed: ['failed', 'Failed'],
  running: ['writing', 'Running'],
  pending: ['queued', 'Queued'],
};

function renderHistory() {
  const host = $('#history');
  $('#history-empty').hidden = state.history.length > 0;
  host.innerHTML = each(state.history, (a) => {
    const [tone, label] = HISTORY_STATUS[a.status] ?? ['queued', a.status];
    return `<li class="history__item ${a.id === state.current?.id ? 'is-active' : ''}">
      <button type="button" class="history__open" data-open="${esc(a.id)}"
        ${a.id === state.current?.id ? 'aria-current="true"' : ''}>
        <span class="history__name">${esc((HR && a.file_name) || a.profile?.headline || (HR ? 'Candidate' : 'CV report'))}</span>
        <span class="history__meta">${esc(fmtDate(a.created_at))} · ${a.progress.total} sections</span>
        <span class="badge badge--${tone}">${esc(label)}</span>
      </button>
      ${
        state.confirmDelete === a.id
          ? `<button type="button" class="btn btn--danger btn--sm" data-delete="${esc(a.id)}">Delete</button>`
          : `<button type="button" class="icon-btn" data-ask-delete="${esc(a.id)}" aria-label="Delete this analysis">${icon('trash')}</button>`
      }
    </li>`;
  });
}

// Header: who is signed in, and a green "Connected" or red "Offline" pill.
function renderHeader(ok) {
  if (ok !== undefined) state.apiOk = ok;
  const user = getUser();
  $('#user-name').textContent = user ? `${user.first_name} ${user.last_name}` : '';
  $('#role-tag').textContent = ROLE_LABELS[ROLE] ?? ROLE;
  $('#role-tag').hidden = false;
  const pill = $('#status-pill');
  let tone = 'neutral';
  let text = 'Checking…';
  if (state.apiOk === false) [tone, text] = ['bad', 'Offline'];
  else if (state.meta) [tone, text] = ['good', 'Connected'];
  pill.className = `key-pill key-pill--${tone}`;
  pill.innerHTML = `<span class="key-pill__dot"></span>${text}`;
  pill.title = state.meta ? `${state.meta.provider} · ${state.meta.model}` : '';
}

function fileSize(bytes) {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function renderDrop() {
  const files = state.files;
  const isFile = state.mode === 'file';
  const limit = `${state.meta?.max_upload_mb ?? 10} MB each`;
  $('#drop-title').textContent = RECRUITER ? 'Drop CVs here or click to browse' : 'Drop your CV here or click to browse';
  $('#drop-sub').textContent = RECRUITER
    ? `Up to ${MAX_FILES} CVs · PDF, DOC, DOCX or TXT · ${limit}`
    : `PDF, DOC, DOCX or TXT · up to ${state.meta?.max_upload_mb ?? 10} MB`;
  $('#drop').hidden = !isFile || files.length >= MAX_FILES;
  const list = $('#file-chip');
  list.hidden = !isFile || files.length === 0;
  list.innerHTML = each(
    files,
    (f, i) => `<li class="file">
      <span class="file__icon">${icon('file')}<span>${esc((f.name.split('.').pop() || 'file').slice(0, 4))}</span></span>
      <span class="file__info"><strong>${esc(f.name)}</strong><span class="muted small">${fileSize(f.size)}</span></span>
      <button type="button" class="icon-btn" data-remove="${i}" aria-label="Remove ${esc(f.name)}">${icon('x')}</button>
    </li>`,
  );
  updateStart();
}

function renderMode() {
  for (const tab of document.querySelectorAll('[data-mode]')) {
    tab.setAttribute('aria-selected', String(tab.dataset.mode === state.mode));
  }
  $('#cv-text').hidden = state.mode !== 'text';
  renderDrop();
}

function renderSectionChecks() {
  $('#section-checks').innerHTML = each(
    state.available,
    (s) => `<label class="pick" title="${esc(s.desc)}">
      <input type="checkbox" data-section="${s.key}" ${state.selected.has(s.key) ? 'checked' : ''} />
      <span class="pick__icon">${icon(s.icon)}</span>
      <span class="pick__text">${esc(s.label)}</span>
    </label>`,
  );
  renderSectionCount();
}

function renderSectionCount() {
  $('#section-count').textContent = `· ${state.selected.size} of ${state.available.length}`;
  $('#job-field').hidden = !state.selected.has('ats_score');
  updateStart();
}

// The start button is only enabled when there is a CV and at least one section,
// and shows a spinner while an analysis is running.
let starting = ''; // button text while analyses are being started, '' when idle
function updateStart() {
  const button = $('#start');
  const running = !!state.current && !TERMINAL.has(state.current.status);
  const n = state.files.length;
  const hasCv = state.mode === 'file' ? n > 0 : !!$('#cv-text').value.trim();
  const label = state.mode === 'file' && n > 1 ? `Analyse ${n} CVs` : TEXT.start;
  setLoading(button, !!starting || running, starting || (running ? 'Analysing…' : label));
  button.disabled = !!starting || running || !hasCv || state.selected.size === 0;
}

function setFormError(message) {
  const el = $('#form-error');
  el.hidden = !message;
  el.textContent = message ?? '';
}

let toastTimer = null;
function toast(message) {
  const el = $('#toast');
  el.textContent = message;
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (el.hidden = true), 3500);
}

function describe(err) {
  return err instanceof Error ? err.message : String(err);
}

async function boot() {
  document.querySelectorAll('[data-logo]').forEach(renderLogo);
  setupThemeToggle($('#theme-toggle'));
  setupPanels({ role: ROLE, toast, onShowAnalyses: () => void loadHistory(), onOpenAnalysis });
  applyText();
  renderSectionChecks();
  renderMode();
  renderContent();
  renderHeader(null);
  const ok = await api.ready();
  renderHeader(ok);
  try {
    const me = await api.me();
    if (me.user) updateUser(me.user);
    if (me.role !== ROLE) return location.reload();
    SECTIONS = sectionsFor(ROLE, me.sections);
    state.available = SECTIONS.filter((s) => me.sections.includes(s.key));
    state.selected = new Set(me.default_sections);
    renderSectionChecks();
    renderHeader();
  } catch {
    state.selected = new Set(state.available.map((s) => s.key));
    renderSectionChecks();
  }
  await loadMeta();
  await loadHistory();
  // Coming back to the page while a CV is being analysed: show it again.
  const running = state.history.find((a) => !TERMINAL.has(a.status));
  if (running && !state.current) await open(running.id);
}

async function onOpenAnalysis(id) {
  await open(id);
  showReport();
}

function applyText() {
  $('#main-tab').textContent = TEXT.tab;
  $('#new-title').textContent = TEXT.title;
  $('#job-label').textContent = TEXT.jobLabel;
  $('#job-hint').textContent = TEXT.jobHint;
  $('#job-description').placeholder = TEXT.jobPlaceholder;
  $('#cv-text').placeholder = TEXT.paste;
  $('#history-title').textContent = TEXT.history;
  $('#history-empty').textContent = TEXT.historyEmpty;
}

async function loadMeta() {
  try {
    state.meta = await api.meta();
    renderHeader(true);
    renderDrop();
  } catch (err) {
    state.meta = null;
    renderHeader(false);
    describe(err);
  }
}

async function loadHistory() {
  try {
    state.history = (await api.list()).items;
    renderHistory();
  } catch (err) {
    describe(err);
  }
}

async function start() {
  const sections = SECTIONS.map((s) => s.key).filter((k) => state.selected.has(k));
  const text = $('#cv-text').value.trim();
  if (sections.length === 0) return setFormError('Pick at least one section.');
  if (state.mode === 'file' && !state.files.length) return setFormError('Choose a CV file first.');
  if (state.mode === 'text' && !text) return setFormError('Paste the CV text first.');

  const options = { sections, output_language: $('#language').value };
  const job = $('#job-description').value.trim();
  if (job && sections.includes('ats_score')) options.job_description = job;
  if (state.mode === 'file' && state.files.length > 1) return startBatch(options);
  await launch(() =>
    state.mode === 'file' ? api.analyzeFile(state.files[0], options) : api.analyzeText(text, options),
  );
}

// Recruiters: one analysis per CV, started one after another. The first one opens live;
// the others appear in "Recent analyses", where each candidate can be opened.
async function startBatch(options) {
  setFormError(null);
  const ids = [];
  const problems = [];
  for (const [i, file] of state.files.entries()) {
    starting = `Starting ${i + 1} of ${state.files.length}…`;
    updateStart();
    try {
      ids.push((await api.analyzeFile(file, options)).analysis_id);
    } catch (err) {
      problems.push(`${file.name}: ${describe(err)}`);
    }
  }
  starting = '';
  if (problems.length) setFormError(`Some CVs could not be started. ${problems.join(' ')}`);
  if (ids.length) {
    toast(`${ids.length} CVs started. Open each one from ${TEXT.history}.`);
    state.opened.clear();
    await open(ids[0]);
    showReport();
    await loadHistory();
  }
  updateStart();
}

// The form is taller than the screen: bring the top of the report into view.
function showReport() {
  const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
  $('#content').scrollIntoView({ behavior: calm ? 'auto' : 'smooth', block: 'start' });
}

// Starts an analysis and opens it live. Used by "Analyse my CV" and by "Retry".
async function launch(request) {
  setFormError(null);
  starting = 'Starting…';
  updateStart();
  try {
    const accepted = await request();
    if (accepted.reused) toast('This CV was already analysed with the same settings, so the saved result is shown.');
    state.opened.clear();
    state.current = await api.get(accepted.analysis_id);
    watch(accepted.analysis_id);
    showReport();
    await loadHistory();
  } catch (err) {
    setFormError(describe(err));
  } finally {
    starting = '';
    updateStart();
  }
}

// "Retry" on a failed section: re-run only that section on the CV the server already has.
function retry(key) {
  const a = state.current;
  const options = { sections: [key], output_language: a.output_language };
  if (a.job_description) options.job_description = a.job_description;
  void launch(() => api.reanalyze(a.cv_id, options));
}

// "Copy" on a card, or "Copy all": copies the readable text of the cards.
async function copyCards(cards) {
  // A closed section has no visible text to read, so open them all for a moment.
  const closed = cards.filter((c) => !c.classList.contains('is-open'));
  closed.forEach((c) => c.classList.add('is-open'));
  const text = cards
    .map((c) => `${c.querySelector('.card__title').textContent}\n\n${c.querySelector('.card__body').innerText.trim()}`)
    .join('\n\n\n');
  closed.forEach((c) => c.classList.remove('is-open'));
  try {
    await navigator.clipboard.writeText(text);
    toast(cards.length > 1 ? 'Report copied to the clipboard' : 'Section copied to the clipboard');
  } catch {
    toast('Copy failed. Your browser blocked clipboard access.');
  }
}

async function open(id) {
  state.confirmDelete = null;
  const shown = state.current?.id;
  try {
    const row = await api.get(id);
    state.current = row;
    if (TERMINAL.has(row.status)) {
      stopStream();
      resetLive();
      if (row.id !== shown) state.opened = new Map([[row.requested_sections[0], true]]);
    } else {
      if (row.id !== shown) state.opened.clear();
      watch(id);
    }
    renderHistory();
    renderContent();
  } catch (err) {
    setFormError(describe(err));
  }
}

async function cancel(id) {
  try {
    const row = await api.cancel(id);
    if (state.current?.id === id) {
      stopStream();
      state.current = row;
      renderContent();
    }
    await loadHistory();
  } catch (err) {
    setFormError(describe(err));
  }
}

async function remove(id) {
  state.confirmDelete = null;
  try {
    await api.delete(id);
    if (state.current?.id === id) {
      stopStream();
      state.current = null;
      renderContent();
    }
    await loadHistory();
  } catch (err) {
    setFormError(describe(err));
  }
}

function resetLive() {
  state.events = [];
  state.drafts = {};
  state.chars = {};
  state.timings = {};
  state.ahead = 0;
}

function watch(id) {
  stopStream();
  resetLive();
  state.usual = usualLengths(state.history, state.current.output_language);
  ticker = setInterval(scheduleRender, 1000);
  connect(id);
  scheduleRender();
}

function connect(id) {
  closeStream = api.stream(
    id,
    (evt) => void onEvent(id, evt),
    async (err) => {
      if (state.current?.id !== id || !closeStream) return;
      log(err ? `stream error: ${err.message ?? err}` : 'stream closed by server');
      try {
        await refresh(id);
      } catch {
        /* keep what we have */
      }
      if (state.current?.id === id && !TERMINAL.has(state.current.status) && closeStream) {
        setTimeout(() => closeStream && state.current?.id === id && connect(id), 1500);
      } else {
        stopStream();
      }
    },
  );
}

function stopStream() {
  closeStream?.();
  closeStream = null;
  if (ticker) clearInterval(ticker);
  ticker = null;
}

function log(line) {
  state.events.push(`${new Date().toLocaleTimeString()}  ${line}`);
  scheduleRender();
}

function patch(partial) {
  const a = state.current;
  if (!a) return;
  Object.assign(a, partial);
  a.progress = {
    completed: a.sections_completed.length,
    failed: Object.keys(a.sections_failed).length,
    total: a.requested_sections.length,
  };
  scheduleRender();
}

function markStart(key, worker) {
  if (!(key in state.timings)) state.timings[key] = { worker, startedAt: Date.now(), endedAt: null };
}

function markEnd(key, failed = false) {
  const t = state.timings[key];
  if (t && !t.endedAt) Object.assign(t, { endedAt: Date.now(), failed });
}

async function refresh(id) {
  const row = await api.get(id);
  if (state.current?.id === id) {
    state.current = row;
    scheduleRender();
  }
}

async function onEvent(id, evt) {
  if (state.current?.id !== id) return;
  const a = state.current;
  if (evt.type === 'section_delta' || evt.type === 'profile_delta') {
    const key = evt.type === 'profile_delta' ? 'profile' : evt.section;
    if (!key) return;
    if (!state.timings[key]) {
      const idx = ALL_SECTIONS.findIndex((s) => s.key === key);
      markStart(key, idx >= 0 ? idx + 1 : null);
    }
    const d = evt.data ?? {};
    state.chars[key] = d.chars ?? 0;
    state.drafts[key] = (d.reset ? '' : (state.drafts[key] ?? '')) + (d.delta ?? '');
    scheduleRender();
    return;
  }
  const worker = evt.data?.worker;
  log((evt.section ? `${evt.type} ${evt.section}` : evt.type) + (worker ? ` (worker ${worker})` : ''));
  switch (evt.type) {
    case 'profile_started':
      markStart('profile', null);
      return;
    case 'section_started':
      if (evt.section) markStart(evt.section, typeof worker === 'number' ? worker : null);
      return;
    case 'snapshot': {
      const d = evt.data ?? {};
      state.ahead = d.ahead ?? 0;
      patch({
        status: d.status ?? a.status,
        sections_completed: d.sections_completed ?? a.sections_completed,
        sections_failed: d.sections_failed ?? a.sections_failed,
      });
      return;
    }
    case 'queued':
      state.ahead = evt.data?.ahead ?? 0;
      scheduleRender();
      return;
    case 'started':
      state.ahead = 0;
      patch({ status: 'running', started_at: a.started_at ?? new Date().toISOString() });
      return;
    case 'profile_ready':
      markEnd('profile');
      delete state.drafts.profile;
      await refresh(id);
      return;
    case 'section_completed':
      if (evt.section) {
        markEnd(evt.section);
        delete state.drafts[evt.section];
        patch({
          result: { ...a.result, [evt.section]: evt.data?.payload ?? {} },
          sections_completed: [...new Set([...a.sections_completed, evt.section])],
        });
      }
      return;
    case 'section_failed':
      if (evt.section) {
        markEnd(evt.section, true);
        delete state.drafts[evt.section];
        patch({ sections_failed: { ...a.sections_failed, [evt.section]: evt.data?.code ?? 'error' } });
      }
      return;
    case 'completed':
    case 'partial':
    case 'failed':
      stopStream();
      state.drafts = {};
      await refresh(id);
      await loadHistory();
      return;
  }
}

function wire() {
  for (const tab of document.querySelectorAll('[data-mode]')) {
    tab.addEventListener('click', () => {
      state.mode = tab.dataset.mode;
      renderMode();
    });
  }

  // File picking: click, or drag and drop with a highlighted drop zone.
  const drop = $('#drop');
  // Job seekers: a new file replaces the old one. Recruiters: files are added (no duplicates, max 10).
  const pickFiles = (list) => {
    const picked = [...list];
    if (!picked.length) return;
    if (!RECRUITER) state.files = picked.slice(0, 1);
    else {
      const known = new Set(state.files.map((f) => f.name + f.size));
      const added = picked.filter((f) => !known.has(f.name + f.size));
      const all = [...state.files, ...added];
      if (all.length > MAX_FILES) toast(`You can analyse up to ${MAX_FILES} CVs at a time.`);
      state.files = all.slice(0, MAX_FILES);
    }
    setFormError(null);
    renderDrop();
  };
  $('#file-input').multiple = RECRUITER;
  $('#file-input').addEventListener('change', (e) => {
    pickFiles(e.target.files ?? []);
    e.target.value = ''; // so the same file can be chosen again after removing it
  });
  drop.addEventListener('dragover', (e) => {
    e.preventDefault();
    drop.classList.add('is-over');
  });
  drop.addEventListener('dragleave', () => drop.classList.remove('is-over'));
  drop.addEventListener('drop', (e) => {
    e.preventDefault();
    drop.classList.remove('is-over');
    pickFiles(e.dataTransfer?.files ?? []);
  });
  $('#file-chip').addEventListener('click', (e) => {
    const btn = e.target.closest('[data-remove]');
    if (!btn) return;
    state.files.splice(Number(btn.dataset.remove), 1);
    renderDrop();
  });
  $('#cv-text').addEventListener('input', updateStart);

  $('#section-checks').addEventListener('change', (e) => {
    const key = e.target.dataset.section;
    if (!key) return;
    if (e.target.checked) state.selected.add(key);
    else state.selected.delete(key);
    renderSectionCount();
  });
  $('#select-all').addEventListener('click', () => {
    state.selected = new Set(state.available.map((s) => s.key));
    renderSectionChecks();
  });
  $('#select-none').addEventListener('click', () => {
    state.selected = new Set();
    renderSectionChecks();
  });

  $('#start').addEventListener('click', () => void start());
  $('#refresh').addEventListener('click', () => void loadHistory());

  $('#history').addEventListener('click', (e) => {
    const btn = e.target.closest('button');
    if (!btn) return;
    if (btn.dataset.open) void open(btn.dataset.open);
    else if (btn.dataset.delete) void remove(btn.dataset.delete);
    else if (btn.dataset.askDelete) {
      state.confirmDelete = btn.dataset.askDelete;
      renderHistory();
    }
  });

  // Buttons inside the results: stop, retry, copy, open or close, copy all, PDF.
  // A click anywhere on a row's header opens or closes it.
  $('#content').addEventListener('click', (e) => {
    const btn = e.target.closest('button') ?? e.target.closest('.card__head')?.querySelector('[data-toggle]');
    if (!btn) return;
    const d = btn.dataset;
    if (d.cancel) void cancel(d.cancel);
    else if (d.retry) retry(d.retry);
    else if (d.copy) void copyCards([btn.closest('.card')]);
    else if (d.copyAll !== undefined) void copyCards([...document.querySelectorAll('#content .card--done')]);
    else if (d.print !== undefined) window.print();
    else if (d.export) void api.download(`/analyses/${d.export}/export?format=${d.format}`).catch((err) => toast(describe(err)));
    else if (d.toggle) {
      state.opened.set(d.toggle, !btn.closest('.card').classList.contains('is-open'));
      renderContent();
    } else if (d.toggleAll) {
      for (const card of document.querySelectorAll('#content .card--done')) {
        state.opened.set(card.dataset.section, d.toggleAll === 'open');
      }
      renderContent();
    }
  });

  $('#sign-out').addEventListener('click', async (e) => {
    e.preventDefault();
    await logout();
    location.replace('login.html');
  });
}

wire();
watchPresses();
void boot();
