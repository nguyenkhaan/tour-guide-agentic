import { expect, test } from "@playwright/test";
import { assertDomGeometry, assertTouchTarget44, createInitialState, installMockApi, loginThroughUi } from "./support/tripMockApi";
import { checkVoiceDraft, installVoiceFixture } from "./support/voiceInput";

test("contextual assistant: consent, follow-up, comparison, real job stages, failure and history", async ({ page }, testInfo) => {
  await installVoiceFixture(page);
  const stamp = "2026-11-22T00:00:00Z";
  const session = { agent_session_id: "00000000-0000-4000-8000-000000000001", trip_id: null, destination_id: "da-lat", title: "Hỏi đáp · Ga Đà Lạt", summary: null, status: "active", created_at: stamp, updated_at: stamp, archived_at: null };
  const messages: Record<string, unknown>[] = [];
  let creates = 0;
  let calls = 0;
  let polls = 0;
  let published = false;
  let submitted: Record<string, unknown> = {};
  let result: Record<string, unknown> = {};
  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const method = request.method();
    const json = (body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (method === "OPTIONS") return route.fulfill({ status: 204, headers: { "access-control-allow-origin": "*", "access-control-allow-methods": "GET,POST,PATCH,OPTIONS", "access-control-allow-headers": "*" } });
    if (path === "/api/auth/login") return json({ access_token: ["synthetic", "access"].join("-"), refresh_token: ["synthetic", "refresh"].join("-"), token_type: "bearer", expires_at: "2026-12-31T00:00:00Z", email: "traveler.e2e@example.com", display_name: "Test traveler", role: "user", status: "active" });
    if (path === "/api/destinations") return json({ items: [{ destination_id: "da-lat", name_vi: "Đà Lạt", name_en: "Da Lat", timezone: "Asia/Ho_Chi_Minh", data_version: "v1" }] });
    if (path === "/api/destinations/da-lat/pois") return json({ destination_id: "da-lat", items: [
      { poi_id: "da-lat:poi:002", destination_id: "da-lat", name_vi: "Ga Đà Lạt", name_en: "Da Lat Railway Station", lat: 11.94, lon: 108.45 },
      { poi_id: "da-lat:poi:006", destination_id: "da-lat", name_vi: "Chùa Linh Phước", name_en: "Linh Phuoc Pagoda", lat: 11.94, lon: 108.5 }
    ] });
    if (path === "/api/agent-sessions" && method === "POST") { creates++; return json(session, 201); }
    if (path === "/api/agent-sessions") return json({ items: creates ? [session] : [], has_more: false, next_cursor: null });
    if (path.endsWith("/messages")) return json({ items: messages, has_more: false, next_cursor: null });
    if (path === `/api/agent-sessions/${session.agent_session_id}`) return json(session);
    if (path === "/api/narration/runs" && method === "POST") {
      submitted = request.postDataJSON(); calls++; polls = 0; published = false;
      expect(submitted.destination_id).toBe("da-lat");
      expect(submitted.agent_session_id).toBe(session.agent_session_id);
      expect(submitted.language).toBe("auto");
      expect(submitted.intent).toBe("auto");
      expect(submitted).not.toHaveProperty("latitude");
      expect(submitted).not.toHaveProperty("longitude");
      const text = String(submitted.question);
      const compare = text.startsWith("Compare");
      const fail = text.startsWith("Trigger");
      const missing = text.startsWith("Unknown");
      const unavailable = text.startsWith("Quota");
      const technical = fail || unavailable;
      const answer = missing ? "Chưa đủ bằng chứng để trả lời chi tiết này." : compare ? "Ga Đà Lạt and Chùa Linh Phước have different architectural features." : text.includes("architecture") ? "The station has three pointed roofs." : "Da Lat Railway Station was completed in 1938.";
      const ids = compare ? ["da-lat:poi:002", "da-lat:poi:006"] : ["da-lat:poi:002"];
      result = { run_id: `result-${calls}`, destination_id: "da-lat", language: "en", status: unavailable ? "provider_unavailable" : fail ? "generation_failed" : missing ? "insufficient_evidence" : "completed", answer: technical ? null : answer, citations: technical || missing ? [] : [{ chunk_id: "da-lat:chunk:1", doc_id: "da-lat:doc:ga:en", section: "History", quote: "The station was completed in 1938.", source_url: "https://example.com/history", source_type: "knowledge" }], insufficient_evidence: missing, retryable: technical, poi_ids: ids, clarification_options: [], progress: [{ stage: "retrieving" }, { stage: "generating" }, { stage: "checking_citation" }, { stage: "responding" }] };
      return json({ run_id: `job-${calls}`, destination_id: "da-lat", status: "running", current_stage: "retrieving", progress: [{ stage: "retrieving" }], result: null }, 202);
    }
    if (path.startsWith("/api/narration/runs/")) {
      polls++;
      if (polls < 3) return json({ run_id: `job-${calls}`, destination_id: "da-lat", status: "running", current_stage: polls === 1 ? "generating" : "checking_citation", progress: [], result: null });
      if (!published && result.answer) {
        messages.push(
          { message_id: `user-${calls}`, agent_session_id: session.agent_session_id, role: "user", content: submitted.question, created_at: stamp, citations_json: [], metadata_json: { poi_ids: result.poi_ids } },
          { message_id: `assistant-${calls}`, agent_session_id: session.agent_session_id, role: "assistant", content: result.answer, created_at: stamp, citations_json: result.citations }
        );
        published = true;
      }
      return json({ run_id: `job-${calls}`, destination_id: "da-lat", status: "completed", current_stage: "responding", progress: [], result });
    }
    return json({ items: [], next_cursor: null, has_more: false });
  });
  await page.goto("/", { waitUntil: "networkidle" });
  await page.getByTestId("email-input").fill("traveler.e2e@example.com");
  await page.getByTestId("password-input").fill(["synthetic", "password", "123"].join("-"));
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await page.getByTestId("bottom-tab-sessions").click();
  await page.getByTestId("sessions-create").click();
  await expect(page.getByText("Bạn muốn khám phá điều gì?", { exact: true })).toBeVisible();
  expect(creates).toBe(0);
  await checkVoiceDraft(page, "Câu hỏi về địa điểm", "narration-send");
  expect(creates).toBe(0);
  expect(calls).toBe(0);
  await page.getByRole("button", { name: "Tôi đang ở đây", exact: true }).click();
  await page.getByRole("button", { name: "Không, chọn thủ công", exact: true }).click();
  await page.getByRole("button", { name: "Ga Đà Lạt", exact: true }).click();
  const input = page.getByLabel("Câu hỏi về địa điểm", { exact: true });
  await input.fill("When was Ga Đà Lạt completed?");
  await page.getByTestId("narration-send").click();
  await expect(page.getByText("Đang kiểm tra nguồn…", { exact: true })).toBeVisible();
  await expect(page.getByText("Da Lat Railway Station was completed in 1938.", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Xem nguồn 1: History", exact: true }).click();
  await expect(page.getByRole("link", { name: "Mở nguồn 1: History" })).toBeVisible();
  await page.getByRole("button", { name: "Đóng nguồn", exact: true }).click();
  await expect(page.getByRole("button", { name: "Đóng nguồn", exact: true })).not.toBeVisible();
  await expect(input).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("contextual-assistant.png") });
  const box = await input.boundingBox();
  expect(box).not.toBeNull();
  expect(box!.y + box!.height).toBeLessThanOrEqual(page.viewportSize()!.height);
  await input.fill("What is special about its architecture?");
  await page.getByTestId("narration-send").click();
  await expect(page.getByText("The station has three pointed roofs.", { exact: true })).toBeVisible();
  expect(submitted.poi_ids).toEqual(["da-lat:poi:002"]);
  await input.fill("Compare Ga Đà Lạt and Chùa Linh Phước");
  await page.getByTestId("narration-send").click();
  await expect(page.getByText("Ga Đà Lạt and Chùa Linh Phước have different architectural features.", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: /Đổi ngữ cảnh: Ga Đà Lạt và Chùa Linh Phước/ })).toBeVisible();
  await input.fill("Trigger technical error");
  await page.getByTestId("narration-send").click();
  await expect(page.getByText(/Đây là lỗi xử lý, không phải kết luận kho thiếu thông tin/)).toBeVisible();
  await expect(input).toHaveValue("Trigger technical error");
  await input.fill("Unknown date outside evidence");
  await page.getByTestId("narration-send").click();
  await expect(page.getByText("Chưa đủ bằng chứng để trả lời chi tiết này.", { exact: true })).toBeVisible();
  await input.fill("Quota temporarily unavailable");
  await page.getByTestId("narration-send").click();
  await expect(page.getByText(/Dịch vụ trả lời tạm thời gián đoạn/)).toBeVisible();
  await expect(input).toHaveValue("Quota temporarily unavailable");
  await page.getByRole("button", { name: "Thử lại câu hỏi", exact: true }).click();
  await expect(page.getByText(/Dịch vụ trả lời tạm thời gián đoạn/)).toBeVisible();
  await page.getByTestId("narration-more").click();
  await page.getByTestId("assistant-history").click();
  await page.getByText(session.title, { exact: true }).click();
  const restoredAnswer = page.getByText("The station has three pointed roofs.", { exact: true }).filter({ visible: true });
  await restoredAnswer.scrollIntoViewIfNeeded();
  await expect(restoredAnswer).toBeVisible();
  expect(creates).toBe(1);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true);
});

