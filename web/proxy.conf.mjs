// Angular dev-server proxy: forwards /api/* to the FastAPI service and injects the API key,
// so the browser never holds the key. Reads API_KEYS (first key) and optional API_URL from
// ../.env, then web/.env, then the process environment.
import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));

function readDotenv(path) {
  const out = {};
  try {
    for (const line of readFileSync(path, 'utf8').split('\n')) {
      const m = line.match(/^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$/);
      if (!m) continue;
      out[m[1]] = m[2].replace(/\s+#.*$/, '').replace(/^(["'])(.*)\1$/, '$2');
    }
  } catch {
    /* file is optional */
  }
  return out;
}

const env = { ...readDotenv(resolve(here, '../.env')), ...readDotenv(resolve(here, '.env')), ...process.env };
const target = env.API_URL || 'http://localhost:8000';
const apiKey = (env.API_KEYS || '').split(',')[0].trim();
if (!apiKey) console.warn('[proxy] no API key found; set API_KEYS in ../.env or web/.env');
else console.log(`[proxy] /api -> ${target} (X-API-Key injected)`);

export default {
  '/api': {
    target,
    changeOrigin: true,
    pathRewrite: { '^/api': '' },
    configure(proxy) {
      proxy.on('proxyReq', (proxyReq) => {
        if (apiKey) proxyReq.setHeader('X-API-Key', apiKey);
      });
    },
  },
};
