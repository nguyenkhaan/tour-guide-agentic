import { Bot } from "lucide-react-native";
import { useCallback, useEffect, useRef, useState } from "react";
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
  const trip = draft.trip;

  const generate = useCallback(async () => {
    if (!trip) return;
    setError(null);
    setElapsed(0);
    updateDraft({ planningTripId: trip.trip_id });
    try {
      const itinerary = await tripApi.createItinerary(trip.trip_id, trip.version);
      updateDraft({ itinerary, planningTripId: null, trip: { ...trip, version: itinerary.version } });
      // Left the screen meanwhile: keep the result (summary offers it) without jumping screens.
      if (mounted.current) navigation.replace("ItineraryResult");
    } catch (caught) {
      updateDraft({ planningTripId: null });
      if (!mounted.current) return;
      setError({
        message: errorMessage(caught),
        conflict: caught instanceof ApiClientError && caught.kind === "conflict"
      });
    }
  }, [navigation, trip, tripApi, updateDraft]);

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
            // A stale or unready profile cannot succeed with the same version; start over instead.
            <RetryState actionLabel="Tạo lại hồ sơ" message={error.message} onRetry={() => { updateDraft({ trip: null, submittedRequest: null, itinerary: null }); navigation.navigate("TripBasic"); }} title="Chưa tạo được lịch trình" />
          ) : (
            <RetryState message={error.message} onRetry={() => void generate()} title="Chưa tạo được lịch trình" />
          )
        ) : (
          <>
            <View style={styles.progressCard}>
              <Bot color={tokens.color.primary} size={32} />
              <ActivityIndicator color={tokens.color.primary} size="large" />
              <Text style={styles.stageText}>Đã chờ {formatElapsed(elapsed)}</Text>
            </View>
            <Text style={styles.title}>AI đang xây dựng chuyến đi cho bạn</Text>
            <Text style={styles.subtitle}>Planner đang chọn điểm đến, kiểm tra thời tiết, đường đi và giờ mở cửa. Có thể mất vài phút.</Text>
          </>
        )}
        <View style={styles.action}>
          <AppButton label="Quay lại hồ sơ" onPress={() => navigation.goBack()} variant="outline" />
        </View>
      </View>
    </AppScreen>
  );
}
