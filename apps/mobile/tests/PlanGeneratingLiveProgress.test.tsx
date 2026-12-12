import React from "react";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react-native";
import { Text } from "react-native";

import { ApiClientError } from "../src/api/client/errors";
import type {
  ItineraryResponse,
  ItineraryRunStatusResponse,
  ReplanItineraryRequest,
  TripApi,
  TripProfileResponse
} from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
import {
  PLAN_GENERATING_STEP_LABELS,
  PLAN_GENERATING_WAITING_MESSAGES,
  PlanGeneratingScreen
} from "../src/features/trip/screens/PlanGeneratingScreen";
import { emptyDraft, TripDraftProvider, useTripDraft } from "../src/features/trip/TripDraftContext";

const trip = {
  trip_id: "trip-1",
  version: 2,
  status: "ready_for_plan",
  destination_id: "da-lat"
} as TripProfileResponse;

const completedItinerary = {
  trip_id: "trip-1",
  destination_id: "da-lat",
  status: "planned",
  version: 3,
  run_id: "run-1",
  validation_status: "valid",
  planner_rounds: 2,
  weather_status: { "2026-12-20": "available" },
  validation: { is_valid: true, violations: [], summary: {} },
  itinerary: { destination_id: "da-lat", days: [] }
} as unknown as ItineraryResponse;

function makeRunStatus(
  overrides: Partial<ItineraryRunStatusResponse> = {}
): ItineraryRunStatusResponse {
  return {
    run_id: "run-1",
    trip_id: "trip-1",
    destination_id: "da-lat",
    status: "running",
    current_step: "gather_facts",
    round: 1,
    review_round: 0,
    steps: [
      { step: "gather_facts", status: "running", round: 1, updated_at: "2026-11-13T10:00:00Z" },
      { step: "draft_itinerary", status: "pending", round: 1, updated_at: "2026-11-13T10:00:00Z" },
      { step: "enrich_slots", status: "pending", round: 1, updated_at: "2026-11-13T10:00:00Z" },
      { step: "validate_draft", status: "pending", round: 1, updated_at: "2026-11-13T10:00:00Z" },
      { step: "review_draft", status: "pending", round: 0, updated_at: "2026-11-13T10:00:00Z" }
    ],
    result: null,
    error_detail: null,
    updated_at: "2026-11-13T10:00:00Z",
    ...overrides
  };
}

function createRunTripApi(overrides: Partial<TripApi> = {}): TripApi {
  return {
    getDestinations: jest.fn(),
    createTripProfile: jest.fn(),
    updateTripProfile: jest.fn(),
    createTripSuggestions: jest.fn(),
    createItinerary: jest.fn(),
    startItineraryRun: jest.fn().mockResolvedValue(makeRunStatus()),
    getItineraryRunStatus: jest.fn().mockResolvedValue(
      makeRunStatus({
        status: "completed",
        current_step: "validate_draft",
        round: 1,
        steps: [
          { step: "gather_facts", status: "completed", round: 1, updated_at: "2026-11-13T10:00:01Z" },
          { step: "draft_itinerary", status: "completed", round: 1, updated_at: "2026-11-13T10:00:02Z" },
          { step: "enrich_slots", status: "completed", round: 1, updated_at: "2026-11-13T10:00:03Z" },
          { step: "validate_draft", status: "completed", round: 1, updated_at: "2026-11-13T10:00:04Z" }
        ],
        result: completedItinerary
      })
    ),
    cancelItineraryRun: jest.fn().mockResolvedValue(
      makeRunStatus({ status: "cancelled" })
    ),
    ...overrides
  };
}

function renderLiveScreen(api: TripApi, pollIntervalMs = 15, params?: { mode: "replan"; tripId: string; replanRequest: ReplanItineraryRequest }) {
  const navigation = { navigate: jest.fn(), goBack: jest.fn(), replace: jest.fn() };
  const result = render(
    <AuthProvider tripApi={api}>
      <TripDraftProvider initialDraft={{ ...emptyDraft, trip }}>
        <PlanGeneratingScreen
          navigation={navigation as never}
          route={{ key: "gen", name: "PlanGenerating", params } as never}
          pollIntervalMs={pollIntervalMs}
        />
      </TripDraftProvider>
    </AuthProvider>
  );
  return { navigation, ...result };
}

