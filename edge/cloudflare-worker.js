// RouteProof public dual-stack entry point. Both origins serve the read-only demo.
const PRIMARY = 'https://routeproof-lake.vercel.app';
const BACKUP = 'https://routeproof-murshid.onrender.com';
const PREVIEWS = new Set([
  '/api/change-gate',
  '/api/change-gate/scenario',
  '/api/topology/evaluate',
  '/api/topology/simulate',
  '/api/topology/import-cisco',
]);
const MAX_BODY = 2 * 1024 * 1024;
const GET_TIMEOUT = 12_000;
const POST_TIMEOUT = 32_000;
const BACKUP_TIMEOUT = 85_000;
const ASSET = /^\/assets\/[^/]+\.(?:js|css|woff2?|svg|png|webp|ico)$/;

function error(status, detail, origin) {
  const headers = {
    'Cache-Control': 'no-store',
    'X-Content-Type-Options': 'nosniff',
    'X-RouteProof-Edge': 'cloudflare',
  };
  if (origin) headers['X-RouteProof-Origin'] = origin;
  if (status === 503) headers['Retry-After'] = '15';
  return Response.json({ detail }, { status, headers });
}

// Buffer only validated, stateless JSON previews so the same request can be replayed.
async function previewBody(request) {
  const reader = request.body?.getReader();
  if (!reader) return new Blob();
  const chunks = [];
  let size = 0;
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) return new Blob(chunks);
      size += value.byteLength;
      if (size > MAX_BODY) {
        void reader.cancel().catch(() => {});
        return null;
      }
      chunks.push(value);
    }
  } finally {
    reader.releaseLock();
  }
}

async function fetchOrigin(origin, source, options, timeout) {
  const target = new URL(origin);
  target.pathname = source.pathname;
  target.search = source.search;
  // Leave the response stream usable once the headers have arrived.
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeout);
  try {
    return await fetch(target, { ...options, signal: controller.signal });
  } catch {
    return null;
  } finally {
    clearTimeout(timer);
  }
}

function usable(response, api) {
  if (!response || response.status >= 500 || response.status === 408) return false;
  // A 200 HTML splash page is not a successful API response.
  return !api || !response.ok || response.headers.get('content-type')?.includes('application/json');
}

function discard(response) {
  void response?.body?.cancel().catch(() => {});
}

function forward(response, api, backend, origin, source) {
  const headers = new Headers(response.headers);
  headers.delete('set-cookie');
  headers.set('x-routeproof-edge', 'cloudflare');
  headers.set('x-routeproof-origin', backend);
  if (api || backend === 'render') headers.set('cache-control', 'no-store');
  const location = headers.get('location');
  if (location) {
    const target = new URL(location, origin + source.pathname);
    if ([PRIMARY, BACKUP].includes(target.origin)) {
      headers.set('location', target.pathname + target.search + target.hash);
    }
  }
  return new Response(response.body, {
    status: response.status, statusText: response.statusText, headers,
  });
}

export default {
  async fetch(request) {
    const source = new URL(request.url);
    const method = request.method;
    const api = source.pathname.startsWith('/api/');
    if (!['GET', 'HEAD', 'POST'].includes(method)) {
      return error(405, 'Method not allowed');
    }

    let body;
    if (method === 'POST') {
      const allowed = PREVIEWS.has(source.pathname) ||
        /^\/api\/snapshots\/[1-9]\d*\/simulate-preview$/.test(source.pathname);
      if (!allowed) return error(403, 'Only stateless previews are allowed.');
      const contentType = request.headers.get('Content-Type') || '';
      if (contentType.split(';')[0].trim().toLowerCase() !== 'application/json') {
        return error(415, 'Send application/json');
      }
      if (Number(request.headers.get('Content-Length')) > MAX_BODY) {
        return error(413, 'Preview exceeds 2 MiB.');
      }
      try {
        body = await previewBody(request);
      } catch {
        return error(400, 'Could not read the preview body.');
      }
      if (body === null) return error(413, 'Preview exceeds 2 MiB.');
    }

    const headers = new Headers({ 'user-agent': 'RouteProof-Edge/2.1' });
    for (const name of ['accept', 'accept-language', 'content-type',
      'if-none-match', 'if-modified-since', 'range']) {
      const value = request.headers.get(name);
      if (value) headers.set(name, value);
    }
    const options = { method, headers, body, redirect: 'manual' };
    const primary = await fetchOrigin(
      PRIMARY, source, options, method === 'POST' ? POST_TIMEOUT : GET_TIMEOUT,
    );
    const missingAsset = primary?.status === 404 && ASSET.test(source.pathname);
    if (!missingAsset && usable(primary, api)) {
      return forward(primary, api, 'vercel', PRIMARY, source);
    }

    const backup = await fetchOrigin(BACKUP, source, options, BACKUP_TIMEOUT);
    if (usable(backup, api)) {
      discard(primary);
      return forward(backup, api, 'render', BACKUP, source);
    }
    discard(backup);
    if (missingAsset) return forward(primary, api, 'vercel', PRIMARY, source);
    discard(primary);
    return error(503, 'RouteProof is temporarily unavailable. Please retry.', 'unavailable');
  },
};
