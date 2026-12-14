import { expect, test } from "@playwright/test";

test.describe("AssistantChatScreen route contract (pre-cutover)", () => {
  test("verifies assistant-chat session and run endpoints are reachable over API", async ({ request }) => {
    const apiBase = process.env.EXPO_PUBLIC_API_URL ?? "http://127.0.0.1:4000";
    const unauth = await request.post(`${apiBase}/api/assistant-chat/sessions`, {
      data: { title: "E2E Smoke" }
    });
    expect(unauth.status()).toBe(401);
    const body = (await unauth.json()) as Record<string, unknown>;
    expect(Object.keys(body).sort()).toEqual(["detail", "path", "timestamp"]);
  });
});
