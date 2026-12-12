import type { ReactNode } from "react";
import { ActivityIndicator, Pressable, Text, TextInput, View } from "react-native";
import { Check, MoreHorizontal, X } from "lucide-react-native";

import type { TripResponse } from "../../../api/client/tourGuideApi";
import { Badge } from "../../../components/Badge";
import { MonoLabel } from "../../../components/MonoLabel";
import { StopStrip, type StopPreview } from "../../../components/trip/StopStrip";
import type { DestinationCover } from "../../../components/trip/useDestinationCovers";
import { VerifiedImage } from "../../../components/VerifiedImage";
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

function destinationLabel(trip: PlanBoardCardData, name?: string): string {
  return trip.requested_destination || name || (trip.destination_id ? catalogLabel(trip.destination_id) : "Chưa chọn điểm đến");
}

export function tripDisplayTitle(trip: PlanBoardCardData, name?: string): string {
  return trip.title || `Chuyến đi ${destinationLabel(trip, name)}`;
}

function isDraftPlan(trip: PlanBoardCardData): boolean {
  if (trip.itinerary_confirmation === "confirmed") return false;
  if (trip.status === "completed" || trip.status === "cancelled") return false;
  return trip.itinerary_confirmation === "draft" || trip.status === "draft";
}

function shortDateRangeVi(start: string | null | undefined, end: string | null | undefined): string {
  if (!start) return "Chưa chọn ngày";
  const [, startMonth, startDay] = start.split("-");
  if (!end || end === start) return `${Number(startDay)} Thg ${Number(startMonth)}`;
  const [, endMonth, endDay] = end.split("-");
  return startMonth === endMonth
    ? `${Number(startDay)}–${Number(endDay)} Thg ${Number(startMonth)}`
    : `${Number(startDay)} Thg ${Number(startMonth)} – ${Number(endDay)} Thg ${Number(endMonth)}`;
}

export function readTripBudgetVnd(profile: TripResponse["profile"]): number | null {
  if (!profile || typeof profile !== "object") return null;
  const budget = (profile as Record<string, unknown>).budget_vnd;
  if (!budget || typeof budget !== "object") return null;
  const total = (budget as Record<string, unknown>).total;
  return typeof total === "number" && Number.isFinite(total) && total > 0 ? total : null;
}

