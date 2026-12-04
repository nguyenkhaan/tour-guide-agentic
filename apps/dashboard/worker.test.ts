import { afterEach, expect, test } from 'bun:test';
import worker from './worker';

const originalFetch = globalThis.fetch;
afterEach(() => { globalThis.fetch = originalFetch; });

test('forwards eval requests and preserves the response', async () => {
  globalThis.fetch = (async (input: RequestInfo | URL) => {
    const request = input as Request;
    expect(new URL(request.url).pathname).toBe('/api/admin/evals/runs');
    expect(new URL(request.url).search).toBe('?page=1');
    expect(request.method).toBe('POST');
    expect(await request.text()).toBe('{"mode":"offline"}');
    return new Response('{"job_id":"123"}', { status: 202 });
  }) as typeof fetch;
  const response = await worker.fetch(new Request('https://dashboard.example/api/admin/evals/runs?page=1', {
    method: 'POST', body: '{"mode":"offline"}',
  }), { BACKEND_URL: 'https://backend.example', ASSETS: { fetch: async () => new Response() } });
  expect(response.status).toBe(202);
  expect(await response.json()).toEqual({ job_id: '123' });
});

test('reports missing configuration and unreachable backend', async () => {
  const assets = { fetch: async () => new Response() };
  const request = new Request('https://dashboard.example/api/admin/evals/catalog');
  expect((await worker.fetch(request, { ASSETS: assets })).status).toBe(503);
  globalThis.fetch = (async () => { throw new Error('offline'); }) as typeof fetch;
  expect((await worker.fetch(request, { BACKEND_URL: 'https://backend.example', ASSETS: assets })).status).toBe(502);
});
