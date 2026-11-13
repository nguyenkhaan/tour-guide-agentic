import { Bot, MessageCircleQuestion } from "lucide-react-native";
import { useEffect, useRef, useState } from "react";
import { Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import { asApiClientError, type ApiClientError } from "../../api/client/errors";
import { AppButton } from "../../components/AppButton";
import { AppScreen } from "../../components/AppScreen";
import { EmptyState, RetryState, ScreenLoader } from "../../components/AsyncState";
import { BottomNavigator } from "../../components/BottomNavigator";
import { BackButton, TextField } from "../../components/FormControls";
import { StepProgressBar } from "../../components/StepProgressBar";
import { TripSuggestionCard } from "../../components/trip/TripSuggestionCard";
import { TripRequestState } from "../../components/trip/TripRequestState";
import type { RootStackParamList } from "../../navigation/types";
import { navigateFooterTab } from "../../navigation/footerNavigation";
import { tokens } from "../../theme/tokens";
import { useAuth } from "../auth/AuthContext";
import { useTripDraft } from "./TripDraftContext";
import { useTripSuggestions } from "./useTripSuggestions";
import { styles } from "./TripSuggestionsScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "TripSuggestions">;
function errorMessage(error: ApiClientError): string {
  if (error.kind === "conflict") return "Hồ sơ đã thay đổi. Hãy kiểm tra hoặc tạo lại hồ sơ; không gửi lại với version cũ.";
  if (error.kind === "unauthorized") return "Phiên đăng nhập không còn hợp lệ. Nội dung đang nhập vẫn được giữ trong phiên ứng dụng.";
  if (error.kind === "validation_error") return "Yêu cầu chưa hợp lệ. Hãy kiểm tra thông tin chuyến đi.";
  return "Dịch vụ tạm thời không khả dụng hoặc phản hồi quá lâu. Nội dung đang nhập vẫn được giữ.";
}

export function TripSuggestionsScreen({ navigation }: Props) {
  const { draft, updateDraft, dirty } = useTripDraft();
  const { tripApi } = useAuth();
  const [submitting, setSubmitting] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const { response, loading, error: suggestionsError, retry } = useTripSuggestions({ enabled: !submitting && !leaving });
  const [submitError, setSubmitError] = useState<ApiClientError | null>(null);
  const submitLock = useRef(false);
  const trip = draft.trip;
  const latestTrip = useRef(trip);
  latestTrip.current = trip;
  const ready = trip?.profile.route === "plan";
  const unsupported = trip?.profile.route === "unsupported" || response?.status === "unsupported";
  const disabledDestination = response?.status === "temporarily_unavailable";
  const questions = trip?.clarification_questions?.slice(0, 3) ?? [];
  const selected = response?.items.filter((item) => draft.selectedSuggestionIds.includes(item.poi_id)) ?? [];
  const conflict = submitError?.kind === "conflict" || suggestionsError?.kind === "conflict";
  const hasChanges = Boolean(draft.additionalAnswer.trim()) || selected.length > 0;
  const canRetry = (error: ApiClientError) => !["conflict", "unauthorized", "validation_error"].includes(error.kind);

  useEffect(() => navigation.addListener?.("focus", () => setLeaving(false)), [navigation]);

  const showSummary = () => {
    setLeaving(true);
    navigation.navigate("TripProfileSummary");
  };

  const submitAnswer = async () => {
    if (!trip || !hasChanges || submitLock.current || conflict) return;
    submitLock.current = true;
    setSubmitting(true);
    setSubmitError(null);
    const answer = draft.additionalAnswer.trim();
    const preferences = selected.length ? `Tôi muốn cân nhắc ghé các địa điểm sau (sở thích tùy chọn, không bắt buộc): ${selected.map((item) => item.name).join(", ")}.` : "";
    try {
      const updated = await tripApi.updateTripProfile(trip.trip_id, {
        destination_id: trip.destination_id ?? null,
        expected_version: trip.version,
        request_text: [answer, preferences].filter(Boolean).join("\n")
      });
      if (latestTrip.current?.trip_id !== trip.trip_id || latestTrip.current.version !== trip.version) return;
      // A ready profile means this submission saved optional POIs/preferences.
      // A clarification that only just became ready still gets its first POI suggestions.
      const finished = ready && updated.profile.route === "plan";
      if (finished) setLeaving(true);
      updateDraft({ trip: updated, itinerary: null, tripSuggestions: null, selectedSuggestionIds: [], additionalAnswer: "" });
      if (finished) navigation.navigate("TripProfileSummary");
    } catch (caught) {
      if (latestTrip.current?.trip_id === trip.trip_id && latestTrip.current.version === trip.version) setSubmitError(asApiClientError(caught));
    } finally {
      submitLock.current = false;
      setSubmitting(false);
    }
  };

  return <AppScreen footer={<BottomNavigator activeTab="plan" onSelect={(tab) => navigateFooterTab(navigation, tab, "plan")} />}>
    <View style={styles.header}><BackButton onPress={() => navigation.goBack()} /><Text style={styles.navTitle}>AI hỗ trợ</Text><View style={styles.headerSpacer} /></View>
    <View style={styles.content}>
      <Text style={styles.title}>Làm rõ chuyến đi</Text>
      <StepProgressBar currentStep={3} label="Bước 3/4 · Làm rõ mong muốn" />
      <View style={styles.aiHeader}><Bot color={tokens.color.primary} size={28} /><Text style={styles.aiName}>TourGuide AI</Text></View>
      <TripRequestState />
      {!trip ? <EmptyState title="Chưa có hồ sơ chuyến đi" message="Hoàn thành thông tin chuyến đi trước khi yêu cầu AI hỗ trợ." /> : unsupported ? <EmptyState title="Điểm đến chưa được hỗ trợ" message={`${trip.profile.requested_destination ?? "Điểm đến này"} chưa được hỗ trợ. Hãy chọn lại điểm đến.`} /> : <>
        <Text style={styles.notice}>{ready ? "Chọn địa điểm bạn muốn cân nhắc hoặc bổ sung mong muốn. Gợi ý là tùy chọn, chưa phải lịch trình đã xác nhận." : "Trả lời các câu hỏi dưới đây để AI hoàn thiện hồ sơ."}</Text>
        <View style={styles.options}>{questions.map((question, index) => <View key={`${index}-${question}`} style={styles.message}><Text style={styles.messageTitle}>{question}</Text></View>)}</View>
        {ready && !dirty ? <>
          <Text style={styles.sectionTitle}>Gợi ý địa điểm cho bạn</Text>
          {loading ? <ScreenLoader label="Đang tìm gợi ý phù hợp…" /> : null}
          {suggestionsError ? <RetryState title="Chưa tải được gợi ý" message={errorMessage(suggestionsError)} onRetry={canRetry(suggestionsError) ? retry : undefined} /> : null}
          {!loading && !suggestionsError && response ? <>
            {response.status === "available" ? <>
              <Text style={styles.notice}>{response.message}</Text>
              <View style={styles.options}>{response.items.map((item) => <TripSuggestionCard key={item.poi_id} suggestion={item} disabled={submitting} selected={draft.selectedSuggestionIds.includes(item.poi_id)} onPress={() => updateDraft({ selectedSuggestionIds: draft.selectedSuggestionIds.includes(item.poi_id) ? draft.selectedSuggestionIds.filter((id) => id !== item.poi_id) : [...draft.selectedSuggestionIds, item.poi_id] })} />)}</View>
            </> : <EmptyState title={response.status === "none" ? "Chưa có gợi ý phù hợp" : disabledDestination ? "Điểm đến đang tạm tắt" : "Cần kiểm tra thêm ràng buộc"} message={response.message} />}
            {response.status === "needs_clarification" && questions.length === 0 ? <Text style={styles.notice}>Hồ sơ đã đủ dữ kiện nhưng có ràng buộc dịch vụ gợi ý chưa hỗ trợ. Bạn có thể quay lại chỉnh sửa hoặc xem hồ sơ mà không chọn POI.</Text> : null}
          </> : null}
        </> : null}
        {!disabledDestination ? <>
          <View style={styles.questionTitle}><MessageCircleQuestion color={tokens.color.muted} size={20} /><Text style={styles.sectionTitle}>{ready ? "Bổ sung mong muốn" : "Trả lời"}</Text></View>
          <TextField label="Câu trả lời của bạn" multiline editable={!submitting} onChangeText={(additionalAnswer) => updateDraft({ additionalAnswer })} placeholder="Nhập câu trả lời hoặc mong muốn khác…" value={draft.additionalAnswer} />
          {submitError ? <RetryState title="Chưa gửi được câu trả lời" message={errorMessage(submitError)} onRetry={canRetry(submitError) ? () => { void submitAnswer(); } : undefined} /> : null}
          <AppButton disabled={!hasChanges || conflict || dirty} label={selected.length ? "Lưu lựa chọn và mong muốn" : "Gửi câu trả lời"} loading={submitting} onPress={() => { void submitAnswer(); }} />
          {ready ? <AppButton label="Xem hồ sơ chuyến đi" disabled={submitting || hasChanges || conflict || dirty} onPress={showSummary} /> : null}
        </> : null}
      </>}
      <View style={styles.action}>
        {unsupported || disabledDestination || !trip ? <AppButton label="Chọn lại điểm đến" onPress={() => navigation.navigate("CreateTrip")} /> : null}
        <AppButton disabled={submitting} label="Quay lại chỉnh sửa" onPress={() => navigation.navigate("TripBasic")} variant="outline" />
      </View>
    </View>
  </AppScreen>;
}
