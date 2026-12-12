import { Button, Text } from "react-native";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react-native";
import type { MemoryApi, MemoryItem, MemoryProposal } from "../src/api/client/memoryApi";
import type { TourGuideApi } from "../src/api/client/tourGuideApi";
import { AuthProvider, useAuth } from "../src/features/auth/AuthContext";
import { MemoryListScreen } from "../src/features/profile/screens/MemoryListScreen";
import { PrivacyCenterScreen } from "../src/features/profile/screens/PrivacyCenterScreen";

jest.mock("@react-navigation/native", () => ({ ...jest.requireActual("@react-navigation/native"), useIsFocused: () => true }));

const date = "2026-11-27T00:00:00Z";
const item: MemoryItem = { memory_id: "memory-1", kind: "general_note", value: { note: "Thích bảo tàng" }, scope: "global", sensitivity: "normal", source: "Tôi thích bảo tàng", created_at: date, updated_at: date, expires_at: "2027-02-25T00:00:00Z" };
const proposal: MemoryProposal = { proposal_id: "proposal-1", kind: item.kind, value: item.value, scope: item.scope, sensitivity: item.sensitivity, source: item.source, created_at: date, confirmation_expires_at: new Date(Date.now() + 600_000).toISOString(), proposed_expires_at: item.expires_at, requires_sensitive_consent: false, retention_days: 90, conflicting_memories: [], conflicting_memory_ids: [], available_actions: ["save", "discard"] };
const page = (items: MemoryItem[], next_cursor?: string) => ({ items, next_cursor, has_more: Boolean(next_cursor) });
const navigation = { goBack: jest.fn(), navigate: jest.fn(), getParent: jest.fn() };
const api = { login: jest.fn().mockResolvedValue({ email: "test@example.invalid" }), getDestinations: jest.fn().mockResolvedValue({ items: [] }) } as unknown as TourGuideApi;
function fixture() {
  return { listMemory: jest.fn().mockResolvedValue(page([])), proposeMemory: jest.fn().mockResolvedValue({ status: "proposed", proposals: [proposal], message: "" }), getMemoryProposal: jest.fn().mockResolvedValue(proposal), applyMemoryToTrip: jest.fn().mockResolvedValue({}), declineMemoryProposal: jest.fn().mockResolvedValue(undefined), confirmMemoryProposal: jest.fn().mockResolvedValue(item), deleteMemory: jest.fn().mockResolvedValue(undefined) };
}

function Profile({ ids }: { ids?: string[] }) {
  const auth = useAuth();
  if (!auth.identity) return <Button title="Test login" onPress={() => void auth.login({email: "test@example.invalid", password: "synthetic"})} />;
  return <>
    <MemoryListScreen navigation={navigation as never} route={{ key: "memory", name: "MemoryList", params: ids ? {proposalIds: ids} : undefined }} />
    <Text>{auth.readTripOnlyMemory("trip-1").ids.join(",")}</Text>
  </>;
}

it("loads a routed proposal and applies trip-only with its bound version", async () => {
  const memory = fixture();
  memory.getMemoryProposal.mockResolvedValue({ ...proposal, trip_id: "trip-1", trip_version: 4, available_actions: ["trip_only", "discard"] });
  memory.applyMemoryToTrip.mockResolvedValue({constraint_id: "temp-1", trip_id: "trip-1", expires_at: proposal.confirmation_expires_at, storage: "session_only"});
  render(<AuthProvider api={api} memoryApi={memory as unknown as MemoryApi}><Profile ids={[proposal.proposal_id]} /></AuthProvider>);
  fireEvent.press(screen.getByText("Test login"));
  fireEvent.press(await screen.findByText("Chỉ dùng cho chuyến này"));
  await waitFor(() => expect(memory.applyMemoryToTrip).toHaveBeenCalledWith(proposal.proposal_id, { expected_version: 4 }, expect.anything()));
  expect(memory.getMemoryProposal).toHaveBeenCalledWith(proposal.proposal_id);
  expect(memory.confirmMemoryProposal).not.toHaveBeenCalled();
  expect(await screen.findByText("temp-1")).toBeTruthy();
});

