import { Bot, Sparkles } from "lucide-react-native";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ActivityIndicator, Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { ApiClientError } from "../../api/client/errors";
import { AppButton } from "../../components/AppButton";
import { AppScreen } from "../../components/AppScreen";
import { RetryState } from "../../components/AsyncState";
import type { RootStackParamList } from "../../navigation/types";
import { tokens } from "../../theme/tokens";
import { useAuth } from "../auth/AuthContext";
import { useTripDraft } from "./TripDraftContext";
import { styles } from "./PlanGeneratingScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "PlanGenerating">;

type PlanError = { message: string; conflict: boolean };

const PIPELINE_STAGES = [
  "Thu thập dữ liệu điểm đến & thời tiết (gather_facts)",
  "Tạo bản nháp lịch trình & phân bổ thời gian (draft_itinerary)",
  "Bổ sung đường đi, giờ mở cửa & chi phí (enrich_slots)",
  "Kiểm tra validator & tối ưu hoá (validate_draft)"
];

const DESTINATION_TIPS: Record<string, string> = {
  "da-lat":
    "Đà Lạt buổi tối thường se lạnh (15-18°C), hãy chuẩn bị áo khoác ấm và ô nhỏ khi tham quan ngoài trời.",
  "nha-trang":
    "Nha Trang nhiều nắng biển, hãy mang theo kem chống nắng, kính râm và bổ sung nước thường xuyên."
};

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

export function PlanGeneratingScreen({ navigation }: Props) {
  const { draft, updateDraft } = useTripDraft();
  const { tripApi } = useAuth();
  const [error, setError] = useState<PlanError | null>(null);
  const [elapsed, setElapsed] = useState(0);
  const started = useRef(false);
  const mounted = useRef(true);
  const inFlight = useRef<AbortController | null>(null);
  const trip = draft.trip;

  const destinationId = draft.destination?.destination_id || "da-lat";
  const destinationName =
    draft.destination?.name_vi || (destinationId === "nha-trang" ? "Nha Trang" : "Đà Lạt");

  const destinationTip = useMemo(
    () => DESTINATION_TIPS[destinationId] || DESTINATION_TIPS["da-lat"],
    [destinationId]
  );

  const generate = useCallback(async () => {
    if (!trip) return;
    setError(null);
    setElapsed(0);
    updateDraft({ planningTripId: trip.trip_id });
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
  }, [navigation, trip, tripApi, updateDraft]);

  const cancelPlanning = () => {
    inFlight.current?.abort();
    updateDraft({ planningTripId: null });
    navigation.goBack();
  };

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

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
              <Text style={styles.stageText}>Đã chờ {formatElapsed(elapsed)}</Text>
            </View>

            <Text style={styles.title}>
              AI đang xây dựng chuyến đi {destinationName} cho bạn
            </Text>
            <Text style={styles.subtitle}>
              Planner đang chọn điểm đến, kiểm tra thời tiết, đường đi và giờ mở cửa. Có thể mất vài phút.
            </Text>

            <View style={styles.stageList}>
              {PIPELINE_STAGES.map((stage) => (
                <View key={stage} style={styles.stageRow}>
                  <View style={styles.stageDot} />
                  <Text style={styles.stageLabel}>{stage}</Text>
                </View>
              ))}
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
