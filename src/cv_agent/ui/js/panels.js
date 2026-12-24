// The role-specific views next to "Analyses": Candidates (HR), API access (developers), Admin.
import { accountClick, accountSubmit, accountView, isAccountForm, leaveAccount } from './account.js';
import { REPORT_FORM, TOPICS, aboutView, reportStatus, sendReport } from './about.js';
import { api } from './api.js';
import { getUser } from './auth-service.js';
import { icon } from './components.js';
import { each, esc, fmtDate, when } from './html.js';
import { PASSWORD_RULE, passwordIsStrong } from './password.js';

const $ = (sel) => document.querySelector(sel);
const ROLE_LABELS = { job_seeker: 'Job seeker', hr_manager: 'HR manager', integrator: 'Developer', admin: 'Admin' };
const STATUS = { completed: 'done', partial: 'medium', failed: 'failed', running: 'writing', pending: 'queued' };

let ctx = null;
let current = 'analyses';
let newKey = null;

export function setupPanels({ role, toast, onShowAnalyses, onOpenAnalysis }) {
  ctx = { role, toast, onShowAnalyses, onOpenAnalysis };
  for (const tab of document.querySelectorAll('[data-view]')) {
    const roles = tab.dataset.roles?.split(' ');
    tab.hidden = !!roles && !roles.includes(role);
    tab.addEventListener('click', () => void show(tab.dataset.view));
  }
  if (location.hash === '#about') void show('about');
  $('#panel-view').addEventListener('click', (e) => void onClick(e));
  $('#panel-view').addEventListener('submit', (e) => void onSubmit(e));
  $('#panel-view').addEventListener('change', (e) => void onChange(e));
}

async function show(view) {
  current = view;
  if (view !== 'account') leaveAccount();
  for (const tab of document.querySelectorAll('[data-view]')) {
    if (tab.dataset.view === view) tab.setAttribute('aria-current', 'page');
    else tab.removeAttribute('aria-current');
  }
  const analyses = view === 'analyses';
  $('#analyses-view').hidden = !analyses;
  $('#panel-view').hidden = analyses;
  if (analyses) return ctx.onShowAnalyses();
  await render();
}

async function render() {
  const host = $('#panel-view');
  host.innerHTML = `<div class="panel"><p class="muted">Loading…</p></div>`;
  try {
    host.innerHTML = await { candidates, api: apiAccess, admin, account: accountView, about: aboutView }[current]();
  } catch (err) {
    host.innerHTML = `<div class="panel"><p class="form-error">${esc(err.message ?? err)}</p></div>`;
  }
}

// ---------- Candidates (HR managers) ----------

const score = (v) => (v == null ? '<span class="muted">–</span>' : `<strong>${esc(v)}</strong>`);
const jod = (v) => (v == null ? '<span class="muted">–</span>' : `${Number(v).toLocaleString('en-US')}`);

async function candidates() {
  const { items } = await api.listAll(100);
  const match = (a) => a.result?.ats_score?.overall_score ?? -1;
  items.sort((a, b) => match(b) - match(a));
  return `
  <section class="panel">
    <div class="panel__head">
      <div>
        <h1 class="panel__title">Candidates</h1>
        <p class="muted small">Everyone you screened, best job match first. Click a file name to open the report.</p>
      </div>
      <div class="actions">
        <button type="button" class="btn btn--secondary btn--sm" data-bulk="json">${icon('download')} JSON</button>
        <button type="button" class="btn btn--primary btn--sm" data-bulk="csv">${icon('download')} Export CSV (Excel)</button>
      </div>
    </div>
    ${
      items.length
        ? `<div class="table-wrap"><table class="data">
      <thead><tr>
        <th>Candidate</th><th>Seniority</th><th>Years</th><th>Job match</th><th>Matched against</th>
        <th>Expects (JOD/mo)</th><th>Status</th><th>Date</th><th></th>
      </tr></thead>
      <tbody>${each(items, (a) => {
        const r = a.result ?? {};
        return `<tr>
          <td><button type="button" class="link-btn" data-report="${esc(a.id)}" dir="auto">${esc(a.file_name || 'Pasted CV')}</button>
            <br /><span class="small muted" dir="auto">${esc(a.profile?.headline ?? '')}</span></td>
          <td>${esc(a.profile?.seniority ?? '')}</td>
          <td>${esc(a.profile?.total_years_experience ?? '')}</td>
          <td>${score(r.ats_score?.overall_score)}</td>
          <td class="small">${esc(r.ats_score?.target_role ?? '')}</td>
          <td>${jod(r.salary_estimate?.monthly_gross_typical)}</td>
          <td><span class="badge badge--${STATUS[a.status] ?? 'queued'}">${esc(a.status)}</span></td>
          <td class="small muted">${esc(fmtDate(a.created_at))}</td>
          <td><button type="button" class="icon-btn" data-one="${esc(a.id)}" aria-label="Download this analysis">${icon('download')}</button></td>
        </tr>`;
      })}</tbody>
    </table></div>`
        : '<p class="muted">No candidates yet. Their reports will be listed here once you add CVs.</p>'
    }
  </section>`;
}

