import { fireEvent, render, screen, waitFor } from "@testing-library/react-native";

import type { TripApi } from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { TraceSummaryScreen } from "../src/features/trace/screens/TraceSummaryScreen";

const runId = "00000000-0000-4000-8000-000000000123";
const navigation = { goBack: jest.fn(), push: jest.fn() };

function show(api: Partial<TripApi>, params?: { runId: string }) {
  return render(<AuthProvider tripApi={api as TripApi}>
    <TraceSummaryScreen navigation={navigation as never} route={{ key: "trace", name: "TraceSummary", params } as never} />
  </AuthProvider>);
}

beforeEach(() => {
  navigation.push.mockClear();
  navigation.goBack.mockClear();
});

it("lists runs without a trip, switches feature tabs and opens a safe run detail", async () => {
  const listFeatureTraceRuns = jest.fn()
    .mockResolvedValueOnce({ items: [], next_offset: null })
    .mockResolvedValueOnce({ items: [{
      run_id: runId, feature: "incident", trip_id: null, destination_id: null,
      started_at: "2026-12-16T00:00:00Z", ended_at: "2026-12-16T00:01:00Z",
      event_count: 3, status: "success"
    }], next_offset: null });
  show({ listFeatureTraceRuns });
  await waitFor(() => expect(listFeatureTraceRuns).toHaveBeenCalledWith("chatbot", 20, 0));
  fireEvent.press(screen.getByText("Xử lý sự cố"));
  await waitFor(() => expect(listFeatureTraceRuns).toHaveBeenCalledWith("incident", 20, 0));
  expect(await screen.findByText("Số bước: 3 · Hoàn tất")).toBeTruthy();
  expect(screen.queryByText(runId)).toBeNull();
  fireEvent.press(screen.getByTestId(`feature-run-${runId}`));
  expect(navigation.push).toHaveBeenCalledWith("TraceSummary", { runId });
});

it("paginates the chosen feature and keeps a clear empty state", async () => {
  const run = {
    run_id: runId, feature: "chatbot", trip_id: null, destination_id: null,
    started_at: "2026-12-16T00:00:00Z", ended_at: "2026-12-16T00:01:00Z",
    event_count: 1, status: "success"
  };
  const listFeatureTraceRuns = jest.fn()
    .mockResolvedValueOnce({ items: [run], next_offset: 20 })
    .mockResolvedValueOnce({ items: [{ ...run, run_id: "00000000-0000-4000-8000-000000000124" }], next_offset: null });
  show({ listFeatureTraceRuns });
  fireEvent.press(await screen.findByText("Tải thêm"));
  await waitFor(() => expect(listFeatureTraceRuns).toHaveBeenCalledWith("chatbot", 20, 20));
  expect(screen.getAllByText("Lần xử lý")).toHaveLength(2);
});

it("opens a no-trip run through the owner-scoped detail API", async () => {
  const getFeatureTraceRun = jest.fn().mockResolvedValue({
    run_id: runId, feature: "chatbot", trip_id: null, destination_id: null,
    cost_status: "unavailable", total_api_cost_usd: null, truncated: false,
    items: [{
      event_id: "00000000-0000-4000-8000-000000000125",
      run_id: runId, feature: "chatbot", trip_id: null,
      timestamp: "2026-12-16T00:00:00Z", node: "assistant_chat_respond",
      event_type: "model_call", status: "success"
    }]
  });
  show({ getFeatureTraceRun }, { runId });
  expect(await screen.findByText("Bước: Soạn câu trả lời của trợ lý")).toBeTruthy();
  expect(getFeatureTraceRun).toHaveBeenCalledWith(runId);
  expect(screen.queryByText("Chọn chuyến đi để xem tiến trình")).toBeNull();
  fireEvent.press(screen.getByRole("button", { name: "Về Minh bạch hệ thống" }));
  expect(navigation.goBack).toHaveBeenCalledTimes(1);
});
