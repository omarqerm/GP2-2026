/**
 * Page controller: owns all state (form, history, the open analysis, live events, per-section
 * drafts of streamed JSON, worker timings) and re-renders the parts that depend on it.
 */
import { ApiError, TERMINAL, api, getKey, setKey } from './api.js';
import { each, esc, fmtDate, fmtNumber } from './html.js';
import { SECTIONS } from './sections.js';
import { renderAnalysis } from './view.js';

const $ = (sel) => document.querySelector(sel);

const state = {
  meta: null,
  history: [],
  current: null,
  events: [],
  /** Raw JSON text streamed so far per section (and 'profile'), dropped once each one completes. */
  drafts: {},
  /** When each worker started and finished (client clock), keyed by section or 'profile'. */
  timings: {},
  mode: 'file',
  file: null,
  selected: new Set(SECTIONS.map((s) => s.key)),
  confirmDelete: null,
};

let closeStream = null;
let ticker = null;

// ---------------------------------------------------------------------------- rendering
let frame = 0;
/** Coalesces renders to one per animation frame (deltas can arrive many times a second). */
function scheduleRender() {
  if (!frame) frame = requestAnimationFrame(() => ((frame = 0), renderContent()));
}

function renderContent() {
  const host = $('#content');
  const a = state.current;
  if (!a) {
    host.innerHTML = `<div class="card empty">
      <h2>Nothing open</h2>
      <p>Start a new analysis on the left or pick a recent one. A full run takes about a minute;
      eight workers write the eight sections at the same time, token by token.</p>
    </div>`;
    return;
  }
  // keep <details> the user opened open across re-renders
  const open = new Set([...host.querySelectorAll('details[open][data-key]')].map((d) => d.dataset.key));
  host.innerHTML = renderAnalysis(a, {
    events: state.events,
    drafts: state.drafts,
    timings: state.timings,
    elapsedMs: elapsed(a),
  });
  for (const d of host.querySelectorAll('details[data-key]')) {
    if (open.has(d.dataset.key)) d.open = true;
  }
}

function elapsed(a) {
  const start = new Date(a.started_at ?? a.created_at).getTime();
  const end = a.finished_at ? new Date(a.finished_at).getTime() : Date.now();
  return Math.max(0, end - start);
}

function renderHistory() {
  const host = $('#history');
  $('#history-empty').hidden = state.history.length > 0;
  host.innerHTML = each(
    state.history,
    (a) => `<li class="${a.id === state.current?.id ? 'active' : ''}">
      <button type="button" class="row" data-open="${esc(a.id)}">
        <span class="status" data-status="${esc(a.status)}">${esc(a.status)}</span>
        <span class="title">${esc(a.profile?.headline || `Analysis ${a.id.slice(0, 8)}`)}</span>
        <span class="when">${esc(fmtDate(a.created_at))} · ${a.progress.completed}/${a.progress.total} sections</span>
      </button>
      ${
        state.confirmDelete === a.id
          ? `<button type="button" class="danger" data-delete="${esc(a.id)}">Confirm delete</button>`
          : `<button type="button" class="link" data-ask-delete="${esc(a.id)}">delete</button>`
      }
    </li>`,
  );
}

function renderHeader(ok) {
  const dot = $('#api-dot');
  dot.className = `dot ${ok === true ? 'ok' : ok === false ? 'bad' : ''}`;
  dot.title = ok === true ? 'API ready' : ok === false ? 'API unreachable' : 'Checking API…';
  const pill = $('#model-pill');
  pill.hidden = !state.meta;
  if (state.meta) pill.textContent = `${state.meta.provider} · ${state.meta.model}`;
}

function renderDrop() {
  const f = state.file;
  $('#drop-title').textContent = f ? f.name : 'Drop a CV here or click to choose';
  $('#drop-sub').textContent = f
    ? `${fmtNumber(f.size)} bytes · click to change`
    : `PDF, DOCX, TXT or Markdown · up to ${state.meta?.max_upload_mb ?? 10} MB`;
  $('#drop').classList.toggle('has', !!f);
}

function renderMode() {
  for (const tab of document.querySelectorAll('[data-mode]')) {
    const on = tab.dataset.mode === state.mode;
    tab.classList.toggle('active', on);
    tab.setAttribute('aria-selected', String(on));
  }
  $('#drop').hidden = state.mode !== 'file';
  $('#cv-text').hidden = state.mode !== 'text';
}

function renderSectionChecks() {
  $('#section-checks').innerHTML = each(
    SECTIONS,
    (s) => `<label class="check">
      <input type="checkbox" data-section="${s.key}" ${state.selected.has(s.key) ? 'checked' : ''} />
      ${esc(s.label)}
    </label>`,
  );
}

