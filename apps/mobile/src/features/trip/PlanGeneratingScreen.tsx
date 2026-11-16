import { Bot, CheckCircle2, CircleAlert } from "lucide-react-native";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ActivityIndicator, Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { ApiClientError } from "../../api/client/errors";
import type {
  ItineraryRunStatusResponse,
  ItineraryRunStepStatus
} from "../../api/client/tourGuideApi";
import { AppButton } from "../../components/AppButton";
import { AppScreen } from "../../components/AppScreen";
import { RetryState } from "../../components/AsyncState";
import type { RootStackParamList } from "../../navigation/types";
import { tokens } from "../../theme/tokens";
import { useAuth } from "../auth/AuthContext";
import { useTripDraft } from "./TripDraftContext";
import { styles } from "./PlanGeneratingScreen.styles";

export const PLAN_GENERATING_STEP_LABELS: ReadonlyArray<{
  step: "gather_facts" | "draft_itinerary" | "enrich_slots" | "validate_draft";
  label: string;
}> = [
  { step: "gather_facts", label: "Thu thập dữ liệu điểm đến & thời tiết" },
  { step: "draft_itinerary", label: "Tạo bản nháp lịch trình & phân bổ thời gian" },
  { step: "enrich_slots", label: "Bổ sung đường đi, giờ mở cửa & chi phí" },
  { step: "validate_draft", label: "Kiểm tra validator & tối ưu hoá" }
];

type Props = NativeStackScreenProps<RootStackParamList, "PlanGenerating"> & {
  pollIntervalMs?: number;
};

type PlanError = { message: string; conflict: boolean };

const DESTINATION_TIPS: Record<string, string> = {
  "da-lat":
    "Đà Lạt buổi tối thường se lạnh (15-18°C), hãy chuẩn bị áo khoác ấm và ô nhỏ khi tham quan ngoài trời.",
  "nha-trang":
    "Nha Trang nhiều nắng biển, hãy mang theo kem chống nắng, kính râm và bổ sung nước thường xuyên."
};

const MAX_VALIDATION_ROUNDS = 4;