test("transient preferred-stop overflow leaves the existing proposal actionable", async ({ page }, testInfo) => {
  const stamp = "2026-12-02T00:00:00Z";
  const session = {
    agent_session_id: "87db5652-dfb5-4be5-8a30-45663ac0ebab", destination_id: "da-lat",
    trip_id: null, kind: "place_qa", status: "active", title: "Kế hoạch Đà Lạt",
    created_at: stamp, updated_at: stamp,
  };
  const proposalId = "e5541224-93e7-4e36-b4ec-f7bd01353f25";
  const question = "Thêm Hồ Xuân Hương vào kế hoạch 1.";
  const overflow = "Kế hoạch 1 chỉ có thể có tối đa 20 điểm ưu tiên. Vui lòng bỏ bớt ít nhất một điểm rồi thử lại.";
  const proposal = {
    proposal_id: proposalId, plan_count: 1, status: "awaiting_approval",
    plans: [{ plan_index: 1, destination_id: "da-lat", destination_name: "Đà Lạt",
      start_date: "2026-12-20", end_date: "2026-12-22", adults: 2, budget_total_vnd: 5_000_000, lodging_mode: "auto" }],
  };
  let historyReads = 0;
  await installMockApi(page, createInitialState());
  await page.route("**/api/agent-sessions**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/messages")) {
      historyReads++;
      await route.fulfill({ json: { items: [{
        message_id: "prior-proposal", agent_session_id: session.agent_session_id, role: "assistant",
        content: "Đây là đề xuất cho chuyến đi Đà Lạt.", created_at: stamp, plan_proposal: proposal,
      }], has_more: false } });
    } else {
      await route.fulfill({ json: path.endsWith(session.agent_session_id) ? session : { items: [session], has_more: false } });
    }
  });
  await page.route("**/api/narration/runs", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    const body = route.request().postDataJSON();
    const isApproval = body.action === "approve_plan";
    const result = {
      run_id: isApproval ? "approval-run" : "overflow-run", destination_id: "da-lat",
      language: "vi", status: isApproval ? "completed" : "needs_clarification",
      answer: isApproval ? "Đã xác nhận đề xuất." : overflow, citations: [],
      insufficient_evidence: false, retryable: false, persisted: isApproval ? null : false,
      progress: isApproval ? [] : [{ stage: "clarifying" }],
    };
    await route.fulfill({ status: 202, json: { run_id: result.run_id, destination_id: "da-lat", status: "completed", progress: [], result } });
  });

  await loginThroughUi(page);
  await page.getByTestId("bottom-tab-sessions").tap();
  await page.getByText(session.title, { exact: true }).tap();
  const approve = page.getByTestId(`chat-plan-approve-${proposalId}`);
  const cancel = page.getByTestId(`chat-plan-cancel-${proposalId}`);
  await expect(approve).toBeEnabled();
  const readsBefore = historyReads;
  const composer = page.getByLabel("Câu hỏi về địa điểm", { exact: true });
  await composer.fill(question);
  await page.getByTestId("narration-send").tap();

  await expect(page.getByText(overflow, { exact: true })).toBeVisible();
  await expect(composer).toHaveValue("");
  await expect(page.getByRole("button", { name: "Tải lại lịch sử" })).toHaveCount(0);
  await expect(approve).toBeEnabled();
  await expect(cancel).toBeEnabled();
  expect(historyReads).toBe(readsBefore);
  await assertDomGeometry(page);
  await assertTouchTarget44(approve, "Approve proposal");
  await assertTouchTarget44(cancel, "Cancel proposal");
  const evidence = process.env.PIPELINE_SCREENSHOT_DIR;
  const file = `preferred-stop-overflow-${testInfo.project.name}.png`;
  await page.screenshot({ path: evidence ? `${evidence}/${file}` : testInfo.outputPath(file) });

  const approval = page.waitForRequest((request) => request.method() === "POST" && new URL(request.url()).pathname === "/api/narration/runs");
  await approve.tap();
  expect((await approval).postDataJSON()).toMatchObject({ action: "approve_plan", proposal_id: proposalId });
});