// ---------- API access (developers) ----------

async function apiAccess() {
  const keys = await api.apiKeys();
  const origin = location.origin;
  return `
  <section class="panel">
    <h1 class="panel__title">API access</h1>
    <p class="muted small">Connect CV analysis to your own system. Send a key in the <code>X-API-Key</code> header.
      Keys work until you revoke them. The full reference is in the <a class="link" href="/docs" target="_blank" rel="noopener">interactive API docs</a>.</p>
    ${when(
      newKey,
      () => `<div class="banner banner--info new-key">
        <span>Copy this key now. It will not be shown again.</span>
        <code id="new-key">${esc(newKey)}</code>
        <button type="button" class="btn btn--secondary btn--sm" data-copy-key>${icon('copy')} Copy</button>
      </div>`,
    )}
    <form class="inline-form" id="key-create">
      <input class="input" name="name" maxlength="80" placeholder="Key name, e.g. ATS sync" required />
      <button class="btn btn--primary" type="submit">Create key</button>
    </form>
    ${
      keys.length
        ? `<div class="table-wrap"><table class="data">
      <thead><tr><th>Name</th><th>Key</th><th>Created</th><th>Last used</th><th></th></tr></thead>
      <tbody>${each(
        keys,
        (k) => `<tr>
          <td><strong>${esc(k.name)}</strong></td>
          <td><code>${esc(k.prefix)}…</code></td>
          <td class="small">${esc(fmtDate(k.created_at))}</td>
          <td class="small">${k.last_used_at ? esc(fmtDate(k.last_used_at)) : '<span class="muted">never</span>'}</td>
          <td><button type="button" class="btn btn--danger btn--sm" data-revoke="${esc(k.id)}">Revoke</button></td>
        </tr>`,
      )}</tbody>
    </table></div>`
        : '<p class="muted small">No keys yet.</p>'
    }
    <h2 class="panel__subtitle">Try it</h2>
    <pre class="code">curl -X POST ${esc(origin)}/v1/analyses \\
  -H "X-API-Key: YOUR_KEY" \\
  -F "file=@cv.pdf" -F "sections=ats_score,salary_estimate"

curl ${esc(origin)}/v1/analyses/ANALYSIS_ID -H "X-API-Key: YOUR_KEY"</pre>
  </section>`;
}

// ---------- Admin ----------

const ok = (good, yes = 'OK', no = 'Problem') =>
  `<span class="badge badge--${good ? 'done' : 'failed'}">${good ? yes : no}</span>`;
const ms = (v) => (v == null ? '–' : `${Math.round(v).toLocaleString('en-US')} ms`);
const secs = (v) => (v == null ? '–' : v >= 1000 ? `${(v / 1000).toFixed(1)} s` : `${Math.round(v)} ms`);

