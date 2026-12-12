import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { useCallback, useEffect, useMemo, useRef, useState, type ComponentProps } from "react";
import { Pressable, ScrollView, Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { ApiClientError } from "../../../api/client/errors";
import type { ItineraryRunStatusResponse, ItineraryRunStepStatus } from "../../../api/client/tourGuideApi";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { RetryState } from "../../../components/AsyncState";
import type { RootStackParamList } from "../../../navigation/types";
import { tokens } from "../../../theme/tokens";
import { useAuth } from "../../auth/AuthContext";
import { useTripDraft } from "../TripDraftContext";
import { styles } from "./PlanGeneratingScreen.styles";

export const PLAN_GENERATING_STEP_LABELS: ReadonlyArray<{
  step: ItineraryRunStepStatus["step"];
  label: string;
}> = [
  { step: "gather_facts", label: "Tìm điểm tham quan, lưu trú & thời tiết" },
  { step: "draft_itinerary", label: "Sắp xếp lịch trình tham quan & nghỉ ngơi" },
  { step: "enrich_slots", label: "Tính đường đi, giờ mở cửa & chi phí dự kiến" },
  { step: "validate_draft", label: "Kiểm tra tính khả thi & hoàn thiện hành trình" },
  { step: "review_draft", label: "Chuyên gia rà soát trải nghiệm, chi phí & an toàn" }
];

export const PLAN_GENERATING_WAITING_MESSAGES: ReadonlyArray<string> = [
  "Đang chọn những điểm đến hợp với bạn nhất",
  "Một hành trình đẹp cần thêm chút thời gian",
  "Các chuyên gia đang rà soát từng chặng đi",
  "Sắp xong rồi, đợi thêm chút nhé",
  "Còn một chút thôi, cố lên nào"
];

const WAITING_MESSAGE_INTERVAL_SECONDS = 20;

type Props = NativeStackScreenProps<RootStackParamList, "PlanGenerating"> & {
  pollIntervalMs?: number;
};

type PlanError = { message: string; conflict?: boolean; tripOnlyUnavailable?: boolean; planningMemoriesChanged?: boolean };

const tripOnlyUnavailable: PlanError = {
  message: "Lưu ý tạm đã hết hạn hoặc không còn dùng được cho hồ sơ này. Hãy quay lại và nêu lại lưu ý nếu cần áp dụng.",
  tripOnlyUnavailable: true
};

// Backend detail for a second run on a trip that is still being planned (409).
const RUN_IN_PROGRESS_DETAIL = "An itinerary run is already in progress for this trip";

function isTripOnlyError(detail: string | null | undefined): boolean {
  return Boolean(detail?.startsWith("Trip-only constraint") || detail === "Trip profile changed; request a new proposal");
}

const DESTINATION_TIPS: Record<string, string> = {
  "da-lat": "Đà Lạt buổi tối thường se lạnh (15-18°C), hãy chuẩn bị áo khoác ấm và ô nhỏ khi tham quan ngoài trời.",
  "nha-trang": "Nha Trang nhiều nắng biển, hãy mang theo kem chống nắng, kính râm và bổ sung nước thường xuyên."
};

const MAX_VALIDATION_ROUNDS = 4;
const MAX_REVIEW_ROUNDS = 2;

const STEP_MATERIAL_ICONS: Record<ItineraryRunStepStatus["step"], ComponentProps<typeof MaterialIcons>["name"]> = {
  gather_facts: "search",
  draft_itinerary: "calendar-month",
  enrich_slots: "route",
  validate_draft: "fact-check",
  review_draft: "groups"
};

function phaseBadgeLabel(runStatus: ItineraryRunStatusResponse | null): string {
  const reviewRound = Math.max(0, Math.min(MAX_REVIEW_ROUNDS, runStatus?.review_round ?? 0));
  if (runStatus?.current_step === "review_draft" && reviewRound > 0) {
    return `Kiểm duyệt ${reviewRound}/${MAX_REVIEW_ROUNDS}`;
  }
  // Reviewers asked for changes: the planner is re-running on their findings.
  if (reviewRound > 0) return "Chỉnh theo góp ý";
  const plannerRound = Math.max(1, Math.min(MAX_VALIDATION_ROUNDS, runStatus?.round ?? 1));
  return `Vòng ${plannerRound}/${MAX_VALIDATION_ROUNDS}`;
}

function errorMessage(error: unknown, isReplan: boolean): string {
  if (error instanceof ApiClientError) {
    if (error.kind === "conflict") {
      return isReplan
        ? "Lịch trình đã thay đổi hoặc có mục đã hoàn tất. Hãy tải lại trước khi tối ưu."
        : "Hồ sơ đã thay đổi hoặc chưa sẵn sàng để lập lịch.";
    }
    if (error.kind === "unavailable") return "Dịch vụ AI tạm thời không khả dụng. Vui lòng thử lại sau.";
    if (error.kind === "unauthorized") return "Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại.";
    if (error.kind === "validation_error") return "Hồ sơ chuyến đi chưa đủ thông tin để lập lịch.";
    return isReplan ? "Không thể tối ưu lại lịch trình. Hãy thử lại." : "Không thể tạo lịch trình. Hãy thử lại.";
  }
  return isReplan ? "Không thể tối ưu lại lịch trình." : "Không thể tạo lịch trình.";
}

/** Seconds since mount, ticking only while `running`; re-key the caller to restart from 0. */
function useElapsedSeconds(running: boolean): number {
  const [elapsed, setElapsed] = useState(0);
  useEffect(() => {
    if (!running) return undefined;
    const timer = setInterval(() => setElapsed((current) => current + 1), 1000);
    return () => clearInterval(timer);
  }, [running]);
  return elapsed;
}

/** Only this line re-renders every second, not the whole generating screen. */
function ElapsedText({ running }: { running: boolean }) {
  const elapsed = useElapsedSeconds(running);
  return <Text style={styles.elapsedText}>{`Đã chờ ${formatElapsed(elapsed)}`}</Text>;
}

function WaitingMessage({ running }: { running: boolean }) {
  const elapsed = useElapsedSeconds(running);
  const message = PLAN_GENERATING_WAITING_MESSAGES[Math.floor(elapsed / WAITING_MESSAGE_INTERVAL_SECONDS) % PLAN_GENERATING_WAITING_MESSAGES.length];
  return <Text accessibilityLiveRegion="polite" style={styles.waitingMessage} testID="generating-waiting-message">{message}</Text>;
}

function formatElapsed(seconds: number): string {
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

function stepStatusLabel(status: ItineraryRunStepStatus["status"]): string {
  switch (status) {
    case "running":
      return "Đang chạy";
    case "completed":
      return "Hoàn tất";
    case "failed":
      return "Thất bại";
    default:
      return "Chờ";
  }
}

export function PlanGeneratingScreen({ navigation, route, pollIntervalMs = 750 }: Props) {
  const { draft, updateDraft } = useTripDraft();
  const { tripApi, readTripOnlyMemory, invalidateTripOnlyMemory, acknowledgeTripOnlyRenewal } = useAuth();
  const mode = route?.params?.mode ?? "create";
  const isReplan = mode === "replan";
  const paramTripId = route?.params?.tripId;
  const replanRequest = route?.params?.replanRequest;

  const [error, setError] = useState<PlanError | null>(null);
  // Bumped to restart the elapsed clock; the per-second ticking lives in small child components.
  const [elapsedEpoch, setElapsedEpoch] = useState(0);
  const [runStatus, setRunStatus] = useState<ItineraryRunStatusResponse | null>(null);
  const started = useRef(false);
  const mounted = useRef(true);
  const cancelled = useRef(false);
  const inFlight = useRef<AbortController | null>(null);
  const activeRunId = useRef<string | null>(null);
  const pollTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const pollWake = useRef<(() => void) | null>(null);
  const activeTripId = paramTripId ?? draft.trip?.trip_id;
  const trip = draft.trip?.trip_id === activeTripId ? draft.trip : null;
  const pendingMemorySelection = draft.planningMemorySelection;
  const memorySelection = !isReplan && pendingMemorySelection?.tripId === activeTripId ? pendingMemorySelection : null;

  const destinationId = draft.destination?.destination_id || trip?.destination_id || "da-lat";
  const destinationName = draft.destination?.name_vi || (destinationId === "nha-trang" ? "Nha Trang" : "Đà Lạt");

  const destinationTip = useMemo(() => DESTINATION_TIPS[destinationId] || DESTINATION_TIPS["da-lat"], [destinationId]);

  const clearPollTimer = useCallback(() => {
    if (pollTimer.current) {
      clearTimeout(pollTimer.current);
      pollTimer.current = null;
    }
    const wake = pollWake.current;
    pollWake.current = null;
    wake?.();
  }, []);

  const cancelServerRun = useCallback(
    (tripId: string, runId: string) => {
      if (!tripApi.cancelItineraryRun) return;
      // Best effort: this also runs during unmount, where a rejection must not surface.
      void Promise.resolve(tripApi.cancelItineraryRun(tripId, runId)).catch(() => undefined);
    },
    [tripApi]
  );

  const sleepPollInterval = useCallback(
    () =>
      new Promise<void>((resolve) => {
        clearPollTimer();
        pollWake.current = resolve;
        pollTimer.current = setTimeout(() => {
          pollTimer.current = null;
          pollWake.current = null;
          resolve();
        }, pollIntervalMs);
      }),
    [clearPollTimer, pollIntervalMs]
  );

  const generate = useCallback(
    async (acknowledgedRenewal = false) => {
      if (!activeTripId) return;
      setError(null);
      setElapsedEpoch((value) => value + 1);
      setRunStatus(null);
      cancelled.current = false;
      const getRunStatus = tripApi.getItineraryRunStatus;
      const resumeRunId = getRunStatus && !acknowledgedRenewal ? activeRunId.current : null;
      clearPollTimer();
      const selection = readTripOnlyMemory(activeTripId);
      if (!resumeRunId && selection.needsRenewal && !acknowledgedRenewal) {
        setError(tripOnlyUnavailable);
        return;
      }
      const constraintIds = !resumeRunId ? selection.ids : [];
      const excludedIds = memorySelection?.excludedIds;
      const planningArgs = excludedIds?.length
        ? ([constraintIds.length ? constraintIds : undefined, excludedIds] as const)
        : constraintIds.length
          ? ([constraintIds] as const)
          : ([] as const);
      const replanBody = replanRequest && (constraintIds.length ? { ...replanRequest, session_constraint_ids: constraintIds } : replanRequest);
      const handleRunError = (caught: unknown) => {
        if (caught instanceof ApiClientError && caught.status === 409 && caught.message === RUN_IN_PROGRESS_DETAIL) {
          // Not a profile conflict: offer a plain retry instead of "recreate profile".
          setError({ message: "Chuyến đi này đang được AI lập lịch ở một phiên khác. Hãy đợi ít phút rồi thử lại." });
        } else if (caught instanceof ApiClientError && caught.status === 409 && caught.message === "Planning memories changed; refresh the selection") {
          setError({ message: "Danh sách sở thích đã thay đổi. Hãy xem lại lựa chọn trước khi tạo lịch trình.", planningMemoriesChanged: true });
        } else if (caught instanceof ApiClientError && ((constraintIds.length > 0 && caught.status === 404) || isTripOnlyError(caught.message))) {
          invalidateTripOnlyMemory(activeTripId);
          setError(tripOnlyUnavailable);
        } else {
          setError({ message: errorMessage(caught, isReplan), conflict: caught instanceof ApiClientError && caught.kind === "conflict" });
        }
      };
      updateDraft({ planningTripId: activeTripId });

      const canStartRun = isReplan ? Boolean(tripApi.startReplanRun && replanBody) : Boolean(tripApi.startItineraryRun && trip);

      if (resumeRunId || canStartRun) {
        try {
          let currentRun =
            resumeRunId && getRunStatus
              ? await getRunStatus(activeTripId, resumeRunId)
              : isReplan
                ? await tripApi.startReplanRun!(activeTripId, replanBody!)
                : await tripApi.startItineraryRun!(activeTripId, trip!.version, ...planningArgs);
          if (!mounted.current || cancelled.current) {
            // The user left while the start request was in flight: stop the now orphaned server run.
            if (currentRun.status === "running") cancelServerRun(activeTripId, currentRun.run_id);
            return;
          }
          activeRunId.current = currentRun.run_id;
          setRunStatus(currentRun);

          while (currentRun.status === "running") {
            if (!getRunStatus) throw new Error("Itinerary run polling is unavailable");
            await sleepPollInterval();
            if (!mounted.current || cancelled.current) return;
            for (let attempt = 0; ; attempt++) {
              try {
                currentRun = await getRunStatus(activeTripId, currentRun.run_id);
                break;
              } catch (failure) {
                if (!(failure instanceof ApiClientError) || failure.kind !== "unavailable" || attempt >= 2) throw failure;
                await sleepPollInterval();
                if (!mounted.current || cancelled.current) return;
              }
            }
            if (!mounted.current || cancelled.current) return;
            setRunStatus(currentRun);
          }

          if (currentRun.status === "needs_clarification") {
            activeRunId.current = null;
            const questions = currentRun.clarification_questions ?? [];
            updateDraft({
              planningTripId: null,
              trip: trip
                ? {
                    ...trip,
                    version: currentRun.trip_version ?? trip.version,
                    status: "clarifying",
                    profile: { ...trip.profile, route: "ask_user" },
                    clarification_questions: questions
                  }
                : trip
            });
            if (mounted.current && !cancelled.current) {
              navigation.replace("TripSuggestions");
            }
            return;
          }

          if (currentRun.status === "completed") {
            activeRunId.current = null;
            const nextItinerary = currentRun.result ?? null;
            updateDraft({
              itinerary: nextItinerary,
              planningTripId: null,
              ...(nextItinerary && memorySelection ? { planningMemorySelection: null } : {}),
              trip: trip && nextItinerary ? { ...trip, version: nextItinerary.version } : trip
            });
            if (mounted.current && !cancelled.current) {
              navigation.replace("ItineraryResult", { tripId: activeTripId });
            }
            return;
          }

          if (currentRun.status === "failed") {
            activeRunId.current = null;
            updateDraft({ planningTripId: null });
            if (isTripOnlyError(currentRun.error_detail)) {
              invalidateTripOnlyMemory(activeTripId);
              setError(tripOnlyUnavailable);
            } else {
              setError({ message: currentRun.error_detail || (isReplan ? "Không thể tối ưu lại lịch trình." : "Không thể tạo lịch trình.") });
            }
            return;
          }

          activeRunId.current = null;
          updateDraft({ planningTripId: null });
          if (mounted.current && !cancelled.current) {
            setError({
              message:
                currentRun.error_detail ||
                (isReplan
                  ? "Lượt tối ưu lịch trình đã bị hủy. Bạn có thể thử lại."
                  : "Lượt tạo lịch trình đã bị hủy. Bạn có thể thử lại.")
            });
          }
        } catch (caught) {
          if (!(caught instanceof ApiClientError) || caught.kind !== "unavailable") activeRunId.current = null;
          updateDraft({ planningTripId: null });
          if (!mounted.current || cancelled.current || (caught instanceof ApiClientError && caught.kind === "cancelled")) {
            return;
          }
          handleRunError(caught);
        }
        return;
      }

      const controller = new AbortController();
      inFlight.current = controller;
      try {
        const itinerary =
          isReplan && tripApi.replanItinerary && replanBody
            ? await tripApi.replanItinerary(activeTripId, replanBody, controller.signal)
            : await tripApi.createItinerary(activeTripId, trip?.version ?? 1, controller.signal, ...planningArgs);
        updateDraft({
          itinerary,
          planningTripId: null,
          ...(memorySelection ? { planningMemorySelection: null } : {}),
          trip: trip ? { ...trip, version: itinerary.version } : trip
        });
        if (mounted.current) navigation.replace("ItineraryResult", { tripId: activeTripId });
      } catch (caught) {
        updateDraft({ planningTripId: null });
        if (!mounted.current || (caught instanceof ApiClientError && caught.kind === "cancelled")) return;
        handleRunError(caught);
      } finally {
        if (inFlight.current === controller) inFlight.current = null;
      }
    },
    [
      activeTripId,
      cancelServerRun,
      clearPollTimer,
      invalidateTripOnlyMemory,
      isReplan,
      memorySelection,
      navigation,
      readTripOnlyMemory,
      replanRequest,
      sleepPollInterval,
      trip,
      tripApi,
      updateDraft
    ]
  );

  const latest = useRef({ activeTripId, cancelServerRun, updateDraft });
  useEffect(() => {
    latest.current = { activeTripId, cancelServerRun, updateDraft };
  });

  // Every way out of this screen (buttons, swipe, Android back) stops the server run and releases
  // the "planning" lock; nothing can resume an abandoned run once polling stops.
  const abandonRun = useCallback(() => {
    const { activeTripId: tripId, cancelServerRun: cancelRun, updateDraft: update } = latest.current;
    cancelled.current = true;
    clearPollTimer();
    inFlight.current?.abort();
    const runId = activeRunId.current;
    activeRunId.current = null;
    if (tripId && runId) cancelRun(tripId, runId);
    update({ planningTripId: null });
  }, [clearPollTimer]);

  const cancelPlanning = () => {
    abandonRun();
    navigation.goBack();
  };

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      abandonRun();
    };
  }, [abandonRun]);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    void generate();
  }, [generate]);

  const stepStatusMap = useMemo(() => {
    const map = new Map<ItineraryRunStepStatus["step"], ItineraryRunStepStatus["status"]>();
    for (const item of runStatus?.steps ?? []) {
      map.set(item.step, item.status);
    }
    return map;
  }, [runStatus]);

  const hasActiveTripNotes = activeTripId ? readTripOnlyMemory(activeTripId).ids.length > 0 : false;
  const continueLabel = isReplan
    ? "Bỏ lưu ý hết hiệu lực"
    : hasActiveTripNotes
      ? "Tiếp tục với lưu ý còn hiệu lực"
      : "Tiếp tục không dùng lưu ý tạm";

  return (
    <AppScreen scroll={false}>
      <ScrollView contentContainerStyle={styles.content} showsVerticalScrollIndicator={false}>
        <View style={styles.topBar}>
          <Pressable accessibilityLabel="Quay lại" accessibilityRole="button" hitSlop={8} onPress={() => navigation.goBack()} style={styles.roundBtn}>
            <MaterialIcons color={tokens.color.inkSoft} name="close" size={20} />
          </Pressable>
          <View style={styles.topTitleWrap}>
            <Text style={styles.navTitle}>{destinationName}</Text>
            <Text style={styles.topSubMeta} testID="generating-round-badge">{phaseBadgeLabel(runStatus)}</Text>
          </View>
          <View importantForAccessibility="no" style={styles.topBarSpacer} />
        </View>

        {error ? (
          error.tripOnlyUnavailable ? (
            <RetryState
              actionLabel={continueLabel}
              message={error.message}
              onRetry={() => {
                if (!activeTripId) return;
                acknowledgeTripOnlyRenewal(activeTripId);
                if (isReplan) navigation.goBack();
                else void generate(true);
              }}
              title="Lưu ý tạm không còn khả dụng"
            />
          ) : error.planningMemoriesChanged ? (
            <RetryState actionLabel="Xem lại sở thích" message={error.message} onRetry={() => navigation.goBack()} title="Sở thích cần được tải lại" />
          ) : error.conflict ? (
            <RetryState
              actionLabel={isReplan ? "Quay lại lịch trình" : "Tạo lại hồ sơ"}
              message={error.message}
              onRetry={() => {
                if (isReplan) {
                  navigation.goBack();
                  return;
                }
                updateDraft({ trip: null, submittedRequest: null, itinerary: null });
                navigation.navigate("TripBasic");
              }}
              title={isReplan ? "Chưa tối ưu được lịch trình" : "Chưa tạo được lịch trình"}
            />
          ) : (
            <RetryState message={error.message} onRetry={() => void generate()} title={isReplan ? "Chưa tối ưu được lịch trình" : "Chưa tạo được lịch trình"} />
          )
        ) : (
          <>
            <View style={styles.heroCenter}>
              <View importantForAccessibility="no" style={styles.orbHaloOuter}>
                <View style={styles.orbHaloInner}>
                  <View style={styles.orbCore}>
                    <MaterialIcons color={tokens.color.white} name="auto-awesome" size={52} />
                  </View>
                </View>
              </View>

              <Text style={styles.title}>
                {isReplan ? "Đang tối ưu lịch" : "Đang lập kế hoạch"}
              </Text>
              <Text style={styles.subtitle}>
                {isReplan
                  ? "Hệ thống đang điều chỉnh lịch trình theo ưu tiên mới và giữ nguyên các điểm đã hoàn tất."
                  : "Hệ thống đang chọn điểm tham quan, kiểm tra thời tiết, đường đi và giờ mở cửa."}
              </Text>
              <ElapsedText key={`elapsed-${elapsedEpoch}`} running={!error} />
            </View>

            <View style={styles.timelineCard}>
              {PLAN_GENERATING_STEP_LABELS.map(({ step, label }, index) => {
                const status = stepStatusMap.get(step) ?? "pending";
                const isLast = index === PLAN_GENERATING_STEP_LABELS.length - 1;
                const matIcon = STEP_MATERIAL_ICONS[step];
                return (
                  <View key={step} style={styles.tlItem} testID={`generating-step-${step}`}>
                    <View importantForAccessibility="no" style={styles.tlLeftCol}>
                      <View
                        style={[
                          styles.tlDot,
                          status === "completed" && styles.tlDotDone,
                          status === "running" && styles.tlDotRun,
                          status === "failed" && styles.tlDotFail
                        ]}
                      >
                        <MaterialIcons
                          color={
                            status === "completed" || status === "running" || status === "failed"
                              ? tokens.color.white
                              : tokens.color.slateMuted
                          }
                          name={
                            status === "completed"
                              ? "check"
                              : status === "failed"
                                ? "close"
                                : matIcon
                          }
                          size={16}
                        />
                      </View>
                      {!isLast ? (
                        <View style={[styles.tlConnector, status === "completed" && styles.tlConnectorDone]} />
                      ) : null}
                    </View>
                    <View style={[styles.tlRightCol, isLast && styles.tlRightColLast]}>
                      <Text
                        style={[
                          styles.stageLabel,
                          status === "running" && styles.stageLabelActive,
                          status === "completed" && styles.stageLabelDone,
                          status === "failed" && styles.stageLabelFailed
                        ]}
                      >
                        {label}
                      </Text>
                      {status !== "pending" ? (
                        <Text
                          style={[
                            styles.stageSub,
                            status === "running" && styles.stageSubRun,
                            status === "failed" && styles.stageSubFail
                          ]}
                        >
                          {stepStatusLabel(status)}
                        </Text>
                      ) : null}
                    </View>
                  </View>
                );
              })}
            </View>

            <View style={styles.infoBanner}>
              <MaterialIcons color={tokens.color.roamBlue} name="lightbulb" size={20} />
              <View style={styles.infoBannerCopy}>
                <WaitingMessage key={`waiting-${elapsedEpoch}`} running={!error} />
                <Text style={styles.tipText}>{`Mẹo hữu ích khi khám phá ${destinationName}: ${destinationTip}`}</Text>
              </View>
            </View>
          </>
        )}
      </ScrollView>

      <View style={styles.dock}>
        {error ? (
          <Pressable accessibilityRole="button" onPress={() => navigation.goBack()} style={styles.dockTextBtn}>
            <Text style={styles.dockTextBtnLabel}>{isReplan ? "Quay lại chỉnh sửa" : "Quay lại hồ sơ"}</Text>
          </Pressable>
        ) : (
          <AppButton label="Hủy" onPress={cancelPlanning} variant="outline" />
        )}
      </View>
    </AppScreen>
  );
}