test("place QA scope gate: Hello/Thanks return scope notice without losing POI follow-up context", async ({ page }) => {
  const stamp = "2026-12-15T00:00:00Z";
  const scopeNotice = "Tôi chỉ hỗ trợ hỏi đáp về địa điểm. Vui lòng đặt câu hỏi liên quan đến địa điểm.";
  const session = {
    agent_session_id: "00000000-0000-4000-8000-000000000099",
    trip_id: null,
    destination_id: "da-lat",
    kind: "place_qa",
    title: "Hỏi đáp · Ga Đà Lạt",
    summary: null,
    status: "active",
    created_at: stamp,
    updated_at: stamp,
    archived_at: null,
  };
  const messages: Record<string, unknown>[] = [];
  let seq = 0;
  let lastSubmitted: Record<string, unknown> = {};

  await installMockApi(page, createInitialState());
  await page.route("**/api/destinations/da-lat/pois", async (route) => {
    await route.fulfill({
      json: {
        destination_id: "da-lat",
        items: [
          { poi_id: "da-lat:poi:002", destination_id: "da-lat", name_vi: "Ga Đà Lạt", name_en: "Da Lat Railway Station", lat: 11.94, lon: 108.45 },
        ],
      },
    });
  });
  await page.route("**/api/agent-sessions**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (route.request().method() === "POST") {
      await route.fulfill({ status: 201, json: session });
      return;
    }
    if (path.endsWith("/messages")) {
      await route.fulfill({ json: { items: messages, has_more: false, next_cursor: null } });
      return;
    }
    await route.fulfill({ json: path.endsWith(session.agent_session_id) ? session : { items: [session], has_more: false, next_cursor: null } });
  });
  await page.route("**/api/narration/runs**", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    lastSubmitted = route.request().postDataJSON();
    seq += 1;
    const text = String(lastSubmitted.question);
    const runId = `scope-run-${seq}`;
    const ts = `2026-12-15T00:0${seq}:00Z`;
    if (text === "Hello" || text === "Cảm ơn") {
      const result = {
        run_id: runId,
        destination_id: "da-lat",
        language: "vi",
        status: "completed",
        outcome: "out_of_scope",
        answer: scopeNotice,
        citations: [],
        insufficient_evidence: false,
        retryable: false,
        poi_ids: [],
        clarification_options: [],
        progress: [{ stage: "responding" }],
      };
      messages.push(
        { message_id: `u-${seq}`, agent_session_id: session.agent_session_id, role: "user", content: text, created_at: ts, citations_json: [], metadata_json: { outcome: "out_of_scope", intent: "out_of_scope" }, run_id: runId },
        { message_id: `a-${seq}`, agent_session_id: session.agent_session_id, role: "assistant", content: scopeNotice, created_at: `2026-12-15T00:0${seq}:01Z`, citations_json: [], metadata_json: { outcome: "out_of_scope", intent: "out_of_scope" }, run_id: runId }
      );
      await route.fulfill({ status: 202, json: { run_id: runId, destination_id: "da-lat", status: "completed", current_stage: "responding", progress: result.progress, result } });
      return;
    }
    if (text === "Provider fault") {
      const result = {
        run_id: runId,
        destination_id: "da-lat",
        language: "vi",
        status: "provider_unavailable",
        outcome: null,
        answer: null,
        citations: [],
        insufficient_evidence: false,
        retryable: true,
        poi_ids: [],
        clarification_options: [],
        progress: [],
      };
      await route.fulfill({ status: 202, json: { run_id: runId, destination_id: "da-lat", status: "failed", current_stage: "responding", progress: [], result } });
      return;
    }
    const answerText = text.includes("Kiến trúc") ? "Ga Đà Lạt có ba mái hình chóp đặc trưng." : "Ga Đà Lạt hoàn thành năm 1938.";
    const citations = [{ chunk_id: "da-lat:chunk:1", doc_id: "da-lat:doc:ga:vi", section: "Lịch sử", quote: "Ga hoàn thành năm 1938.", source_url: "https://example.com/history", source_type: "knowledge" }];
    const result = {
      run_id: runId,
      destination_id: "da-lat",
      language: "vi",
      status: "completed",
      outcome: "knowledge",
      answer: answerText,
      citations,
      insufficient_evidence: false,
      retryable: false,
      poi_ids: ["da-lat:poi:002"],
      clarification_options: [],
      progress: [{ stage: "retrieving" }, { stage: "generating" }, { stage: "checking_citation" }, { stage: "responding" }],
    };
    messages.push(
      { message_id: `u-${seq}`, agent_session_id: session.agent_session_id, role: "user", content: text, created_at: ts, citations_json: [], metadata_json: { outcome: "knowledge", poi_ids: ["da-lat:poi:002"] }, run_id: runId },
      { message_id: `a-${seq}`, agent_session_id: session.agent_session_id, role: "assistant", content: answerText, created_at: `2026-12-15T00:0${seq}:01Z`, citations_json: citations, metadata_json: { outcome: "knowledge", poi_ids: ["da-lat:poi:002"] }, run_id: runId }
    );
    await route.fulfill({ status: 202, json: { run_id: runId, destination_id: "da-lat", status: "completed", current_stage: "responding", progress: result.progress, result } });
  });

  await loginThroughUi(page);
  await page.getByTestId("bottom-tab-sessions").click();
  await page.getByText(session.title, { exact: true }).click();
  const input = page.getByLabel("Câu hỏi về địa điểm", { exact: true });

  // 1. Hello -> fixed scope notice, no citation button, no insufficient-evidence copy
  await input.fill("Hello");
  await page.getByTestId("narration-send").click();
  await expect(page.getByText(scopeNotice, { exact: true })).toBeVisible();
  await expect(page.getByTestId("place-qa-scope-notice")).toHaveCount(1);
  await expect(page.getByText(/Chưa đủ bằng chứng/)).toHaveCount(0);

  // 2. Mixed Hello + POI question -> grounded cited answer
  await input.fill("Hello, Ga Đà Lạt hoàn thành năm nào?");
  await page.getByTestId("narration-send").click();
  await expect(page.getByText("Ga Đà Lạt hoàn thành năm 1938.", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Xem nguồn 1: Lịch sử" }).first()).toBeVisible();

  // 3. Cảm ơn -> fixed scope notice
  await input.fill("Cảm ơn");
  await page.getByTestId("narration-send").click();
  await expect(page.getByTestId("place-qa-scope-notice")).toHaveCount(2);

  // 4. Follow-up after Cảm ơn preserves Ga Đà Lạt POI scope
  await input.fill("Kiến trúc của nó có gì đặc biệt?");
  await page.getByTestId("narration-send").click();
  await expect(page.getByText("Ga Đà Lạt có ba mái hình chóp đặc trưng.", { exact: true })).toBeVisible();
  expect(lastSubmitted.poi_ids).toEqual(["da-lat:poi:002"]);

  // 5. Provider error -> retry error without false insufficient evidence
  await input.fill("Provider fault");
  await page.getByTestId("narration-send").click();
  await expect(page.getByText(/Dịch vụ trả lời tạm thời gián đoạn/)).toBeVisible();
});
