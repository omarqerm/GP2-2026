// The stream is read with fetch() because EventSource cannot send the Authorization header.
import { clearSession, getToken } from './auth-service.js';

const BASE = '/v1';

export const TERMINAL = new Set(['completed', 'partial', 'failed']);

export class ApiError extends Error {
  constructor(message, status, code) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

function authHeaders() {
  return { Authorization: `Bearer ${getToken()}` };
}

// The session ended (inactivity, sign-out elsewhere, or a disabled account): back to sign in.
function sessionEnded() {
  clearSession();
  location.replace('login.html?expired=1');
}

async function send(path, { method = 'GET', body, json } = {}) {
  const headers = authHeaders();
  if (json !== undefined) {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(json);
  }
  let res;
  try {
    res = await fetch(path, { method, headers, body });
  } catch {
    throw new ApiError('API unreachable. Is the server running?', 0, 'network');
  }
  if (res.status === 401) {
    sessionEnded();
    throw new ApiError('Your session has ended. Please sign in again.', 401, 'session_expired');
  }
  return res;
}

async function request(path, options) {
  const res = await send(path, options);
  if (res.status === 204) return null;
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const err = data?.error ?? {};
    throw new ApiError(
      `${err.message || res.statusText || 'Request failed'} (${res.status})`,
      res.status,
      err.code,
    );
  }
  return data;
}

export const api = {
  async ready() {
    try {
      const res = await fetch('/readyz');
      return res.ok;
    } catch {
      return false;
    }
  },
  me: () => request('/auth/me'),
  changePassword: (current_password, new_password) =>
    request('/auth/password', { method: 'POST', json: { current_password, new_password } }),
  problemReports: () => request(`${BASE}/problem-reports`),
  sendProblemReport: (topic, message) =>
    request(`${BASE}/problem-reports`, { method: 'POST', json: { topic, message } }),
  allProblemReports: () => request(`${BASE}/admin/problem-reports`),
  resolveProblemReport: (id, resolved) =>
    request(`${BASE}/admin/problem-reports/${id}`, { method: 'PATCH', json: { resolved } }),
  twoFactorSetup: () => request('/auth/2fa/setup', { method: 'POST' }),
  twoFactorEnable: (code) => request('/auth/2fa/enable', { method: 'POST', json: { code } }),
  deleteAccount: (password) => request('/auth/delete-account', { method: 'POST', json: { password } }),
  twoFactorDisable: (password) => request('/auth/2fa/disable', { method: 'POST', json: { password } }),
  meta: () => request(`${BASE}/meta`),
  listAll: (limit = 100) => request(`${BASE}/analyses?limit=${limit}`),
  apiKeys: () => request(`${BASE}/me/api-keys`),
  createApiKey: (name) => request(`${BASE}/me/api-keys`, { method: 'POST', json: { name } }),
  revokeApiKey: (id) => request(`${BASE}/me/api-keys/${id}`, { method: 'DELETE' }),
  system: () => request(`${BASE}/admin/system`),
  metrics: (days = 7) => request(`${BASE}/admin/metrics?days=${days}`),
  users: () => request(`${BASE}/admin/users`),
  updateUser: (id, changes) => request(`${BASE}/admin/users/${id}`, { method: 'PATCH', json: changes }),

  /** Downloads a file from the API (the browser cannot add the Authorization header to a link). */
  async download(path) {
    const res = await send(`${BASE}${path}`);
    if (!res.ok) throw new ApiError(`Download failed (${res.status})`, res.status);
    const name = /filename="([^"]+)"/.exec(res.headers.get('content-disposition') || '')?.[1] || 'export';
    const url = URL.createObjectURL(await res.blob());
    const link = Object.assign(document.createElement('a'), { href: url, download: name });
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  },
  list: (limit = 15) => request(`${BASE}/analyses?limit=${limit}`),
  get: (id) => request(`${BASE}/analyses/${id}`),
  delete: (id) => request(`${BASE}/analyses/${id}`, { method: 'DELETE' }),
  cancel: (id) => request(`${BASE}/analyses/${id}/cancel`, { method: 'POST' }),

  analyzeFile(file, { sections, output_language, job_description }) {
    const form = new FormData();
    form.append('file', file, file.name);
    form.append('sections', sections.join(','));
    form.append('output_language', output_language);
    if (job_description) form.append('job_description', job_description);
    return request(`${BASE}/analyses`, { method: 'POST', body: form });
  },

  /** Re-run some sections on a CV the server already stored (used by "Retry"). */
  reanalyze: (cvId, options) => request(`${BASE}/cvs/${cvId}/analyses`, { method: 'POST', json: options }),

  analyzeText(text, options) {
    return request(`${BASE}/analyses/text`, { method: 'POST', json: { text, ...options } });
  },

  /** Returns a function that aborts the stream. */
  stream(id, onEvent, onClosed) {
    const controller = new AbortController();
    (async () => {
      try {
        const res = await fetch(`${BASE}/analyses/${id}/stream`, {
          headers: { ...authHeaders(), Accept: 'text/event-stream' },
          signal: controller.signal,
        });
        if (res.status === 401) return sessionEnded();
        if (!res.ok || !res.body) throw new ApiError(`stream failed (${res.status})`, res.status);
        const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
        let buffer = '';
        for (;;) {
          const { value, done } = await reader.read();
          if (done) break;
          buffer += value;
          // events are separated by a blank line; sse-starlette writes \r\n
          let sep;
          while ((sep = buffer.search(/\r?\n\r?\n/)) >= 0) {
            const block = buffer.slice(0, sep);
            buffer = buffer.slice(sep).replace(/^\r?\n\r?\n/, '');
            const evt = parseBlock(block);
            if (evt) onEvent(evt);
          }
        }
        onClosed(null);
      } catch (err) {
        if (!controller.signal.aborted) onClosed(err);
      }
    })();
    return () => controller.abort();
  },
};

function parseBlock(block) {
  const data = [];
  for (const line of block.split(/\r?\n/)) {
    if (line.startsWith('data:')) data.push(line.slice(5).replace(/^ /, ''));
  }
  if (!data.length) return null;
  try {
    return JSON.parse(data.join('\n'));
  } catch {
    return null;
  }
}
