import { ArrowLeft, Bot, CalendarRange, CheckCircle2, CircleAlert, Lightbulb, Route, Search, ShieldCheck, X, type LucideIcon } from "lucide-react-native";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ActivityIndicator, Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { ApiClientError } from "../../../api/client/errors";
import type {
  ItineraryRunStatusResponse,
  ItineraryRunStepStatus
} from "../../../api/client/tourGuideApi";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { RetryState } from "../../../components/AsyncState";
import type { RootStackParamList } from "../../../navigation/types";
import { tokens } from "../../../theme/tokens";
import { useAuth } from "../../auth/AuthContext";
import { useTripDraft } from "../TripDraftContext";
import { styles } from "./PlanGeneratingScreen.styles";

export const PLAN_GENERATING_STEP_LABELS: ReadonlyArray<{
  step: "gather_facts" | "draft_itinerary" | "enrich_slots" | "validate_draft";
  label: string;
}> = [
  { step: "gather_facts", label: "Tìm điểm tham quan, lưu trú & thời tiết" },
  { step: "draft_itinerary", label: "Sắp xếp lịch trình tham quan & nghỉ ngơi" },
  { step: "enrich_slots", label: "Tính đường đi, giờ mở cửa & chi phí dự kiến" },
  { step: "validate_draft", label: "Kiểm tra tính khả thi & hoàn thiện hành trình" }
];

type Props = NativeStackScreenProps<RootStackParamList, "PlanGenerating"> & {
  pollIntervalMs?: number;
};

type PlanError = { message: string; conflict?: boolean; tripOnlyUnavailable?: boolean; planningMemoriesChanged?: boolean };

const tripOnlyUnavailable: PlanError = {
  message: "Lưu ý tạm đã hết hạn hoặc không còn dùng được cho hồ sơ này. Hãy quay lại và nêu lại lưu ý nếu cần áp dụng.",
  tripOnlyUnavailable: true
};

function isTripOnlyError(detail: string | null | undefined): boolean {
  return Boolean(detail?.startsWith("Trip-only constraint") || detail === "Trip profile changed; request a new proposal");
}

const DESTINATION_TIPS: Record<string, string> = {
  "da-lat":
    "Đà Lạt buổi tối thường se lạnh (15-18°C), hãy chuẩn bị áo khoác ấm và ô nhỏ khi tham quan ngoài trời.",
  "nha-trang":
    "Nha Trang nhiều nắng biển, hãy mang theo kem chống nắng, kính râm và bổ sung nước thường xuyên."
};

const MAX_VALIDATION_ROUNDS = 4;

const STEP_ICONS: Record<(typeof PLAN_GENERATING_STEP_LABELS)[number]["step"], LucideIcon> = {
  gather_facts: Search,
  draft_itinerary: CalendarRange,
  enrich_slots: Route,
  validate_draft: ShieldCheck
};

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

