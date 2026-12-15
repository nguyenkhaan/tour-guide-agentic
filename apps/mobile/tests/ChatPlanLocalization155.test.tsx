import { act, fireEvent, render, screen, waitFor } from "@testing-library/react-native";

import { createTourGuideApi, type NarrationRunResponse, type TourGuideApi } from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { NarrationConversation } from "../src/features/guide/screens/NarrationChatScreen";

const planningSubtitle = "Hỏi đáp · Lên kế hoạch";
const planningCaption = "Hỏi về điểm đến hoặc cho tôi biết bạn muốn đi đâu để cùng lên kế hoạch.";
const knowledgeCaption = "Hỏi về lịch sử, văn hóa, kiến trúc hoặc so sánh các địa điểm. Không cần tạo chuyến đi để hỏi.";
const summary = [
  "Ngân sách gồm: Lưu trú, Ăn uống, Vé tham quan, Di chuyển",
  "Nhịp độ: Thong thả",
  "Sở thích: Thiên nhiên, Thủ công",
].join("\n");

function mount(chatIntent: "auto" | "knowledge") {
  const stamp = "2026-12-02T00:00:00Z";
  const runId = "57608284-34df-4a14-8b6c-ec3b54763049";
  const response: NarrationRunResponse = {
    run_id: runId, destination_id: "da-lat", status: "completed", current_stage: "responding", progress: [],
    result: {
      run_id: runId, destination_id: "da-lat", status: "completed", language: "vi", answer: summary,
      citations: [], clarification_options: [], poi_ids: [], progress: [], insufficient_evidence: false, retryable: false,
      plan_proposal: {
        proposal_id: "e5541224-93e8-4e36-b4ec-f7bd01353f25", status: "awaiting_approval", plan_count: 1,
        plans: [{
          plan_index: 1, destination_id: "da-lat", destination_name: "Đà Lạt", adults: 2,
          start_date: "2027-01-02", end_date: "2027-01-03", budget_total_vnd: 2_000_000,
          budget_includes: ["stay", "food", "tickets", "transport"], pace: "relaxed", interests: ["nature", "craft"],
          children_ages: [], child_heights_cm: [], preferred_poi_ids: [], defaulted_fields: [], overridden_fields: [],
        }],
      },
    },
  };
  const api: TourGuideApi = {
    ...createTourGuideApi(),
    getDestinations: async () => ({ items: [{
      destination_id: "da-lat", name_vi: "Đà Lạt", name_en: "Da Lat", timezone: "Asia/Ho_Chi_Minh", data_version: "test",
    }] }),
    getDestinationPois: async () => ({
      destination_id: "da-lat", items: [], bounds: { east: 1, north: 1, south: 0, west: 0 },
    }),
    createAgentSession: async () => ({
      agent_session_id: "87db5652-dfb6-4be5-8a30-45663ac0ebab", destination_id: "da-lat", kind: "place_qa",
      legacy_general_chat: false, status: "active", created_at: stamp, updated_at: stamp,
    }),
    listSessionMessages: async () => ({ items: [], has_more: false }),
    startNarrationRun: async () => response,
  };
  render(<AuthProvider api={api}><NarrationConversation options={{ chatIntent, destinationId: "da-lat" }} /></AuthProvider>);
}

it("advertises planning in the general chat header and welcome caption", async () => {
  mount("auto");
  expect(await screen.findByText("Bạn muốn khám phá điều gì?")).toBeVisible();
  expect(screen.getByRole("header", { name: "Trợ lý du lịch" })).toBeVisible();
  expect(screen.getByText(planningSubtitle)).toHaveProp("numberOfLines", 1);
  expect(screen.getByText(planningCaption)).toBeVisible();
  expect(screen.queryByText(knowledgeCaption)).toBeNull();
});

it("keeps the destination and place Q&A caption in knowledge chat", async () => {
  mount("knowledge");
  expect(await screen.findByText("Bạn muốn khám phá điều gì?")).toBeVisible();
  expect(screen.getByRole("header", { name: "Hỏi đáp địa điểm" })).toBeVisible();
  expect(screen.getByText("Đà Lạt")).toHaveProp("numberOfLines", 1);
  expect(screen.getByText(knowledgeCaption)).toBeVisible();
  expect(screen.queryByText(planningSubtitle)).toBeNull();
  expect(screen.queryByText(planningCaption)).toBeNull();
});

it("displays the server's localized proposal text alongside approval controls", async () => {
  mount("auto");
  fireEvent.changeText(await screen.findByLabelText(/Câu hỏi|Tin nhắn/i), "Lập kế hoạch đi Đà Lạt");
  const send = screen.getByTestId("narration-send");
  await waitFor(() => expect(send).toBeEnabled());
  await act(async () => { fireEvent.press(send); });

  for (const paragraph of summary.split("\n")) {
    expect(await screen.findByText(paragraph)).toBeVisible();
  }
  expect(screen.getByRole("button", { name: "Đồng ý tạo kế hoạch" })).toBeVisible();
  expect(screen.getByText(planningSubtitle)).toBeVisible();
});
