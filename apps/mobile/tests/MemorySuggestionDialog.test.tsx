import { fireEvent, render, screen, waitFor, within } from "@testing-library/react-native";

import type { MemoryItem, MemoryProposalResult } from "../src/api/client/memoryApi";
import { AppButton } from "../src/components/AppButton";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { useMemorySuggestion } from "../src/features/profile/components/MemorySuggestionDialog";
import { memoryProposal, memorySuggestion } from "./fixtures/memorySuggestion";

const onDone = jest.fn();

function Harness({ result }: { result: MemoryProposalResult }) {
  const { offer, dialog } = useMemorySuggestion();
  return <><AppButton label="Mở đề xuất" onPress={() => offer(result, onDone)} />{dialog}</>;
}

function open(result: MemoryProposalResult) {
  render(<AuthProvider><Harness result={result} /></AuthProvider>);
  fireEvent.press(screen.getByRole("button", { name: "Mở đề xuất" }));
  return within(screen.getByTestId("memory-suggestion-dialog"));
}

function json(body: unknown, status: number) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

afterEach(() => {
  jest.restoreAllMocks();
  onDone.mockClear();
});

it("explains why the destination is unsupported without offering to save or apply it", () => {
  const fetchSpy = jest.spyOn(global, "fetch");
  const message = "Điểm đến trong sở thích chưa được hỗ trợ. Ứng dụng hỗ trợ Đà Lạt, Nha Trang.";
  const dialog = open({ status: "needs_clarification", proposals: [], message });
  expect(dialog.getByText(message)).toBeTruthy();
  expect(dialog.queryByRole("button", { name: "Đồng ý lưu" })).toBeNull();
  expect(dialog.queryByRole("button", { name: "Chỉ dùng cho chuyến này" })).toBeNull();
  fireEvent.press(dialog.getByRole("button", { name: "Tiếp tục" }));
  expect(onDone).toHaveBeenCalledTimes(1);
  expect(fetchSpy).not.toHaveBeenCalled();
});

it("previews the original statement, scope and retention and saves one proposal at a time", async () => {
  const first = memoryProposal({ scope: "destination", destination_id: "da-lat" });
  const second = memoryProposal({ proposal_id: "second", source: "Tôi thích ăn mì" });
  const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValueOnce(json({}, 201))
    .mockResolvedValueOnce(new Response(null, { status: 204 }));
  const dialog = open(memorySuggestion(first, second));
  expect(dialog.getByText("“Tôi ăn chay”")).toBeTruthy();
  expect(dialog.queryByRole("button", { name: "Chỉ dùng cho chuyến này" })).toBeNull();
  expect(dialog.getByText("Phạm vi")).toBeTruthy();
  expect(dialog.getByText("Đà Lạt")).toBeTruthy();
  expect(dialog.getByText("90 ngày")).toBeTruthy();
  expect(fetchSpy).not.toHaveBeenCalled();
  fireEvent.press(dialog.getByRole("button", { name: "Đồng ý lưu" }));
  expect(await screen.findByText("“Tôi thích ăn mì”")).toBeTruthy();
  const confirmed = fetchSpy.mock.calls[0][0] as Request;
  expect(new URL(confirmed.url).pathname).toBe("/api/memory/proposals/" + first.proposal_id + "/confirm");
  await expect(confirmed.json()).resolves.toEqual({ consent_to_sensitive_storage: false });
  fireEvent.press(screen.getByRole("button", { name: "Không lưu" }));
  expect(onDone).not.toHaveBeenCalled();
  await waitFor(() => expect(onDone).toHaveBeenCalledTimes(1));
  const skipped = fetchSpy.mock.calls[1][0] as Request;
  expect(skipped.method).toBe("DELETE");
  expect(new URL(skipped.url).pathname).toBe("/api/memory/proposals/second");
});

it("saves sensitive memory only after the separate consent action", async () => {
  const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValueOnce(json({}, 201));
  const dialog = open(memorySuggestion(memoryProposal({
    kind: "dietary_allergy", source: "Tôi dị ứng với đậu phộng", value: { item: "đậu phộng", label_vi: "Đậu phộng" },
    sensitivity: "sensitive", requires_sensitive_consent: true, retention_days: 30
  })));
  fireEvent.press(dialog.getByRole("button", { name: "Đồng ý lưu" }));
  expect(dialog.getByText("Lưu thông tin nhạy cảm?")).toBeTruthy();
  fireEvent.press(dialog.getByRole("button", { name: "Quay lại" }));
  expect(fetchSpy).not.toHaveBeenCalled();
  fireEvent.press(dialog.getByRole("button", { name: "Đồng ý lưu" }));
  fireEvent.press(dialog.getByRole("button", { name: "Xác nhận lưu" }));
  expect(await screen.findByText("Đã lưu sở thích.")).toBeTruthy();
  await expect((fetchSpy.mock.calls[0][0] as Request).json()).resolves.toEqual({ consent_to_sensitive_storage: true });
  fireEvent.press(screen.getByRole("button", { name: "Tiếp tục" }));
  expect(onDone).toHaveBeenCalledTimes(1);
  expect(screen.queryByText("“Tôi dị ứng với đậu phộng”")).toBeNull();
});