function formatElapsed(seconds: number): string {
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

function stepStatusLabel(status: ItineraryRunStepStatus["status"]): string {
  switch (status) {
    case "running":
      return "Đang xử lý";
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
  const [elapsed, setElapsed] = useState(0);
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
  const destinationName =
    draft.destination?.name_vi || (destinationId === "nha-trang" ? "Nha Trang" : "Đà Lạt");

  const destinationTip = useMemo(
    () => DESTINATION_TIPS[destinationId] || DESTINATION_TIPS["da-lat"],
    [destinationId]
  );

  const clearPollTimer = useCallback(() => {
    if (pollTimer.current) {
      clearTimeout(pollTimer.current);
      pollTimer.current = null;
    }
    const wake = pollWake.current;
    pollWake.current = null;
    wake?.();
  }, []);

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

  const generate = useCallback(async (acknowledgedRenewal = false) => {
    if (!activeTripId) return;
    setError(null);
    setElapsed(0);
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
      ? [constraintIds.length ? constraintIds : undefined, excludedIds] as const
      : constraintIds.length ? [constraintIds] as const : [] as const;
    const replanBody = replanRequest && (constraintIds.length
      ? { ...replanRequest, session_constraint_ids: constraintIds }
      : replanRequest);
    const handleRunError = (caught: unknown) => {
      if (caught instanceof ApiClientError && caught.status === 409 && caught.message === "Planning memories changed; refresh the selection") {
        setError({ message: "Danh sách sở thích đã thay đổi. Hãy xem lại lựa chọn trước khi tạo lịch trình.", planningMemoriesChanged: true });
      } else if (caught instanceof ApiClientError && (
        (constraintIds.length > 0 && caught.status === 404) || isTripOnlyError(caught.message)
      )) {
        invalidateTripOnlyMemory(activeTripId);
        setError(tripOnlyUnavailable);
      } else {
        setError({ message: errorMessage(caught, isReplan), conflict: caught instanceof ApiClientError && caught.kind === "conflict" });
      }
    };
    updateDraft({ planningTripId: activeTripId });

    const canStartRun = isReplan
      ? Boolean(tripApi.startReplanRun && replanBody)
      : Boolean(tripApi.startItineraryRun && trip);

    if (resumeRunId || canStartRun) {
      try {
        let currentRun = resumeRunId && getRunStatus
          ? await getRunStatus(activeTripId, resumeRunId)
          : isReplan
            ? await tripApi.startReplanRun!(activeTripId, replanBody!)
            : await tripApi.startItineraryRun!(activeTripId, trip!.version, ...planningArgs);
        if (!mounted.current || cancelled.current) return;
        activeRunId.current = currentRun.run_id;
        setRunStatus(currentRun);

        while (currentRun.status === "running") {
          if (!getRunStatus) throw new Error("Itinerary run polling is unavailable");
          await sleepPollInterval();
          if (!mounted.current || cancelled.current) return;
          // A transient GET failure does not mean the server job failed. Retry
          // only this read; never submit a second planning POST here.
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
            trip:
              trip && nextItinerary
                ? { ...trip, version: nextItinerary.version }
                : trip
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
      const itinerary = isReplan && tripApi.replanItinerary && replanBody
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
  }, [activeTripId, clearPollTimer, invalidateTripOnlyMemory, isReplan, memorySelection, navigation, readTripOnlyMemory, replanRequest, sleepPollInterval, trip, tripApi, updateDraft]);

  const cancelPlanning = () => {
    cancelled.current = true;
    clearPollTimer();
    inFlight.current?.abort();
    const runId = activeRunId.current;
    if (activeTripId && runId && tripApi.cancelItineraryRun) {
      void tripApi.cancelItineraryRun(activeTripId, runId).catch(() => undefined);
    }
    updateDraft({ planningTripId: null });
    navigation.goBack();
  };

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      clearPollTimer();
    };
  }, [clearPollTimer]);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    void generate();
  }, [generate]);

  useEffect(() => {
    if (error) return undefined;
    const timer = setInterval(() => setElapsed((current) => current + 1), 1000);
    return () => clearInterval(timer);
  }, [error]);

  const stepStatusMap = useMemo(() => {
    const map = new Map<ItineraryRunStepStatus["step"], ItineraryRunStepStatus["status"]>();
    for (const item of runStatus?.steps ?? []) {
      map.set(item.step, item.status);
    }
    return map;
  }, [runStatus]);

  const currentRound = Math.max(1, Math.min(MAX_VALIDATION_ROUNDS, runStatus?.round ?? 1));
  const hasActiveTripNotes = activeTripId ? readTripOnlyMemory(activeTripId).ids.length > 0 : false;
  const continueLabel = isReplan
    ? "Bỏ lưu ý hết hiệu lực"
    : hasActiveTripNotes ? "Tiếp tục với lưu ý còn hiệu lực" : "Tiếp tục không dùng lưu ý tạm";

  return (
    <AppScreen scroll={false}>
      <View style={styles.content}>
        <Text style={styles.navTitle}>{isReplan ? "Đang tối ưu lịch" : "Đang lập kế hoạch"}</Text>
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
            <RetryState
              actionLabel="Xem lại sở thích"
              message={error.message}
              onRetry={() => navigation.goBack()}
              title="Sở thích cần được tải lại"
            />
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
            <RetryState
              message={error.message}
              onRetry={() => void generate()}
              title={isReplan ? "Chưa tối ưu được lịch trình" : "Chưa tạo được lịch trình"}
            />
          )
        ) : (
          <>
            <View style={styles.progressCard}>
              <Bot color={tokens.color.primary} size={36} />
              <ActivityIndicator color={tokens.color.primary} size="large" />
              <View style={styles.roundBadge} testID="generating-round-badge">
                <Text style={styles.roundBadgeText}>
                  Vòng {currentRound}/{MAX_VALIDATION_ROUNDS}
                </Text>
              </View>
              <Text style={styles.stageText}>Đã chờ {formatElapsed(elapsed)}</Text>
            </View>

            <Text style={styles.title}>
              {isReplan
                ? `AI đang tối ưu lại lịch trình ${destinationName}`
                : `AI đang xây dựng chuyến đi ${destinationName} cho bạn`}
            </Text>
            <Text style={styles.subtitle}>
              {isReplan
                ? "Hệ thống đang điều chỉnh lịch trình theo ưu tiên mới và giữ nguyên các điểm đã hoàn tất."
                : "Hệ thống đang chọn điểm tham quan, kiểm tra thời tiết, đường đi và giờ mở cửa. Có thể mất vài phút."}
            </Text>

            <View style={styles.stageList}>
              {PLAN_GENERATING_STEP_LABELS.map(({ step, label }) => {
                const status = stepStatusMap.get(step) ?? "pending";
                const StepIcon = STEP_ICONS[step];
                return (
                  <View key={step} style={styles.stageRow} testID={`generating-step-${step}`}>
                    {status === "completed" ? (
                      <CheckCircle2 color={tokens.color.success} size={16} />
                    ) : status === "failed" ? (
                      <CircleAlert color={tokens.color.danger} size={16} />
                    ) : status === "running" ? (
                      <ActivityIndicator color={tokens.color.primary} size="small" />
                    ) : (
                      <StepIcon color={tokens.color.muted} size={16} />
                    )}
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
                    <Text style={styles.stageStatusPill}>{stepStatusLabel(status)}</Text>
                  </View>
                );
              })}
            </View>

            <View style={styles.destinationCard}>
              <View style={styles.tipHeader}><Lightbulb color={tokens.color.warningText} size={18} /><Text style={styles.destinationTitle}>Mẹo hữu ích khi khám phá {destinationName}</Text></View>
              <Text style={styles.destinationTip}>{destinationTip}</Text>
            </View>
          </>
        )}

        <View style={styles.action}>
          <AppButton
            icon={ArrowLeft}
            label={isReplan ? "Quay lại chỉnh sửa" : "Quay lại hồ sơ"}
            onPress={() => navigation.goBack()}
            variant="outline"
          />
          {error ? null : <AppButton icon={X} label="Hủy" onPress={cancelPlanning} variant="soft" />}
        </View>
      </View>
    </AppScreen>
  );
}
