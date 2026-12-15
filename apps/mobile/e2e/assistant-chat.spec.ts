import { expect, test } from "@playwright/test";

test.describe("AssistantChatScreen route & trip selection contracts (pre-cutover)", () => {
  test("verifies assistant-chat session, run, trip-choices, and trip-selection endpoints enforce auth", async ({
    request
  }) => {
    const apiBase = process.env.EXPO_PUBLIC_API_URL ?? "http://127.0.0.1:4000";
    const fakeSession = "00000000-0000-4000-8000-000000000033";

    const unauthCreate = await request.post(`${apiBase}/api/assistant-chat/sessions`, {
      data: { title: "E2E Smoke" }
    });
    expect(unauthCreate.status()).toBe(401);
    const body = (await unauthCreate.json()) as Record<string, unknown>;
    expect(Object.keys(body).sort()).toEqual(["detail", "path", "timestamp"]);

    const unauthChoices = await request.get(
      `${apiBase}/api/assistant-chat/sessions/${fakeSession}/trip-choices`
    );
    expect(unauthChoices.status()).toBe(401);

    const unauthSelect = await request.post(
      `${apiBase}/api/assistant-chat/sessions/${fakeSession}/trip-selection`,
      {
        data: {
          selection_turn_id: "00000000-0000-4000-8000-000000000055",
          trip_id: "00000000-0000-4000-8000-000000000066"
        }
      }
    );
    expect(unauthSelect.status()).toBe(401);

    const fakeProposal = "00000000-0000-4000-8000-000000000077";
    const proposalBase = `${apiBase}/api/agent-sessions/${fakeSession}/itinerary-proposals/${fakeProposal}`;
    expect((await request.get(proposalBase)).status()).toBe(401);
    expect((await request.post(`${proposalBase}/confirm`, { data: {
      revision: 1, digest: "a".repeat(64), idempotency_key: "e2e-preview-confirm"
    } })).status()).toBe(401);
    expect((await request.post(`${proposalBase}/cancel`)).status()).toBe(401);

  });
});