it("asks the user to select which existing item to replace and sends its version", async () => {
  const existing: MemoryItem = {
    memory_id: "old-pace", kind: "pace", scope: "global", sensitivity: "normal",
    value: { preferred_pace: "moderate", max_walking_km_per_day: 4 }, source: "Sở thích trước đây",
    created_at: "2026-11-26T00:00:00Z", updated_at: "2026-11-26T00:00:00.123456Z", expires_at: "2099-01-01T00:00:00Z"
  };
  const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValueOnce(json({}, 201));
  const dialog = open(memorySuggestion(memoryProposal({
    kind: "pace", source: "Tôi thích lịch trình nhẹ nhàng", value: { preferred_pace: "relaxed" },
    conflicting_memory_ids: [existing.memory_id], conflicting_memories: [existing]
  })));
  expect(dialog.getByRole("button", { name: "Lưu thay thế" })).toBeDisabled();
  expect(dialog.getByText("Đi bộ tối đa 4 km mỗi ngày")).toBeTruthy();
  fireEvent.press(dialog.getByRole("radio"));
  fireEvent.press(dialog.getByRole("button", { name: "Lưu thay thế" }));
  await screen.findByText("Đã lưu sở thích.");
  await expect((fetchSpy.mock.calls[0][0] as Request).json()).resolves.toEqual({
    consent_to_sensitive_storage: false, replace_memory_id: existing.memory_id, expected_updated_at: existing.updated_at
  });
});

it.each([404, 409])("clears the stale preview and lets the user continue when saving returns %s", async (code) => {
  const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValueOnce(json({ detail: "Private failure" }, code));
  const dialog = open(memorySuggestion(memoryProposal({ source: "Câu gốc tổng hợp" })));
  fireEvent.press(dialog.getByRole("button", { name: "Đồng ý lưu" }));
  await screen.findByText(/nêu lại sở thích để nhận đề xuất mới/);
  expect(screen.queryByText("“Câu gốc tổng hợp”")).toBeNull();
  expect(screen.queryByText("Private failure")).toBeNull();
  fireEvent.press(screen.getByRole("button", { name: "Tiếp tục" }));
  expect(onDone).toHaveBeenCalledTimes(1);
  expect(fetchSpy).toHaveBeenCalledTimes(1);
});

it("skips expired proposals without exposing their content or sending a request", () => {
  const fetchSpy = jest.spyOn(global, "fetch");
  const dialog = open(memorySuggestion(memoryProposal({ confirmation_expires_at: "2000-01-01T00:00:00Z" })));
  expect(dialog.queryByText("“Tôi ăn chay”")).toBeNull();
  expect(dialog.getByText(/Đề xuất đã hết hạn/)).toBeTruthy();
  fireEvent.press(dialog.getByRole("button", { name: "Tiếp tục" }));
  expect(onDone).toHaveBeenCalledTimes(1);
  expect(fetchSpy).not.toHaveBeenCalled();
});

it("turns a notice-only result into an inline conversation note instead of a blocking modal", () => {
  const onDecision = jest.fn();
  function ChatHarness() {
    const { offer, dialog } = useMemorySuggestion();
    const message = "Phần thông tin sức khỏe hoặc cá nhân trong tin nhắn chưa được dùng để lập kế hoạch và không được lưu.";
    return <><AppButton label="Mở đề xuất" onPress={() => offer({ status: "needs_clarification", proposals: [], message }, onDone, onDecision)} />{dialog}</>;
  }
  render(<AuthProvider><ChatHarness /></AuthProvider>);
  fireEvent.press(screen.getByRole("button", { name: "Mở đề xuất" }));
  expect(screen.queryByTestId("memory-suggestion-dialog")).toBeNull();
  expect(onDecision).toHaveBeenCalledWith(expect.stringMatching(/^memory-notice-/), expect.stringContaining("không được lưu"));
  expect(onDone).toHaveBeenCalledTimes(1);
});
