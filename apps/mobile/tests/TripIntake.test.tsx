import { fireEvent, render, screen, waitFor } from "@testing-library/react-native";
import { Button, Text } from "react-native";
import { ApiClientError } from "../src/api/client/errors";
import type { TripProfileResponse } from "../src/api/client/tourGuideApi";
import { TripDraftProvider, useTripDraft } from "../src/features/trip/TripDraftContext";
import { TripSuggestionsScreen } from "../src/features/trip/screens/TripSuggestionsScreen";
import { TripProfileSummaryScreen } from "../src/features/trip/screens/TripProfileSummaryScreen";
import { TripCatalogScreen } from "../src/features/trip/screens/TripCatalogScreen";
import { mockDestinationCatalog } from "../src/features/trip/mockCatalog";

const mockApi = { createAgentSession: jest.fn(), createTrip: jest.fn(), updateTrip: jest.fn(), getDestinations: jest.fn(), createTripSuggestions: jest.fn() };
const mockTripApi = { updateTripProfile: mockApi.updateTrip, createTripSuggestions: mockApi.createTripSuggestions };
const mockInvalidateTripOnlyMemory = jest.fn();
jest.mock("../src/features/auth/AuthContext", () => ({ useAuth: () => ({
  api: mockApi, tripApi: mockTripApi,
  readTripOnlyMemory: () => ({ ids: [], needsRenewal: false }),
  invalidateTripOnlyMemory: mockInvalidateTripOnlyMemory
}) }));
const tabDispatch = jest.fn();
const navigation = { navigate: jest.fn(), goBack: jest.fn(), getParent: () => ({ dispatch: tabDispatch }) };
const props = { navigation, route: {} } as unknown as React.ComponentProps<typeof TripSuggestionsScreen>;

function response(route: "plan" | "ask_user" | "unsupported"): TripProfileResponse {
  return {
    trip_id: "synthetic-trip", run_id: "synthetic-run", destination_id: route === "unsupported" ? null : "da-lat", version: 1,
    status: route === "plan" ? "ready_for_plan" : route === "ask_user" ? "clarifying" : "unsupported",
    profile: { route, language: "vi", destination_id: route === "unsupported" ? null : "da-lat", requested_destination: route === "unsupported" ? "Bangkok" : "Đà Lạt", budget_vnd: { total: null } },
    clarification_questions: route === "ask_user" ? ["Bạn dự kiến chi bao nhiêu?"] : []
  };
}
function Controls() {
  const { resetForDestination, updateDraft, submitDraft, result, error, draft } = useTripDraft();
  return <>
    <Button title="destination" onPress={() => resetForDestination(mockDestinationCatalog[0])} />
    <Button title="edit" onPress={() => updateDraft({ startDate: "13/11/2026", endDate: "15/11/2026", budgetDescription: "khoảng 8 triệu", children: 1, specialNotes: "ăn chay" })} />
    <Button title="send" onPress={() => { void submitDraft(); }} />
    <Text>{result ? `version ${result.version}` : "no result"}</Text><Text>{error?.kind ?? "no error"}</Text>
    <Text>{draft.budgetDescription}</Text>
  </>;
}
function mount() {
  const summaryProps = props as unknown as React.ComponentProps<typeof TripProfileSummaryScreen>;
  return render(<TripDraftProvider><Controls /><TripSuggestionsScreen {...props} /><TripProfileSummaryScreen {...summaryProps} /></TripDraftProvider>);
}
async function submit() {
  fireEvent.press(screen.getByText("destination"));
  fireEvent.press(screen.getByText("edit"));
  fireEvent.press(screen.getByText("send"));
  await waitFor(() => expect(mockApi.createTrip).toHaveBeenCalledTimes(1));
}
beforeEach(() => {
  jest.clearAllMocks();
  mockApi.createAgentSession.mockResolvedValue({ agent_session_id: "synthetic-session" });
  mockApi.createTripSuggestions.mockImplementation(async (id: string, version: number) => ({ trip_id: id, profile_version: version, status: "none", message: "Chưa có gợi ý", items: [] }));
});

it("uses the real response profile, keeps natural budget and never invents children's ages", async () => {
  mockApi.createTrip.mockResolvedValue(response("plan"));
  mount(); await submit();
  await screen.findByText("version 1");
  expect(mockApi.createTrip.mock.calls[0][0]).toMatchObject({ agent_session_id: "synthetic-session", destination_id: "da-lat", start_date: "2026-11-13", end_date: "2026-11-15" });
  expect(mockApi.createTrip.mock.calls[0][0].request_text).toContain("khoảng 8 triệu");
  expect(mockApi.createTrip.mock.calls[0][0].request_text).toContain("chưa cung cấp tuổi trẻ em");
  expect(screen.getAllByText("Chưa xác minh").length).toBeGreaterThan(0);
});

