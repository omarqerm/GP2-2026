// The stream is read with fetch() because EventSource cannot send the X-API-Key header.

const BASE = '/v1';
const KEY_STORAGE = 'cv_agent_api_key';

export const TERMINAL = new Set(['completed', 'partial', 'failed']);

export class ApiError extends Error {
  constructor(message, status, code) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export function getKey() {
  return localStorage.getItem(KEY_STORAGE) || '';
}

export function setKey(key) {
  if (key) localStorage.setItem(KEY_STORAGE, key.trim());
  else localStorage.removeItem(KEY_STORAGE);
}

async function request(path, { method = 'GET', body, json } = {}) {
  const headers = { 'X-API-Key': getKey() };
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
  meta: () => request(`${BASE}/meta`),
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
          headers: { 'X-API-Key': getKey(), Accept: 'text/event-stream' },
          signal: controller.signal,
        });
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
