import { useEffect, useMemo, useRef, useState } from "react";
import { Pressable, Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import {
  Armchair,
  Baby,
  Bike,
  Bus,
  Calendar,
  CarFront,
  CarTaxiFront,
  Coffee,
  FileText,
  Flower2,
  Footprints,
  Gauge,
  Landmark,
  MapPin,
  Mountain,
  Sparkles,
  UserRound,
  UtensilsCrossed,
  WalletCards,
  Zap,
  type LucideIcon
} from "lucide-react-native";

import { asApiClientError } from "../../../api/client/errors";
import type { UserProfile } from "../../../api/client/tourGuideApi";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { RetryState } from "../../../components/AsyncState";
import { BottomNavigator } from "../../../components/BottomNavigator";
import { ChoiceChip, TextField } from "../../../components/FormControls";
import { IconBadge } from "../../../components/IconBadge";
import { MonoLabel } from "../../../components/MonoLabel";
import { PillOption } from "../../../components/PillOption";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { StepProgressBar } from "../../../components/StepProgressBar";
import { CalendarView } from "../../../components/trip/CalendarView";
import { TravelerCounter } from "../../../components/trip/TravelerCounter";
import { navigateFooterTab } from "../../../navigation/footerNavigation";
import type { RootStackParamList } from "../../../navigation/types";
import { tokens } from "../../../theme/tokens";
import { useAuth } from "../../auth/AuthContext";
import { useMemorySuggestion } from "../../profile/components/MemorySuggestionDialog";
import { useTripDraft, type TripDraft } from "../TripDraftContext";
import {
  buildProfilePreferencesPatch,
  prefillDraftFromUserProfile,
  type ProfileTravelDefaults
} from "../tripProfileDefaults";
import { buildCreateTripRequest, childAgesComplete, MAX_CHILD_AGE, TRANSPORT_OPTIONS } from "../tripRequest";
import { styles } from "./TripBasicScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "TripBasic">;

const PACE_OPTIONS: Array<{ value: NonNullable<TripDraft["pace"]>; label: string; Icon: LucideIcon }> = [
  { value: "relaxed", label: "Thong thả", Icon: Armchair },
  { value: "moderate", label: "Cân bằng", Icon: Gauge },
  { value: "packed", label: "Nhanh · Check-in", Icon: Zap }
];

const INTEREST_OPTIONS: Array<{ value: NonNullable<TripDraft["interests"]>[number]; label: string; Icon: LucideIcon }> = [
  { value: "food", label: "Ẩm thực bản địa", Icon: UtensilsCrossed },
  { value: "nature", label: "Thiên nhiên & Check-in", Icon: Mountain },
  { value: "cafe", label: "Cà phê view đẹp", Icon: Coffee },
  { value: "history", label: "Văn hóa - Lịch sử", Icon: Landmark },
  { value: "wellness", label: "Nghỉ dưỡng Spa", Icon: Flower2 },
  { value: "family", label: "Dành cho gia đình", Icon: Baby }
];

const TRANSPORT_ICONS: Record<string, LucideIcon> = {
  motorbike: Bike,
  car: CarTaxiFront,
  bus: Bus,
  walking: Footprints
};

function extractDefaultsFromDraft(draft: TripDraft): ProfileTravelDefaults {
  return {
    budgetDescription: draft.budgetDescription,
    pace: draft.pace,
    interests: [...draft.interests],
    customInterests: [...draft.customInterests],
    transport: draft.transport,
    adults: draft.adults,
    children: draft.children,
    childAges: [...draft.childAges],
    specialNotes: draft.specialNotes
  };
}

function areDefaultsEqual(a: ProfileTravelDefaults, b: ProfileTravelDefaults): boolean {
  return (
    a.budgetDescription.trim() === b.budgetDescription.trim() &&
    a.pace === b.pace &&
    a.transport === b.transport &&
    a.adults === b.adults &&
    a.children === b.children &&
    a.specialNotes.trim() === b.specialNotes.trim() &&
    JSON.stringify(a.childAges) === JSON.stringify(b.childAges) &&
    JSON.stringify(a.interests) === JSON.stringify(b.interests) &&
    JSON.stringify(a.customInterests) === JSON.stringify(b.customInterests)
  );
}

export function TripBasicScreen({ navigation }: Props) {
  const { draft, updateDraft } = useTripDraft();
  const { api, tripApi } = useAuth();
  const memorySuggestion = useMemorySuggestion();

  const [newInterest, setNewInterest] = useState("");
  const [loadedProfile, setLoadedProfile] = useState<UserProfile | null>(null);
  const [baselineDefaults, setBaselineDefaults] = useState<ProfileTravelDefaults | null>(null);
  const [savingDefaults, setSavingDefaults] = useState(false);
  const [saveDefaultsError, setSaveDefaultsError] = useState<string | null>(null);
  const [saveDefaultsSuccess, setSaveDefaultsSuccess] = useState(false);

  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const mountedRef = useRef(true);
  const updateDraftRef = useRef(updateDraft);
  updateDraftRef.current = updateDraft;
  const draftRef = useRef(draft);
  draftRef.current = draft;

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  useEffect(() => {
    let active = true;
    if (typeof api?.getProfile !== "function") return undefined;
    const defaultsAtRequest = extractDefaultsFromDraft(draftRef.current);

    void Promise.resolve(api.getProfile())
      .then((profile) => {
        if (!active || !mountedRef.current || !profile) return;
        const prefilled = prefillDraftFromUserProfile(profile);
        setLoadedProfile(profile);
        setBaselineDefaults(prefilled);
        if (areDefaultsEqual(extractDefaultsFromDraft(draftRef.current), defaultsAtRequest)) {
          updateDraftRef.current(prefilled);
        }
      })
      .catch(() => {
        // Keep current draft editable if profile defaults fail to load.
      });

    return () => {
      active = false;
    };
  }, [api]);

  const totalTravelers = draft.adults + draft.children;
  const today = startOfToday();
  const startDateError = validateStartDate(draft.startDate, today);
  const dateError = validateDates(draft.startDate, draft.endDate);
  const startDay = parseDayMonthYear(draft.startDate);
  const endMinDate = startDay && startDay > today ? startDay : today;
  const agesReady = childAgesComplete(draft.childAges);

  const currentDefaults = useMemo(() => extractDefaultsFromDraft(draft), [draft]);
  const isDefaultsDirty = useMemo(
    () => baselineDefaults !== null && !areDefaultsEqual(currentDefaults, baselineDefaults),
    [baselineDefaults, currentDefaults]
  );

  const setChildAge = (index: number, raw: string) => {
    const digits = raw.replace(/\D/g, "");
    const age = digits === "" ? null : Number(digits);
    updateDraft({
      childAges: draft.childAges.map((current, position) => (position === index ? age : current))
    });
  };

  const toggleInterest = (interest: NonNullable<TripDraft["interests"]>[number]) => {
    updateDraft({
      interests: draft.interests.includes(interest)
        ? draft.interests.filter((item) => item !== interest)
        : [...draft.interests, interest]
    });
  };

  const addInterest = () => {
    const value = newInterest.trim();
    if (!value || draft.customInterests.includes(value)) return;
    updateDraft({ customInterests: [...draft.customInterests, value] });
    setNewInterest("");
  };

  const handleSaveDefaults = async () => {
    if (savingDefaults || !isDefaultsDirty || typeof api?.updateProfile !== "function") return;
    setSavingDefaults(true);
    setSaveDefaultsError(null);
    setSaveDefaultsSuccess(false);
    try {
      const patch = buildProfilePreferencesPatch(currentDefaults, loadedProfile?.preferences_json);
      const updated = await api.updateProfile(patch);
      if (!mountedRef.current) return;
      setLoadedProfile(updated);
      setBaselineDefaults(currentDefaults);
      setSaveDefaultsSuccess(true);
    } catch (caught) {
      if (!mountedRef.current) return;
      const err = asApiClientError(caught);
      setSaveDefaultsError(err.message || "Không thể lưu thông tin mặc định.");
    } finally {
      if (mountedRef.current) {
        setSavingDefaults(false);
      }
    }
  };

  const routeAfterProfile = (trip: NonNullable<TripDraft["trip"]>) => {
    const hasQuestions = (trip.clarification_questions?.length ?? 0) > 0;
    if (trip.profile.route === "plan" && !hasQuestions) {
      navigation.navigate("TripProfileSummary");
      return;
    }
    navigation.navigate("TripSuggestions");
  };

  const submitProfile = async () => {
    if (submitting) return;
    const request = buildCreateTripRequest(draft);
    const requestKey = JSON.stringify(request);
    if (draft.trip && draft.submittedRequest === requestKey) {
      routeAfterProfile(draft.trip);
      return;
    }
    setSubmitting(true);
    setSubmitError(null);
    try {
      const { memory_suggestion, ...trip } = await tripApi.createTripProfile(request);
      if (!mountedRef.current) return;
      updateDraft({
        trip,
        submittedRequest: requestKey,
        itinerary: null,
        planningMemorySelection: null,
        tripSuggestions: null,
        selectedSuggestionIds: [],
        clarificationAnswers: {},
        additionalAnswer: ""
      });
      memorySuggestion.offer(memory_suggestion, () => routeAfterProfile(trip));
    } catch (caught) {
      if (!mountedRef.current) return;
      const err = asApiClientError(caught);
      setSubmitError(
        err.kind === "unauthorized"
          ? "Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại."
          : err.kind === "validation_error"
            ? "Thông tin chuyến đi chưa hợp lệ. Hãy kiểm tra ngày và số người."
            : "Chưa gửi được hồ sơ chuyến đi. Hãy thử lại."
      );
    } finally {
      if (mountedRef.current) {
        setSubmitting(false);
      }
    }
  };

  const canSubmit = !startDateError && !dateError && Boolean(draft.startDate) && Boolean(draft.endDate) && agesReady;

  return (
    <AppScreen footer={<BottomNavigator activeTab="plan" onSelect={(tab) => navigateFooterTab(navigation, tab, "plan")} />}>
      {memorySuggestion.dialog}
      <ScreenHeader
        onBack={() => (navigation.canGoBack() ? navigation.goBack() : navigation.replace("CreateTrip"))}
        right={<MonoLabel color={tokens.color.ink}>2 / 4</MonoLabel>}
        subtitle="Bước 1 · Thông tin chuyến đi"
        title="Thiết lập chuyến đi"
      />
      <View style={styles.progressWrap}>
        <StepProgressBar currentStep={2} totalSteps={4} />
      </View>

      <View style={styles.content}>
        <Text style={styles.heroHeadline}>
          Đi khi nào, <Text style={styles.heroHeadlineBold}>với ai?</Text>
        </Text>
        <Text style={styles.subtitle}>
          Thông tin được điền sẵn từ hồ sơ cá nhân. Bạn có thể tùy chỉnh riêng cho chuyến đi này.
        </Text>

        {/* Destination Summary Card (07) */}
        <View style={styles.destinationCard}>
          <IconBadge Icon={MapPin} size="md" tone="green" />
          <View style={styles.destinationCopy}>
            <MonoLabel>Điểm đến đã chọn</MonoLabel>
            <Text style={styles.destinationName}>{draft.destination?.name_vi ?? "Chưa chọn điểm đến"}</Text>
            <Text numberOfLines={1} style={styles.destinationDetail}>
              {draft.destination?.name_en ?? "Chọn điểm đến được hỗ trợ để AI lập lịch trình."}
            </Text>
          </View>
          <Pressable
            accessibilityRole="button"
            onPress={() => navigation.navigate("CreateTrip")}
            style={styles.changeDestBtn}
            testID="trip-change-destination-btn"
          >
            <Text style={styles.changeDestText}>Đổi điểm đến</Text>
          </Pressable>
        </View>

        {/* Block 1: Dates (07) */}
        <View style={styles.sectionCard}>
          <View style={styles.sectionHeaderRow}>
            <IconBadge Icon={Calendar} size="sm" tone="green" />
            <Text style={styles.sectionTitle}>Thời gian chuyến đi</Text>
          </View>
          <View style={styles.dateInput}>
            <View style={styles.fieldContent}>
              <TextField
                error={startDateError}
                label="Ngày khởi hành"
                onChangeText={(startDate) => updateDraft({ startDate })}
                placeholder="DD/MM/YYYY"
                value={draft.startDate}
              />
            </View>
            <CalendarView label="ngày khởi hành" minDate={today} onSelect={(startDate) => updateDraft({ startDate })} value={draft.startDate} />
          </View>
          <View style={styles.dateInput}>
            <View style={styles.fieldContent}>
              <TextField
                error={dateError}
                label="Ngày kết thúc"
                onChangeText={(endDate) => updateDraft({ endDate })}
                placeholder="DD/MM/YYYY"
                value={draft.endDate}
              />
            </View>
            <CalendarView label="ngày kết thúc" minDate={endMinDate} onSelect={(endDate) => updateDraft({ endDate })} value={draft.endDate} />
          </View>
        </View>

        {/* Block 2: Travelers (07) */}
        <View style={styles.sectionCard}>
          <View style={styles.sectionHeaderRow}>
            <IconBadge Icon={UserRound} size="sm" tone="lime" />
            <Text style={styles.sectionTitle}>Số lượng thành viên</Text>
          </View>
          <View style={styles.stack}>
            <TravelerCounter
              label="Người lớn"
              max={6 - draft.children}
              min={1}
              onChange={(adults) => updateDraft({ adults })}
              value={draft.adults}
            />
            <View style={styles.divider} />
            <TravelerCounter
              label="Trẻ em"
              max={6 - draft.adults}
              onChange={(children) => updateDraft({ children })}
              value={draft.children}
            />
            {draft.childAges.map((age, index) => (
              <TextField
                error={age !== null && age > MAX_CHILD_AGE ? `Tuổi trẻ em từ 0 đến ${MAX_CHILD_AGE}` : undefined}
                key={`child-age-${index}`}
                keyboardType="number-pad"
                label={`Tuổi trẻ em ${index + 1}`}
                maxLength={2}
                onChangeText={(value) => setChildAge(index, value)}
                placeholder="Ví dụ: 6"
                value={age === null ? "" : String(age)}
              />
            ))}
            <MonoLabel>{`Tổng cộng: ${totalTravelers} thành viên`}</MonoLabel>
          </View>
        </View>

        {/* Block 3: Budget & Transport (07) */}
        <View style={styles.sectionCard}>
          <View style={styles.sectionHeaderRow}>
            <IconBadge Icon={WalletCards} size="sm" tone="clay" />
            <Text style={styles.sectionTitle}>Ngân sách & Di chuyển</Text>
          </View>
          <TextField
            hint="Ví dụ: 5.000.000 VNĐ hoặc mô tả mức chi tiêu mong muốn."
            label="Ngân sách dự kiến"
            onChangeText={(budgetDescription) => {
              setSaveDefaultsSuccess(false);
              updateDraft({ budgetDescription });
            }}
            placeholder="Nhập ngân sách (VND)…"
            value={draft.budgetDescription}
          />
          <View style={styles.subSectionRow}>
            <CarFront color={tokens.color.muted} size={16} />
            <Text style={styles.subSectionLabel}>Phương tiện di chuyển chính</Text>
          </View>
          <View style={styles.chips}>
            {TRANSPORT_OPTIONS.map((option) => (
              <ChoiceChip
                Icon={TRANSPORT_ICONS[option.value]}
                key={option.value}
                label={option.label}
                onPress={() => {
                  setSaveDefaultsSuccess(false);
                  updateDraft({ transport: draft.transport === option.value ? null : option.value });
                }}
                selected={draft.transport === option.value}
              />
            ))}
          </View>
        </View>

        {/* Block 4: Pace & Interests (08) */}
        <View style={styles.sectionCard}>
          <View style={styles.sectionHeaderRow}>
            <IconBadge Icon={Sparkles} size="sm" tone="ink" />
            <Text style={styles.sectionTitle}>Nhịp độ & Sở thích</Text>
          </View>
          <Text style={styles.subSectionLabel}>Nhịp độ chuyến đi</Text>
          <View style={styles.segBar}>
            {PACE_OPTIONS.map((option) => {
              const selected = draft.pace === option.value;
              return (
                <Pressable
                  accessibilityRole="button"
                  accessibilityState={{ selected }}
                  key={option.value}
                  onPress={() => {
                    setSaveDefaultsSuccess(false);
                    updateDraft({ pace: selected ? null : option.value });
                  }}
                  style={[styles.segItem, selected && styles.segItemActive]}
                >
                  <option.Icon color={selected ? tokens.color.ink : tokens.color.muted} size={14} strokeWidth={2} />
                  <Text numberOfLines={1} style={[styles.segText, selected && styles.segTextActive]}>
                    {option.label}
                  </Text>
                </Pressable>
              );
            })}
          </View>

          <Text style={styles.subSectionLabel}>Chủ đề yêu thích</Text>
          <View style={styles.pillStack}>
            {INTEREST_OPTIONS.map((option) => (
              <PillOption
                key={option.value}
                label={option.label}
                onPress={() => {
                  setSaveDefaultsSuccess(false);
                  toggleInterest(option.value);
                }}
                selected={draft.interests.includes(option.value)}
              />
            ))}
          </View>

          {draft.customInterests.length > 0 ? (
            <View style={styles.chips}>
              {draft.customInterests.map((interest) => (
                <ChoiceChip
                  key={interest}
                  label={interest}
                  onPress={() => {
                    setSaveDefaultsSuccess(false);
                    updateDraft({
                      customInterests: draft.customInterests.filter((item) => item !== interest)
                    });
                  }}
                  selected
                />
              ))}
            </View>
          ) : null}

          <View style={styles.addInterestRow}>
            <View style={styles.addInterestField}>
              <TextField
                label="Thêm chủ đề riêng"
                onChangeText={setNewInterest}
                placeholder="Ví dụ: chụp ảnh film"
                value={newInterest}
              />
            </View>
            <AppButton
              fullWidth={false}
              label="Thêm"
              onPress={addInterest}
              size="sm"
              style={styles.addInterestBtn}
              variant="soft"
            />
          </View>
        </View>

        {/* Block 5: Stay & Special Notes (08) */}
        <View style={styles.sectionCard}>
          <View style={styles.sectionHeaderRow}>
            <IconBadge Icon={FileText} size="sm" tone="sky" />
            <Text style={styles.sectionTitle}>Lưu trú & Ghi chú đặc biệt</Text>
          </View>
          <TextField
            hint="Ví dụ: ưu tiên gần trung tâm, ăn chay, ít đi bộ, có xe đẩy trẻ em."
            label="Ghi chú đặc biệt · Tùy chọn"
            multiline
            onChangeText={(specialNotes) => {
              setSaveDefaultsSuccess(false);
              updateDraft({ specialNotes });
            }}
            placeholder="Nhập yêu cầu lưu trú hoặc lưu ý riêng…"
            value={draft.specialNotes}
          />
        </View>

        {saveDefaultsError ? (
          <View accessibilityRole="alert" style={styles.errorBanner}>
            <Text style={styles.errorBannerText}>{saveDefaultsError}</Text>
          </View>
        ) : null}

        {saveDefaultsSuccess ? (
          <View style={styles.successBanner}>
            <Text style={styles.successBannerText}>Đã cập nhật thông tin mặc định cho hồ sơ.</Text>
          </View>
        ) : null}

        {submitError ? (
          <RetryState message={submitError} onRetry={() => void submitProfile()} title="Chưa gửi được hồ sơ" />
        ) : null}

        <View style={styles.action}>
          {isDefaultsDirty ? (
            <AppButton
              label="Cập nhật thông tin mặc định"
              loading={savingDefaults}
              onPress={() => void handleSaveDefaults()}
              testID="update-profile-defaults-btn"
              variant="outline"
            />
          ) : null}
          <AppButton
            disabled={!canSubmit}
            icon={Sparkles}
            label="Tiếp tục lập lịch trình"
            loading={submitting}
            onPress={() => void submitProfile()}
            testID="trip-create-ai-btn"
            variant="primary"
          />
        </View>
      </View>
    </AppScreen>
  );
}

function startOfToday(): Date {
  const now = new Date();
  return new Date(now.getFullYear(), now.getMonth(), now.getDate());
}

/** Local calendar day for a valid `DD/MM/YYYY` string, otherwise null. */
function parseDayMonthYear(value: string): Date | null {
  const [day, month, year] = value.split("/").map(Number);
  if (!day || !month || !year) return null;
  const parsed = new Date(year, month - 1, day);
  return parsed.getFullYear() === year && parsed.getMonth() === month - 1 && parsed.getDate() === day ? parsed : null;
}

function validateStartDate(start: string, today: Date): string | undefined {
  const startDay = parseDayMonthYear(start);
  if (startDay && startDay < today) return "Ngày khởi hành không được trước hôm nay";
  return undefined;
}

function validateDates(start: string, end: string): string | undefined {
  if (!start || !end) return undefined;
  const parse = (value: string) => {
    const parts = value.split("/").map(Number);
    if (parts.length !== 3 || parts.some(Number.isNaN)) return null;
    return new Date(Date.UTC(parts[2], parts[1] - 1, parts[0]));
  };
  const startDate = parse(start);
  const endDate = parse(end);
  if (!startDate || !endDate) return "Nhập ngày theo định dạng DD/MM/YYYY";
  const days = Math.round((endDate.getTime() - startDate.getTime()) / 86_400_000) + 1;
  if (days < 1 || days > 5) return "Chuyến đi cần có từ 1 đến 5 ngày";
  return undefined;
}
