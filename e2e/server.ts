const server = Bun.serve({
  port: 4173,
  fetch(req) {
    const url = new URL(req.url);
    if (url.pathname === "/" || url.pathname === "/index.html") {
      return new Response(Bun.file("e2e/harness/index.html"), {
        headers: { "Content-Type": "text/html; charset=utf-8" }
      });
    }
    return new Response("Not found", { status: 404 });
  }
});

console.log(`E2E Test Harness Server running at http://localhost:${server.port}`);