export function PlanBoardCard({ trip, cover, destinationName, list, onOpen }: {
  trip: PlanBoardCardData;
  cover?: DestinationCover;
  destinationName?: string;
  list?: ListControls;
  onOpen: () => void;
}) {
  const draft = isDraftPlan(trip);
  const neutralStatus = draft || trip.status === "cancelled";
  const status = list && draft ? "Bản nháp"
    : list && !["in_progress", "completed", "cancelled"].includes(trip.status) ? "Sắp khởi hành"
    : tripStatusChip(trip.status, draft).label;
  const displayTitle = tripDisplayTitle(trip, destinationName);
  const destination = destinationLabel(trip, destinationName);
  const budget = trip.budget_total_vnd == null ? "ngân sách chưa xác minh" : `${trip.budget_total_vnd.toLocaleString("vi-VN")} ₫`;
  const stopSummary = list?.stopSummary ?? (trip.day_count && trip.stop_count != null
    ? `${trip.day_count} ngày · ${trip.stop_count} điểm dừng`
    : null) ?? (list && draft ? "Bản nháp" : destination);
  const edit = list?.edit;
  const testID = `${list ? "plan-card" : "chat-plan-card"}-${trip.trip_id}`;

  if (trip.is_deleted) {
    return <Pressable accessibilityRole="button" accessibilityLabel="Kế hoạch đã bị xoá"
      disabled testID={testID} style={[styles.card, styles.deletedCard]}>
      <MonoLabel>Kế hoạch đã bị xoá</MonoLabel>
    </Pressable>;
  }

  return <View testID={list ? testID : undefined} style={[
    styles.card,
    { borderLeftColor: neutralStatus ? tokens.color.line : tokens.color.green },
    list?.isTablet && styles.cardTablet,
    list?.isSelected && styles.cardSelected,
  ]}>
    <Pressable accessibilityRole="button" accessibilityLabel={list ? undefined : `Mở kế hoạch ${displayTitle}`}
      onLongPress={list?.onLongPress} onPress={() => {
        if (list?.selectionMode) list.onSelect();
        else if (!edit) onOpen();
      }} style={({ pressed }) => pressed && styles.cardPressed} testID={list ? `plan-open-${trip.trip_id}` : testID}>
      <View style={styles.cardCover}>
        <VerifiedImage category={cover?.category} fallbackLabel={destination} fill image={cover?.image} />
        <Badge label={status} style={styles.coverBadge} tone={neutralStatus ? "neutral" : "lime"} />
      </View>
      {!edit ? <View style={styles.cardBody}>
        <View style={styles.cardTitleRow}>
          <Text numberOfLines={1} style={styles.cardTitle}>{displayTitle}</Text>
          <MonoLabel>{shortDateRangeVi(trip.start_date, trip.end_date)}</MonoLabel>
        </View>
        <MonoLabel style={styles.cardMeta}>{`${stopSummary} · ${budget}`}</MonoLabel>
        {list ? list.stopStrip : trip.preview_stops?.length ? <StopStrip previewStops={trip.preview_stops} /> : null}
      </View> : null}
    </Pressable>
    {list?.selectionMode ? <Pressable accessibilityLabel={`Chọn ${displayTitle}`} accessibilityRole="checkbox"
      accessibilityState={{ checked: list.isSelected }} hitSlop={8} onPress={list.onSelect}
      style={[styles.checkbox, list.isSelected && styles.checkboxChecked]} testID={`plan-card-checkbox-${trip.trip_id}`}>
      {list.isSelected ? <Check color={tokens.color.white} size={16} strokeWidth={2.4} /> : null}
    </Pressable> : list && !edit ? <Pressable accessibilityLabel={`Đổi tên kế hoạch ${displayTitle}`} accessibilityRole="button"
      onPress={() => list.onRename(displayTitle)} style={styles.moreButton} testID={`plan-title-edit-btn-${trip.trip_id}`}>
      <MoreHorizontal color={tokens.color.ink} size={16} strokeWidth={1.9} />
    </Pressable> : null}
    {edit ? <View style={styles.cardBody}>
        <View style={styles.cardTitleRow}>
            <TextInput accessibilityLabel="Tên kế hoạch" autoFocus editable={!edit.isSaving} maxLength={255}
              onChangeText={edit.onChangeTitle} onSubmitEditing={edit.onSave} returnKeyType="done"
              style={styles.titleInput} testID={`plan-title-input-${trip.trip_id}`} value={edit.title} />
            <Pressable accessibilityLabel="Hủy đổi tên" accessibilityRole="button" disabled={edit.isSaving}
              onPress={(event) => { event?.stopPropagation?.(); edit.onCancel(); }} style={styles.titleIconBtn}
              testID={`plan-title-cancel-btn-${trip.trip_id}`}>
              <X color={tokens.color.muted} size={16} strokeWidth={2.2} />
            </Pressable>
            <Pressable accessibilityLabel="Lưu tên kế hoạch" accessibilityRole="button" disabled={edit.isSaving}
              onPress={(event) => { event?.stopPropagation?.(); edit.onSave(); }} style={[styles.titleIconBtn, styles.titleSaveBtn]}
              testID={`plan-title-save-btn-${trip.trip_id}`}>
              {edit.isSaving ? <ActivityIndicator color={tokens.color.white} size="small" /> : <Check color={tokens.color.white} size={16} strokeWidth={2.2} />}
            </Pressable>
        </View>
        {edit?.error ? <Text style={styles.titleEditError}>{edit.error}</Text> : null}
        <MonoLabel style={styles.cardMeta}>{`${stopSummary} · ${budget}`}</MonoLabel>
        {list ? list.stopStrip : trip.preview_stops?.length ? <StopStrip previewStops={trip.preview_stops} /> : null}
      </View> : null}
  </View>;
}
