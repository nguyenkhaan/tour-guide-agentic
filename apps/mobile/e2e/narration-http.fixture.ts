import { test as base, expect } from "@playwright/test";
import { spawn } from "node:child_process";
import { createServer } from "node:net";
import { resolve } from "node:path";

export const test = base.extend<object, { narrationApi: string; apiHostModule: string }>({
  apiHostModule: ["tests.narration_http_server", { scope: "worker", option: true }],
  narrationApi: [async ({ browserName, apiHostModule }, use) => {
    if (browserName !== "chromium") throw new Error("The UC-03 web integration suite targets Chromium");
    const port = await new Promise<number>((done, reject) => {
      const server = createServer(); server.once("error", reject);
      server.listen(0, "127.0.0.1", () => { const address = server.address(); if (!address || typeof address === "string") return reject(new Error("No test port")); server.close(() => done(address.port)); });
    });
    const live = process.env.NARRATION_E2E_LIVE === "1";
    const child = spawn("uv", ["run", "--locked", "python", "-B", "-m", apiHostModule, "--port", String(port), ...(live ? ["--live"] : [])], {
      cwd: resolve(process.cwd(), "../backend"), stdio: "ignore", windowsHide: true
    });
    const url = `http://127.0.0.1:${port}`;
    try {
      let ready = false;
      for (let i = 0; i < 100; i++) {
        if (child.exitCode !== null) throw new Error("Narration test host exited; verify TEST_DATABASE_URL and integration_test schema");
        try { if ((await fetch(url + "/api/health/liveness")).ok) { ready = true; break; } } catch { /* Startup. */ }
        await new Promise((done) => setTimeout(done, 300));
      }
      if (!ready) throw new Error("Narration test host did not become ready");
      await use(url);
    } finally {
      // Graceful HTTP shutdown is test-only and lets the host clean its own synthetic rows.
      try { await fetch(url + "/__test__/shutdown", { method: "POST" }); } catch { /* Already stopped. */ }
      await Promise.race([new Promise<void>((done) => child.once("exit", () => done())), new Promise<void>((done) => setTimeout(done, 8_000))]);
      if (child.exitCode === null) child.kill();
    }
  }, { scope: "worker", timeout: 60_000 }]
});

export { expect };
