import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import type { ReactNode } from "react";
import { ActivityIndicator, Pressable, Text, TextInput, View } from "react-native";

import type { TripResponse } from "../../../api/client/tourGuideApi";
import { MonoLabel } from "../../../components/MonoLabel";
import { StopStrip, type StopPreview } from "../../../components/trip/StopStrip";
import type { DestinationCover } from "../../../components/trip/useDestinationCovers";
import { VerifiedImage } from "../../../components/VerifiedImage";
import { useUiLanguage, type UiLanguage } from "../../../config/uiLanguage";
import { tokens } from "../../../theme/tokens";
import { destinationLabel as catalogLabel } from "../../conversation/conversationCopy";
import { tripStatusChip } from "../models/tripStatusCopy";
import { styles } from "./PlanBoardCard.styles";

export interface PlanBoardCardData {
  trip_id: string;
  title?: string | null;
  destination_id?: string | null;
  requested_destination?: string | null;
  start_date?: string | null;
  end_date?: string | null;
  status: TripResponse["status"];
  itinerary_confirmation?: "draft" | "confirmed" | null;
  budget_total_vnd?: number | null;
  day_count?: number | null;
  stop_count?: number | null;
  preview_stops?: ReadonlyArray<StopPreview> | null;
  created_at: string;
  is_deleted?: boolean;
}

type ListControls = {
  isTablet: boolean;
  selectionMode: boolean;
  isSelected: boolean;
  onSelect: () => void;
  onLongPress: () => void;
  onRename: (title: string) => void;
  stopSummary: string | null;
  stopStrip: ReactNode;
  edit?: {
    title: string;
    isSaving: boolean;
    error: string | null;
    onChangeTitle: (value: string) => void;
    onSave: () => void;
    onCancel: () => void;
  };
};

const EN_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function destinationLabel(trip: PlanBoardCardData, name?: string, language: UiLanguage = "vi"): string {
  return trip.requested_destination || name || (trip.destination_id ? catalogLabel(trip.destination_id) : language === "en" ? "No destination selected" : "Chưa chọn điểm đến");
}

export function tripDisplayTitle(trip: PlanBoardCardData, name?: string, language: UiLanguage = "vi"): string {
  if (trip.title) return trip.title;
  const dest = destinationLabel(trip, name, language);
  return language === "en" ? `${dest} trip` : `Chuyến đi ${dest}`;
}

function isDraftPlan(trip: PlanBoardCardData): boolean {
  if (trip.itinerary_confirmation === "confirmed") return false;
  if (trip.status === "completed" || trip.status === "cancelled") return false;
  return trip.itinerary_confirmation === "draft" || trip.status === "draft";
}

function shortDateRange(start: string | null | undefined, end: string | null | undefined, language: UiLanguage = "vi"): string {
  const en = language === "en";
  if (!start) return en ? "No dates selected" : "Chưa chọn ngày";
  const [, startMonth, startDay] = start.split("-");
  const fmtMonth = (m: string) => (en ? (EN_MONTHS[Number(m) - 1] ?? m) : `Thg ${Number(m)}`);
  if (!end || end === start) return `${Number(startDay)} ${fmtMonth(startMonth)}`;
  const [, endMonth, endDay] = end.split("-");
  return startMonth === endMonth
    ? `${Number(startDay)}–${Number(endDay)} ${fmtMonth(startMonth)}`
    : `${Number(startDay)} ${fmtMonth(startMonth)} – ${Number(endDay)} ${fmtMonth(endMonth)}`;
}

export function readTripBudgetVnd(profile: TripResponse["profile"]): number | null {
  if (!profile || typeof profile !== "object") return null;
  const budget = (profile as Record<string, unknown>).budget_vnd;
  if (!budget || typeof budget !== "object") return null;
  const total = (budget as Record<string, unknown>).total;
  return typeof total === "number" && Number.isFinite(total) && total > 0 ? total : null;
}