it("shows clarification and sends the next answer with the returned version", async () => {
  mockApi.createTrip.mockResolvedValue(response("ask_user"));
  mockApi.updateTrip.mockResolvedValue({ ...response("plan"), version: 2 });
  mount(); await submit();
  await screen.findByText("Bạn dự kiến chi bao nhiêu?");
  fireEvent.changeText(screen.getByLabelText("Câu trả lời của bạn"), "8 triệu tổng cộng");
  fireEvent.press(screen.getByText("Gửi câu trả lời"));
  await screen.findByText("version 2");
  expect(mockInvalidateTripOnlyMemory).toHaveBeenCalledWith("synthetic-trip");
  expect(mockApi.updateTrip).toHaveBeenCalledWith("synthetic-trip", expect.objectContaining({ expected_version: 1, destination_id: "da-lat", request_text: "8 triệu tổng cộng" }));
  expect(mockApi.updateTrip.mock.calls[0][1]).not.toHaveProperty("start_date");
  expect(screen.queryByText("Bạn dự kiến chi bao nhiêu?")).toBeNull();
});

it("shows unsupported and blocks confirmation", async () => {
  mockApi.createTrip.mockResolvedValue(response("unsupported"));
  mount(); await submit();
  await screen.findByText(/Điểm đến Bangkok hiện chưa được hỗ trợ/);
  expect(screen.getByRole("button", { name: "Tạo lịch trình với AI" }).props.accessibilityState.disabled).toBe(true);
});

it("navigates from the summary footer to destination selection and Profile after intake", async () => {
  mockApi.createTrip.mockResolvedValue(response("plan"));
  const summaryProps = props as unknown as React.ComponentProps<typeof TripProfileSummaryScreen>;
  render(<TripDraftProvider><Controls /><TripProfileSummaryScreen {...summaryProps} /></TripDraftProvider>);
  await submit();
  await screen.findByText("version 1");
  fireEvent.press(screen.getByRole("tab", { name: "Khám phá" }));
  expect(tabDispatch).toHaveBeenLastCalledWith(expect.objectContaining({ type: "JUMP_TO", payload: expect.objectContaining({ name: "ExploreTab" }) }));
  fireEvent.press(screen.getByRole("tab", { name: "Hồ sơ" }));
  expect(tabDispatch).toHaveBeenLastCalledWith(expect.objectContaining({ type: "JUMP_TO", payload: expect.objectContaining({ name: "ProfileTab" }) }));
  expect(screen.getByText("version 1")).toBeTruthy();
});

it("blocks confirmation after changing the form until it is submitted again", async () => {
  mockApi.createTrip.mockResolvedValue(response("plan"));
  mount(); await submit();
  await screen.findByText("version 1");
  fireEvent.press(screen.getByText("edit"));
  expect(screen.getByRole("button", { name: "Tạo lịch trình với AI" }).props.accessibilityState.disabled).toBe(true);
});

it("sends structured calendar dates when resubmitting an edited trip", async () => {
  mockApi.createTrip.mockResolvedValue(response("plan"));
  mockApi.updateTrip.mockResolvedValue({ ...response("plan"), version: 2 });
  mount(); await submit();
  await screen.findByText("version 1");
  fireEvent.press(screen.getByText("edit"));
  fireEvent.press(screen.getByText("send"));
  await screen.findByText("version 2");
  expect(mockApi.updateTrip).toHaveBeenCalledWith("synthetic-trip", expect.objectContaining({ start_date: "2026-11-13", end_date: "2026-11-15", expected_version: 1 }));
});

it.each(["unavailable", "unauthorized", "conflict"] as const)("preserves user input on %s", async (kind) => {
  mockApi.createTrip.mockRejectedValue(new ApiClientError(kind, "synthetic failure"));
  mount(); await submit();
  await screen.findByText(kind);
  expect(screen.getByText("khoảng 8 triệu")).toBeTruthy();
  if (kind === "unavailable") {
    mockApi.createTrip.mockResolvedValue(response("plan"));
    fireEvent.press(screen.getByText("Thử lại"));
    await screen.findByText("version 1");
    expect(mockApi.createAgentSession).toHaveBeenCalledTimes(1);
  }
});

it("loads catalog and retries without a fixture fallback", async () => {
  mockApi.getDestinations.mockRejectedValueOnce(new ApiClientError("unavailable", "offline")).mockResolvedValueOnce({ items: mockDestinationCatalog });
  render(<TripCatalogScreen />);
  fireEvent.press(await screen.findByText("Thử lại"));
  await screen.findByText("Đà Lạt");
  expect(mockApi.getDestinations).toHaveBeenCalledTimes(2);
});
