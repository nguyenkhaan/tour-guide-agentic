import { expect, test } from "@playwright/test";

test("conversation hub and POI reader keep sources and continue the same UC03 session", async ({ page }, info) => {
  const stamp = "2026-11-28T00:00:00Z";
  const session = { agent_session_id: "00000000-0000-4000-8000-000000000001", destination_id: "da-lat", trip_id: null, kind: "place_qa", title: "Thuyết minh · Ga Đà Lạt", summary: null, status: "active", created_at: stamp, updated_at: stamp, archived_at: null };
  const poi = { destination_id: "da-lat", poi_id: "da-lat:poi:002", name_vi: "Ga Đà Lạt", name_en: "Da Lat Station", category: "sightseeing", tags: [], lat: 11.94, lon: 108.45, images: [], primary_image: null, source_urls: [], opening_hours_status: "unverified", price_status: "unverified", star_rating_status: "unverified", ticket_prices: [] };
  const entry = { destination_id: "da-lat", doc_id: "da-lat:doc:ga-da-lat:vi", title: "Ga Đà Lạt", poi_id: poi.poi_id, kind: "poi", language: "vi", available_languages: ["vi", "en"], tags: [], images: [], sections: [{ heading: "Giới thiệu", content: "Tài liệu kiểm thử giao diện." }], sources: [], poi };
  const citation = { chunk_id: "da-lat:chunk:synthetic", doc_id: entry.doc_id, section: "Lịch sử", source_url: "https://example.com/history", quote: "Bằng chứng tổng hợp cho kiểm thử.", source_type: "knowledge" };
  const messages: object[] = [];
  let creates = 0;
  const bodies: Record<string, unknown>[] = [];
  let result: Record<string, unknown> = {};
  await page.route("**/api/**", async (route) => {
    const request = route.request(), path = decodeURIComponent(new URL(request.url()).pathname), method = request.method();
    const json = (value: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(value) });
    if (method === "OPTIONS") return route.fulfill({ status: 204 });
    if (path === "/api/auth/login") return json({ access_token: ["synthetic", "access"].join("-"), refresh_token: ["synthetic", "refresh"].join("-"), expires_at: "2099-01-01T00:00:00Z", display_name: "Synthetic traveler" });
    if (path === "/api/destinations") return json({ items: [{ destination_id: "da-lat", name_vi: "Đà Lạt", name_en: "Da Lat", timezone: "Asia/Ho_Chi_Minh" }] });
    if (path.endsWith("/pois")) return json({ items: path.includes("da-lat") ? [poi] : [] });
    if (path.endsWith("/guide")) return json({ items: path.includes("da-lat") ? [{ ...entry, excerpt: "Tài liệu kiểm thử", source: { source_id: "test", url: citation.source_url } }] : [], next_cursor: null });
    if (path.includes("/guide/")) return json(entry);
    if (path === "/api/agent-sessions" && method === "POST") { creates++; return json(session, 201); }
    if (path === "/api/agent-sessions") return json({ items: creates ? [session] : [], has_more: false, next_cursor: null });
    if (path.endsWith("/messages")) return json({ items: messages, has_more: false, next_cursor: null });
    if (path.startsWith("/api/agent-sessions/")) return json(session);
    if (path === "/api/narration/runs" && method === "POST") {
      const body = request.postDataJSON(); bodies.push(body);
      const answer = body.mode === "detailed" ? "Bài thuyết minh chi tiết đã kiểm chứng trong fixture." : "Bài thuyết minh ngắn đã kiểm chứng trong fixture.";
      result = { run_id: "run-1", destination_id: "da-lat", language: body.language, status: "completed", answer, citations: [citation], insufficient_evidence: false, retryable: false, progress: [], poi_ids: [poi.poi_id], clarification_options: [] };
      messages.push({ message_id: `message-${bodies.length}`, agent_session_id: session.agent_session_id, role: "assistant", content: answer, citations_json: [citation], metadata_json: {}, created_at: stamp });
      return json({ run_id: "job-1", destination_id: "da-lat", status: "completed", result, progress: [] }, 202);
    }
    return json({ detail: "Synthetic fixture: unavailable" }, 503);
  });
  await page.goto("/");
  await page.getByTestId("email-input").fill("synthetic@example.test");
  await page.getByTestId("password-input").fill("synthetic-password-123");
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await page.getByTestId("bottom-tab-sessions").click();
  await expect(page.getByRole("heading", { name: "Hội thoại", exact: true })).toBeVisible();
  await expect(page.getByTestId("sessions-create")).toBeVisible();
  expect(creates).toBe(0);
  await page.screenshot({ path: info.outputPath("conversation-hub.png") });
  await page.getByRole("tab", { name: "Cẩm nang", exact: true }).click();
  await page.getByTestId("guide-card-da-lat:doc:ga-da-lat:vi").click();
  await page.getByTestId("guide-narrate-button").click();
  await expect(page.getByTestId("narration-reader")).toBeVisible();
  expect(bodies).toHaveLength(0);
  await page.getByRole("button", { name: "Tạo thuyết minh", exact: true }).click();
  await expect(page.getByText("Bài thuyết minh ngắn đã kiểm chứng trong fixture.", { exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "Mở nguồn 1: Lịch sử" })).toBeVisible();
  await page.getByRole("button", { name: "Chi tiết", exact: true }).click();
  await expect(page.getByText("Bài thuyết minh ngắn đã kiểm chứng trong fixture.", { exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "Tạo thuyết minh", exact: true }).click();
  await expect(page.getByText("Bài thuyết minh chi tiết đã kiểm chứng trong fixture.", { exact: true }).filter({ visible: true })).toBeVisible();
  await page.screenshot({ path: info.outputPath("narration-reader.png"), fullPage: true });
  await page.getByRole("button", { name: "Hỏi thêm về Ga Đà Lạt", exact: true }).click();
  await expect(page.getByLabel("Câu hỏi về địa điểm")).toBeVisible();
  await expect(page.getByText("Bài thuyết minh chi tiết đã kiểm chứng trong fixture.", { exact: true }).filter({ visible: true })).toBeVisible();
  expect(creates).toBe(1);
  expect(bodies.map((body) => body.mode)).toEqual(["short", "detailed"]);
  expect(bodies.every((body) => body.poi_id === poi.poi_id && body.intent === "knowledge")).toBe(true);
});