describe("PlanGeneratingScreen live polling progress", () => {
  it("preserves selected replan options and resumes only GET after a network outage", async () => {
    const request: ReplanItineraryRequest = { expected_version: 2, preferences: ["indoor", "reduce_travel"], target_days: [1, 2], must_include_poi_ids: ["da-lat:poi:002"] };
    const getItineraryRunStatus = jest.fn().mockRejectedValue(new ApiClientError("unavailable", "Synthetic outage"));
    const startReplanRun = jest.fn().mockResolvedValue(makeRunStatus());
    const api = createRunTripApi({ startReplanRun, getItineraryRunStatus });
    const { navigation } = renderLiveScreen(api, 15, { mode: "replan", tripId: "trip-1", replanRequest: request });
    await screen.findByText("Dịch vụ AI tạm thời không khả dụng. Vui lòng thử lại sau.");
    expect(startReplanRun).toHaveBeenCalledWith("trip-1", request);
    getItineraryRunStatus.mockResolvedValueOnce(makeRunStatus({ status: "completed", result: completedItinerary }));
    fireEvent.press(screen.getByRole("button", { name: "Thử lại" }));
    await waitFor(() => expect(navigation.replace).toHaveBeenCalledWith("ItineraryResult", { tripId: "trip-1" }));
    expect(startReplanRun).toHaveBeenCalledTimes(1);
    expect(api.startItineraryRun).not.toHaveBeenCalled();
  });

  it("continues the same server job after transient polling failures without another POST", async () => {
    const getItineraryRunStatus = jest.fn()
      .mockRejectedValueOnce(new ApiClientError("unavailable", "Synthetic network failure"))
      .mockRejectedValueOnce(new ApiClientError("unavailable", "Synthetic timeout"))
      .mockResolvedValueOnce(makeRunStatus({ status: "completed", result: completedItinerary }));
    const api = createRunTripApi({ getItineraryRunStatus });
    const { navigation } = renderLiveScreen(api);
    await waitFor(() => expect(navigation.replace).toHaveBeenCalledWith("ItineraryResult", { tripId: "trip-1" }));
    expect(api.startItineraryRun).toHaveBeenCalledTimes(1);
    expect(getItineraryRunStatus).toHaveBeenCalledTimes(3);
    expect(getItineraryRunStatus.mock.calls.every(([tripId, runId]) => tripId === "trip-1" && runId === "run-1")).toBe(true);
  });

  it("stops bounded polling retries instead of endlessly hiding an outage", async () => {
    const getItineraryRunStatus = jest.fn().mockRejectedValue(new ApiClientError("unavailable", "Synthetic outage"));
    const api = createRunTripApi({ getItineraryRunStatus });
    const { navigation } = renderLiveScreen(api);
    await screen.findByText("Dịch vụ AI tạm thời không khả dụng. Vui lòng thử lại sau.");
    expect(getItineraryRunStatus).toHaveBeenCalledTimes(3);
    expect(api.startItineraryRun).toHaveBeenCalledTimes(1);
    getItineraryRunStatus.mockResolvedValueOnce(makeRunStatus({ status: "completed", result: completedItinerary }));
    fireEvent.press(screen.getByRole("button", { name: "Thử lại" }));
    await waitFor(() => expect(navigation.replace).toHaveBeenCalledWith("ItineraryResult", { tripId: "trip-1" }));
    expect(getItineraryRunStatus).toHaveBeenCalledTimes(4);
    expect(api.startItineraryRun).toHaveBeenCalledTimes(1);
  });

  it("exports clean Vietnamese step labels without internal node names", () => {
    expect(PLAN_GENERATING_STEP_LABELS).toEqual([
      { step: "gather_facts", label: "Tìm điểm tham quan, lưu trú & thời tiết" },
      { step: "draft_itinerary", label: "Sắp xếp lịch trình tham quan & nghỉ ngơi" },
      { step: "enrich_slots", label: "Tính đường đi, giờ mở cửa & chi phí dự kiến" },
      { step: "validate_draft", label: "Kiểm tra tính khả thi & hoàn thiện hành trình" },
      { step: "review_draft", label: "Chuyên gia rà soát trải nghiệm, chi phí & an toàn" }
    ]);
  });

  it("shows the reviewer phase after planner steps finish, then the revision phase", async () => {
    const plannerDone = [
      { step: "gather_facts", status: "completed", round: 1, updated_at: "2026-11-13T10:00:01Z" },
      { step: "draft_itinerary", status: "completed", round: 1, updated_at: "2026-11-13T10:00:02Z" },
      { step: "enrich_slots", status: "completed", round: 1, updated_at: "2026-11-13T10:00:03Z" },
      { step: "validate_draft", status: "completed", round: 1, updated_at: "2026-11-13T10:00:04Z" }
    ] as const;
    let releaseReview: () => void = () => undefined;
    const reviewGate = new Promise<void>((resolve) => {
      releaseReview = resolve;
    });
    let releaseRevision: () => void = () => undefined;
    const revisionGate = new Promise<void>((resolve) => {
      releaseRevision = resolve;
    });
    const getItineraryRunStatus = jest
      .fn()
      .mockResolvedValueOnce(
        makeRunStatus({
          current_step: "review_draft",
          review_round: 1,
          steps: [...plannerDone, { step: "review_draft", status: "running", round: 1, updated_at: "2026-11-13T10:00:05Z" }]
        })
      )
      .mockImplementationOnce(async () => {
        await reviewGate;
        return makeRunStatus({
          current_step: "draft_itinerary",
          review_round: 1,
          steps: [
            plannerDone[0],
            { step: "draft_itinerary", status: "running", round: 1, updated_at: "2026-11-13T10:00:06Z" },
            { step: "enrich_slots", status: "pending", round: 1, updated_at: "2026-11-13T10:00:06Z" },
            { step: "validate_draft", status: "pending", round: 1, updated_at: "2026-11-13T10:00:06Z" },
            { step: "review_draft", status: "pending", round: 1, updated_at: "2026-11-13T10:00:06Z" }
          ]
        });
      })
      .mockImplementationOnce(async () => {
        await revisionGate;
        return makeRunStatus({ status: "completed", review_round: 2, result: completedItinerary });
      });

    const api = createRunTripApi({ getItineraryRunStatus });
    const { navigation } = renderLiveScreen(api, 15);

    expect(await screen.findByText("Kiểm duyệt 1/2")).toBeTruthy();
    expect(screen.getByTestId("generating-step-review_draft")).toBeTruthy();
    expect(screen.queryByText(/review_draft/)).toBeNull();

    releaseReview();
    expect(await screen.findByText("Chỉnh theo góp ý")).toBeTruthy();
    expect(navigation.replace).not.toHaveBeenCalled();

    releaseRevision();
    await waitFor(() => expect(navigation.replace).toHaveBeenCalledWith("ItineraryResult", { tripId: "trip-1" }));
  });

  it("rotates a centered waiting message every 20 seconds while the run is still going", () => {
    jest.useFakeTimers();
    try {
      const api = createRunTripApi({ getItineraryRunStatus: jest.fn(() => new Promise<ItineraryRunStatusResponse>(() => undefined)) });
      renderLiveScreen(api, 15);

      expect(PLAN_GENERATING_WAITING_MESSAGES).toHaveLength(5);
      expect(PLAN_GENERATING_WAITING_MESSAGES).toEqual(
        expect.arrayContaining(["Sắp xong rồi, đợi thêm chút nhé", "Còn một chút thôi, cố lên nào"])
      );
      const message = () => screen.getByTestId("generating-waiting-message");
      expect(message()).toHaveTextContent(PLAN_GENERATING_WAITING_MESSAGES[0]);

      act(() => {
        jest.advanceTimersByTime(19_000);
      });
      expect(message()).toHaveTextContent(PLAN_GENERATING_WAITING_MESSAGES[0]);

      act(() => {
        jest.advanceTimersByTime(1_000);
      });
      expect(message()).toHaveTextContent(PLAN_GENERATING_WAITING_MESSAGES[1]);

      act(() => {
        jest.advanceTimersByTime(80_000);
      });
      expect(message()).toHaveTextContent(PLAN_GENERATING_WAITING_MESSAGES[0]);
    } finally {
      jest.useRealTimers();
    }
  });

  it("renders clean Vietnamese labels, zero raw node identifiers, polls steps & rounds, and opens ItineraryResult with { tripId }", async () => {
    const getItineraryRunStatus = jest
      .fn()
      .mockResolvedValueOnce(
        makeRunStatus({
          status: "running",
          current_step: "draft_itinerary",
          round: 1,
          steps: [
            { step: "gather_facts", status: "completed", round: 1, updated_at: "2026-11-13T10:00:01Z" },
            { step: "draft_itinerary", status: "running", round: 1, updated_at: "2026-11-13T10:00:02Z" },
            { step: "enrich_slots", status: "pending", round: 1, updated_at: "2026-11-13T10:00:02Z" },
            { step: "validate_draft", status: "pending", round: 1, updated_at: "2026-11-13T10:00:02Z" }
          ]
        })
      )
      .mockResolvedValueOnce(
        makeRunStatus({
          status: "running",
          current_step: "validate_draft",
          round: 2,
          steps: [
            { step: "gather_facts", status: "completed", round: 1, updated_at: "2026-11-13T10:00:01Z" },
            { step: "draft_itinerary", status: "completed", round: 2, updated_at: "2026-11-13T10:00:03Z" },
            { step: "enrich_slots", status: "completed", round: 2, updated_at: "2026-11-13T10:00:04Z" },
            { step: "validate_draft", status: "running", round: 2, updated_at: "2026-11-13T10:00:05Z" }
          ]
        })
      )
      .mockResolvedValueOnce(
        makeRunStatus({
          status: "completed",
          current_step: "validate_draft",
          round: 2,
          steps: [
            { step: "gather_facts", status: "completed", round: 1, updated_at: "2026-11-13T10:00:01Z" },
            { step: "draft_itinerary", status: "completed", round: 2, updated_at: "2026-11-13T10:00:03Z" },
            { step: "enrich_slots", status: "completed", round: 2, updated_at: "2026-11-13T10:00:04Z" },
            { step: "validate_draft", status: "completed", round: 2, updated_at: "2026-11-13T10:00:06Z" }
          ],
          result: completedItinerary
        })
      );

    const api = createRunTripApi({ getItineraryRunStatus });
    const { navigation } = renderLiveScreen(api, 15);

    expect(screen.getByTestId("generating-step-gather_facts")).toBeTruthy();
    expect(screen.getByTestId("generating-step-draft_itinerary")).toBeTruthy();
    expect(screen.getByTestId("generating-step-enrich_slots")).toBeTruthy();
    expect(screen.getByTestId("generating-step-validate_draft")).toBeTruthy();
    expect(screen.getByTestId("generating-round-badge")).toBeTruthy();

    for (const { label } of PLAN_GENERATING_STEP_LABELS) {
      expect(screen.getByText(label)).toBeTruthy();
    }

    // Zero internal LangGraph node identifiers in visible UI text
    expect(
      screen.queryByText(/gather_facts|draft_itinerary|enrich_slots|validate_draft/i)
    ).toBeNull();

    await waitFor(() =>
      expect(navigation.replace).toHaveBeenCalledWith("ItineraryResult", {
        tripId: "trip-1"
      })
    );
    expect(api.startItineraryRun).toHaveBeenCalledTimes(1);
    expect(api.startItineraryRun).toHaveBeenCalledWith("trip-1", 2);
    expect(getItineraryRunStatus).toHaveBeenCalledWith("trip-1", "run-1");
    expect(getItineraryRunStatus.mock.calls.length).toBeGreaterThanOrEqual(3);
  });

  it("displays round updates (e.g. Vòng 2/4) while polling", async () => {
    let releaseSecondPoll: () => void = () => undefined;
    const secondPollGate = new Promise<void>((resolve) => {
      releaseSecondPoll = resolve;
    });

    const getItineraryRunStatus = jest
      .fn()
      .mockResolvedValueOnce(
        makeRunStatus({
          status: "running",
          current_step: "validate_draft",
          round: 2,
          steps: [
            { step: "gather_facts", status: "completed", round: 1, updated_at: "2026-11-13T10:00:01Z" },
            { step: "draft_itinerary", status: "completed", round: 2, updated_at: "2026-11-13T10:00:02Z" },
            { step: "enrich_slots", status: "completed", round: 2, updated_at: "2026-11-13T10:00:03Z" },
            { step: "validate_draft", status: "running", round: 2, updated_at: "2026-11-13T10:00:04Z" }
          ]
        })
      )
      .mockImplementationOnce(async () => {
        await secondPollGate;
        return makeRunStatus({
          status: "completed",
          round: 2,
          result: completedItinerary
        });
      });

    const api = createRunTripApi({ getItineraryRunStatus });
    const { navigation } = renderLiveScreen(api, 15);

    await screen.findByTestId("generating-round-badge");
    expect(await screen.findByText(/Vòng 2\/4/)).toBeTruthy();

    releaseSecondPoll();
    await waitFor(() =>
      expect(navigation.replace).toHaveBeenCalledWith("ItineraryResult", {
        tripId: "trip-1"
      })
    );
  });

  it("displays backend error_detail and stops navigating when run status is failed", async () => {
    const api = createRunTripApi({
      getItineraryRunStatus: jest.fn().mockResolvedValue(
        makeRunStatus({
          status: "failed",
          current_step: "enrich_slots",
          round: 1,
          steps: [
            { step: "gather_facts", status: "completed", round: 1, updated_at: "2026-11-13T10:00:01Z" },
            { step: "draft_itinerary", status: "completed", round: 1, updated_at: "2026-11-13T10:00:02Z" },
            { step: "enrich_slots", status: "failed", round: 1, updated_at: "2026-11-13T10:00:03Z" },
            { step: "validate_draft", status: "pending", round: 1, updated_at: "2026-11-13T10:00:03Z" }
          ],
          error_detail: "Không đủ dữ liệu điểm đến hợp lệ"
        })
      )
    });

    const { navigation } = renderLiveScreen(api, 15);

    expect(await screen.findByText("Không đủ dữ liệu điểm đến hợp lệ")).toBeTruthy();
    expect(navigation.replace).not.toHaveBeenCalled();
  });

  it("handles 409 conflict and 503 unavailable on startItineraryRun", async () => {
    const conflictApi = createRunTripApi({
      startItineraryRun: jest
        .fn()
        .mockRejectedValue(new ApiClientError("conflict", "Trip version conflict", 409))
    });
    const { navigation: conflictNav } = renderLiveScreen(conflictApi, 15);

    expect(
      await screen.findByText("Hồ sơ đã thay đổi hoặc chưa sẵn sàng để lập lịch.")
    ).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Thử lại" })).toBeNull();
    fireEvent.press(screen.getByRole("button", { name: "Tạo lại hồ sơ" }));
    expect(conflictNav.navigate).toHaveBeenCalledWith("TripBasic");

    const retryApi = createRunTripApi({
      startItineraryRun: jest
        .fn()
        .mockRejectedValueOnce(new ApiClientError("unavailable", "Service down", 503))
        .mockResolvedValueOnce(makeRunStatus())
    });
    const { navigation: retryNav } = renderLiveScreen(retryApi, 15);

    fireEvent.press(await screen.findByRole("button", { name: "Thử lại" }));
    await waitFor(() =>
      expect(retryNav.replace).toHaveBeenCalledWith("ItineraryResult", {
        tripId: "trip-1"
      })
    );
    expect(retryApi.startItineraryRun).toHaveBeenCalledTimes(2);
  });

  it("treats a 409 for a run already in progress as retryable, not as a profile conflict", async () => {
    const startItineraryRun = jest
      .fn()
      .mockRejectedValueOnce(new ApiClientError("conflict", "An itinerary run is already in progress for this trip", 409))
      .mockResolvedValueOnce(makeRunStatus());
    const api = createRunTripApi({ startItineraryRun });
    const { navigation } = renderLiveScreen(api, 15);

    expect(await screen.findByText("Chuyến đi này đang được AI lập lịch ở một phiên khác. Hãy đợi ít phút rồi thử lại.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Tạo lại hồ sơ" })).toBeNull();

    fireEvent.press(screen.getByRole("button", { name: "Thử lại" }));
    await waitFor(() => expect(navigation.replace).toHaveBeenCalledWith("ItineraryResult", { tripId: "trip-1" }));
    expect(startItineraryRun).toHaveBeenCalledTimes(2);
    expect(navigation.navigate).not.toHaveBeenCalledWith("TripBasic");
  });

  it("calls cancelItineraryRun and returns via goBack when Hủy is pressed", async () => {
    const getItineraryRunStatus = jest.fn().mockResolvedValue(makeRunStatus());
    const cancelItineraryRun = jest
      .fn()
      .mockResolvedValue(makeRunStatus({ status: "cancelled" }));
    const api = createRunTripApi({
      getItineraryRunStatus,
      cancelItineraryRun
    });

    const { navigation } = renderLiveScreen(api, 40);

    await waitFor(() => expect(api.startItineraryRun).toHaveBeenCalledTimes(1));
    fireEvent.press(screen.getByRole("button", { name: "Hủy" }));

    await waitFor(() =>
      expect(cancelItineraryRun).toHaveBeenCalledWith("trip-1", "run-1")
    );
    expect(navigation.goBack).toHaveBeenCalledTimes(1);
    expect(navigation.replace).not.toHaveBeenCalled();
  });

  it("cancels the server run and releases the planning lock when the screen is left mid-run", async () => {
    const cancelItineraryRun = jest.fn().mockResolvedValue(makeRunStatus({ status: "cancelled" }));
    const api = createRunTripApi({
      getItineraryRunStatus: jest.fn().mockResolvedValue(makeRunStatus()),
      cancelItineraryRun
    });
    const navigation = { navigate: jest.fn(), goBack: jest.fn(), replace: jest.fn() };
    function PlanningProbe() {
      const { draft } = useTripDraft();
      return <Text testID="planning-trip">{draft.planningTripId ?? "none"}</Text>;
    }
    function Harness({ planning }: { planning: boolean }) {
      return (
        <>
          {planning ? (
            <PlanGeneratingScreen navigation={navigation as never} route={{ key: "gen", name: "PlanGenerating" } as never} pollIntervalMs={15} />
          ) : null}
          <PlanningProbe />
        </>
      );
    }
    const tree = (planning: boolean) => (
      <AuthProvider tripApi={api}>
        <TripDraftProvider initialDraft={{ ...emptyDraft, trip }}>
          <Harness planning={planning} />
        </TripDraftProvider>
      </AuthProvider>
    );
    const { rerender } = render(tree(true));

    await waitFor(() => expect(api.getItineraryRunStatus).toHaveBeenCalled());
    expect(screen.getByTestId("planning-trip")).toHaveTextContent("trip-1");

    // Leaving by any route (back arrow, swipe, Android back) unmounts the screen.
    rerender(tree(false));

    expect(cancelItineraryRun).toHaveBeenCalledTimes(1);
    expect(cancelItineraryRun).toHaveBeenCalledWith("trip-1", "run-1");
    expect(screen.getByTestId("planning-trip")).toHaveTextContent("none");
    const polls = (api.getItineraryRunStatus as jest.Mock).mock.calls.length;
    await new Promise((resolve) => setTimeout(resolve, 60));
    expect((api.getItineraryRunStatus as jest.Mock).mock.calls.length).toBe(polls);
    expect(navigation.replace).not.toHaveBeenCalled();
  });

  it("cancels a run whose start request finishes after the screen was left", async () => {
    let resolveStart: (value: ItineraryRunStatusResponse) => void = () => undefined;
    const cancelItineraryRun = jest.fn().mockResolvedValue(makeRunStatus({ status: "cancelled" }));
    const api = createRunTripApi({
      startItineraryRun: jest.fn(
        () =>
          new Promise<ItineraryRunStatusResponse>((resolve) => {
            resolveStart = resolve;
          })
      ),
      cancelItineraryRun
    });

    const { unmount } = renderLiveScreen(api, 15);
    await waitFor(() => expect(api.startItineraryRun).toHaveBeenCalledTimes(1));
    unmount();
    expect(cancelItineraryRun).not.toHaveBeenCalled();

    await act(async () => {
      resolveStart(makeRunStatus({ run_id: "run-late" }));
    });

    expect(cancelItineraryRun).toHaveBeenCalledWith("trip-1", "run-late");
    expect(api.getItineraryRunStatus).not.toHaveBeenCalled();
  });

  it("does not navigate when unmounted before polling completes", async () => {
    let resolvePoll: (value: ItineraryRunStatusResponse) => void = () => undefined;
    const api = createRunTripApi({
      getItineraryRunStatus: jest.fn(
        () =>
          new Promise<ItineraryRunStatusResponse>((resolve) => {
            resolvePoll = resolve;
          })
      )
    });

    const { navigation, unmount } = renderLiveScreen(api, 15);
    await waitFor(() => expect(api.getItineraryRunStatus).toHaveBeenCalledTimes(1));

    unmount();
    resolvePoll(
      makeRunStatus({
        status: "completed",
        result: completedItinerary
      })
    );
    await Promise.resolve();

    expect(navigation.replace).not.toHaveBeenCalled();
  });

  it("falls back to trip.destination_id when draft.destination is null", async () => {
    const nhaTrangTrip = {
      ...trip,
      destination_id: "nha-trang"
    } as TripProfileResponse;
    const api = createRunTripApi({
      getItineraryRunStatus: jest.fn().mockResolvedValue(makeRunStatus({ destination_id: "nha-trang" }))
    });
    const navigation = { navigate: jest.fn(), goBack: jest.fn(), replace: jest.fn() };
    render(
      <AuthProvider tripApi={api}>
        <TripDraftProvider initialDraft={{ ...emptyDraft, destination: null, trip: nhaTrangTrip }}>
          <PlanGeneratingScreen
            navigation={navigation as never}
            route={{ key: "gen", name: "PlanGenerating" } as never}
            pollIntervalMs={40}
          />
        </TripDraftProvider>
      </AuthProvider>
    );

    expect(screen.getByText("Nha Trang")).toBeTruthy();
    expect(screen.getByText("Đang lập kế hoạch")).toBeTruthy();
    expect(screen.getByText(/Mẹo hữu ích khi khám phá Nha Trang/)).toBeTruthy();
    await waitFor(() => expect(api.startItineraryRun).toHaveBeenCalledTimes(1));
  });

  it("shows a retryable error instead of hanging when the server marks the run cancelled", async () => {
    const startItineraryRun = jest
      .fn()
      .mockResolvedValueOnce(makeRunStatus({ run_id: "run-1", status: "running" }))
      .mockResolvedValueOnce(makeRunStatus({ run_id: "run-2", status: "completed", result: completedItinerary }));
    const getItineraryRunStatus = jest
      .fn()
      .mockResolvedValueOnce(makeRunStatus({ run_id: "run-1", status: "cancelled" }));
    const api = createRunTripApi({ startItineraryRun, getItineraryRunStatus });

    const { navigation } = renderLiveScreen(api, 15);

    expect(await screen.findByText("Lượt tạo lịch trình đã bị hủy. Bạn có thể thử lại.")).toBeTruthy();
    expect(navigation.replace).not.toHaveBeenCalled();

    fireEvent.press(screen.getByRole("button", { name: "Thử lại" }));
    await waitFor(() => expect(navigation.replace).toHaveBeenCalledWith("ItineraryResult", { tripId: "trip-1" }));
    expect(startItineraryRun).toHaveBeenCalledTimes(2);
  });
});
