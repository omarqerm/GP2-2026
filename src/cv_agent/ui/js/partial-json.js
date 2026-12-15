// Parses JSON that is still being written: closes whatever is open, or drops the last
// incomplete member. Returns null until there is something usable.
export function parsePartialJson(text) {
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

function scan(s) {
  const stack = [];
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
  const cut = lastComma > lastOpen ? lastComma : lastOpen >= 0 ? lastOpen + 1 : 0;
  return { closers: stack.reverse().join(''), inString, cut };
}
