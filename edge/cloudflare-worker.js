// RouteProof public dual-stack entry point.
// Keep the upstream fixed and allow only read-only demonstration operations.
const ORIGIN = 'https://routeproof-lake.vercel.app';
const PREVIEWS = new Set([
  '/api/change-gate',
  '/api/change-gate/scenario',
  '/api/topology/evaluate',
  '/api/topology/simulate',
  '/api/topology/import-cisco',
]);
const MAX_BODY = 2 * 1024 * 1024;

function error(status, detail) {
  return Response.json({ detail }, {
    status,
    headers: { 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff' },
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
    }

    const target = new URL(ORIGIN);
    target.pathname = source.pathname;
    target.search = source.search;
    const headers = new Headers();
    for (const name of ['accept', 'accept-language', 'content-type',
      'if-none-match', 'if-modified-since', 'range']) {
      const value = request.headers.get(name);
      if (value) headers.set(name, value);
    }
    const options = { method, headers, redirect: 'manual' };
    if (method === 'POST') options.body = request.body;

    try {
      const upstream = await fetch(target.toString(), options);
      const output = new Headers(upstream.headers);
      output.delete('set-cookie');
      output.set('x-routeproof-edge', 'cloudflare');
      if (api) output.set('cache-control', 'no-store');
      const location = output.get('location');
      if (location) {
        const redirect = new URL(location, target);
        if (redirect.origin === ORIGIN) {
          output.set('location', redirect.pathname + redirect.search + redirect.hash);
        }
      }
      return new Response(upstream.body, {
        status: upstream.status, statusText: upstream.statusText, headers: output,
      });
    } catch {
      return error(502, 'RouteProof origin is temporarily unavailable. Please retry.');
    }
  },
};