export function PlanBoardCard({ trip, cover, destinationName, featured = false, list, onOpen }: {
  trip: PlanBoardCardData;
  cover?: DestinationCover;
  destinationName?: string;
  featured?: boolean;
  list?: ListControls;
  onOpen: () => void;
}) {
  const { language } = useUiLanguage();
  const en = language === "en";
  const draft = isDraftPlan(trip);
  const neutralStatus = draft || trip.status === "cancelled";
  const isOkStatus = !neutralStatus && (trip.status === "completed" || trip.itinerary_confirmation === "confirmed");
  const status = list && draft ? (en ? "Draft" : "Bản nháp")
    : list && !["in_progress", "completed", "cancelled"].includes(trip.status) ? (en ? "Upcoming" : "Sắp khởi hành")
    : tripStatusChip(trip.status, draft, language).label;
  const displayTitle = tripDisplayTitle(trip, destinationName, language);
  const destination = destinationLabel(trip, destinationName, language);
  const dateLabel = shortDateRange(trip.start_date, trip.end_date, language);
  const budget = trip.budget_total_vnd == null
    ? (en ? "unverified budget" : "ngân sách chưa xác minh")
    : `${trip.budget_total_vnd.toLocaleString(en ? "en-US" : "vi-VN")} ₫`;
  const stopSummary = list?.stopSummary ?? (trip.day_count && trip.stop_count != null
    ? (en
        ? `${trip.day_count} ${trip.day_count === 1 ? "day" : "days"} · ${trip.stop_count} ${trip.stop_count === 1 ? "stop" : "stops"}`
        : `${trip.day_count} ngày · ${trip.stop_count} điểm dừng`)
    : null) ?? (list && draft ? (en ? "Draft" : "Bản nháp") : destination);
  const edit = list?.edit;
  const testID = `${list ? "plan-card" : "chat-plan-card"}-${trip.trip_id}`;

  if (trip.is_deleted) {
    return (
      <Pressable
        accessibilityLabel={en ? "Plan deleted" : "Kế hoạch đã bị xoá"}
        accessibilityRole="button"
        disabled
        style={[styles.card, styles.deletedCard]}
        testID={testID}
      >
        <MonoLabel>{en ? "Plan deleted" : "Kế hoạch đã bị xoá"}</MonoLabel>
      </Pressable>
    );
  }

  // Featured full-bleed hero card (PLAN-01 top card)
  if (featured && list && !list.selectionMode && !edit && !list.isTablet) {
    return (
      <View style={styles.heroCard} testID={testID}>
        <Pressable
          accessibilityRole="button"
          onLongPress={list.onLongPress}
          onPress={onOpen}
          style={({ pressed }) => [{ flex: 1 }, pressed && styles.cardPressed]}
          testID={`plan-open-${trip.trip_id}`}
        >
          <VerifiedImage category={cover?.category} fallbackLabel={destination} fill image={cover?.image} />
          <View pointerEvents="none" style={styles.heroScrim} />
          <View style={styles.heroBody}>
            <View style={styles.heroTopRow}>
              <View style={styles.heroStatusPill}>
                <Text style={styles.heroStatusText}>{status}</Text>
              </View>
            </View>

            <View style={styles.heroBottom}>
              <View style={styles.heroMetaRow}>
                <MaterialIcons color={tokens.color.white} name="calendar-month" size={16} />
                <Text numberOfLines={1} style={styles.heroMetaText}>
                  {`${dateLabel} · ${stopSummary}`}
                </Text>
              </View>
              <Text numberOfLines={2} style={styles.heroTitle}>{displayTitle}</Text>
              <Text numberOfLines={1} style={styles.heroBudget}>{budget}</Text>
            </View>
          </View>
        </Pressable>
        <Pressable
          accessibilityLabel={en ? `Rename plan ${displayTitle}` : `Đổi tên kế hoạch ${displayTitle}`}
          accessibilityRole="button"
          onPress={() => list.onRename(displayTitle)}
          style={styles.heroMoreBtn}
          testID={`plan-title-edit-btn-${trip.trip_id}`}
        >
          <MaterialIcons color={tokens.color.white} name="more-horiz" size={22} />
        </Pressable>
      </View>
    );
  }

  // Standard horizontal row card (`.list-row.plan-card`)
  return (
    <View
      style={[
        styles.card,
        list?.isTablet && styles.cardTablet,
        list?.isSelected && styles.cardSelected
      ]}
      testID={list ? testID : undefined}
    >
      {edit ? (
        <View style={styles.editBox}>
          <Pressable
            accessibilityRole="button"
            onPress={() => undefined}
            style={{ flexDirection: "row", alignItems: "center", gap: 10 }}
            testID={list ? `plan-open-${trip.trip_id}` : testID}
          >
            <View style={styles.thumbCompact}>
              <VerifiedImage category={cover?.category} fallbackLabel={destination} fill image={cover?.image} />
            </View>
            <Text numberOfLines={1} style={[styles.cardMeta, { flex: 1 }]}>{`${dateLabel} · ${stopSummary} · ${budget}`}</Text>
          </Pressable>
          <View style={styles.cardTitleRow}>
            <TextInput
              accessibilityLabel={en ? "Plan title" : "Tên kế hoạch"}
              autoFocus
              editable={!edit.isSaving}
              maxLength={255}
              onChangeText={edit.onChangeTitle}
              onSubmitEditing={edit.onSave}
              returnKeyType="done"
              style={styles.titleInput}
              testID={`plan-title-input-${trip.trip_id}`}
              value={edit.title}
            />
            <Pressable
              accessibilityLabel={en ? "Cancel rename" : "Hủy đổi tên"}
              accessibilityRole="button"
              disabled={edit.isSaving}
              onPress={(event) => {
                event?.stopPropagation?.();
                edit.onCancel();
              }}
              style={styles.titleIconBtn}
              testID={`plan-title-cancel-btn-${trip.trip_id}`}
            >
              <MaterialIcons color={tokens.color.slateMuted} name="close" size={18} />
            </Pressable>
            <Pressable
              accessibilityLabel={en ? "Save plan title" : "Lưu tên kế hoạch"}
              accessibilityRole="button"
              disabled={edit.isSaving}
              onPress={(event) => {
                event?.stopPropagation?.();
                edit.onSave();
              }}
              style={[styles.titleIconBtn, styles.titleSaveBtn]}
              testID={`plan-title-save-btn-${trip.trip_id}`}
            >
              {edit.isSaving ? (
                <ActivityIndicator color={tokens.color.white} size="small" />
              ) : (
                <MaterialIcons color={tokens.color.white} name="check" size={18} />
              )}
            </Pressable>
          </View>
          {edit.error ? <Text style={styles.titleEditError}>{edit.error}</Text> : null}
        </View>
      ) : (
        <View style={styles.rowOuter}>
          <Pressable
            accessibilityLabel={list ? undefined : (en ? `Open plan ${displayTitle}` : `Mở kế hoạch ${displayTitle}`)}
            accessibilityRole="button"
            onLongPress={list?.onLongPress}
            onPress={() => {
              if (list?.selectionMode) list.onSelect();
              else onOpen();
            }}
            style={({ pressed }) => [styles.rowInner, pressed && styles.cardPressed]}
            testID={list ? `plan-open-${trip.trip_id}` : testID}
          >
            {list?.selectionMode ? (
              <Pressable
                accessibilityLabel={en ? `Select ${displayTitle}` : `Chọn ${displayTitle}`}
                accessibilityRole="checkbox"
                accessibilityState={{ checked: list.isSelected }}
                hitSlop={8}
                onPress={list.onSelect}
                style={[styles.checkbox, list.isSelected && styles.checkboxChecked]}
                testID={`plan-card-checkbox-${trip.trip_id}`}
              >
                {list.isSelected ? <MaterialIcons color={tokens.color.white} name="check" size={18} /> : null}
              </Pressable>
            ) : null}

            <View style={[styles.thumb, list?.selectionMode && styles.thumbCompact]}>
              <VerifiedImage category={cover?.category} fallbackLabel={destination} fill image={cover?.image} />
            </View>

            <View style={styles.rowBody}>
              <View style={[styles.statusPill, neutralStatus ? styles.statusPillMist : isOkStatus ? styles.statusPillOk : styles.statusPillBlue]}>
                <Text style={[styles.statusPillText, neutralStatus ? styles.statusPillTextMist : isOkStatus ? styles.statusPillTextOk : styles.statusPillTextBlue]}>
                  {status}
                </Text>
              </View>
              <Text numberOfLines={1} style={styles.cardTitle}>{displayTitle}</Text>
              <Text numberOfLines={1} style={styles.cardMeta}>
                {`${dateLabel} · ${stopSummary} · ${budget}`}
              </Text>
              {!list?.selectionMode ? (
                list ? list.stopStrip : trip.preview_stops?.length ? <StopStrip previewStops={trip.preview_stops} /> : null
              ) : null}
            </View>
          </Pressable>

          {list && !list.selectionMode ? (
            <Pressable
              accessibilityLabel={en ? `Rename plan ${displayTitle}` : `Đổi tên kế hoạch ${displayTitle}`}
              accessibilityRole="button"
              onPress={() => list.onRename(displayTitle)}
              style={styles.moreButton}
              testID={`plan-title-edit-btn-${trip.trip_id}`}
            >
              <MaterialIcons color={tokens.color.slateMuted} name="more-horiz" size={20} />
            </Pressable>
          ) : !list ? (
            <MaterialIcons color={tokens.color.slateFaint} name="chevron-right" size={22} />
          ) : null}
        </View>
      )}
    </View>
  );
}
