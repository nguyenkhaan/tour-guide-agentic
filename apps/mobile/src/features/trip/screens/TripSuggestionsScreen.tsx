import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { MessageCircleQuestion } from "lucide-react-native";
import { useEffect, useRef, useState } from "react";
import { Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { asApiClientError, type ApiClientError } from "../../../api/client/errors";
import type { ClarificationQuestion } from "../../../api/client/tourGuideApi";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { EmptyState, RetryState } from "../../../components/AsyncState";
import { BottomNavigator } from "../../../components/BottomNavigator";
import { ChoiceChip, TextField } from "../../../components/FormControls";
import { MonoLabel } from "../../../components/MonoLabel";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { StepProgressBar } from "../../../components/StepProgressBar";
import { TripRequestState } from "../../../components/trip/TripRequestState";
import { TripSuggestionCard } from "../../../components/trip/TripSuggestionCard";
import { navigateFooterTab } from "../../../navigation/footerNavigation";
import type { RootStackParamList } from "../../../navigation/types";
import { tokens } from "../../../theme/tokens";
import { materialIcon } from "../../../theme/icons";
import { useAuth } from "../../auth/AuthContext";
import { useMemorySuggestion } from "../../profile/components/MemorySuggestionDialog";
import { useTripDraft } from "../TripDraftContext";
import { useTripSuggestions } from "../useTripSuggestions";
import { styles } from "./TripSuggestionsScreen.styles";
import { SkeletonList } from "../../../components/Skeleton";

const ArrowForwardIcon = materialIcon("arrow-forward");

type Props = NativeStackScreenProps<RootStackParamList, "TripSuggestions">;

function errorMessage(error: ApiClientError): string {
  if (error.kind === "conflict") return "Hồ sơ đã thay đổi. Hãy kiểm tra hoặc tạo lại hồ sơ; không gửi lại với version cũ.";
  if (error.kind === "unauthorized") return "Phiên đăng nhập không còn hợp lệ. Nội dung đang nhập vẫn được giữ trong phiên ứng dụng.";
  if (error.kind === "validation_error") return "Yêu cầu chưa hợp lệ. Hãy kiểm tra thông tin chuyến đi.";
  return "Dịch vụ tạm thời không khả dụng hoặc phản hồi quá lâu. Nội dung đang nhập vẫn được giữ.";
}

export function TripSuggestionsScreen({ navigation }: Props) {
  const { draft, updateDraft, dirty } = useTripDraft();
  const { tripApi, readTripOnlyMemory, invalidateTripOnlyMemory } = useAuth();
  const memorySuggestion = useMemorySuggestion();
  const [submitting, setSubmitting] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const [customSelected, setCustomSelected] = useState<Record<string, boolean>>({});
  const { response, loading, error: suggestionsError, retry } = useTripSuggestions({ enabled: !submitting && !leaving });
  const [submitError, setSubmitError] = useState<ApiClientError | null>(null);
  const submitLock = useRef(false);
  const trip = draft.trip;
  const tripOnlyMemory = trip ? readTripOnlyMemory(trip.trip_id) : undefined;
  const latestTrip = useRef(trip);
  latestTrip.current = trip;
  const ready = trip?.profile.route === "plan";
  const unsupported = trip?.profile.route === "unsupported" || response?.status === "unsupported";
  const disabledDestination = response?.status === "temporarily_unavailable";
  const questions: ClarificationQuestion[] = (trip?.clarification_questions ?? [])
    .slice(0, 3)
    .map((question, index) =>
      typeof question === "string"
        ? {
            question_id: `legacy:${index}`,
            field: "legacy",
            prompt: question,
            answer_type: "text",
            required: false,
            suggested_options: [],
            allow_custom_input: true
          }
        : question
    );
  const selected = response?.items.filter((item) => draft.selectedSuggestionIds.includes(item.poi_id)) ?? [];
  const conflict = submitError?.kind === "conflict" || suggestionsError?.kind === "conflict";
  const hasChanges =
    Boolean(draft.additionalAnswer.trim()) ||
    Object.values(draft.clarificationAnswers).some((value) => value.trim().length > 0) ||
    selected.length > 0;
  const invalidQuestion = questions.find((question) => {
    const value = draft.clarificationAnswers[question.question_id]?.trim() ?? "";
    if (!question.required && !value) return false;
    if (!value) return true;
    const enforceIntegerBounds =
      question.field === "child_height_cm" ||
      (question.min_value !== undefined && question.min_value !== null) ||
      (question.max_value !== undefined && question.max_value !== null);
    if (question.answer_type === "integer" && enforceIntegerBounds) {
      const number = Number(value);
      return !Number.isInteger(number) || number < (question.min_value ?? 30) || number > (question.max_value ?? 250);
    }
    return false;
  });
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
    const clarification_answers = Object.entries(draft.clarificationAnswers)
      .filter(([, value]) => value.trim().length > 0)
      .map(([question_id, value]) => ({ question_id, value }));
    try {
      const payload = {
        destination_id: trip.destination_id ?? null,
        expected_version: trip.version,
        ...(answer ? { request_text: answer } : {}),
        ...(clarification_answers.length ? { clarification_answers } : {}),
        ...(selected.length ? { selected_poi_ids: selected.map((item) => item.poi_id) } : {})
      };
      const { memory_suggestion, ...updated } = await tripApi.updateTripProfile(trip.trip_id, payload);
      if (latestTrip.current?.trip_id !== trip.trip_id || latestTrip.current.version !== trip.version) return;
      if (JSON.stringify(trip.profile) !== JSON.stringify(updated.profile)) invalidateTripOnlyMemory(trip.trip_id);
      const finished = updated.profile.route === "plan" && (updated.clarification_questions?.length ?? 0) === 0;
      if (finished) setLeaving(true);
      setCustomSelected({});
      updateDraft({
        trip: updated,
        itinerary: null,
        tripSuggestions: null,
        selectedSuggestionIds: [],
        additionalAnswer: "",
        clarificationAnswers: {}
      });
      memorySuggestion.offer(memory_suggestion, finished ? () => navigation.navigate("TripProfileSummary") : undefined);
    } catch (caught) {
      if (latestTrip.current?.trip_id === trip.trip_id && latestTrip.current.version === trip.version) {
        setSubmitError(asApiClientError(caught));
      }
    } finally {
      submitLock.current = false;
      setSubmitting(false);
    }
  };

  return (
    <AppScreen footer={<BottomNavigator activeTab="plan" onSelect={(tab) => navigateFooterTab(navigation, tab, "plan")} />}>
      {memorySuggestion.dialog}
      <ScreenHeader
        onBack={() => navigation.goBack()}
        right={<MonoLabel color={tokens.color.slateMuted}>3 / 5</MonoLabel>}
        title="Làm rõ chuyến đi"
      />
      <View style={styles.content}>
        <StepProgressBar currentStep={3} totalSteps={5} />
        <View>
          <Text accessibilityRole="header" style={styles.blueTitle}>AI hỏi thêm vài điều</Text>
          <Text style={styles.leadSub}>Trả lời để lịch trình sát ý bạn hơn. Tối đa 3 câu.</Text>
        </View>
        <TripRequestState />
        {!trip ? (
          <EmptyState
            message="Hoàn thành thông tin chuyến đi trước khi yêu cầu AI hỗ trợ."
            title="Chưa có hồ sơ chuyến đi"
          />
        ) : unsupported ? (
          <EmptyState
            message={`${trip.profile.requested_destination ?? "Điểm đến này"} chưa được hỗ trợ. Hãy chọn lại điểm đến.`}
            title="Điểm đến chưa được hỗ trợ"
          />
        ) : (
          <>
            <Text style={styles.notice}>
              {ready
                ? "Chọn địa điểm bạn muốn cân nhắc hoặc bổ sung mong muốn."
                : "Chọn gợi ý nhanh hoặc nhập câu trả lời để AI hoàn thiện lịch trình."}
            </Text>
            <View style={styles.options}>
              {questions.map((question: ClarificationQuestion, qIndex: number) => {
                const value = draft.clarificationAnswers[question.question_id] ?? "";
                const suggestedOptions = question.suggested_options ?? [];
                const allowCustom = question.allow_custom_input ?? true;
                const isCustomActive = Boolean(customSelected[question.question_id]) || suggestedOptions.length === 0;
                const error =
                  invalidQuestion?.question_id === question.question_id
                    ? question.field === "child_height_cm" || question.min_value != null || question.max_value != null
                      ? `Nhập số từ ${question.min_value ?? 30} đến ${question.max_value ?? 250} cm`
                      : "Vui lòng trả lời câu hỏi này"
                    : undefined;
                return (
                  <View key={question.question_id} style={styles.message}>
                    <View style={styles.aiBubble}>
                      <View importantForAccessibility="no" style={styles.aiBadge}>
                        <MaterialIcons color={tokens.color.white} name="smart-toy" size={20} />
                      </View>
                      <View style={styles.aiBubbleCopy}>
                        <Text style={styles.questionOverline}>
                          {`Câu ${qIndex + 1}/${questions.length} · ${question.required ? "bắt buộc" : "tùy chọn"}`}
                        </Text>
                        <Text style={styles.messageTitle}>{question.prompt}</Text>
                      </View>
                    </View>
                    {suggestedOptions.length > 0 ? (
                      <View style={styles.chipsRow}>
                        {suggestedOptions.map((option) => (
                          <ChoiceChip
                            key={option}
                            label={option}
                            onPress={() => {
                              setCustomSelected((prev) => ({ ...prev, [question.question_id]: false }));
                              updateDraft({
                                clarificationAnswers: {
                                  ...draft.clarificationAnswers,
                                  [question.question_id]: option
                                }
                              });
                            }}
                            selected={!isCustomActive && value === option}
                          />
                        ))}
                        {allowCustom ? (
                          <ChoiceChip
                            label="Tự nhập câu trả lời"
                            onPress={() => {
                              setCustomSelected((prev) => ({ ...prev, [question.question_id]: true }));
                              if (suggestedOptions.includes(value)) {
                                updateDraft({
                                  clarificationAnswers: {
                                    ...draft.clarificationAnswers,
                                    [question.question_id]: ""
                                  }
                                });
                              }
                            }}
                            selected={Boolean(customSelected[question.question_id])}
                            testID={`clarification-custom-option-${question.question_id}`}
                          />
                        ) : null}
                      </View>
                    ) : null}
                    {isCustomActive ? (
                      <TextField
                        editable={!submitting}
                        error={error}
                        keyboardType={
                          question.field === "child_height_cm" || question.min_value != null ? "number-pad" : "default"
                        }
                        label={question.required ? "Câu trả lời bắt buộc" : "Câu trả lời (tuỳ chọn)"}
                        onChangeText={(next) =>
                          updateDraft({ clarificationAnswers: { ...draft.clarificationAnswers, [question.question_id]: next } })
                        }
                        placeholder="Nhập câu trả lời của bạn…"
                        testID={`clarification-custom-input-${question.question_id}`}
                        value={value}
                      />
                    ) : null}
                  </View>
                );
              })}
            </View>
            {ready && !dirty ? (
              <View style={styles.message}>
                <View style={styles.aiBubble}>
                  <View importantForAccessibility="no" style={styles.aiBadge}>
                    <MaterialIcons color={tokens.color.white} name="smart-toy" size={20} />
                  </View>
                  <View style={styles.aiBubbleCopy}>
                    <Text style={styles.questionOverline}>Gợi ý địa điểm · tùy chọn</Text>
                    <Text style={styles.messageTitle}>Bạn muốn ghé những địa điểm nào?</Text>
                  </View>
                </View>
                {loading ? <SkeletonList count={3} label="Đang tìm gợi ý phù hợp…" /> : null}
                {suggestionsError ? (
                  <RetryState
                    message={errorMessage(suggestionsError)}
                    onRetry={canRetry(suggestionsError) ? retry : undefined}
                    title="Chưa tải được gợi ý"
                  />
                ) : null}
                {!loading && !suggestionsError && response ? (
                  <>
                    {response.status === "available" ? (
                      <>
                        <Text style={styles.notice}>{response.message}</Text>
                        <View style={styles.options}>
                          {response.items.map((item) => (
                            <TripSuggestionCard
                              disabled={submitting}
                              key={item.poi_id}
                              onPress={() =>
                                updateDraft({
                                  selectedSuggestionIds: draft.selectedSuggestionIds.includes(item.poi_id)
                                    ? draft.selectedSuggestionIds.filter((id) => id !== item.poi_id)
                                    : [...draft.selectedSuggestionIds, item.poi_id]
                                })
                              }
                              selected={draft.selectedSuggestionIds.includes(item.poi_id)}
                              suggestion={item}
                            />
                          ))}
                        </View>
                      </>
                    ) : (
                      <EmptyState
                        message={response.message}
                        title={
                          response.status === "none"
                            ? "Chưa có gợi ý phù hợp"
                            : disabledDestination
                              ? "Điểm đến đang tạm tắt"
                              : "Cần kiểm tra thêm ràng buộc"
                        }
                      />
                    )}
                    {response.status === "needs_clarification" && questions.length === 0 ? (
                      <Text style={styles.notice}>
                        Hồ sơ đã đủ dữ kiện nhưng có ràng buộc dịch vụ gợi ý chưa hỗ trợ. Bạn có thể quay lại chỉnh sửa hoặc tạo lịch trình.
                      </Text>
                    ) : null}
                  </>
                ) : null}
              </View>
            ) : null}
            {!disabledDestination ? (
              <>
                <View style={styles.questionTitle}>
                  <MessageCircleQuestion color={tokens.color.muted} size={20} />
                  <Text style={styles.sectionTitle}>{ready ? "Bổ sung mong muốn" : "Ghi chú thêm (tuỳ chọn)"}</Text>
                </View>
                {tripOnlyMemory && (tripOnlyMemory.needsRenewal || (!ready && tripOnlyMemory.ids.length > 0)) ? (
                  <Text style={styles.notice}>
                    Nếu muốn dùng lưu ý tạm cho hồ sơ sau khi bổ sung, hãy nêu lại lưu ý cùng câu trả lời.
                  </Text>
                ) : null}
                <TextField
                  editable={!submitting}
                  label="Câu trả lời của bạn"
                  multiline
                  onChangeText={(additionalAnswer) => updateDraft({ additionalAnswer })}
                  placeholder="Nhập câu trả lời hoặc mong muốn khác…"
                  value={draft.additionalAnswer}
                />
                {submitError ? (
                  <RetryState
                    message={errorMessage(submitError)}
                    onRetry={
                      canRetry(submitError)
                        ? () => {
                            void submitAnswer();
                          }
                        : undefined
                    }
                    title="Chưa gửi được câu trả lời"
                  />
                ) : null}
                <AppButton
                  disabled={!hasChanges || Boolean(invalidQuestion) || conflict || dirty}
                  icon={ArrowForwardIcon}
                  label={selected.length ? "Lưu lựa chọn và mong muốn" : "Gửi câu trả lời"}
                  loading={submitting}
                  onPress={() => {
                    void submitAnswer();
                  }}
                  variant="primary"
                />
                {ready ? (
                  <AppButton
                    disabled={submitting || hasChanges || conflict || dirty}
                    label="Xem tổng quan hồ sơ"
                    onPress={showSummary}
                    variant="outline"
                  />
                ) : null}
              </>
            ) : null}
          </>
        )}
        <View style={styles.action}>
          {unsupported || disabledDestination || !trip ? (
            <AppButton label="Chọn lại điểm đến" onPress={() => navigation.navigate("CreateTrip")} variant="primary" />
          ) : null}
          <AppButton
            disabled={submitting}
            label="Quay lại chỉnh sửa"
            onPress={() => navigation.navigate("TripBasic")}
            variant="outline"
          />
        </View>
      </View>
    </AppScreen>
  );
}
