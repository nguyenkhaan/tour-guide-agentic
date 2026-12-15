import { act, fireEvent, render, screen } from "@testing-library/react-native";
import type { ItineraryProposal, TourGuideApi } from "../src/api/client/tourGuideApi";
import { ApiClientError } from "../src/api/client/errors";
import { ItineraryProposalCard } from "../src/components/conversation/ItineraryProposalCard";
import fixture from "./fixtures/itineraryProposal.json";

function mount(status: ItineraryProposal["status"] = "awaiting_confirmation", overrides: Partial<ItineraryProposal> = {}) {
  const proposal = { ...fixture, ...overrides, status, expires_at: new Date(Date.now() + 60_000).toISOString() } as ItineraryProposal;
  const applied = { ...proposal, status: "applied", result_trip_id: "synthetic-created-trip" };
  const api = {
    getItineraryProposal: jest.fn().mockResolvedValue(proposal),
    confirmItineraryProposal: jest.fn().mockResolvedValue({ proposal: applied }),
    cancelItineraryProposal: jest.fn().mockResolvedValue({ ...proposal, status: "cancelled" })
  };
  render(<ItineraryProposalCard proposal={proposal} api={api as unknown as TourGuideApi} />);
  return { api, proposal, applied };
}

it("shows preview and only saves on explicit confirmation", async () => {
  const { api, proposal } = mount();
  await act(async () => {});
  expect(api.confirmItineraryProposal).not.toHaveBeenCalled();
  expect(screen.getByText(/Ngày 1/)).toBeTruthy();
  await act(async () => fireEvent.press(screen.getByRole("button", { name: "Xác nhận lưu chuyến đi" })));
  expect(api.confirmItineraryProposal).toHaveBeenCalledWith(proposal.session_id, proposal.proposal_id, expect.objectContaining({ revision: proposal.revision, digest: proposal.digest }));
  expect(screen.getByText("Đã lưu chuyến đi.")).toBeTruthy();
});

it("cancels without confirming or changing memory", async () => {
  const { api } = mount();
  await act(async () => {});
  await act(async () => fireEvent.press(screen.getByRole("button", { name: "Hủy đề xuất lịch trình" })));
  expect(api.cancelItineraryProposal).toHaveBeenCalledTimes(1);
  expect(api.confirmItineraryProposal).not.toHaveBeenCalled();
});

it("reconciles a lost confirmation response by GET without retrying POST", async () => {
  const { api, applied } = mount();
  await act(async () => {});
  api.confirmItineraryProposal.mockRejectedValueOnce(new Error("connection lost"));
  api.getItineraryProposal.mockResolvedValueOnce(applied);
  await act(async () => fireEvent.press(screen.getByRole("button", { name: "Xác nhận lưu chuyến đi" })));
  expect(screen.getByText("Đã lưu chuyến đi.")).toBeTruthy();
  expect(api.confirmItineraryProposal).toHaveBeenCalledTimes(1);
});

it.each(["expired", "superseded", "cancelled", "applied"] as const)("does not confirm %s proposals", async (status) => {
  const { api } = mount(status);
  await act(async () => {});
  fireEvent.press(screen.getByRole("button", { name: "Xác nhận lưu chuyến đi" }));
  expect(api.confirmItineraryProposal).not.toHaveBeenCalled();
});

it("requires acknowledgement of high reviewer findings", async () => {
  const { api } = mount("awaiting_confirmation", { review: { ...fixture.review, has_high_findings: true } as ItineraryProposal["review"] });
  await act(async () => {});
  fireEvent.press(screen.getByRole("button", { name: "Xác nhận lưu chuyến đi" }));
  expect(api.confirmItineraryProposal).not.toHaveBeenCalled();
  fireEvent.press(screen.getByRole("button", { name: "Xác nhận đã đọc cảnh báo quan trọng" }));
  await act(async () => fireEvent.press(screen.getByRole("button", { name: "Xác nhận lưu chuyến đi" })));
  expect(api.confirmItineraryProposal).toHaveBeenCalledWith(expect.any(String), expect.any(String), expect.objectContaining({ acknowledge_high_findings: true }));
});

it("opens an applied trip using its actual backend status", async () => {
  const proposal = { ...fixture, status: "applied", result_trip_id: "synthetic-saved-trip" } as ItineraryProposal;
  const api = {
    getItineraryProposal: jest.fn().mockResolvedValue(proposal),
    getTrip: jest.fn().mockResolvedValue({ trip_id: "synthetic-saved-trip", status: "planned",
      itinerary_confirmation: "confirmed", title: "Chuyến đã lưu", destination_id: "da-lat",
      start_date: proposal.profile.start_date, end_date: proposal.profile.end_date,
      created_at: proposal.created_at })
  };
  const onOpen = jest.fn();
  render(<ItineraryProposalCard proposal={proposal} api={api as unknown as TourGuideApi} onOpen={onOpen} />);
  await act(async () => {});
  expect(api.getTrip).toHaveBeenCalledWith("synthetic-saved-trip");
  expect(screen.getByText("Đã lên lịch")).toBeTruthy();
  fireEvent.press(screen.getByTestId("chat-plan-card-synthetic-saved-trip"));
  expect(onOpen).toHaveBeenCalledWith("synthetic-saved-trip");
});

it("shows the server diff and a separate update confirmation", async () => {
  const { api } = mount("awaiting_confirmation", { operation: "update", base_version: 3,
    diff: { has_changes: true, added_count: 1, removed_count: 1, modified_count: 1, changed_days: [1],
      cost_delta_vnd: null, cost_delta_status: "unverified", changes: [
        { change_type: "modified", day_number: 1, slot_id: "slot-1", before_poi_id: "da-lat:poi:old", after_poi_id: "da-lat:poi:new",
          before_start_time: "09:00:00", after_start_time: "10:00:00", before_end_time: "10:00:00", after_end_time: "11:00:00",
          before_cost_vnd: null, after_cost_vnd: null }
      ] } });
  await act(async () => {});
  expect(screen.getByText("Thay đổi lịch trình · phiên bản gốc 3")).toBeTruthy();
  expect(screen.getByText(/da-lat:poi:old → da-lat:poi:new/)).toBeTruthy();
  expect(screen.getByText("Chênh lệch chi phí: Chưa xác minh")).toBeTruthy();
  expect(api.confirmItineraryProposal).not.toHaveBeenCalled();
  await act(async () => fireEvent.press(screen.getByRole("button", { name: "Lưu thay đổi lịch trình" })));
  expect(api.confirmItineraryProposal).toHaveBeenCalledTimes(1);
  expect(screen.getByText("Đã lưu thay đổi lịch trình.")).toBeTruthy();
});


it("requires a new preview after a version conflict without retrying confirmation", async () => {
  const { api } = mount("awaiting_confirmation", { operation: "update", base_version: 3 });
  await act(async () => {});
  api.confirmItineraryProposal.mockRejectedValueOnce(new ApiClientError("conflict", "Changed", 409));
  await act(async () => fireEvent.press(screen.getByRole("button", { name: "Lưu thay đổi lịch trình" })));
  expect(screen.getByText(/yêu cầu bản xem trước mới/)).toBeTruthy();
  fireEvent.press(screen.getByRole("button", { name: "Lưu thay đổi lịch trình" }));
  expect(api.confirmItineraryProposal).toHaveBeenCalledTimes(1);
});
