import { useMemo, useState } from "react";
import {
  Modal,
  Pressable,
  ScrollView,
  Text,
  View
} from "react-native";
import {
  ArrowLeft,
  ChevronDown,
  List,
  Map as MapIcon,
  Sparkles,
  X
} from "lucide-react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { EmptyState, RetryState, ScreenLoader } from "../../components/AsyncState";
import { BottomNavigator } from "../../components/BottomNavigator";
import type { RootStackParamList } from "../../navigation/types";
import { tokens } from "../../theme/tokens";
import { useTripDraft } from "./TripDraftContext";
import type {
  DestinationId,
  ItineraryScenarioId,
  PoiMetadata
} from "./models/itineraryContracts";
import { buildMapViewModel } from "./models/mapViewModel";
import { getScenarioBundle, mockPoiCatalog } from "./mockItineraryData";
import { DaySelectorTabs } from "./components/DaySelectorTabs";
import { CostSummaryCard } from "./components/CostSummaryCard";
import { WeatherAndToolBanner } from "./components/WeatherAndToolBanner";
import { ViolationBanner } from "./components/ViolationBanner";
import { TimelineSlotCard } from "./components/TimelineSlotCard";
import { TransitPill } from "./components/TransitPill";
import { PoiDetailSheet } from "./components/PoiDetailSheet";
import { TripMapView } from "./components/TripMapView";
import { styles } from "./ItineraryScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "Itinerary">;

type ScreenTab = "timeline" | "map";

type TestState =
  | "ready"
  | "loading"
  | "empty"
  | "error_unauthorized"
  | "error_conflict"
  | "error_unavailable"
  | "error_validation";

const SCENARIO_LABELS: Record<
  ItineraryScenarioId,
  { label: string; desc: string }
> = {
  valid: {
    label: "Hợp lệ (Chuẩn)",
    desc: "Lịch trình chuẩn 3 ngày, 0 vi phạm, giá và giờ đã xác minh"
  },
  violations: {
    label: "Có vi phạm validator",
    desc: "Ngoài giờ mở cửa, thiếu thời gian di chuyển, trùng lặp slot"
  },
  null_prices: {
    label: "Chi phí chưa xác minh (null)",
    desc: "Có khoản chi và giờ mở cửa null, dự toán chưa đầy đủ"
  },
  route_unknown: {
    label: "Lỗi định tuyến (Routing)",
    desc: "Routing unavailable, không cộng 0m, cảnh báo kiểm tra lộ trình"
  },
  weather_unavailable: {
    label: "Lỗi thời tiết (Weather)",
    desc: "Không có dự báo thời tiết, dữ liệu chưa xác minh, ưu tiên trong nhà"
  },
  max_rounds_exhausted: {
    label: "Hết 4 vòng tối ưu",
    desc: "Đã chạy tối đa 4 vòng, hiển thị phương án tốt nhất kèm vi phạm"
  }
};