async function admin() {
  const self = getUser()?.id;
  const [system, metrics, users, problems] = await Promise.all([
    api.system(),
    api.metrics(7),
    api.users(),
    api.allProblemReports(),
  ]);
  const o = system.ollama;
  const a = metrics.analyses;
  return `
  <div class="admin-grid">
    <section class="panel">
      <div class="panel__head"><h1 class="panel__title">System health</h1>
        <button type="button" class="icon-btn" data-reload aria-label="Refresh">${icon('retry')}</button></div>
      <dl class="facts">
        <dt>Database</dt><dd>${ok(system.database.ok)} <span class="muted small">${ms(system.database.response_ms)}</span></dd>
        <dt>Ollama server</dt><dd>${ok(o.reachable, 'Reachable', 'Down')} <span class="muted small">${esc(o.base_url)} · ${o.version ? `v${esc(o.version)} · ` : ''}${ms(o.response_ms)}</span></dd>
        <dt>Model ${esc(o.model)}</dt><dd>${ok(o.model_pulled, 'Downloaded', 'Not pulled')} ${o.model_loaded ? ok(true, 'Loaded in memory') : when(o.reachable, '<span class="muted small">not in memory yet (loads on the next analysis)</span>')}</dd>
        <dt>Active provider</dt><dd>${esc(system.provider)} · ${esc(system.model)}</dd>
        <dt>Running analyses</dt><dd>${esc(system.jobs.running)}</dd>
        <dt>Temporary uploads</dt><dd>${esc(system.uploads_waiting_for_deletion)} <span class="muted small">(should be 0)</span></dd>
        <dt>Uptime</dt><dd>${esc(Math.round(system.uptime_s / 60))} min · version ${esc(system.version)}</dd>
      </dl>
      ${when(o.error, () => `<p class="form-error small">${esc(o.error)}</p>`)}
    </section>

    <section class="panel">
      <h2 class="panel__title">Analyses, last ${esc(metrics.window_days)} days</h2>
      <div class="stats">
        ${each(Object.entries(a.by_status), ([k, v]) => `<div><strong>${esc(v)}</strong><span>${esc(k)}</span></div>`) || '<p class="muted small">No analyses yet.</p>'}
      </div>
      <dl class="facts">
        <dt>Average time</dt><dd>${secs(a.duration.avg_ms)}</dd>
        <dt>Median / 95th percentile</dt><dd>${secs(a.duration.p50_ms)} / ${secs(a.duration.p95_ms)}</dd>
        <dt>Slowest</dt><dd>${secs(a.duration.max_ms)}</dd>
      </dl>
      ${when(
        a.per_step.length,
        () => `<h3 class="panel__subtitle">Average time per step</h3>
        <table class="data compact"><tbody>${each(a.per_step, (s) => `<tr><td>${esc(s.step)}</td><td>${secs(s.avg_ms)}</td><td class="muted small">p95 ${secs(s.p95_ms)}</td></tr>`)}</tbody></table>`,
      )}
    </section>

    <section class="panel wide">
      <h2 class="panel__title">Problem reports <span class="muted small">(${problems.filter((r) => !r.resolved_at).length} open)</span></h2>
      ${
        problems.length
          ? `<div class="table-wrap"><table class="data">
        <thead><tr><th>From</th><th>About</th><th>Message</th><th>Date</th><th>Status</th><th></th></tr></thead>
        <tbody>${each(
          problems,
          (r) => `<tr>
            <td><strong>${esc(r.user.first_name)} ${esc(r.user.last_name)}</strong><br /><a class="link small" href="mailto:${esc(r.user.email)}">${esc(r.user.email)}</a></td>
            <td class="small">${esc(TOPICS[r.topic] ?? r.topic)}</td>
            <td class="problem__text" dir="auto">${esc(r.message)}</td>
            <td class="small muted">${esc(fmtDate(r.created_at))}</td>
            <td>${reportStatus(r)}</td>
            <td><button type="button" class="btn btn--secondary btn--sm" data-resolve="${esc(r.id)}" data-resolved="${!!r.resolved_at}">${r.resolved_at ? 'Open again' : 'Mark resolved'}</button></td>
          </tr>`,
        )}</tbody>
      </table></div>`
          : '<p class="muted small">Nothing reported yet. Reports from the About us page appear here.</p>'
      }
    </section>

    <section class="panel wide">
      <h2 class="panel__title">Request latency <span class="muted small">(since the server started)</span></h2>
      <div class="table-wrap"><table class="data">
        <thead><tr><th>Request</th><th>Count</th><th>Errors</th><th>Average</th><th>Median</th><th>95th pct</th><th>Slowest</th></tr></thead>
        <tbody>${each(
          metrics.requests.by_route,
          (r) => `<tr><td><code>${esc(r.method)} ${esc(r.route)}</code></td><td>${esc(r.count)}</td>
            <td>${r.errors ? `<span class="badge badge--failed">${esc(r.errors)}</span>` : '0'}</td>
            <td>${ms(r.avg_ms)}</td><td>${ms(r.p50_ms)}</td><td>${ms(r.p95_ms)}</td><td>${ms(r.max_ms)}</td></tr>`,
        )}</tbody>
      </table></div>
    </section>

    <section class="panel wide">
      <h2 class="panel__title">Users</h2>
      <div class="table-wrap"><table class="data">
        <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Company</th><th>Last sign-in</th><th>Status</th><th></th></tr></thead>
        <tbody>${each(
          users,
          (u) => `<tr class="${u.is_active ? '' : 'is-disabled'}">
            <td><strong>${esc(u.first_name)} ${esc(u.last_name)}</strong></td>
            <td>${esc(u.email)}</td>
            <td><select class="input input--sm" data-role-of="${esc(u.id)}" aria-label="Role of ${esc(u.email)}" ${u.id === self ? 'disabled' : ''}>
              ${each(Object.entries(ROLE_LABELS), ([v, l]) => `<option value="${v}" ${v === u.role ? 'selected' : ''}>${l}</option>`)}
            </select></td>
            <td>${esc(u.company_name ?? '')}</td>
            <td class="small">${u.last_login_at ? esc(fmtDate(u.last_login_at)) : '<span class="muted">never</span>'}</td>
            <td>${ok(u.is_active, 'Active', 'Disabled')}</td>
            <td class="actions">${
              u.id === self
                ? '<span class="muted small">you</span>'
                : `<button type="button" class="btn btn--${u.is_active ? 'danger' : 'secondary'} btn--sm" data-toggle-user="${esc(u.id)}" data-active="${u.is_active}">${u.is_active ? 'Disable' : 'Enable'}</button>
              <button type="button" class="btn btn--secondary btn--sm" data-reset-user="${esc(u.id)}">Reset password</button>
              ${when(u.two_factor_enabled, () => `<button type="button" class="btn btn--secondary btn--sm" data-two-factor-off="${esc(u.id)}">Turn off two-factor</button>`)}`
            }</td>
          </tr>`,
        )}</tbody>
      </table></div>
    </section>
  </div>`;
}

