import { afterAll, beforeAll, expect, test } from "bun:test";
import { type ChildProcess, spawn } from "node:child_process";
import { once } from "node:events";
import { createServer } from "node:net";
import { resolve } from "node:path";

import { createTourGuideApi } from "../src/api/client/tourGuideApi";

let port: number;
let baseUrl: string;
let backend: ChildProcess | undefined;
let backendOutput = "";

async function reserveAvailablePort(): Promise<number> {
  return new Promise((resolvePort, reject) => {
    const server = createServer();
    server.once("error", reject);
    server.listen(0, "127.0.0.1", () => {
      const address = server.address();
      if (!address || typeof address === "string") {
        server.close();
        reject(new Error("Could not reserve a local TCP port"));
        return;
      }
      server.close((error) => (error ? reject(error) : resolvePort(address.port)));
    });
  });
}

async function waitForLiveness(): Promise<void> {
  const deadline = Date.now() + 15_000;
  while (Date.now() < deadline) {
    if (backend?.exitCode !== null && backend?.exitCode !== undefined) {
      throw new Error(`Local FastAPI exited early (${backend.exitCode}): ${backendOutput}`);
    }
    try {
      const response = await fetch(`${baseUrl}/api/health/liveness`);
      if (response.ok) return;
    } catch {
      // The local FastAPI process is still starting.
    }
    await new Promise((resolveDelay) => setTimeout(resolveDelay, 100));
  }
  throw new Error(`Local FastAPI did not become ready within 15 seconds: ${backendOutput}`);
}

beforeAll(async () => {
  port = await reserveAvailablePort();
  baseUrl = `http://127.0.0.1:${port}`;
  backend = spawn(
    "uv",
    ["run", "uvicorn", "src.app:app", "--host", "127.0.0.1", "--port", String(port)],
    {
      cwd: resolve(import.meta.dir, "../../backend"),
      env: {
        ...process.env,
        ACCESS_SECRET: "integration-access-signing-material-at-least-32-bytes",
        REFRESH_SECRET: "integration-refresh-signing-material-at-least-32-bytes"
      },
      stdio: "pipe"
    }
  );
  backend.stdout?.on("data", (chunk: Buffer) => {
    backendOutput += chunk.toString();
  });
  backend.stderr?.on("data", (chunk: Buffer) => {
    backendOutput += chunk.toString();
  });
  backend.on("error", (error) => {
    backendOutput += error.message;
  });
  await waitForLiveness();
}, 20_000);

afterAll(async () => {
  if (!backend || backend.killed) return;
  if (process.platform === "win32" && backend.pid) {
    const taskkill = spawn("taskkill", ["/pid", String(backend.pid), "/T", "/F"], {
      stdio: "ignore"
    });
    await once(taskkill, "exit");
    return;
  }

  backend.kill("SIGTERM");
  await once(backend, "exit");
}, 10_000);

test("calls the local FastAPI health endpoint and maps its auth rejection", async () => {
  const api = createTourGuideApi({ baseUrl, timeoutMs: 2_000 });

  await expect(api.getLiveness()).resolves.toEqual({
    status: "ok",
    message: "Cloudian 💙 Cloud"
  });
  await expect(api.getSession()).rejects.toMatchObject({
    kind: "unauthorized",
    status: 401,
    message: "Authentication required"
  });
});

test("loads the real catalog and requires authentication for UC-01 writes", async () => {
  const api = createTourGuideApi({ baseUrl, timeoutMs: 2_000 });
  const catalog = await api.getDestinations();
  expect(catalog.items.map((item) => item.destination_id)).toContain("da-lat");
  await expect(api.createTrip({ request_text: "Synthetic trip request" })).rejects.toMatchObject({ kind: "unauthorized", status: 401 });
  await expect(api.updateTrip("00000000-0000-4000-8000-000000000001", { destination_id: "da-lat", expected_version: 1, request_text: "Synthetic answer" })).rejects.toMatchObject({ kind: "unauthorized", status: 401 });
});
