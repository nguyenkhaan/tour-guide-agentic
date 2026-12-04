interface Env {
  BACKEND_URL?: string;
  ASSETS: { fetch(request: Request): Promise<Response> };
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);
    if (!url.pathname.startsWith('/api/')) return env.ASSETS.fetch(request);
    if (!env.BACKEND_URL) {
      return Response.json({ detail: 'BACKEND_URL is not configured' }, { status: 503 });
    }
    try {
      const backend = new URL(env.BACKEND_URL);
      if (!['http:', 'https:'].includes(backend.protocol) || backend.pathname !== '/' || backend.search || backend.hash || backend.username || backend.password) {
        throw new Error('Invalid backend origin');
      }
      url.protocol = backend.protocol;
      url.host = backend.host;
      return await fetch(new Request(url, request));
    } catch {
      return Response.json({ detail: 'Backend unavailable or BACKEND_URL invalid' }, { status: 502 });
    }
  },
};