// ---------- Events ----------

async function run(action, message) {
  try {
    await action();
    if (message) ctx.toast(message);
  } catch (err) {
    ctx.toast(err.message ?? String(err));
  }
}

async function onClick(e) {
  const btn = e.target.closest('button');
  if (!btn) return;
  const d = btn.dataset;
  if (d.bulk) return run(() => api.download(`/analyses/export?format=${d.bulk}`));
  if (d.report) {
    await show('analyses');
    return ctx.onOpenAnalysis(d.report);
  }
  if (d.one) return run(() => api.download(`/analyses/${d.one}/export?format=json`));
  if (d.account) {
    let redraw = false;
    await run(async () => (redraw = await accountClick(d.account, ctx.toast)));
    if (redraw) await render();
    return;
  }
  if (d.twoFactorOff) {
    await run(() => api.updateUser(d.twoFactorOff, { two_factor_enabled: false }), 'Two-factor turned off for this user');
    return render();
  }
  if (d.reload !== undefined) return render();
  if (d.copyKey !== undefined) {
    return run(() => navigator.clipboard.writeText(newKey), 'Key copied to the clipboard');
  }
  if (d.revoke) {
    newKey = null;
    await run(() => api.revokeApiKey(d.revoke), 'Key revoked');
    return render();
  }
  if (d.resolve) {
    await run(() => api.resolveProblemReport(d.resolve, d.resolved !== 'true'), 'Report updated');
    return render();
  }
  if (d.toggleUser) {
    await run(() => api.updateUser(d.toggleUser, { is_active: d.active !== 'true' }), 'User updated');
    return render();
  }
  if (d.resetUser) {
    const password = window.prompt(`New password for this user.\n${PASSWORD_RULE}`);
    if (!password) return;
    if (!passwordIsStrong(password)) return ctx.toast(PASSWORD_RULE);
    await run(() => api.updateUser(d.resetUser, { password }), 'Password changed. The user was signed out.');
  }
}

async function onSubmit(e) {
  if (isAccountForm(e.target)) {
    e.preventDefault();
    if (await accountSubmit(e.target, ctx.toast)) await render();
    return;
  }
  if (e.target.id === REPORT_FORM) {
    e.preventDefault();
    if (await sendReport(e.target, ctx.toast)) await render();
    return;
  }
  if (e.target.id !== 'key-create') return;
  e.preventDefault();
  const name = new FormData(e.target).get('name')?.toString().trim();
  if (!name) return;
  await run(async () => {
    newKey = (await api.createApiKey(name)).key;
  }, 'Key created');
  await render();
}

async function onChange(e) {
  const id = e.target.dataset.roleOf;
  if (!id) return;
  await run(() => api.updateUser(id, { role: e.target.value }), 'Role changed');
  await render();
}
