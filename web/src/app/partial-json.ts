/**
 * Best-effort parser for a JSON document that is still being written.
 *
 * The agent streams each section as JSON text; this closes whatever is open (strings, arrays,
 * objects) and, if that still does not parse, backs off to the last complete member, so the
 * UI can render fields as soon as they are complete. Returns null until there is anything usable.
 */
export function parsePartialJson(text: string): unknown {
  let candidate = text.trimStart();
  if (!candidate.startsWith('{') && !candidate.startsWith('[')) return null;
  try {
    return JSON.parse(candidate);
  } catch {
    /* incomplete: repair below */
  }
  for (let attempt = 0; attempt < 8; attempt++) {
    const { closers, inString, cut } = scan(candidate);
    const repaired = candidate + (inString ? '"' : '') + closers;
    try {
      return JSON.parse(repaired);
    } catch {
      /* dangling key, colon, comma or literal: drop the last member and retry */
    }
    if (cut <= 0) return null;
    candidate = candidate.slice(0, cut);
  }
  return null;
}

interface Scan {
  /** Closing brackets for every container still open, innermost first. */
  closers: string;
  inString: boolean;
  /** Where to cut to drop the trailing incomplete member (0 when nothing can be dropped). */
  cut: number;
}

function scan(s: string): Scan {
  const stack: string[] = [];
  let inString = false;
  let escaped = false;
  let lastComma = -1;
  let lastOpen = -1;
  for (let i = 0; i < s.length; i++) {
    const c = s[i];
    if (inString) {
      if (escaped) escaped = false;
      else if (c === '\\') escaped = true;
      else if (c === '"') inString = false;
      continue;
    }
    if (c === '"') inString = true;
    else if (c === '{' || c === '[') {
      stack.push(c === '{' ? '}' : ']');
      lastOpen = i;
    } else if (c === '}' || c === ']') {
      stack.pop();
    } else if (c === ',') {
      lastComma = i;
    }
  }
  // Prefer cutting at the last comma (drops one member); otherwise keep the last opener and
  // drop everything typed inside it.
  const cut = lastComma > lastOpen ? lastComma : lastOpen >= 0 ? lastOpen + 1 : 0;
  return { closers: stack.reverse().join(''), inString, cut };
}
