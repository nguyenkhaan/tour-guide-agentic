import { useRef, useState } from "react";
import {
  Modal,
  Pressable,
  ScrollView,
  Text,
  View
} from "react-native";
import {
  Check,
  Clock,
  Compass,
  ExternalLink,
  Footprints,
  Layers,
  Minus,
  Plus,
  X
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
import { GOOGLE_MAPS_API_KEY } from "../../../config/environment";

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

const MAP_LAYER_OPTIONS: Array<{
  id: MapLayer;
  label: string;
  desc: string;
}> = [
  {
    id: "standard",
    label: "Tiêu chuẩn",
    desc: "Bản đồ đường phố rõ nét theo lộ trình"
  },
  {
    id: "satellite",
    label: "Vệ tinh",
    desc: "Ảnh vệ tinh kết hợp nhãn địa điểm"
  },
  {
    id: "traffic",
    label: "Giao thông",
    desc: "Hiển thị tình trạng giao thông trực tiếp"
  }
];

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
  const usesGoogleMaps = Boolean(GOOGLE_MAPS_API_KEY.trim());
  const [activeLayer, setActiveLayer] = useState<MapLayer>("standard");
  const [isLayerModalOpen, setIsLayerModalOpen] = useState(false);
  const [isFullscreenOpen, setIsFullscreenOpen] = useState(false);
  const canvasRef = useRef<TripMapCanvasHandle>(null);
  const fullscreenCanvasRef = useRef<TripMapCanvasHandle>(null);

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
    const matched = resolvedModel.pins.find(
      (p) => p.pinId === pinId || p.slotId === pinId
    );
    if (!matched) return;
    canvasRef.current?.focusPin(matched.pinId);
    fullscreenCanvasRef.current?.focusPin(matched.pinId);
    onSelectPin?.(matched.pinId);
    onSelectSlot?.(matched.slotId);
    onOpenSlotDetail?.(matched.slotId);
  };

  const isInline = variant === "inline";

  const renderPinStrip = () =>
    resolvedModel.pins.length > 0 ? (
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
    ) : null;

  return (
    <View
      style={[styles.container, isInline && styles.inlineContainer]}
      testID="trip-map-view"
    >
      {/* Controls Row: Day Pills & Compact Layer Picker */}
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
        ) : (
          <View />
        )}

        <Pressable
          testID="map-layer-picker-btn"
          accessibilityRole="button"
          accessibilityLabel="Chọn lớp bản đồ"
          onPress={() => setIsLayerModalOpen(true)}
          style={styles.layerPickerBtn}
        >
          <Layers size={16} color={tokens.color.primary} />
          <Text style={styles.layerPickerBtnText}>Lớp bản đồ</Text>
        </Pressable>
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

      {/* Interactive map canvas + floating controls */}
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
            <Plus size={18} color={tokens.color.text} />
          </Pressable>

          <Pressable
            testID="map-zoom-out-btn"
            accessibilityRole="button"
            accessibilityLabel="Thu nhỏ bản đồ"
            onPress={() => canvasRef.current?.zoomOut()}
            style={styles.mapControlBtn}
          >
            <Minus size={18} color={tokens.color.text} />
          </Pressable>

          <Pressable
            testID="map-fit-bounds-btn"
            accessibilityRole="button"
            accessibilityLabel="Căn giữa toàn bộ điểm dừng"
            onPress={() => canvasRef.current?.fitBounds()}
            style={styles.mapControlBtn}
          >
            <Compass size={18} color={tokens.color.text} />
          </Pressable>

          <Pressable
            testID="map-expand-button"
            accessibilityRole="button"
            accessibilityLabel="Mở rộng bản đồ"
            onPress={() => {
              setIsFullscreenOpen(true);
              onToggleExpand?.();
            }}
            style={[styles.mapControlBtn, styles.expandFloatingBtn]}
          >
            <ExternalLink size={17} color={tokens.color.primary} />
          </Pressable>
        </View>
      </View>

      {/* Accessible Quick-Select Pin Strip (Verified Stops Only) */}
      {renderPinStrip()}

      {/* Selected Stop Card (Full in standalone, Compact chip in inline) */}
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
              {activePin.restrictionNoticeVi ? <Text accessibilityRole="alert" style={styles.unverifiedText}>{activePin.restrictionNoticeVi}</Text> : null}
              {activePin.isHoursUnverified ? <Text style={styles.unverifiedText}>{activePin.openingHoursLabelVi}</Text> : null}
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
                <Clock size={13} color={tokens.color.muted} />
                <Text style={styles.selectedMetaText}>{activePin.timeWindow}</Text>
              </View>

              {activePin.orderNumber > 1 ? (
                <View style={styles.selectedMetaItem}>
                  <Footprints size={13} color={tokens.color.muted} />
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
                  {activePin.isHoursUnverified ? "" : "Mở cửa: "}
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

            {activePin.restrictionNoticeVi ? <Text accessibilityRole="alert" style={styles.unverifiedText}>{activePin.restrictionNoticeVi}</Text> : null}

            <Pressable
              accessibilityRole="button"
              accessibilityLabel={`Xem chi tiết ${activePin.titleVi}`}
              onPress={() => {
                onOpenDetail?.(activePin.poiId);
                onOpenSlotDetail?.(activePin.slotId);
              }}
              style={styles.detailActionBtn}
            >
              <Text style={styles.detailActionBtnText}>Xem chi tiết</Text>
            </Pressable>
          </View>
        )
      ) : null}

      {/* Map Layer Picker Modal */}
      {isLayerModalOpen ? (
        <Modal
          animationType="none"
          transparent
          visible
          onRequestClose={() => setIsLayerModalOpen(false)}
        >
          <View style={styles.modalOverlay} testID="map-layer-modal">
            <Pressable
              style={styles.modalBackdrop}
              onPress={() => setIsLayerModalOpen(false)}
            />
            <View style={styles.layerSheet}>
              <View style={styles.layerSheetHeader}>
                <Text style={styles.layerSheetTitle}>Chọn kiểu bản đồ</Text>
                <Pressable
                  accessibilityRole="button"
                  accessibilityLabel="Đóng chọn lớp bản đồ"
                  onPress={() => setIsLayerModalOpen(false)}
                  style={styles.layerCloseBtn}
                >
                  <X size={18} color={tokens.color.text} />
                </Pressable>
              </View>

              {MAP_LAYER_OPTIONS.filter((layerOpt) => layerOpt.id !== "traffic" || usesGoogleMaps).map((layerOpt) => {
                const isSelected = activeLayer === layerOpt.id;
                const description =
                  layerOpt.id === "satellite" && !usesGoogleMaps
                    ? "Ảnh vệ tinh Esri World Imagery"
                    : layerOpt.desc;
                return (
                  <Pressable
                    key={layerOpt.id}
                    testID={`map-layer-option-${layerOpt.id}`}
                    accessibilityRole="button"
                    accessibilityState={{ selected: isSelected }}
                    onPress={() => {
                      setActiveLayer(layerOpt.id);
                      setIsLayerModalOpen(false);
                    }}
                    style={[
                      styles.layerOptionBtn,
                      isSelected && styles.layerOptionBtnActive
                    ]}
                  >
                    <View style={styles.layerOptionTextCol}>
                      <Text
                        style={[
                          styles.layerOptionTitle,
                          isSelected && styles.layerOptionTitleActive
                        ]}
                      >
                        {layerOpt.label}
                      </Text>
                      <Text style={styles.layerOptionDesc}>{description}</Text>
                    </View>
                    {isSelected ? (
                      <Check size={18} color={tokens.color.primary} />
                    ) : null}
                  </Pressable>
                );
              })}
            </View>
          </View>
        </Modal>
      ) : null}

      {/* Near-Fullscreen Map Modal */}
      {isFullscreenOpen ? (
        <Modal
          animationType="none"
          transparent={false}
          visible
          onRequestClose={() => setIsFullscreenOpen(false)}
        >
          <View style={styles.fullscreenOverlay} testID="map-fullscreen-modal">
            <View style={styles.fullscreenCard}>
              <View style={styles.fullscreenHeader}>
                <Text style={styles.fullscreenTitle} numberOfLines={1}>
                  Bản đồ {resolvedModel.destinationNameVi} · {resolvedModel.activeDateLabel}
                </Text>
                <View style={styles.fullscreenHeaderActions}>
                  <Pressable
                    accessibilityRole="button"
                    accessibilityLabel="Đổi lớp bản đồ"
                    onPress={() => setIsLayerModalOpen(true)}
                    style={styles.layerPickerBtn}
                  >
                    <Layers size={16} color={tokens.color.primary} />
                    <Text style={styles.layerPickerBtnText}>Lớp</Text>
                  </Pressable>

                  <Pressable
                    testID="map-collapse-button"
                    accessibilityRole="button"
                    accessibilityLabel="Thu gọn bản đồ"
                    onPress={() => setIsFullscreenOpen(false)}
                    style={styles.collapseBtn}
                  >
                    <X size={20} color={tokens.color.text} />
                  </Pressable>
                </View>
              </View>

              <View style={[styles.canvasFrame, styles.fullscreenCanvasFrame]}>
                <TripMapCanvas
                  ref={fullscreenCanvasRef}
                  model={resolvedModel}
                  selectedPinId={activePin?.pinId ?? null}
                  activeLayer={activeLayer satisfies MapLayerFilter}
                  onSelectPin={handleSelectPinById}
                  variant="fullscreen"
                  testID="trip-map-fullscreen-canvas"
                />

                <View style={styles.floatingControlsCol}>
                  <Pressable
                    accessibilityRole="button"
                    accessibilityLabel="Phóng to bản đồ"
                    onPress={() => fullscreenCanvasRef.current?.zoomIn()}
                    style={styles.mapControlBtn}
                  >
                    <Plus size={18} color={tokens.color.text} />
                  </Pressable>
                  <Pressable
                    accessibilityRole="button"
                    accessibilityLabel="Thu nhỏ bản đồ"
                    onPress={() => fullscreenCanvasRef.current?.zoomOut()}
                    style={styles.mapControlBtn}
                  >
                    <Minus size={18} color={tokens.color.text} />
                  </Pressable>
                  <Pressable
                    accessibilityRole="button"
                    accessibilityLabel="Căn giữa toàn bộ điểm dừng"
                    onPress={() => fullscreenCanvasRef.current?.fitBounds()}
                    style={styles.mapControlBtn}
                  >
                    <Compass size={18} color={tokens.color.text} />
                  </Pressable>
                </View>
              </View>

              {renderPinStrip()}
            </View>
          </View>
        </Modal>
      ) : null}
    </View>
  );
}
