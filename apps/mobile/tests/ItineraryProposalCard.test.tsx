import { act, fireEvent, render, screen } from "@testing-library/react-native";
import type { ItineraryProposal, TourGuideApi } from "../src/api/client/tourGuideApi";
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
