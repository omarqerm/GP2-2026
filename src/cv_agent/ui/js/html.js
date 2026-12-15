/** Small helpers for building HTML strings safely. */

const ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };

/** Escapes any value for use in text or a quoted attribute; null/undefined become ''. */
export function esc(value) {
  if (value === null || value === undefined) return '';
  return String(value).replace(/[&<>"']/g, (c) => ESC[c]);
}

/** Joins a list through a render function; tolerates missing or non-array values. */
export function each(list, render) {
  return Array.isArray(list) ? list.map(render).join('') : '';
}

/** Renders `html` only when `cond` is truthy. */
export function when(cond, html) {
  return cond ? (typeof html === 'function' ? html() : html) : '';
}

const numberFmt = new Intl.NumberFormat();
export const fmtNumber = (n) => (n === null || n === undefined ? '' : numberFmt.format(n));
export const fmtPercent = (x) => (typeof x === 'number' ? `${Math.round(x * 100)}%` : '');

/** Clamps a number into 0..100 for a CSS width. */
export function pct(x) {
  const n = Number(x);
  return Number.isFinite(n) ? Math.max(0, Math.min(100, n)) : 0;
}

/** A progress bar; `cls` adds e.g. 'risk' or 'inline'. */
export function bar(value, cls = '') {
  return `<div class="bar ${cls}"><div class="fill" style="width:${pct(value)}%"></div></div>`;
}

export function titleCase(s) {
  return String(s ?? '').replace(/\w\S*/g, (w) => w[0].toUpperCase() + w.slice(1).toLowerCase());
}

export function fmtDate(iso) {
  if (!iso) return '';
  return new Date(iso).toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  });
}
