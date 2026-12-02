import { test as base, expect } from "@playwright/test";
import { spawn } from "node:child_process";
import { createServer } from "node:net";
import { resolve } from "node:path";

export const test = base.extend<object, { traceApi: string }>({
  traceApi: [async ({ browserName }, use) => {
    if (browserName !== "chromium") throw new Error("Trace HTTP evidence targets Chromium");
    const port = await new Promise<number>((done, reject) => {
      const socket = createServer();
      socket.once("error", reject);
      socket.listen(0, "127.0.0.1", () => {
        const address = socket.address();
        if (!address || typeof address === "string") return reject(new Error("No loopback test port"));
        socket.close(() => done(address.port));
      });
    });
    const child = spawn("uv", ["run", "--locked", "python", "-B", "-m", "tests.trace_http_server", "--port", String(port)], {
      cwd: resolve(process.cwd(), "../backend"), stdio: "ignore", windowsHide: true
    });
    let startupError = false;
    child.on("error", () => { startupError = true; });
    const url = `http://127.0.0.1:${port}`;
    let forcedShutdown = false;
    try {
      let ready = false;
      for (let attempt = 0; attempt < 100; attempt++) {
        if (startupError || child.exitCode !== null) throw new Error("Trace test host exited; check uv, TEST_DATABASE_URL and integration_test/app_test_role");
        try {
          if ((await fetch(url + "/api/health/liveness", { signal: AbortSignal.timeout(1_000) })).ok) { ready = true; break; }
        } catch { /* Startup. */ }
        await new Promise((done) => setTimeout(done, 300));
      }
      if (!ready) throw new Error("Trace HTTP test host did not become ready");
      await use(url);
    } finally {
      try { await fetch(url + "/__test__/shutdown", { method: "POST", signal: AbortSignal.timeout(2_000) }); } catch { /* Already stopped. */ }
      if (child.exitCode === null && !startupError) {
        await Promise.race([
          new Promise<void>((done) => child.once("exit", () => done())),
          new Promise<void>((done) => setTimeout(done, 8_000))
        ]);
      }
      if (child.exitCode === null && !startupError) {
        child.kill();
        forcedShutdown = true;
      }
    }
    if (forcedShutdown) throw new Error("Trace host required forced shutdown; verify cleanup of its trace-e2e synthetic users");
  }, { scope: "worker", timeout: 60_000 }]
});

export { expect };