export function ItineraryScreen({ route, navigation }: Props) {
  const { draft } = useTripDraft();
  const destinationId: DestinationId =
    (draft.destination?.destination_id as DestinationId) || "da-lat";

  const [scenario, setScenario] = useState<ItineraryScenarioId>(
    route.params?.scenario || "valid"
  );
  const [activeTab, setActiveTab] = useState<ScreenTab>(
    route.params?.initialTab || "timeline"
  );
  const [activeDayNumber, setActiveDayNumber] = useState<number>(1);
  const [selectedPoiForDetail, setSelectedPoiForDetail] =
    useState<PoiMetadata | null>(null);
  const [isScenarioModalOpen, setIsScenarioModalOpen] = useState(false);
  const [testState, setTestState] = useState<TestState>("ready");
  const [selectedPinId, setSelectedPinId] = useState<string | null>(null);

  // Bundle data from mock scenario
  const bundle = useMemo(
    () => getScenarioBundle(destinationId, scenario),
    [destinationId, scenario]
  );

  // Active day plan
  const activeDayPlan = useMemo(
    () =>
      bundle.days.find((d) => d.day_number === activeDayNumber) || bundle.days[0],
    [bundle, activeDayNumber]
  );

  // Days list for selector tabs
  const availableDays = useMemo(
    () =>
      bundle.days.map((d) => {
        const parts = d.date.split("-");
        const shortDate =
          parts.length === 3 ? `${parts[2]}/${parts[1]}` : d.date;
        return {
          dayNumber: d.day_number,
          dateLabel: `Ngày ${d.day_number} (${shortDate})`
        };
      }),
    [bundle]
  );

  // Normalized map view model
  const mapViewModel = useMemo(
    () => buildMapViewModel(bundle, mockPoiCatalog, activeDayNumber),
    [bundle, activeDayNumber]
  );

  // Destination display name
  const destinationNameVi =
    destinationId === "nha-trang" ? "Nha Trang" : "Đà Lạt";
  const dateRangeLabel =
    bundle.days.length > 0
      ? `${formatDate(bundle.days[0].date)} — ${formatDate(
          bundle.days[bundle.days.length - 1].date
        )}`
      : "";

  // Handle error & async states
  if (testState === "loading") {
    return (
      <View style={styles.root}>
        <ScreenLoader label="Đang tải và tối ưu lịch trình AI..." />
      </View>
    );
  }

  if (testState === "empty") {
    return (
      <View style={styles.root}>
        <EmptyState
          title="Không tìm thấy lịch trình"
          message="Chưa có điểm tham quan nào phù hợp với yêu cầu này."
          actionLabel="Đặt lại kịch bản"
          onRetry={() => setTestState("ready")}
        />
      </View>
    );
  }

  if (testState === "error_unauthorized") {
    return (
      <View style={styles.root}>
        <RetryState
          title="Lỗi xác thực (401)"
          message="Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại."
          actionLabel="Thử lại"
          onRetry={() => setTestState("ready")}
        />
      </View>
    );
  }

  if (testState === "error_conflict") {
    return (
      <View style={styles.root}>
        <RetryState
          title="Xung đột dữ liệu (409)"
          message="Lịch trình đang được chỉnh sửa bởi phiên khác."
          actionLabel="Tải lại bản mới nhất"
          onRetry={() => setTestState("ready")}
        />
      </View>
    );
  }

  if (testState === "error_unavailable") {
    return (
      <View style={styles.root}>
        <RetryState
          title="Dịch vụ không khả dụng (503)"
          message="Hệ thống cơ sở dữ liệu địa điểm hoặc AI planner đang bảo trì."
          actionLabel="Thử lại"
          onRetry={() => setTestState("ready")}
        />
      </View>
    );
  }

  if (testState === "error_validation") {
    return (
      <View style={styles.root}>
        <RetryState
          title="Lỗi dữ liệu (422)"
          message="Yêu cầu lịch trình không đúng quy cách hoặc thiếu thông tin điểm đến."
          actionLabel="Quay lại"
          onRetry={() => setTestState("ready")}
        />
      </View>
    );
  }

  return (
    <View style={styles.root}>
      {/* Top Header */}
      <View style={styles.topNav}>
        <View style={styles.navHeaderRow}>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Quay lại hồ sơ"
            onPress={() => navigation.navigate("TripProfileSummary")}
            style={styles.backButton}
          >
            <ArrowLeft size={20} color="#111527" />
          </Pressable>

          <View style={styles.navTitles}>
            <Text style={styles.destinationTitle}>{destinationNameVi}</Text>
            {dateRangeLabel ? (
              <Text style={styles.dateSubtitle}>{dateRangeLabel}</Text>
            ) : null}
          </View>

          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Chọn kịch bản kiểm thử"
            onPress={() => setIsScenarioModalOpen(true)}
            style={styles.scenarioButton}
          >
            <Sparkles size={13} color={tokens.color.primary} />
            <Text style={styles.scenarioButtonText}>Kịch bản</Text>
            <ChevronDown size={13} color={tokens.color.primary} />
          </Pressable>
        </View>

        {/* View Mode Toggle: Timeline vs Map */}
        <View accessibilityRole="tablist" style={styles.modeToggleRow}>
          <Pressable
            accessibilityRole="tab"
            accessibilityState={{ selected: activeTab === "timeline" }}
            accessibilityLabel="Lịch trình chi tiết"
            onPress={() => setActiveTab("timeline")}
            style={[
              styles.modeTab,
              activeTab === "timeline" && styles.activeModeTab
            ]}
          >
            <List
              size={15}
              color={activeTab === "timeline" ? tokens.color.primary : "#4B5563"}
            />
            <Text
              style={[
                styles.modeTabText,
                activeTab === "timeline" && styles.activeModeTabText
              ]}
            >
              Lịch trình chi tiết
            </Text>
          </Pressable>

          <Pressable
            accessibilityRole="tab"
            accessibilityState={{ selected: activeTab === "map" }}
            accessibilityLabel="Bản đồ tuyến đường"
            onPress={() => setActiveTab("map")}
            style={[styles.modeTab, activeTab === "map" && styles.activeModeTab]}
          >
            <MapIcon
              size={15}
              color={activeTab === "map" ? tokens.color.primary : "#4B5563"}
            />
            <Text
              style={[
                styles.modeTabText,
                activeTab === "map" && styles.activeModeTabText
              ]}
            >
              Bản đồ tuyến đường
            </Text>
          </Pressable>
        </View>
      </View>

      {/* Main Body */}
      <ScrollView
        style={styles.scrollBody}
        contentContainerStyle={styles.scrollContent}
        showsVerticalScrollIndicator={false}
      >
        {/* Day Selector Tabs (Shared between Timeline and Map) */}
        <DaySelectorTabs
          availableDays={availableDays}
          activeDayNumber={activeDayNumber}
          onSelectDay={(dayNum) => {
            setActiveDayNumber(dayNum);
            setSelectedPinId(null);
          }}
        />

        {activeTab === "timeline" ? (
          <>
            {/* Human-Friendly Violation Banner (if any) */}
            <ViolationBanner
              violations={bundle.violations}
              maxRoundsExhausted={bundle.max_rounds_exhausted}
              plannerRoundsUsed={bundle.planner_rounds_used}
            />

            {/* Quick Stats & Budget Truthfulness Card */}
            <CostSummaryCard
              summary={bundle.summary}
              activeDayNumber={activeDayNumber}
              totalStops={activeDayPlan.slots.length}
            />

            {/* Weather & Tool Fault Banner */}
            <WeatherAndToolBanner
              weather={activeDayPlan.weather}
              routingNotice={bundle.routing_notice}
            />

            {/* Day Overview Summary */}
            <View style={styles.dayOverviewCard}>
              <View style={styles.dayOverviewTitleRow}>
                <Text style={styles.dayThemeText}>{activeDayPlan.theme_vi}</Text>
              </View>
              <View style={styles.dayMetricsRow}>
                <Text style={styles.dayMetricItem}>
                  {activeDayPlan.slots.length} điểm tham quan
                </Text>
                <Text style={styles.dayMetricItem}>•</Text>
                <Text style={styles.dayMetricItem}>
                  {Math.round(
                    ((bundle.summary.total_activity_minutes[activeDayNumber] || 0) /
                      60) *
                      10
                  ) / 10}
                  h hoạt động
                </Text>
                <Text style={styles.dayMetricItem}>•</Text>
                <Text style={styles.dayMetricItem}>
                  {Math.round(
                    ((bundle.summary.total_walking_distance_m[activeDayNumber] ||
                      0) /
                      1000) *
                      10
                  ) / 10}
                  km di chuyển
                </Text>
              </View>
            </View>

            {/* Chronological Slots List */}
            <View style={styles.slotsList}>
              {activeDayPlan.slots.map((slot, index) => {
                const poi = mockPoiCatalog[slot.poi_id];
                const isFirst = index === 0;

                return (
                  <View key={slot.slot_id}>
                    {!isFirst && (
                      <TransitPill
                        slot={slot}
                        isRoutingUnavailableGlobal={
                          bundle.routing_notice.status === "unavailable"
                        }
                      />
                    )}

                    <TimelineSlotCard
                      slot={slot}
                      orderNumber={index + 1}
                      poi={poi}
                      violations={bundle.violations}
                      onOpenDetail={(targetPoi) =>
                        setSelectedPoiForDetail(targetPoi)
                      }
                    />
                  </View>
                );
              })}
            </View>
          </>
        ) : (
          /* Map View Mode */
          <TripMapView
            model={mapViewModel}
            selectedPinId={selectedPinId}
            onSelectPin={(pinId) => setSelectedPinId(pinId)}
            onOpenDetail={(poiId) => {
              const poi = mockPoiCatalog[poiId];
              if (poi) setSelectedPoiForDetail(poi);
            }}
            onSelectDay={(dayNum) => setActiveDayNumber(dayNum)}
          />
        )}
      </ScrollView>

      {/* POI Detail Sheet Modal */}
      <PoiDetailSheet
        poi={selectedPoiForDetail}
        visible={Boolean(selectedPoiForDetail)}
        onClose={() => setSelectedPoiForDetail(null)}
      />

      {/* Scenario Switcher Modal (For evaluation & verification) */}
      <Modal
        animationType="fade"
        transparent
        visible={isScenarioModalOpen}
        onRequestClose={() => setIsScenarioModalOpen(false)}
      >
        <View style={styles.scenarioModalOverlay}>
          <Pressable
            style={styles.scenarioModalBackdrop}
            onPress={() => setIsScenarioModalOpen(false)}
          />
          <View style={styles.scenarioModalContent}>
            <View style={styles.scenarioModalHeader}>
              <Text style={styles.scenarioModalTitle}>Chọn kịch bản kiểm thử UC-02</Text>
              <Pressable
                accessibilityRole="button"
                accessibilityLabel="Đóng chọn kịch bản"
                onPress={() => setIsScenarioModalOpen(false)}
              >
                <X size={20} color="#111527" />
              </Pressable>
            </View>

            <ScrollView showsVerticalScrollIndicator={false}>
              {(Object.keys(SCENARIO_LABELS) as ItineraryScenarioId[]).map(
                (key) => {
                  const isActive = scenario === key && testState === "ready";
                  const item = SCENARIO_LABELS[key];
                  return (
                    <Pressable
                      key={key}
                      accessibilityRole="button"
                      accessibilityLabel={item.label}
                      onPress={() => {
                        setScenario(key);
                        setTestState("ready");
                        setIsScenarioModalOpen(false);
                      }}
                      style={[
                        styles.scenarioItem,
                        isActive && styles.activeScenarioItem
                      ]}
                    >
                      <Text
                        style={[
                          styles.scenarioItemLabel,
                          isActive && styles.activeScenarioItemLabel
                        ]}
                      >
                        {item.label}
                      </Text>
                      <Text style={styles.scenarioItemDesc}>{item.desc}</Text>
                    </Pressable>
                  );
                }
              )}

              {/* Async State Triggers for completeness */}
              <Pressable
                accessibilityRole="button"
                accessibilityLabel="Trạng thái Đang tải (Loading)"
                onPress={() => {
                  setTestState("loading");
                  setIsScenarioModalOpen(false);
                }}
                style={styles.scenarioItem}
              >
                <Text style={styles.scenarioItemLabel}>Kiểm thử: Đang tải (Loading)</Text>
                <Text style={styles.scenarioItemDesc}>Hiển thị ScreenLoader</Text>
              </Pressable>

              <Pressable
                accessibilityRole="button"
                accessibilityLabel="Trạng thái Trống (Empty)"
                onPress={() => {
                  setTestState("empty");
                  setIsScenarioModalOpen(false);
                }}
                style={styles.scenarioItem}
              >
                <Text style={styles.scenarioItemLabel}>Kiểm thử: Không có lịch trình (Empty)</Text>
                <Text style={styles.scenarioItemDesc}>Hiển thị EmptyState</Text>
              </Pressable>

              <Pressable
                accessibilityRole="button"
                accessibilityLabel="Trạng thái Lỗi 503 (Unavailable)"
                onPress={() => {
                  setTestState("error_unavailable");
                  setIsScenarioModalOpen(false);
                }}
                style={styles.scenarioItem}
              >
                <Text style={styles.scenarioItemLabel}>Kiểm thử: Lỗi dịch vụ 503</Text>
                <Text style={styles.scenarioItemDesc}>Hiển thị RetryState</Text>
              </Pressable>
            </ScrollView>
          </View>
        </View>
      </Modal>

      {/* Bottom Navigator */}
      <BottomNavigator activeTab="plan" />
    </View>
  );
}

function formatDate(isoDate: string): string {
  if (!isoDate) return "";
  const parts = isoDate.split("-");
  if (parts.length === 3) {
    return `${parts[2]}/${parts[1]}/${parts[0]}`;
  }
  return isoDate;
}
