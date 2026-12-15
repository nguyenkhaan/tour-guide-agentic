import { afterAll, beforeAll, expect, test } from "bun:test";
import { type ChildProcess, spawn } from "node:child_process";
import { createHmac, randomBytes } from "node:crypto";
import { once } from "node:events";
import { mkdtemp, rm } from "node:fs/promises";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

import { createTourGuideApi } from "../src/api/client/tourGuideApi";
import { createMemoryApi } from "../src/api/client/memoryApi";

let port: number;
let baseUrl: string;
let backend: ChildProcess | undefined;
let backendOutput = "";
const integrationAccessKey = randomBytes(32).toString("hex");

test("generated checker ignores line endings but rejects content drift and missing files", async () => {
  const directory = await mkdtemp(join(tmpdir(), "tour-guide-contract-"));
  const checker = await Bun.file(resolve(import.meta.dir, "../scripts/check-generated.ts")).text();
  try {
    await Bun.write(join(directory, "check-generated.ts"), checker);
    await Bun.write(join(directory, "package.json"), JSON.stringify({ scripts: { "api:generate": "bun generate.ts" } }));
    for (const [before, after, expected] of [
      ["synthetic\r\n", "synthetic\n", 0],
      ["synthetic\n", "synthetic\r\n", 0],
      ["synthetic\n", "changed\n", 1],
      [null, "synthetic\n", 1],
    ] as const) {
      for (const file of ["openapi.json", "src/api/generated/schema.ts"]) {
        const path = join(directory, file);
        if (before === null) await rm(path, { force: true });
        else await Bun.write(path, before);
      }
      await Bun.write(join(directory, "generate.ts"), `await Bun.write("openapi.json", ${JSON.stringify(after)}); await Bun.write("src/api/generated/schema.ts", ${JSON.stringify(after)});`);
      const child = Bun.spawn([process.execPath, "check-generated.ts"], { cwd: directory, stdout: "ignore", stderr: "ignore" });
      expect(await child.exited).toBe(expected);
    }
  } finally {
    await rm(directory, { recursive: true, force: true });
  }
});

