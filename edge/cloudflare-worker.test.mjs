import assert from 'node:assert/strict';
import test from 'node:test';
import worker from './cloudflare-worker.js';

const site = 'https://routeproof.murshidbinsiraj.workers.dev';
const vercel = 'https://routeproof-lake.vercel.app';
const render = 'https://routeproof-murshid.onrender.com';

function origins(t, handler) {
  const visited = [];
  t.mock.method(globalThis, 'fetch', async (url, options) => {
    const target = new URL(url);
    visited.push(target.origin);
    return handler(target, options);
  });
  return visited;
}

test('healthy primary responds without touching Render or forwarding credentials', async (t) => {
  const visited = origins(t, (target, options) => {
    assert.equal(target.href, vercel + '/api/health?probe=1');
    assert.equal(options.headers.get('cookie'), null);
    assert.equal(options.headers.get('authorization'), null);
    assert.equal(options.redirect, 'manual');
    return Response.json({ status: 'ok' }, { headers: { 'set-cookie': 'origin=1' } });
  });
  const response = await worker.fetch(new Request(site + '/api/health?probe=1', {
    headers: { cookie: 'private=1', authorization: 'Bearer example' },
  }));
  assert.equal(response.headers.get('x-routeproof-origin'), 'vercel');
  assert.equal(response.headers.get('set-cookie'), null);
  assert.deepEqual(await response.json(), { status: 'ok' });
  assert.deepEqual(visited, [vercel]);
});

test('fault retries the full stateless preview body on Render', async (t) => {
  const json = '{"before":{},"after":{}}';
  const visited = origins(t, async (target, options) => {
    assert.equal(target.pathname, '/api/change-gate');
    assert.equal(options.method, 'POST');
    assert.equal(await options.body.text(), json);
    if (target.origin === vercel) return new Response('outage', { status: 503 });
    return Response.json({ decision: 'BLOCK' });
  });
  const response = await worker.fetch(new Request(site + '/api/change-gate', {
    method: 'POST', body: json, headers: { 'content-type': 'application/json' },
  }));
  assert.equal(response.headers.get('x-routeproof-origin'), 'render');
  assert.equal(response.headers.get('cache-control'), 'no-store');
  assert.deepEqual(await response.json(), { decision: 'BLOCK' });
  assert.deepEqual(visited, [vercel, render]);
});

test('a connection failure falls back and the next request returns to Vercel', async (t) => {
  let failed = true;
  const visited = origins(t, (target) => {
    if (failed && target.origin === vercel) throw new TypeError('network unavailable');
    return new Response('ready');
  });
  assert.equal((await worker.fetch(new Request(site))).headers.get('x-routeproof-origin'), 'render');
  failed = false;
  assert.equal((await worker.fetch(new Request(site))).headers.get('x-routeproof-origin'), 'vercel');
  assert.deepEqual(visited, [vercel, render, vercel]);
});

test('ordinary client errors do not trigger failover', async (t) => {
  for (const code of [403, 404, 422, 429]) {
    t.mock.method(globalThis, 'fetch', async () => new Response('client response', { status: code }));
    const response = await worker.fetch(new Request(site + '/api/examples/unknown'));
    assert.equal(response.status, code);
    assert.equal(response.headers.get('x-routeproof-origin'), 'vercel');
    t.mock.restoreAll();
  }
});

test('a missing hashed JavaScript asset is retried on the backup', async (t) => {
  const visited = origins(t, (target) => target.origin === vercel
    ? new Response('missing', { status: 404 }) : new Response('export {};'));
  const response = await worker.fetch(new Request(site + '/assets/index-fallback.js'));
  assert.equal(response.headers.get('x-routeproof-origin'), 'render');
  assert.deepEqual(visited, [vercel, render]);
});

test('both origins failing returns a retryable error', async (t) => {
  const visited = origins(t, () => new Response(null, { status: 502 }));
  const response = await worker.fetch(new Request(site));
  assert.equal(response.status, 503);
  assert.equal(response.headers.get('x-routeproof-origin'), 'unavailable');
  assert.equal(response.headers.get('retry-after'), '15');
  assert.deepEqual(visited, [vercel, render]);
});

test('an HTML startup page does not count as a successful health response', async (t) => {
  origins(t, (target) => target.origin === vercel
    ? new Response(null, { status: 503 })
    : new Response('<html>Starting</html>', { headers: { 'content-type': 'text/html' } }));
  const response = await worker.fetch(new Request(site + '/api/health'));
  assert.equal(response.status, 503);
});

test('writes and oversized streamed requests are blocked before either origin', async (t) => {
  const visited = origins(t, () => assert.fail('disallowed request reached an origin'));
  const write = await worker.fetch(new Request(site + '/api/projects', { method: 'POST' }));
  const large = await worker.fetch(new Request(site + '/api/change-gate', {
    method: 'POST', headers: { 'content-type': 'application/json' },
    body: 'x'.repeat(2 * 1024 * 1024 + 1),
  }));
  assert.equal(write.status, 403);
  assert.equal(large.status, 413);
  assert.deepEqual(visited, []);
});

test('same-origin fallback redirects keep visitors on the public hostname', async (t) => {
  origins(t, (target) => target.origin === vercel
    ? new Response(null, { status: 502 }) : Response.redirect(render + '/?continued=1'));
  const response = await worker.fetch(new Request(site));
  assert.equal(response.headers.get('location'), '/?continued=1');
});