function errorMessage(error: unknown): string {
  if (error instanceof ApiClientError) {
    if (error.kind === "conflict") return "Hồ sơ đã thay đổi hoặc chưa sẵn sàng để lập lịch.";
    if (error.kind === "unavailable") return "Dịch vụ AI tạm thời không khả dụng. Vui lòng thử lại sau.";
    return error.message;
  }
  return "Không thể tạo lịch trình.";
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

export function PlanGeneratingScreen({ navigation, pollIntervalMs = 750 }: Props) {
  const { draft, updateDraft } = useTripDraft();
  const { tripApi } = useAuth();
  const [error, setError] = useState<PlanError | null>(null);
  const [elapsed, setElapsed] = useState(0);
  const [runStatus, setRunStatus] = useState<ItineraryRunStatusResponse | null>(null);
  const started = useRef(false);
  const mounted = useRef(true);
  const cancelled = useRef(false);
  const inFlight = useRef<AbortController | null>(null);
  const activeRunId = useRef<string | null>(null);
  const pollTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const trip = draft.trip;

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
  }, []);

  const sleepPollInterval = useCallback(
    () =>
      new Promise<void>((resolve) => {
        clearPollTimer();
        pollTimer.current = setTimeout(() => {
          pollTimer.current = null;
          resolve();
        }, pollIntervalMs);
      }),
    [clearPollTimer, pollIntervalMs]
  );

  const generate = useCallback(async () => {
    if (!trip) return;
    setError(null);
    setElapsed(0);
    setRunStatus(null);
    cancelled.current = false;
    activeRunId.current = null;
    clearPollTimer();
    updateDraft({ planningTripId: trip.trip_id });

    const startRun = tripApi.startItineraryRun;
    const getRunStatus = tripApi.getItineraryRunStatus;

    if (startRun && getRunStatus) {
      try {
        let currentRun = await startRun(trip.trip_id, trip.version);
        if (!mounted.current || cancelled.current) return;
        activeRunId.current = currentRun.run_id;
        setRunStatus(currentRun);

        while (currentRun.status === "running") {
          await sleepPollInterval();
          if (!mounted.current || cancelled.current) return;
          currentRun = await getRunStatus(trip.trip_id, currentRun.run_id);
          if (!mounted.current || cancelled.current) return;
          setRunStatus(currentRun);
        }

        if (currentRun.status === "completed") {
          const nextItinerary = currentRun.result ?? null;
          updateDraft({
            itinerary: nextItinerary,
            planningTripId: null,
            trip: nextItinerary ? { ...trip, version: nextItinerary.version } : trip
          });
          if (mounted.current && !cancelled.current) {
            navigation.replace("ItineraryResult", { tripId: trip.trip_id });
          }
          return;
        }

        if (currentRun.status === "failed") {
          updateDraft({ planningTripId: null });
          setError({
            message: currentRun.error_detail || "Không thể tạo lịch trình.",
            conflict: false
          });
          return;
        }

        updateDraft({ planningTripId: null });
      } catch (caught) {
        updateDraft({ planningTripId: null });
        if (!mounted.current || cancelled.current || (caught instanceof ApiClientError && caught.kind === "cancelled")) {
          return;
        }
        setError({
          message: errorMessage(caught),
          conflict: caught instanceof ApiClientError && caught.kind === "conflict"
        });
      }
      return;
    }

    const controller = new AbortController();
    inFlight.current = controller;
    try {
      const itinerary = await tripApi.createItinerary(trip.trip_id, trip.version, controller.signal);
      updateDraft({ itinerary, planningTripId: null, trip: { ...trip, version: itinerary.version } });
      if (mounted.current) navigation.replace("ItineraryResult");
    } catch (caught) {
      updateDraft({ planningTripId: null });
      if (!mounted.current || (caught instanceof ApiClientError && caught.kind === "cancelled")) return;
      setError({
        message: errorMessage(caught),
        conflict: caught instanceof ApiClientError && caught.kind === "conflict"
      });
    } finally {
      if (inFlight.current === controller) inFlight.current = null;
    }
  }, [clearPollTimer, navigation, sleepPollInterval, trip, tripApi, updateDraft]);

  const cancelPlanning = () => {
    cancelled.current = true;
    clearPollTimer();
    inFlight.current?.abort();
    const runId = activeRunId.current;
    if (trip && runId && tripApi.cancelItineraryRun) {
      void tripApi.cancelItineraryRun(trip.trip_id, runId).catch(() => undefined);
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

  return (
    <AppScreen scroll={false}>
      <View style={styles.content}>
        <Text style={styles.navTitle}>Đang tạo</Text>
        {error ? (
          error.conflict ? (
            <RetryState
              actionLabel="Tạo lại hồ sơ"
              message={error.message}
              onRetry={() => {
                updateDraft({ trip: null, submittedRequest: null, itinerary: null });
                navigation.navigate("TripBasic");
              }}
              title="Chưa tạo được lịch trình"
            />
          ) : (
            <RetryState
              message={error.message}
              onRetry={() => void generate()}
              title="Chưa tạo được lịch trình"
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
              AI đang xây dựng chuyến đi {destinationName} cho bạn
            </Text>
            <Text style={styles.subtitle}>
              Planner đang chọn điểm đến, kiểm tra thời tiết, đường đi và giờ mở cửa. Có thể mất vài phút.
            </Text>

            <View style={styles.stageList}>
              {PLAN_GENERATING_STEP_LABELS.map(({ step, label }) => {
                const status = stepStatusMap.get(step) ?? "pending";
                return (
                  <View key={step} style={styles.stageRow} testID={`generating-step-${step}`}>
                    {status === "completed" ? (
                      <CheckCircle2 color={tokens.color.success} size={16} />
                    ) : status === "failed" ? (
                      <CircleAlert color={tokens.color.danger} size={16} />
                    ) : status === "running" ? (
                      <ActivityIndicator color={tokens.color.primary} size="small" />
                    ) : (
                      <View style={styles.stageDot} />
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
              <Text style={styles.destinationTitle}>Mẹo hữu ích khi khám phá {destinationName}</Text>
              <Text style={styles.destinationTip}>{destinationTip}</Text>
            </View>
          </>
        )}

        <View style={styles.action}>
          <AppButton label="Quay lại hồ sơ" onPress={() => navigation.goBack()} variant="outline" />
          {error ? null : <AppButton label="Hủy" onPress={cancelPlanning} variant="soft" />}
        </View>
      </View>
    </AppScreen>
  );
}