it("loads subsequent memory pages and saves proposals only after explicit confirmation", async () => {
  const memory = fixture();
  memory.listMemory.mockResolvedValueOnce(page([], "next")).mockResolvedValueOnce(page([]));
  render(<AuthProvider api={api} memoryApi={memory as unknown as MemoryApi}><Profile /></AuthProvider>);
  fireEvent.press(screen.getByText("Test login"));
  fireEvent.press(await screen.findByText("Xem thêm"));
  await waitFor(() => expect(memory.listMemory).toHaveBeenCalledWith({ cursor: "next" }, expect.anything()));
  memory.listMemory.mockResolvedValue(page([item]));
  fireEvent.press(await screen.findByLabelText("Thêm sở thích"));
  fireEvent.press(screen.getByText("Hoặc mô tả bằng lời để trợ lý gợi ý"));
  fireEvent.changeText(screen.getByLabelText("Sở thích mới"), item.source);
  fireEvent.press(screen.getByText("Xem đề xuất"));
  const save = within(await screen.findByTestId("memory-suggestion-dialog")).getByText("Đồng ý lưu");
  expect(memory.confirmMemoryProposal).not.toHaveBeenCalled();
  fireEvent.press(save);
  await waitFor(() => expect(memory.confirmMemoryProposal).toHaveBeenCalledWith(proposal.proposal_id, { consent_to_sensitive_storage: false }, expect.anything()));
  fireEvent.press(await screen.findByText("Tiếp tục"));
  expect(await screen.findByTestId("memory-memory-1")).toBeTruthy();
});

it("requires confirmation and verifies that saved memory is empty after deletion", async () => {
  const memory = fixture();
  memory.listMemory
    .mockResolvedValueOnce(page([item], "next")).mockResolvedValueOnce(page([{ ...item, memory_id: "memory-2" }]))
    .mockResolvedValueOnce(page([item], "next")).mockResolvedValueOnce(page([{ ...item, memory_id: "memory-2" }])).mockResolvedValueOnce(page([]));
  render(<AuthProvider api={api} memoryApi={memory as unknown as MemoryApi}><PrivacyCenterScreen navigation={navigation as never} route={{ key: "privacy", name: "PrivacyCenter" } as never} /></AuthProvider>);
  expect(await screen.findByText("02")).toBeTruthy();
  fireEvent.press(screen.getByText("Xóa toàn bộ sở thích"));
  expect(memory.deleteMemory).not.toHaveBeenCalled();
  fireEvent.press(screen.getByText("Xóa sở thích"));
  expect(await screen.findByText("Không còn sở thích đã lưu.")).toBeTruthy();
  expect(memory.deleteMemory.mock.calls).toEqual([["memory-1"], ["memory-2"]]);
  expect(memory.listMemory).toHaveBeenCalledTimes(5);
});

it("reports remaining memories when the re-check after deletion is not empty, and cancel deletes nothing", async () => {
  const memory = fixture();
  memory.listMemory
    .mockResolvedValueOnce(page([item]))
    .mockResolvedValueOnce(page([item]))
    .mockResolvedValueOnce(page([{ ...item, memory_id: "memory-late" }]));
  render(<AuthProvider api={api} memoryApi={memory as unknown as MemoryApi}><PrivacyCenterScreen navigation={navigation as never} route={{ key: "privacy", name: "PrivacyCenter" } as never} /></AuthProvider>);
  expect(await screen.findByText("01")).toBeTruthy();
  fireEvent.press(screen.getByText("Xóa toàn bộ sở thích"));
  fireEvent.press(screen.getByText("Hủy"));
  expect(memory.deleteMemory).not.toHaveBeenCalled();
  fireEvent.press(screen.getByText("Xóa toàn bộ sở thích"));
  fireEvent.press(screen.getByText("Xóa sở thích"));
  expect(await screen.findByText("Vẫn còn 1 sở thích. Kiểm tra lại danh sách.")).toBeTruthy();
  expect(memory.deleteMemory.mock.calls).toEqual([["memory-1"]]);
});