test("memory generated client requires authentication on real FastAPI routes", async () => {
  const api = createMemoryApi({ baseUrl });
  const trips = createTourGuideApi({ baseUrl });
  await expect(api.listMemory()).rejects.toMatchObject({ kind: "unauthorized" });
  await expect(trips.getTripPlanningMemories!("00000000-0000-4000-8000-000000000001"))
    .rejects.toMatchObject({ kind: "unauthorized", status: 401 });
  await expect(api.proposeMemory({ statement: "Tôi thích lịch trình nhẹ nhàng", scope: "global" })).rejects.toMatchObject({ kind: "unauthorized" });
  await expect(api.applyMemoryToTrip("00000000-0000-4000-8000-000000000001", { expected_version: 1 }))
    .rejects.toMatchObject({ kind: "unauthorized", status: 401 });
  await expect(api.createMemory({
    kind: "pace", scope: "global", sensitivity: "normal",
    consent_to_sensitive_storage: false, value: { preferred_pace: "relaxed" },
    source: "Synthetic integration preference"
  }, "synthetic-integration-key")).rejects.toMatchObject({ kind: "unauthorized" });
});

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
  // Keep the actual server process in our tree; the Windows uv wrapper can exit first.
  backend = spawn(
    resolve(import.meta.dir, process.platform === "win32" ? "../../backend/.venv/Scripts/python.exe" : "../../backend/.venv/bin/python"),
    ["-m", "uvicorn", "src.app:app", "--host", "127.0.0.1", "--port", String(port)],
    {
      cwd: resolve(import.meta.dir, "../../backend"),
      env: {
        ...process.env,
        DATABASE_URL: "postgresql+asyncpg://dummy:dummy@127.0.0.1:5432/dummy",
        ACCESS_SECRET: integrationAccessKey,
        REFRESH_SECRET: "integration-refresh-signing-material-at-least-32-bytes"
      },
      stdio: "pipe",
      windowsHide: true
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

test("maps unauthenticated profile and conversation requests to 401 unauthorized", async () => {
  const api = createTourGuideApi({ baseUrl, timeoutMs: 2_000 });

  await expect(api.getProfile()).rejects.toMatchObject({
    kind: "unauthorized",
    status: 401,
    message: "Authentication required"
  });

  await expect(api.listAgentSessions()).rejects.toMatchObject({
    kind: "unauthorized",
    status: 401,
    message: "Authentication required"
  });

  await expect(api.createAgentSession({ destination_id: "da-lat" })).rejects.toMatchObject({
    kind: "unauthorized",
    status: 401,
    message: "Authentication required"
  });

  await expect(api.listSessionMessages("00000000-0000-0000-0000-000000000000")).rejects.toMatchObject({
    kind: "unauthorized",
    status: 401,
    message: "Authentication required"
  });

  await expect(api.listGuideEntries?.("da-lat")).rejects.toMatchObject({
    kind: "unauthorized",
    status: 401,
    message: "Authentication required"
  });
  await expect(api.getGuideEntry?.("da-lat", "da-lat:doc:market:vi", "vi")).rejects.toMatchObject({
    kind: "unauthorized",
    status: 401,
    message: "Authentication required"
  });
  await expect(api.createTripAssistantSession?.("00000000-0000-4000-8000-000000000001")).rejects.toMatchObject({
    kind: "unauthorized",
    status: 401,
    message: "Authentication required"
  });
  await expect(api.sendTripAssistantMessage?.(
    "00000000-0000-4000-8000-000000000001",
    "00000000-0000-4000-8000-000000000002",
    { content: "Mưa thì đi đâu?", language: "vi" }
  )).rejects.toMatchObject({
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
  await expect(api.createTripSuggestions("00000000-0000-4000-8000-000000000001", 1)).rejects.toMatchObject({ kind: "unauthorized", status: 401 });
});

test("maps validation and invalid token errors accurately", async () => {
  const api = createTourGuideApi({ baseUrl, timeoutMs: 2_000 });

  await expect(
    api.register({
      email: "not-an-email",
      password: "123",
      display_name: ""
    })
  ).rejects.toMatchObject({
    kind: "validation_error",
    status: 422
  });

  const badRt = ["invalid", "jwt", "payload", "123"].join("-");

  await expect(
    api.refresh(badRt)
  ).rejects.toMatchObject({
    kind: "unauthorized",
    status: 401
  });

  await expect(
    api.logout(badRt)
  ).rejects.toMatchObject({
    kind: "unauthorized",
    status: 401
  });
});

test("trace summary real HTTP requires authentication and validates selection before database access", async () => {
  const api = createTourGuideApi({ baseUrl, timeoutMs: 2_000 });
  await expect(api.getTraceSummary!({ destination_id: "da-lat", trip_id: "00000000-0000-4000-8000-000000000001" })).rejects.toMatchObject({ kind: "unauthorized", status: 401 });

  // Ephemeral test-only signing key matches this isolated server; no database fixture or login bypass in the app.
  const now = Math.floor(Date.now() / 1000);
  const header = Buffer.from(JSON.stringify({ alg: "HS256", typ: "JWT" })).toString("base64url");
  const claims = Buffer.from(JSON.stringify({ sub: "00000000-0000-4000-8000-000000000001", role: "user", jti: "synthetic-trace-validation", type: "access", iat: now, exp: now + 60 })).toString("base64url");
  const signature = createHmac("sha256", integrationAccessKey).update(`${header}.${claims}`).digest("base64url");
  const authenticated = createTourGuideApi({ baseUrl, timeoutMs: 2_000, getAccessToken: () => `${header}.${claims}.${signature}` });
  for (const query of [
    { destination_id: "da-lat" },
    { destination_id: "da-lat", trip_id: "invalid-uuid" },
    { destination_id: "", run_id: "synthetic-run" }
  ]) {
    await expect(authenticated.getTraceSummary!(query)).rejects.toMatchObject({ kind: "validation_error", status: 422 });
  }
});

test("calls the narration endpoint through the generated client", async () => {
  const api = createTourGuideApi({ baseUrl, timeoutMs: 2_000, agentTimeoutMs: 2_000 });

  await expect(api.narrate({
    destination_id: "da-lat",
    question: "When was Da Lat Railway Station built?",
    language: "en",
    mode: "short"
  })).rejects.toMatchObject({
    kind: "unauthorized",
    status: 401
  });
  await expect(api.startNarrationRun({ destination_id: "da-lat", question: "Ga Đà Lạt xây khi nào?", mode: "short" })).rejects.toMatchObject({ kind: "unauthorized", status: 401 });
  await expect(api.getNarrationRun("00000000-0000-4000-8000-000000000001", "da-lat")).rejects.toMatchObject({ kind: "unauthorized", status: 401 });
});

test("itinerary proposal generated wrappers map 401, 422, and 409 D-17 envelopes", async () => {
  const sessionId = "00000000-0000-4000-8000-000000000011";
  const proposalId = "00000000-0000-4000-8000-000000000022";
  const validDigest = "a".repeat(64);
  const unauthApi = createTourGuideApi({ baseUrl, timeoutMs: 2_000 });

  await expect(unauthApi.getItineraryProposal!(sessionId, proposalId)).rejects.toMatchObject({
    kind: "unauthorized",
    status: 401,
    message: "Authentication required"
  });
  await expect(
    unauthApi.confirmItineraryProposal!(sessionId, proposalId, {
      revision: 1,
      digest: validDigest,
      idempotency_key: "mobile-test-confirm-001"
    })
  ).rejects.toMatchObject({
    kind: "unauthorized",
    status: 401,
    message: "Authentication required"
  });
  await expect(unauthApi.cancelItineraryProposal!(sessionId, proposalId)).rejects.toMatchObject({
    kind: "unauthorized",
    status: 401,
    message: "Authentication required"
  });

  // Synthetic JWT signed with ephemeral local integrationAccessKey -> exercises real FastAPI 422 envelope
  const now = Math.floor(Date.now() / 1000);
  const header = Buffer.from(JSON.stringify({ alg: "HS256", typ: "JWT" })).toString("base64url");
  const claims = Buffer.from(
    JSON.stringify({
      sub: "00000000-0000-4000-8000-000000000001",
      role: "user",
      jti: "synthetic-proposal-validation",
      type: "access",
      iat: now,
      exp: now + 60
    })
  ).toString("base64url");
  const signature = createHmac("sha256", integrationAccessKey)
    .update(`${header}.${claims}`)
    .digest("base64url");
  const authApi = createTourGuideApi({
    baseUrl,
    timeoutMs: 2_000,
    getAccessToken: () => `${header}.${claims}.${signature}`
  });

  await expect(authApi.getItineraryProposal!("not-a-uuid", proposalId)).rejects.toMatchObject({
    kind: "validation_error",
    status: 422
  });
  await expect(
    authApi.confirmItineraryProposal!(sessionId, proposalId, {
      revision: 0,
      digest: "bad-digest",
      idempotency_key: "short"
    })
  ).rejects.toMatchObject({
    kind: "validation_error",
    status: 422
  });

  // Verify HTTP 409 D-17 conflict envelope mapping over real local HTTP through confirmItineraryProposal
  const conflictServer = Bun.serve({
    hostname: "127.0.0.1",
    port: 0,
    fetch(request) {
      const url = new URL(request.url);
      return new Response(
        JSON.stringify({
          path: url.pathname,
          timestamp: new Date().toISOString(),
          detail: "Itinerary proposal digest mismatch"
        }),
        { status: 409, headers: { "Content-Type": "application/json" } }
      );
    }
  });
  try {
    const conflictApi = createTourGuideApi({
      baseUrl: `http://127.0.0.1:${conflictServer.port}`,
      timeoutMs: 2_000
    });
    await expect(
      conflictApi.confirmItineraryProposal!(sessionId, proposalId, {
        revision: 1,
        digest: validDigest,
        idempotency_key: "mobile-test-conflict-001"
      })
    ).rejects.toMatchObject({
      kind: "conflict",
      status: 409,
      message: "Itinerary proposal digest mismatch"
    });
  } finally {
    conflictServer.stop(true);
  }
});

test("assistant chat generated wrappers enforce auth and validation envelopes", async () => {
  const sessionId = "00000000-0000-4000-8000-000000000033";
  const runId = "00000000-0000-4000-8000-000000000044";
  const unauthApi = createTourGuideApi({ baseUrl, timeoutMs: 2_000, agentTimeoutMs: 2_000 });

  await expect(unauthApi.createAssistantChatSession!({ title: "Chat du lịch" })).rejects.toMatchObject({
    kind: "unauthorized",
    status: 401
  });
  await expect(
    unauthApi.startAssistantChatRun!(sessionId, {
      content: "Hello",
      language: "auto",
      client_turn_id: "mobile-ac-turn-001"
    })
  ).rejects.toMatchObject({
    kind: "unauthorized",
    status: 401
  });
  await expect(unauthApi.getAssistantChatSession!(sessionId)).rejects.toMatchObject({
    kind: "unauthorized", status: 401
  });
  await expect(unauthApi.getAssistantChatRun!(sessionId, runId)).rejects.toMatchObject({
    kind: "unauthorized",
    status: 401
  });
  await expect(unauthApi.cancelAssistantChatRun!(sessionId, runId)).rejects.toMatchObject({
    kind: "unauthorized",
    status: 401
  });
  await expect(unauthApi.listAssistantChatTripChoices!(sessionId)).rejects.toMatchObject({
    kind: "unauthorized",
    status: 401
  });
  await expect(
    unauthApi.selectAssistantChatTrip!(sessionId, {
      selection_turn_id: "00000000-0000-4000-8000-000000000055",
      trip_id: "00000000-0000-4000-8000-000000000066"
    })
  ).rejects.toMatchObject({
    kind: "unauthorized",
    status: 401
  });

  // Synthetic JWT exercises real FastAPI 422 validation envelope on blank content / short client_turn_id.
  const now = Math.floor(Date.now() / 1000);
  const header = Buffer.from(JSON.stringify({ alg: "HS256", typ: "JWT" })).toString("base64url");
  const claims = Buffer.from(
    JSON.stringify({
      sub: "00000000-0000-4000-8000-000000000001",
      role: "user",
      jti: "synthetic-ac-validation",
      type: "access",
      iat: now,
      exp: now + 60
    })
  ).toString("base64url");
  const signature = createHmac("sha256", integrationAccessKey)
    .update(`${header}.${claims}`)
    .digest("base64url");
  const authed = createTourGuideApi({
    baseUrl,
    timeoutMs: 2_000,
    agentTimeoutMs: 2_000,
    getAccessToken: () => `${header}.${claims}.${signature}`
  });

  await expect(
    authed.startAssistantChatRun!(sessionId, {
      content: "   ",
      language: "auto",
      client_turn_id: "mobile-ac-turn-001"
    })
  ).rejects.toMatchObject({
    kind: "validation_error",
    status: 422
  });
  await expect(
    authed.startAssistantChatRun!(sessionId, {
      content: "Hello",
      language: "auto",
      client_turn_id: "short"
    })
  ).rejects.toMatchObject({
    kind: "validation_error",
    status: 422
  });
});
