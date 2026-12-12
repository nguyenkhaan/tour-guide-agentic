import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { useContext, useRef, useState } from "react";
import { Modal, Pressable, ScrollView, Text, View } from "react-native";
import { SafeAreaInsetsContext } from "react-native-safe-area-context";

import { MonoLabel } from "../../../components/MonoLabel";
import { GOOGLE_MAPS_API_KEY } from "../../../config/environment";
import { tokens } from "../../../theme/tokens";
import type { MapLayerFilter, MapViewModel } from "../models/mapViewModel";
import { TripMapCanvas } from "./TripMapCanvas";
import type { TripMapCanvasHandle } from "./TripMapCanvas.types";
import { styles } from "./TripMapScreen.styles";

export type TripMapStop = { slotId: string; title: string; startTime: string; endTime: string; completed: boolean };

type TripMapScreenProps = {
  visible: boolean;
  onClose: () => void;
  model: MapViewModel;
  dayNumber: number;
  stops: TripMapStop[];
  /** `3 điểm · 5,2 km`; distance part is omitted when unverified. */
  summary: string;
  selectedSlotId: string | null;
  onSelectSlot: (slotId: string) => void;
  onOpenDetail: (slotId: string) => void;
  onOptimize?: () => void;
};

const LAYERS: Array<{ id: MapLayerFilter; label: string }> = [
  { id: "standard", label: "Tiêu chuẩn" },
  { id: "satellite", label: "Vệ tinh" },
  { id: "traffic", label: "Giao thông" }
].filter((layer) => layer.id !== "traffic" || Boolean(GOOGLE_MAPS_API_KEY.trim()));

/** Full-screen itinerary map (14-ban-do-lich-trinh): thin map, square numbered pins, "Điểm dừng hôm nay" sheet. */
export function TripMapScreen({ visible, onClose, model, dayNumber, stops, summary, selectedSlotId, onSelectSlot, onOpenDetail, onOptimize }: TripMapScreenProps) {
  const top = useContext(SafeAreaInsetsContext)?.top ?? 0;
  const canvas = useRef<TripMapCanvasHandle>(null);
  const [layerIndex, setLayerIndex] = useState(0);
  const [showLayer, setShowLayer] = useState(false);
  const firstOpen = stops.find((stop) => !stop.completed)?.slotId ?? null;
  const activeSlot = selectedSlotId ?? firstOpen;
  const activePin = model.pins.find((pin) => pin.slotId === activeSlot) ?? null;

  const select = (slotId: string) => {
    const pin = model.pins.find((item) => item.slotId === slotId);
    if (pin) canvas.current?.focusPin(pin.pinId);
    onSelectSlot(slotId);
  };

  return (
    <Modal animationType="slide" onRequestClose={onClose} presentationStyle="fullScreen" visible={visible}>
      <View style={styles.root} testID="trip-map-screen">
        <View style={styles.map}>
          <TripMapCanvas
            activeLayer={LAYERS[layerIndex].id}
            model={model}
            onSelectPin={(pinId) => { const pin = model.pins.find((item) => item.pinId === pinId || item.slotId === pinId); if (pin) onSelectSlot(pin.slotId); }}
            ref={canvas}
            selectedPinId={activePin?.pinId ?? null}
            testID="trip-map-canvas"
            variant="fullscreen"
          />
          <View style={[styles.topRow, { top: top + 12 }]}>
            <Pressable accessibilityLabel="Quay lại lịch trình" accessibilityRole="button" onPress={onClose} style={styles.iconButton} testID="trip-map-close"><MaterialIcons color={tokens.color.inkSoft} name="arrow-back-ios-new" size={18} /></Pressable>
            <View style={styles.pill}>
              <MonoLabel color={tokens.color.inkSoft}>{`Ngày ${String(dayNumber).padStart(2, "0")}`}</MonoLabel>
              <View style={styles.pillDivider} />
              <Text style={styles.pillPlace}>{model.destinationNameVi}</Text>
            </View>
            <Pressable accessibilityLabel={`Lớp bản đồ: ${LAYERS[layerIndex].label}`} accessibilityRole="button" onPress={() => { setLayerIndex((value) => (value + 1) % LAYERS.length); setShowLayer(true); }} style={styles.iconButton} testID="map-layer-picker-btn"><MaterialIcons color={tokens.color.inkSoft} name="layers" size={22} /></Pressable>
          </View>
          {showLayer ? <Text style={[styles.layerHint, { top: top + 64 }]}>{LAYERS[layerIndex].label}</Text> : null}
          <Text style={styles.attribution}>{model.attribution.tiles || "© OpenStreetMap"}</Text>
        </View>
        <View style={styles.sheet}>
          <View style={styles.grab} />
          <View style={styles.sheetHead}>
            <View>
              <Text accessibilityRole="header" style={styles.sheetTitle}>Điểm dừng hôm nay</Text>
              <Text style={styles.sheetMeta}>{summary}</Text>
            </View>
            {onOptimize ? (
              <Pressable accessibilityRole="button" hitSlop={10} onPress={onOptimize} style={{ alignItems: "center", flexDirection: "row", gap: 4 }}>
                <MaterialIcons color={tokens.color.roamBlue} name="route" size={18} />
                <Text style={{ color: tokens.color.roamBlue, fontFamily: tokens.font.bold, fontSize: 13.5 }}>Tối ưu tuyến</Text>
              </Pressable>
            ) : null}
          </View>
          <ScrollView showsVerticalScrollIndicator={false}>
            {stops.map((stop, index) => {
              const active = stop.slotId === activeSlot && !stop.completed;
              const pin = model.pins.find((item) => item.slotId === stop.slotId);
              return (
                <Pressable accessibilityLabel={`${String(index + 1).padStart(2, "0")} ${stop.title}`} accessibilityRole="button" accessibilityState={{ selected: active }} key={stop.slotId} onLongPress={() => onOpenDetail(stop.slotId)} onPress={() => select(stop.slotId)} style={styles.row}>
                  <MonoLabel color={active ? tokens.color.roamBlue : tokens.color.slateMuted}>{String(index + 1).padStart(2, "0")}</MonoLabel>
                  <View style={styles.rowCopy}>
                    <Text numberOfLines={1} style={[styles.rowTitle, active && styles.rowTitleActive]}>{stop.title}</Text>
                    <MonoLabel color={active ? tokens.color.roamBlue : tokens.color.slateMuted} style={styles.rowTime}>{`${stop.startTime} — ${stop.endTime}`}</MonoLabel>
                    {pin?.restrictionNoticeVi ? (
                      <Text accessibilityRole="alert" style={styles.restrictionNotice} testID={`trip-map-stop-restriction-${stop.slotId}`}>
                        {pin.restrictionNoticeVi}
                      </Text>
                    ) : null}
                  </View>
                  {stop.completed
                    ? <View style={styles.done}><MaterialIcons color={tokens.color.verifiedGreen} name="check" size={18} /></View>
                    : active
                      ? <Pressable accessibilityLabel={`Xem chi tiết ${stop.title}`} accessibilityRole="button" onPress={() => onOpenDetail(stop.slotId)} style={styles.go}><MaterialIcons color={tokens.color.white} name="navigation" size={20} /></Pressable>
                      : <MaterialIcons color={tokens.color.slateMuted} name="schedule" size={22} />}
                </Pressable>
              );
            })}
            {model.unverifiedStops.length ? <Text style={styles.unverified}>Chưa có toạ độ xác minh: {model.unverifiedStops.map((item) => item.titleVi).join(", ")}.</Text> : null}
          </ScrollView>
        </View>
      </View>
    </Modal>
  );
}
