import { useState } from "react";
import {
  LayoutChangeEvent,
  Pressable,
  Text,
  View
} from "react-native";
import {
  Clock,
  Footprints
} from "lucide-react-native";
import type {
  MapRouteSegmentViewModel,
  MapViewModel
} from "../models/mapViewModel";
import { styles } from "./TripMapView.styles";

interface TripMapViewProps {
  model: MapViewModel;
  selectedPinId?: string | null;
  onSelectPin?: (pinId: string) => void;
  onOpenDetail?: (poiId: string) => void;
  onSelectDay?: (dayNumber: number) => void;
}

type MapLayer = "standard" | "satellite" | "traffic";

export function TripMapView({
  model,
  selectedPinId,
  onSelectPin,
  onOpenDetail,
  onSelectDay
}: TripMapViewProps) {
  const [activeLayer, setActiveLayer] = useState<MapLayer>("standard");
  const [canvasDimensions, setCanvasDimensions] = useState({
    width: 350,
    height: 380
  });

  const activePin =
    model.pins.find((p) => p.pinId === selectedPinId) || model.pins[0];

  const handleCanvasLayout = (e: LayoutChangeEvent) => {
    const { width, height } = e.nativeEvent.layout;
    if (width > 0 && height > 0) {
      setCanvasDimensions({ width, height });
    }
  };

  return (
    <View style={styles.container}>
      {/* Controls Row: Day Pills & Layer Toggle */}
      <View style={styles.controlsRow}>
        {onSelectDay && model.availableDays.length > 1 ? (
          <View style={styles.layerToggleRow}>
            {model.availableDays.map((d) => {
              const isDayActive = d.dayNumber === model.activeDayNumber;
              return (
                <Pressable
                  key={d.dayNumber}
                  accessibilityRole="button"
                  accessibilityState={{ selected: isDayActive }}
                  accessibilityLabel={`Xem ngày ${d.dayNumber}`}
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
          <Pressable
            accessibilityRole="button"
            accessibilityState={{ selected: activeLayer === "standard" }}
            onPress={() => setActiveLayer("standard")}
            style={[
              styles.layerChip,
              activeLayer === "standard" && styles.activeLayerChip
            ]}
          >
            <Text
              style={[
                styles.layerChipText,
                activeLayer === "standard" && styles.activeLayerChipText
              ]}
            >
              Tiêu chuẩn
            </Text>
          </Pressable>

          <Pressable
            accessibilityRole="button"
            accessibilityState={{ selected: activeLayer === "satellite" }}
            onPress={() => setActiveLayer("satellite")}
            style={[
              styles.layerChip,
              activeLayer === "satellite" && styles.activeLayerChip
            ]}
          >
            <Text
              style={[
                styles.layerChipText,
                activeLayer === "satellite" && styles.activeLayerChipText
              ]}
            >
              Vệ tinh
            </Text>
          </Pressable>

          <Pressable
            accessibilityRole="button"
            accessibilityState={{ selected: activeLayer === "traffic" }}
            onPress={() => setActiveLayer("traffic")}
            style={[
              styles.layerChip,
              activeLayer === "traffic" && styles.activeLayerChip
            ]}
          >
            <Text
              style={[
                styles.layerChipText,
                activeLayer === "traffic" && styles.activeLayerChipText
              ]}
            >
              Giao thông
            </Text>
          </Pressable>
        </View>
      </View>

      {/* Unverified Coordinates Callout Strip */}
      {model.unverifiedStops && model.unverifiedStops.length > 0 ? (
        <View style={styles.unverifiedBanner} accessibilityLabel="Các điểm chưa xác minh toạ độ">
          <Text style={styles.unverifiedBannerText}>
            Lưu ý: Có {model.unverifiedStops.length} điểm tham quan chưa có toạ độ xác minh trên bản đồ ({model.unverifiedStops.map((s) => s.titleVi).join(", ")}).
          </Text>
        </View>
      ) : null}

      {/* Map Canvas */}
      <View
        onLayout={handleCanvasLayout}
        accessibilityLabel={`Bản đồ ${model.destinationNameVi}`}
        style={[
          styles.mapCanvas,
          activeLayer === "satellite" && styles.satelliteCanvas,
          activeLayer === "traffic" && styles.trafficCanvas
        ]}
      >
        {/* Route Segments connecting pins */}
        {model.segments.map((segment) => (
          <RenderRouteSegment
            key={segment.segmentId}
            segment={segment}
            canvasWidth={canvasDimensions.width}
            canvasHeight={canvasDimensions.height}
          />
        ))}

        {/* Numbered Pins */}
        {model.pins.map((pin) => {
          const isSelected = activePin?.pinId === pin.pinId;
          const hasError = pin.hasErrorViolation;

          return (
            <Pressable
              key={pin.pinId}
              accessibilityRole="button"
              accessibilityLabel={`Điểm #${pin.orderNumber}: ${pin.titleVi}`}
              onPress={() => onSelectPin?.(pin.pinId)}
              style={[
                styles.pinContainer,
                {
                  left: `${pin.normalizedPosition.xPercent}%`,
                  top: `${pin.normalizedPosition.yPercent}%`
                }
              ]}
            >
              <View
                style={[
                  styles.pinCircle,
                  isSelected && styles.selectedPinCircle,
                  hasError && styles.errorPinCircle
                ]}
              >
                <Text style={styles.pinNumber}>{pin.orderNumber}</Text>
              </View>
            </Pressable>
          );
        })}
      </View>

      {/* Selected Stop Bottom Card */}
      {activePin && (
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

          {/* Time, Distance & Duration */}
          <View style={styles.selectedMetaRow}>
            <View style={styles.selectedMetaItem}>
              <Clock size={13} color="#687087" />
              <Text style={styles.selectedMetaText}>{activePin.timeWindow}</Text>
            </View>

            {activePin.orderNumber > 1 && (
              <View style={styles.selectedMetaItem}>
                <Footprints size={13} color="#687087" />
                <Text
                  style={[
                    styles.selectedMetaText,
                    activePin.isRouteUnverified && styles.unverifiedText
                  ]}
                >
                  {activePin.distanceFromPrevKm !== null
                    ? `${activePin.distanceFromPrevKm} km (${activePin.travelMinutesFromPrev} phút)`
                    : `${activePin.travelMinutesFromPrev} phút (Chưa xác minh km)`}
                </Text>
              </View>
            )}
          </View>

          {/* Cost and Opening Hours */}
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

          {/* Action button to view details */}
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={`Xem chi tiết ${activePin.titleVi}`}
            onPress={() => onOpenDetail?.(activePin.poiId)}
            style={styles.detailActionBtn}
          >
            <Text style={styles.detailActionBtnText}>Xem chi tiết địa điểm</Text>
          </Pressable>
        </View>
      )}

      {/* Mandatory Attribution Footer */}
      <View style={styles.attributionFooter}>
        <Text style={styles.attributionText}>
          {model.attribution.tiles} · {model.attribution.routing}
        </Text>
      </View>
    </View>
  );
}

function RenderRouteSegment({
  segment,
  canvasWidth,
  canvasHeight
}: {
  segment: MapRouteSegmentViewModel;
  canvasWidth: number;
  canvasHeight: number;
}) {
  const x1 = (segment.fromPos.xPercent / 100) * canvasWidth;
  const y1 = (segment.fromPos.yPercent / 100) * canvasHeight;
  const x2 = (segment.toPos.xPercent / 100) * canvasWidth;
  const y2 = (segment.toPos.yPercent / 100) * canvasHeight;

  const dx = x2 - x1;
  const dy = y2 - y1;
  const length = Math.sqrt(dx * dx + dy * dy);
  const angleRad = Math.atan2(dy, dx);
  const angleDeg = (angleRad * 180) / Math.PI;

  const midX = (x1 + x2) / 2;
  const midY = (y1 + y2) / 2;

  return (
    <>
      <View
        style={[
          styles.segmentLine,
          segment.isUnverified && styles.segmentUnverified,
          {
            width: length,
            left: midX - length / 2,
            top: midY - 1.5,
            transform: [{ rotate: `${angleDeg}deg` }]
          }
        ]}
      />
      <View
        style={[
          styles.segmentBadge,
          {
            left: midX - 35,
            top: midY - 10
          }
        ]}
      >
        <Text style={styles.segmentBadgeText}>
          {segment.distanceLabelVi} • {segment.durationLabelVi}
        </Text>
      </View>
    </>
  );
}
