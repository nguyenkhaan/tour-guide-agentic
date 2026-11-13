import { useRef, useState } from "react";
import {
  Pressable,
  ScrollView,
  Text,
  View
} from "react-native";
import {
  Clock,
  Compass,
  ExternalLink,
  Footprints,
  Minus,
  Plus
} from "lucide-react-native";
import type {
  MapLayerFilter,
  MapPinViewModel,
  MapViewModel
} from "../models/mapViewModel";
import { TripMapCanvas } from "./TripMapCanvas";
import type { TripMapCanvasHandle } from "./TripMapCanvas.types";
import { styles } from "./TripMapView.styles";
import { tokens } from "../../../theme/tokens";

export interface TripMapViewProps {
  viewModel?: MapViewModel;
  model?: MapViewModel;
  selectedSlotId?: string | null;
  selectedPinId?: string | null;
  onSelectSlot?: (slotId: string) => void;
  onSelectPin?: (pinId: string) => void;
  onOpenSlotDetail?: (slotId: string) => void;
  onOpenDetail?: (poiId: string) => void;
  onSelectDay?: (dayNumber: number) => void;
  variant?: "inline" | "fullscreen";
  onToggleExpand?: () => void;
}

type MapLayer = "standard" | "satellite" | "traffic";

export function TripMapView({
  viewModel,
  model,
  selectedSlotId,
  selectedPinId,
  onSelectSlot,
  onSelectPin,
  onOpenSlotDetail,
  onOpenDetail,
  onSelectDay,
  variant = "fullscreen",
  onToggleExpand
}: TripMapViewProps) {
  const resolvedModel = viewModel ?? model;
  const [activeLayer, setActiveLayer] = useState<MapLayer>("standard");
  const canvasRef = useRef<TripMapCanvasHandle>(null);

  if (!resolvedModel) {
    return null;
  }

  const activePin: MapPinViewModel | undefined =
    (selectedSlotId
      ? resolvedModel.pins.find((p) => p.slotId === selectedSlotId)
      : undefined) ||
    (selectedPinId
      ? resolvedModel.pins.find((p) => p.pinId === selectedPinId)
      : undefined) ||
    resolvedModel.pins[0];

  const handleSelectPinById = (pinId: string) => {
    const matched = resolvedModel.pins.find((p) => p.pinId === pinId);
    if (!matched) return;
    canvasRef.current?.focusPin(matched.pinId);
    onSelectPin?.(matched.pinId);
    onSelectSlot?.(matched.slotId);
  };

  const isInline = variant === "inline";
  const expandLabel = variant === "fullscreen" ? "Thu gọn bản đồ" : "Mở rộng bản đồ";

  return (
    <View
      style={[styles.container, isInline && styles.inlineContainer]}
      testID="trip-map-view"
    >
      {/* Controls Row: Day Pills & Layer Toggle */}
      <View style={styles.controlsRow}>
        {onSelectDay && resolvedModel.availableDays.length > 1 ? (
          <View style={styles.layerToggleRow}>
            {resolvedModel.availableDays.map((d) => {
              const isDayActive = d.dayNumber === resolvedModel.activeDayNumber;
              return (
                <Pressable
                  key={d.dayNumber}
                  accessibilityRole="button"
                  accessibilityState={{ selected: isDayActive }}
                  accessibilityLabel={`Xem ngày ${d.dayNumber}`}
                  hitSlop={8}
                  onPress={() => onSelectDay(d.dayNumber)}
                  style={[
                    styles.layerChip,
                    isDayActive && styles.activeLayerChip
                  ]}
                >
                  <Text
                    style={[
                      styles.layerChipText,
                      isDayActive && styles.activeLayerChipText
                    ]}
                  >
                    Ngày {d.dayNumber}
                  </Text>
                </Pressable>
              );
            })}
          </View>
        ) : null}

        {/* Layer toggle chips */}
        <View style={styles.layerToggleRow}>
          {(
            [
              { id: "standard", label: "Tiêu chuẩn" },
              { id: "satellite", label: "Vệ tinh" },
              { id: "traffic", label: "Giao thông" }
            ] satisfies Array<{ id: MapLayer; label: string }>
          ).map((layerOpt) => {
            const isActive = activeLayer === layerOpt.id;
            return (
              <Pressable
                key={layerOpt.id}
                accessibilityRole="button"
                accessibilityState={{ selected: isActive }}
                hitSlop={8}
                onPress={() => setActiveLayer(layerOpt.id)}
                style={[
                  styles.layerChip,
                  isActive && styles.activeLayerChip
                ]}
              >
                <Text
                  style={[
                    styles.layerChipText,
                    isActive && styles.activeLayerChipText
                  ]}
                >
                  {layerOpt.label}
                </Text>
              </Pressable>
            );
          })}
        </View>
      </View>

      {/* Unverified Coordinates Callout Strip */}
      {resolvedModel.unverifiedStops && resolvedModel.unverifiedStops.length > 0 ? (
        <View
          style={styles.unverifiedBanner}
          accessibilityLabel="Các điểm chưa xác minh toạ độ"
        >
          <Text style={styles.unverifiedBannerText}>
            Lưu ý: Có {resolvedModel.unverifiedStops.length} điểm tham quan chưa có toạ độ xác minh trên bản đồ ({resolvedModel.unverifiedStops.map((s) => s.titleVi).join(", ")}).
          </Text>
        </View>
      ) : null}

      {/* Real OpenStreetMap Interactive Canvas + Floating Controls */}
      <View style={styles.canvasFrame}>
        <TripMapCanvas
          ref={canvasRef}
          model={resolvedModel}
          selectedPinId={activePin?.pinId ?? null}
          activeLayer={activeLayer satisfies MapLayerFilter}
          onSelectPin={handleSelectPinById}
          variant={variant}
          testID="trip-map-canvas"
        />

        {/* Map Zoom / Fit / Expand Floating Controls (all >= 44x44) */}
        <View style={styles.floatingControlsCol}>
          <Pressable
            testID="map-zoom-in-btn"
            accessibilityRole="button"
            accessibilityLabel="Phóng to bản đồ"
            onPress={() => canvasRef.current?.zoomIn()}
            style={styles.mapControlBtn}
          >
            <Plus size={18} color="#171B30" />
          </Pressable>

          <Pressable
            testID="map-zoom-out-btn"
            accessibilityRole="button"
            accessibilityLabel="Thu nhỏ bản đồ"
            onPress={() => canvasRef.current?.zoomOut()}
            style={styles.mapControlBtn}
          >
            <Minus size={18} color="#171B30" />
          </Pressable>

          <Pressable
            testID="map-fit-bounds-btn"
            accessibilityRole="button"
            accessibilityLabel="Căn giữa toàn bộ điểm dừng"
            onPress={() => canvasRef.current?.fitBounds()}
            style={styles.mapControlBtn}
          >
            <Compass size={18} color="#171B30" />
          </Pressable>

          {onToggleExpand ? (
            <Pressable
              testID="map-expand-button"
              accessibilityRole="button"
              accessibilityLabel={expandLabel}
              onPress={onToggleExpand}
              style={[styles.mapControlBtn, styles.expandFloatingBtn]}
            >
              <ExternalLink size={17} color={tokens.color.primary} />
            </Pressable>
          ) : null}
        </View>
      </View>

      {/* Accessible Quick-Select Pin Strip (Verified Stops Only) */}
      {resolvedModel.pins.length > 0 ? (
        <ScrollView
          horizontal
          showsHorizontalScrollIndicator={false}
          contentContainerStyle={styles.pinStripContainer}
        >
          {resolvedModel.pins.map((pin) => {
            const isSelected = activePin?.pinId === pin.pinId;
            return (
              <Pressable
                key={pin.pinId}
                accessibilityRole="button"
                accessibilityLabel={`Điểm #${pin.orderNumber}: ${pin.titleVi}`}
                accessibilityState={{ selected: isSelected }}
                onPress={() => handleSelectPinById(pin.pinId)}
                style={[
                  styles.pinChip,
                  isSelected && styles.activePinChip,
                  pin.hasErrorViolation && styles.errorPinChip
                ]}
              >
                <View
                  style={[
                    styles.pinCircle,
                    isSelected && styles.selectedPinCircle,
                    pin.hasErrorViolation && styles.errorPinCircle
                  ]}
                >
                  <Text style={styles.pinNumber}>{pin.orderNumber}</Text>
                </View>
              </Pressable>
            );
          })}
        </ScrollView>
      ) : null}

      {/* Selected Stop Card (Full in fullscreen/standalone, Compact chip in inline) */}
      {activePin ? (
        isInline ? (
          <View style={styles.inlineSelectedChip}>
            <View style={styles.inlineSelectedInfo}>
              <Text style={styles.inlineSelectedTitle} numberOfLines={1}>
                Đang chọn điểm {activePin.orderNumber} · {activePin.timeWindow}
              </Text>
              {activePin.orderNumber > 1 ? (
                <Text
                  style={[
                    styles.inlineSelectedSub,
                    activePin.isRouteUnverified && styles.unverifiedText
                  ]}
                  numberOfLines={1}
                >
                  {activePin.legSummaryVi}
                </Text>
              ) : null}
            </View>
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={`Mở chi tiết điểm ${activePin.orderNumber}`}
              onPress={() => {
                onOpenDetail?.(activePin.poiId);
                onOpenSlotDetail?.(activePin.slotId);
              }}
              style={styles.inlineChipDetailBtn}
            >
              <Text style={styles.inlineChipDetailText}>Chi tiết</Text>
            </Pressable>
          </View>
        ) : (
          <View style={styles.selectedCard}>
            <View style={styles.selectedCardHeader}>
              <View style={styles.selectedOrderBadge}>
                <Text style={styles.selectedOrderText}>#{activePin.orderNumber}</Text>
              </View>

              <Text style={styles.selectedTitle} numberOfLines={1}>
                {activePin.titleVi}
              </Text>

              <View style={styles.selectedCategoryBadge}>
                <Text style={styles.selectedCategoryText}>
                  {activePin.categoryLabelVi}
                </Text>
              </View>
            </View>

            <View style={styles.selectedMetaRow}>
              <View style={styles.selectedMetaItem}>
                <Clock size={13} color="#687087" />
                <Text style={styles.selectedMetaText}>{activePin.timeWindow}</Text>
              </View>

              {activePin.orderNumber > 1 ? (
                <View style={styles.selectedMetaItem}>
                  <Footprints size={13} color="#687087" />
                  <Text
                    style={[
                      styles.selectedMetaText,
                      activePin.isRouteUnverified && styles.unverifiedText
                    ]}
                  >
                    {activePin.legSummaryVi}
                  </Text>
                </View>
              ) : null}
            </View>

            <View style={styles.selectedMetaRow}>
              <View style={styles.selectedMetaItem}>
                <Text style={styles.selectedMetaText}>
                  Giá:{" "}
                  <Text
                    style={[
                      styles.selectedMetaText,
                      activePin.isCostUnverified && styles.unverifiedText
                    ]}
                  >
                    {activePin.costLabelVi}
                  </Text>
                </Text>
              </View>

              <View style={styles.selectedMetaItem}>
                <Text style={styles.selectedMetaText}>
                  Mở cửa:{" "}
                  <Text
                    style={[
                      styles.selectedMetaText,
                      activePin.isHoursUnverified && styles.unverifiedText
                    ]}
                  >
                    {activePin.openingHoursLabelVi}
                  </Text>
                </Text>
              </View>
            </View>

            <Pressable
              accessibilityRole="button"
              accessibilityLabel={`Xem chi tiết ${activePin.titleVi}`}
              onPress={() => {
                onOpenDetail?.(activePin.poiId);
                onOpenSlotDetail?.(activePin.slotId);
              }}
              style={styles.detailActionBtn}
            >
              <Text style={styles.detailActionBtnText}>Xem chi tiết địa điểm</Text>
            </Pressable>
          </View>
        )
      ) : null}

      {/* Mandatory Attribution Footer */}
      <View style={styles.attributionFooter}>
        <Text style={styles.attributionText} testID="map-attribution-text">
          {`${resolvedModel.attribution.tiles} · ${resolvedModel.attribution.routing}`}
        </Text>
      </View>
    </View>
  );
}
