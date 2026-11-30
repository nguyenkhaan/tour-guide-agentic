import { fireEvent, render, screen, waitFor } from "@testing-library/react-native";
import type { MemoryApi, MemoryItem, MemoryProposal } from "../src/api/client/memoryApi";
import type { TourGuideApi } from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { MemoryListScreen } from "../src/features/profile/screens/MemoryListScreen";
import { PrivacyCenterScreen } from "../src/features/profile/screens/PrivacyCenterScreen";

const date = "2026-11-27T00:00:00Z";
const item: MemoryItem = { memory_id: "memory-1", kind: "general_note", value: { note: "Thích bảo tàng" }, scope: "global", sensitivity: "normal", source: "Tôi thích bảo tàng", created_at: date, updated_at: date, expires_at: "2027-02-25T00:00:00Z" };
const proposal: MemoryProposal = { proposal_id: "proposal-1", kind: item.kind, value: item.value, scope: item.scope, sensitivity: item.sensitivity, source: item.source, created_at: date, confirmation_expires_at: "2026-11-27T00:15:00Z", proposed_expires_at: item.expires_at, requires_sensitive_consent: false, retention_days: 90, conflicting_memories: [], conflicting_memory_ids: [], available_actions: ["save", "discard"] };
const page = (items: MemoryItem[], next_cursor?: string) => ({ items, next_cursor, has_more: Boolean(next_cursor) });
const navigation = { goBack: jest.fn(), navigate: jest.fn(), getParent: jest.fn() };
const api = { getDestinations: jest.fn().mockResolvedValue({ items: [] }) } as unknown as TourGuideApi;
function fixture() {
  return { listMemory: jest.fn().mockResolvedValue(page([])), proposeMemory: jest.fn().mockResolvedValue({ status: "proposed", proposals: [proposal], message: "" }), getMemoryProposal: jest.fn().mockResolvedValue(proposal), applyMemoryToTrip: jest.fn().mockResolvedValue({}), declineMemoryProposal: jest.fn().mockResolvedValue(undefined), confirmMemoryProposal: jest.fn().mockResolvedValue(item), deleteMemory: jest.fn().mockResolvedValue(undefined) };
}

it("loads a routed proposal and applies trip-only with its bound version", async () => {
  const memory = fixture();
  memory.getMemoryProposal.mockResolvedValue({ ...proposal, trip_id: "trip-1", trip_version: 4, available_actions: ["trip_only", "discard"] });
  render(<AuthProvider api={api} memoryApi={memory as unknown as MemoryApi}><MemoryListScreen navigation={navigation as never} route={{ key: "memory", name: "MemoryList", params: { proposalIds: [proposal.proposal_id] } } as never} /></AuthProvider>);
  fireEvent.press(await screen.findByText("Chỉ dùng cho chuyến đi này"));
  await waitFor(() => expect(memory.applyMemoryToTrip).toHaveBeenCalledWith(proposal.proposal_id, { expected_version: 4 }));
  expect(memory.getMemoryProposal).toHaveBeenCalledWith(proposal.proposal_id);
  expect(memory.confirmMemoryProposal).not.toHaveBeenCalled();
  await waitFor(() => expect(screen.queryByTestId("memory-suggestion")).toBeNull());
});

it("loads subsequent memory pages and saves proposals only after explicit confirmation", async () => {
  const memory = fixture();
  memory.listMemory.mockResolvedValueOnce(page([], "next")).mockResolvedValueOnce(page([]));
  render(<AuthProvider api={api} memoryApi={memory as unknown as MemoryApi}><MemoryListScreen navigation={navigation as never} route={{ key: "memory", name: "MemoryList" } as never} /></AuthProvider>);
  fireEvent.press(await screen.findByText("Thêm sở thích"));
  expect(memory.listMemory).toHaveBeenLastCalledWith({ limit: 100, cursor: "next" });
  fireEvent.changeText(screen.getByLabelText("Sở thích mới"), item.source);
  fireEvent.press(screen.getByText("Xem đề xuất"));
  fireEvent.press(await screen.findByText("Lưu sở thích"));
  expect(memory.confirmMemoryProposal).not.toHaveBeenCalled();
  fireEvent.press(screen.getByText("Xác nhận lưu"));
  await waitFor(() => expect(memory.confirmMemoryProposal).toHaveBeenCalledWith(proposal.proposal_id, { consent_to_sensitive_storage: false }));
  expect(await screen.findByTestId("memory-memory-1")).toBeTruthy();
});

it("requires confirmation and verifies that saved memory is empty after deletion", async () => {
  const memory = fixture();
  memory.listMemory.mockResolvedValueOnce(page([item], "next")).mockResolvedValueOnce(page([{ ...item, memory_id: "memory-2" }])).mockResolvedValueOnce(page([]));
  render(<AuthProvider api={api} memoryApi={memory as unknown as MemoryApi}><PrivacyCenterScreen navigation={navigation as never} route={{ key: "privacy", name: "PrivacyCenter" } as never} /></AuthProvider>);
  fireEvent.press(screen.getByText("Xóa toàn bộ sở thích"));
  expect(memory.deleteMemory).not.toHaveBeenCalled();
  fireEvent.press(screen.getByText("Xóa sở thích"));
  expect(await screen.findByText("Không còn sở thích đã lưu.")).toBeTruthy();
  expect(memory.deleteMemory.mock.calls).toEqual([["memory-1"], ["memory-2"]]);
  expect(memory.listMemory).toHaveBeenCalledTimes(3);
});