function setFormError(message) {
  const el = $('#form-error');
  el.hidden = !message;
  el.textContent = message ?? '';
}

function describe(err) {
  if (err instanceof ApiError && (err.status === 401 || err.code === 'auth_not_configured')) {
    showKeyDialog();
  }
  return err instanceof Error ? err.message : String(err);
}

// ---------------------------------------------------------------------------- API key dialog
function showKeyDialog() {
  const dialog = $('#key-dialog');
  $('#key-input').value = getKey();
  if (!dialog.open) dialog.showModal();
}

// ---------------------------------------------------------------------------- boot
async function boot() {
  renderSectionChecks();
  renderMode();
  renderDrop();
  renderContent();
  renderHeader(null);
  const ok = await api.ready();
  renderHeader(ok);
  if (!getKey()) {
    showKeyDialog();
    return;
  }
  await loadMeta();
  await loadHistory();
}

async function loadMeta() {
  try {
    state.meta = await api.meta();
    renderHeader(true);
    renderDrop();
  } catch (err) {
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

// ---------------------------------------------------------------------------- form actions
async function start() {
  const sections = SECTIONS.map((s) => s.key).filter((k) => state.selected.has(k));
  const text = $('#cv-text').value.trim();
  if (sections.length === 0) return setFormError('Pick at least one section.');
  if (state.mode === 'file' && !state.file) return setFormError('Choose a CV file first.');
  if (state.mode === 'text' && !text) return setFormError('Paste the CV text first.');

  setFormError(null);
  const button = $('#start');
  button.disabled = true;
  button.textContent = 'Starting…';
  try {
    const options = { sections, output_language: $('#language').value };
    const accepted =
      state.mode === 'file'
        ? await api.analyzeFile(state.file, options)
        : await api.analyzeText(text, options);
    state.current = await api.get(accepted.analysis_id);
    watch(accepted.analysis_id);
    await loadHistory();
  } catch (err) {
    setFormError(describe(err));
  } finally {
    button.disabled = false;
    button.textContent = 'Analyze CV';
  }
}

async function open(id) {
  state.confirmDelete = null;
  try {
    const row = await api.get(id);
    state.current = row;
    if (TERMINAL.has(row.status)) {
      stopStream();
      resetLive();
    } else {
      watch(id);
    }
    renderHistory();
    renderContent();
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

// ---------------------------------------------------------------------------- live progress
function resetLive() {
  state.events = [];
  state.drafts = {};
  state.timings = {};
}

function watch(id) {
  stopStream();
  resetLive();
  ticker = setInterval(scheduleRender, 1000);
  connect(id);
  scheduleRender();
}

/** Opens the stream; if it drops before a terminal event, re-reads the row and reconnects. */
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

/** Applies a partial update to the open analysis and recomputes its progress counters. */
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
      const idx = SECTIONS.findIndex((s) => s.key === key);
      markStart(key, idx >= 0 ? idx + 1 : null);
    }
    const d = evt.data ?? {};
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
      patch({
        status: d.status ?? a.status,
        sections_completed: d.sections_completed ?? a.sections_completed,
        sections_failed: d.sections_failed ?? a.sections_failed,
      });
      return;
    }
    case 'started':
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

// ---------------------------------------------------------------------------- wiring
function wire() {
  for (const tab of document.querySelectorAll('[data-mode]')) {
    tab.addEventListener('click', () => {
      state.mode = tab.dataset.mode;
      renderMode();
    });
  }

  const drop = $('#drop');
  $('#file-input').addEventListener('change', (e) => {
    state.file = e.target.files?.[0] ?? null;
    setFormError(null);
    renderDrop();
  });
  drop.addEventListener('dragover', (e) => e.preventDefault());
  drop.addEventListener('drop', (e) => {
    e.preventDefault();
    const dropped = e.dataTransfer?.files?.[0];
    if (dropped) {
      state.file = dropped;
      setFormError(null);
      renderDrop();
    }
  });

  $('#section-checks').addEventListener('change', (e) => {
    const key = e.target.dataset.section;
    if (!key) return;
    if (e.target.checked) state.selected.add(key);
    else state.selected.delete(key);
  });
  $('#select-all').addEventListener('click', () => {
    state.selected = new Set(SECTIONS.map((s) => s.key));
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

  $('#key-button').addEventListener('click', showKeyDialog);
  $('#key-form').addEventListener('submit', () => {
    // the dialog closes itself (method="dialog"); store the key and reload what needs it
    setKey($('#key-input').value);
    setFormError(null);
    void loadMeta().then(loadHistory);
  });
}

wire();
void boot();
