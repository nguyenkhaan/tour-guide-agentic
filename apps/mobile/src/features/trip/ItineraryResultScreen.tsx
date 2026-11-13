import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Modal,
  Pressable,
  RefreshControl,
  ScrollView,
  Text,
  useWindowDimensions,
  View
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import {
  ArrowLeft,
  ChevronDown,
  List,
  Map as MapIcon,
  Sparkles,
  X
} from "lucide-react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { ApiClientError } from "../../api/client/errors";
import type {
  DestinationPoiSummary,
  DestinationRouteLegInput
} from "../../api/client/tourGuideApi";
import { EmptyState, RetryState, ScreenLoader } from "../../components/AsyncState";
import { BottomNavigator } from "../../components/BottomNavigator";
import type { RootStackParamList } from "../../navigation/types";
import { tokens } from "../../theme/tokens";
import { useAuth } from "../auth/AuthContext";
import { useTripDraft } from "./TripDraftContext";
import { lookupCatalogPoi } from "./data/poiCatalog";
import { getItineraryFixture } from "./fixtures/itineraryFixtures";
import type {
  DestinationId,
  ItineraryResponse,
  ItineraryScenarioId,
  PoiDisplayInfo,
  PoiMetadata,
  SlotContract,
  SlotDTO,
  ValidationSummaryContract,
  ViolationContract
} from "./models/itineraryContracts";
import {
  formatWalkingMetersLabel,
  toDestinationId,
  tripResponseToItineraryResponse
} from "./models/itineraryContracts";
import { buildMapViewModel, type RoutePathsOverride } from "./models/mapViewModel";
import { DaySelectorTabs } from "./components/DaySelectorTabs";
import { CostSummaryCard } from "./components/CostSummaryCard";
import { WeatherAndToolBanner } from "./components/WeatherAndToolBanner";
import { ViolationBanner } from "./components/ViolationBanner";
import { TimelineSlotCard } from "./components/TimelineSlotCard";
import { TransitPill } from "./components/TransitPill";
import { PoiDetailSheet } from "./components/PoiDetailSheet";
import { TripMapView } from "./components/TripMapView";
import { styles } from "./ItineraryResultScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "ItineraryResult">;

type ScreenTab = "timeline" | "map";

type TestState =
  | "ready"
  | "loading"
  | "empty"
  | "error_unauthorized"
  | "error_conflict"
  | "error_unavailable"
  | "error_validation";

const TABLET_BREAKPOINT_PX = 720;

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

function mapTravelMode(
  mode?: SlotDTO["travel_mode"]
): "car" | "motorcycle" | "walking" {
  if (mode === "foot-walking") return "walking";
  if (mode === "driving-car") return "car";
  return "motorcycle";
}

export function ItineraryResultScreen({ route, navigation }: Props) {
  const { draft, updateDraft } = useTripDraft();
  const { tripApi } = useAuth();
  const { width: viewportWidth } = useWindowDimensions();
  const isTablet = viewportWidth >= TABLET_BREAKPOINT_PX;

  const paramTripId = route?.params?.tripId;
  const tripId = paramTripId ?? draft.trip?.trip_id;

  const [selectedScenario, setSelectedScenario] = useState<ItineraryScenarioId | null>(
    route?.params?.scenario ?? null
  );
  const [activeTab, setActiveTab] = useState<ScreenTab>(
    route?.params?.initialTab || "timeline"
  );
  const [activeDayNumber, setActiveDayNumber] = useState<number>(1);
  const [selectedSlotId, setSelectedSlotId] = useState<string | null>(null);
  const [selectedDetailContext, setSelectedDetailContext] = useState<{
    poi: PoiDisplayInfo;
    slotId: string | null;
  } | null>(null);
  const [isScenarioModalOpen, setIsScenarioModalOpen] = useState(false);
  const [testState, setTestState] = useState<TestState>("ready");
  const [isRefreshing, setIsRefreshing] = useState(false);
  const hasMatchingDraftItinerary = Boolean(
    draft.itinerary && (!paramTripId || draft.itinerary.trip_id === paramTripId)
  );
  const destinationId: DestinationId = toDestinationId(
    (!selectedScenario && hasMatchingDraftItinerary
      ? draft.itinerary?.destination_id
      : undefined) ?? draft.destination?.destination_id
  );
  const [isHydrating, setIsHydrating] = useState<boolean>(
    () => Boolean(!route?.params?.scenario && !hasMatchingDraftItinerary && tripId && tripApi.getTrip)
  );
  const [poiCatalogById, setPoiCatalogById] = useState<Record<string, PoiDisplayInfo>>({});
  const [routePathsByKey, setRoutePathsByKey] = useState<RoutePathsOverride>({});
  const hydratedTripIdRef = useRef<string | null>(null);

  // Active itinerary data: prefer scenario fixture if selected, else matching draft.itinerary (never silently fake valid fixture)
  const itinerary: ItineraryResponse | null = useMemo(() => {
    if (selectedScenario) {
      return getItineraryFixture(selectedScenario, destinationId);
    }
    return hasMatchingDraftItinerary ? (draft.itinerary ?? null) : null;
  }, [selectedScenario, destinationId, hasMatchingDraftItinerary, draft.itinerary]);

  const days = useMemo(() => itinerary?.itinerary?.days || [], [itinerary]);

  const activeDayPlan = useMemo(
    () => days.find((d) => d.day_number === activeDayNumber) || days[0],
    [days, activeDayNumber]
  );

  const resolvedDayNumber = activeDayPlan?.day_number ?? 1;

  useEffect(() => {
    if (days.length === 0) {
      if (activeDayNumber !== 1) {
        setActiveDayNumber(1);
      }
      return;
    }
    const hasActiveDay = days.some((d) => d.day_number === activeDayNumber);
    if (!hasActiveDay) {
      setActiveDayNumber(days[0].day_number);
    }
  }, [days, activeDayNumber]);

  useEffect(() => {
    setSelectedSlotId(null);
  }, [resolvedDayNumber, selectedScenario, destinationId]);

  useEffect(() => {
    if (selectedScenario || hasMatchingDraftItinerary || !tripId || !tripApi.getTrip) {
      setIsHydrating(false);
      return;
    }
    if (hydratedTripIdRef.current === tripId) {
      setIsHydrating(false);
      return;
    }

    let cancelled = false;
    setIsHydrating(true);
    setTestState("ready");

    void (async () => {
      try {
        const updatedTrip = await tripApi.getTrip!(tripId);
        if (cancelled) return;
        hydratedTripIdRef.current = tripId;
        const updatedItinerary = tripResponseToItineraryResponse(updatedTrip);
        if (updatedItinerary) {
          updateDraft({ itinerary: updatedItinerary });
        }
      } catch (err) {
        if (cancelled) return;
        hydratedTripIdRef.current = tripId;
        if (err instanceof ApiClientError) {
          if (err.kind === "unauthorized") setTestState("error_unauthorized");
          else if (err.kind === "conflict") setTestState("error_conflict");
          else setTestState("error_unavailable");
        } else {
          setTestState("error_unavailable");
        }
      } finally {
        if (!cancelled) {
          setIsHydrating(false);
        }
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [selectedScenario, hasMatchingDraftItinerary, tripId, tripApi, updateDraft]);

  useEffect(() => {
    setPoiCatalogById({});
    if (!tripApi.getDestinationPois) {
      return;
    }

    let cancelled = false;

    void (async () => {
      try {
        const catalog = await tripApi.getDestinationPois!(destinationId);
        if (cancelled || !catalog?.items) return;

        const nextMap: Record<string, PoiDisplayInfo> = {};
        for (const item of catalog.items) {
          const fallback = lookupCatalogPoi(destinationId, item.poi_id);
          nextMap[item.poi_id] = mergeDestinationPoiSummary(destinationId, item, fallback);
        }
        setPoiCatalogById(nextMap);
      } catch {
        // Non-fatal: keep verified local catalog fallback without fabricating images
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [destinationId, tripApi]);

  useEffect(() => {
    setRoutePathsByKey({});
    if (!itinerary || !tripApi.getDestinationRoutePaths) {
      return;
    }

    const itineraryDays = itinerary.itinerary?.days ?? [];
    const seenKeys = new Set<string>();
    const legs: DestinationRouteLegInput[] = [];

    for (const day of itineraryDays) {
      const slots = day.slots ?? [];
      for (let idx = 0; idx < slots.length - 1; idx++) {
        const fromSlot = slots[idx];
        const toSlot = slots[idx + 1];
        if (!fromSlot?.poi_id || !toSlot?.poi_id || fromSlot.poi_id === toSlot.poi_id) {
          continue;
        }
        if (toSlot.travel_status === "unverified" || toSlot.travel_minutes_from_prev == null) {
          continue;
        }
        const key = `${fromSlot.poi_id}->${toSlot.poi_id}`;
        if (seenKeys.has(key)) {
          continue;
        }
        seenKeys.add(key);
        const mode: "walking" | "driving" =
          toSlot.travel_mode === "driving-car" ? "driving" : "walking";
        legs.push({
          from_poi_id: fromSlot.poi_id,
          to_poi_id: toSlot.poi_id,
          mode
        });
      }
    }

    if (legs.length === 0) {
      return;
    }

    let cancelled = false;
    const batch = legs.slice(0, 25);

    void (async () => {
      try {
        const response = await tripApi.getDestinationRoutePaths!(destinationId, batch);
        if (cancelled || !response?.items) return;

        const nextPaths: RoutePathsOverride = {};
        for (const item of response.items) {
          if (
            item.path_status === "verified" &&
            Array.isArray(item.route_coordinates) &&
            item.route_coordinates.length >= 2
          ) {
            const waypoints = item.route_coordinates
              .filter(
                (pair) =>
                  Array.isArray(pair) &&
                  pair.length >= 2 &&
                  Number.isFinite(pair[0]) &&
                  Number.isFinite(pair[1])
              )
              .map(([lat, lon]) => ({ lat, lon }));
            if (waypoints.length >= 2) {
              nextPaths[`${item.from_poi_id}->${item.to_poi_id}`] = waypoints;
            }
          }
        }
        setRoutePathsByKey(nextPaths);
      } catch {
        // Non-fatal: keep straight unhydrated fallback when routing service is unavailable
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [destinationId, itinerary, tripApi]);

  const resolvePoi = useCallback(
    (poiId: string): PoiDisplayInfo | null =>
      poiCatalogById[poiId] ?? lookupCatalogPoi(destinationId, poiId),
    [poiCatalogById, destinationId]
  );

  const availableDays = useMemo(
    () =>
      days.map((d) => {
        const parts = d.date.split("-");
        const shortDate = parts.length === 3 ? `${parts[2]}/${parts[1]}` : d.date;
        return {
          dayNumber: d.day_number,
          dateLabel: `Ngày ${d.day_number} (${shortDate})`
        };
      }),
    [days]
  );

  const mapViewModel = useMemo(
    () =>
      itinerary
        ? buildMapViewModel(
            itinerary,
            resolvedDayNumber,
            undefined,
            poiCatalogById,
            undefined,
            routePathsByKey
          )
        : null,
    [itinerary, resolvedDayNumber, poiCatalogById, routePathsByKey]
  );

  const destinationNameVi =
    (draft.destination?.destination_id === destinationId ? draft.destination.name_vi : undefined) ||
    (destinationId === "nha-trang" ? "Nha Trang" : "Đà Lạt");

  const dateRangeLabel =
    days.length > 0
      ? `${formatDate(days[0].date)} — ${formatDate(days[days.length - 1].date)}`
      : "";

  const handleRefresh = useCallback(async () => {
    if (!tripId || !tripApi.getTrip) {
      setIsRefreshing(false);
      return;
    }
    setIsRefreshing(true);
    try {
      const updatedTrip = await tripApi.getTrip(tripId);
      const updatedItinerary = tripResponseToItineraryResponse(updatedTrip);
      if (updatedItinerary) {
        updateDraft({ itinerary: updatedItinerary });
      }
      setTestState("ready");
    } catch (err) {
      if (err instanceof ApiClientError) {
        if (err.kind === "unauthorized") setTestState("error_unauthorized");
        else if (err.kind === "conflict") setTestState("error_conflict");
        else setTestState("error_unavailable");
      } else {
        setTestState("error_unavailable");
      }
    } finally {
      setIsRefreshing(false);
    }
  }, [tripId, tripApi, updateDraft]);

  const handleRetryFromError = useCallback(() => {
    setTestState("ready");
    if (!itinerary && !selectedScenario && tripId && tripApi.getTrip) {
      setIsHydrating(true);
      void handleRefresh().finally(() => {
        setIsHydrating(false);
      });
    }
  }, [itinerary, selectedScenario, tripId, tripApi.getTrip, handleRefresh]);

  const handleSelectSlot = useCallback((slotId: string) => {
    setSelectedSlotId(slotId);
  }, []);

  const handleOpenDetailBySlotId = useCallback(
    (slotId: string) => {
      const matchedSlot = activeDayPlan?.slots.find((s) => s.slot_id === slotId);
      if (!matchedSlot) return;
      const poi = resolvePoi(matchedSlot.poi_id);
      if (poi) {
        setSelectedDetailContext({ poi, slotId });
      }
    },
    [activeDayPlan, resolvePoi]
  );

  const handleLocateOnMapFromSheet = useCallback(
    (poi: PoiDisplayInfo) => {
      const targetSlotId =
        selectedDetailContext?.slotId ??
        activeDayPlan?.slots.find((s) => s.poi_id === poi.poi_id)?.slot_id ??
        null;
      if (targetSlotId) {
        setSelectedSlotId(targetSlotId);
      }
      setSelectedDetailContext(null);
    },
    [selectedDetailContext, activeDayPlan]
  );

  const scenarioModal = (
    <Modal
      animationType="fade"
      onRequestClose={() => setIsScenarioModalOpen(false)}
      transparent
      visible={isScenarioModalOpen}
    >
      <View style={styles.scenarioModalOverlay} testID="scenario-modal">
        <Pressable onPress={() => setIsScenarioModalOpen(false)} style={styles.scenarioModalBackdrop} />

        <View style={styles.scenarioModalContent}>
          <View style={styles.scenarioModalHeader}>
            <Text style={styles.scenarioModalTitle}>Chọn kịch bản kiểm thử (Issue #41)</Text>
            <Pressable
              accessibilityLabel="Đóng modal"
              accessibilityRole="button"
              onPress={() => setIsScenarioModalOpen(false)}
              style={styles.scenarioCloseButton}
            >
              <X color="#687087" size={20} />
            </Pressable>
          </View>

          <ScrollView>
            {(Object.keys(SCENARIO_LABELS) as ItineraryScenarioId[]).map((key) => {
              const item = SCENARIO_LABELS[key];
              const isActive = selectedScenario === key;

              return (
                <Pressable
                  accessibilityLabel={`Chọn kịch bản ${item.label}`}
                  accessibilityRole="button"
                  key={key}
                  onPress={() => {
                    setSelectedScenario(key);
                    setTestState("ready");
                    setIsScenarioModalOpen(false);
                  }}
                  style={[styles.scenarioItem, isActive && styles.activeScenarioItem]}
                >
                  <Text style={[styles.scenarioItemLabel, isActive && styles.activeScenarioItemLabel]}>
                    {item.label}
                  </Text>
                  <Text style={styles.scenarioItemDesc}>{item.desc}</Text>
                </Pressable>
              );
            })}

            <Pressable
              accessibilityLabel="Trạng thái Lỗi 401 (Unauthorized)"
              accessibilityRole="button"
              onPress={() => {
                setTestState("error_unauthorized");
                setIsScenarioModalOpen(false);
              }}
              style={styles.scenarioItem}
            >
              <Text style={styles.scenarioItemLabel}>Kiểm thử: Lỗi 401 Unauthorized</Text>
              <Text style={styles.scenarioItemDesc}>Hiển thị RetryState xác thực</Text>
            </Pressable>

            <Pressable
              accessibilityLabel="Trạng thái Lỗi 409 (Conflict)"
              accessibilityRole="button"
              onPress={() => {
                setTestState("error_conflict");
                setIsScenarioModalOpen(false);
              }}
              style={styles.scenarioItem}
            >
              <Text style={styles.scenarioItemLabel}>Kiểm thử: Lỗi 409 Conflict</Text>
              <Text style={styles.scenarioItemDesc}>Hiển thị RetryState xung đột phiên</Text>
            </Pressable>

            <Pressable
              accessibilityLabel="Trạng thái Không có lịch trình (Empty)"
              accessibilityRole="button"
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
              accessibilityLabel="Trạng thái Lỗi 503 (Unavailable)"
              accessibilityRole="button"
              onPress={() => {
                setTestState("error_unavailable");
                setIsScenarioModalOpen(false);
              }}
              style={styles.scenarioItem}
            >
              <Text style={styles.scenarioItemLabel}>Kiểm thử: Lỗi dịch vụ 503</Text>
              <Text style={styles.scenarioItemDesc}>Hiển thị RetryState</Text>
            </Pressable>

            <Pressable
              accessibilityLabel="Trạng thái Đang tải (Loading)"
              accessibilityRole="button"
              onPress={() => {
                setTestState("loading");
                setIsScenarioModalOpen(false);
              }}
              style={styles.scenarioItem}
            >
              <Text style={styles.scenarioItemLabel}>Kiểm thử: Đang tải (ScreenLoader)</Text>
              <Text style={styles.scenarioItemDesc}>Hiển thị ScreenLoader</Text>
            </Pressable>
          </ScrollView>
        </View>
      </View>
    </Modal>
  );

  // Handle error & async states
  if (testState === "loading" || isHydrating) {
    return (
      <SafeAreaView edges={["top", "bottom"]} style={styles.root}>
        <ScreenLoader label="Đang tải và tối ưu lịch trình AI..." />
      </SafeAreaView>
    );
  }

  if (testState === "error_unauthorized") {
    return (
      <SafeAreaView edges={["top", "bottom"]} style={styles.root}>
        <RetryState
          actionLabel="Thử lại"
          message="Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại."
          onRetry={handleRetryFromError}
          title="Lỗi xác thực (401)"
        />
      </SafeAreaView>
    );
  }

  if (testState === "error_conflict") {
    return (
      <SafeAreaView edges={["top", "bottom"]} style={styles.root}>
        <RetryState
          actionLabel="Tải lại bản mới nhất"
          message="Lịch trình đang được chỉnh sửa bởi phiên khác."
          onRetry={handleRetryFromError}
          title="Xung đột dữ liệu (409)"
        />
      </SafeAreaView>
    );
  }

  if (testState === "error_unavailable") {
    return (
      <SafeAreaView edges={["top", "bottom"]} style={styles.root}>
        <RetryState
          actionLabel="Thử lại"
          message="Hệ thống cơ sở dữ liệu địa điểm hoặc AI planner đang bảo trì."
          onRetry={handleRetryFromError}
          title="Dịch vụ không khả dụng (503)"
        />
      </SafeAreaView>
    );
  }

  if (testState === "error_validation") {
    return (
      <SafeAreaView edges={["top", "bottom"]} style={styles.root}>
        <RetryState
          actionLabel="Quay lại"
          message="Yêu cầu lịch trình không đúng quy cách hoặc thiếu thông tin điểm đến."
          onRetry={handleRetryFromError}
          title="Lỗi dữ liệu (422)"
        />
      </SafeAreaView>
    );
  }

  if (testState === "empty" || !itinerary || days.length === 0) {
    return (
      <SafeAreaView edges={["top", "bottom"]} style={styles.root}>
        <View style={styles.emptyWrapper}>
          <EmptyState
            actionLabel="Quay lại hồ sơ"
            message="Chưa có lịch trình nào được tạo cho chuyến đi này."
            onRetry={() => navigation.navigate("TripProfileSummary")}
            title="Chưa có lịch trình"
          />
          <Pressable
            accessibilityLabel="Xem kịch bản mẫu"
            accessibilityRole="button"
            onPress={() => setIsScenarioModalOpen(true)}
            style={styles.emptySecondaryButton}
          >
            <Text style={styles.emptySecondaryButtonText}>Xem kịch bản mẫu</Text>
          </Pressable>
        </View>
        {scenarioModal}
      </SafeAreaView>
    );
  }

  // Cost summary mapping
  const validationSummary: ValidationSummaryContract = {
    total_cost_vnd: itinerary.validation?.summary?.total_cost_vnd ?? 0,
    has_incomplete_budget: itinerary.validation?.summary?.has_incomplete_budget ?? false,
    budget_limit_vnd: null,
    total_activity_minutes: itinerary.validation?.summary?.total_activity_minutes ?? {},
    total_walking_distance_m: itinerary.validation?.summary?.total_walking_distance_m ?? {},
    unverified_walking_legs: itinerary.validation?.summary?.unverified_walking_legs ?? 0
  };

  const violations: ViolationContract[] = (itinerary.validation?.violations ?? []).map((v) => ({
    rule: v.rule,
    severity: v.severity,
    slot_ref: v.slot_ref ?? null,
    message: v.message,
    suggestion: v.suggestion ?? null
  }));

  const isWeatherAvailable = Boolean(
    activeDayPlan && itinerary.weather_status?.[activeDayPlan.date] === "available"
  );

  const weatherDayInfo = {
    status: (isWeatherAvailable ? "ok" : "unavailable") as "ok" | "unavailable",
    temp_c: null,
    condition_vi: isWeatherAvailable
      ? "Dự báo thời tiết khả dụng"
      : "Không có dự báo thời tiết",
    humidity_pct: null,
    precipitation_mm_3h: null,
    source: "Open-Meteo",
    verified_at: null,
    error_detail: isWeatherAvailable ? null : "Không nhận được phản hồi từ Open-Meteo",
    next_action_vi: isWeatherAvailable
      ? null
      : "Hành động tiếp theo: Thử tải lại dự báo hoặc ưu tiên điểm tham quan trong nhà"
  };

  const routingNotice = {
    status: (validationSummary.unverified_walking_legs > 0 ? "unavailable" : "ok") as "ok" | "unavailable",
    source: "openrouteservice",
    verified_at: null,
    message_vi: validationSummary.unverified_walking_legs > 0 ? "Khoảng cách/tuyến đường chưa xác minh" : null,
    next_action_vi: validationSummary.unverified_walking_legs > 0
      ? "Hành động tiếp theo: Kiểm tra lộ trình thực tế tại điểm đến hoặc chọn phương tiện taxi/xe máy"
      : null
  };

  const inlineMapNode = mapViewModel ? (
    <View style={styles.inlineMapSection} testID="inline-trip-map-section">
      <TripMapView
        onOpenSlotDetail={handleOpenDetailBySlotId}
        onSelectSlot={handleSelectSlot}
        onToggleExpand={() => setActiveTab("map")}
        selectedSlotId={selectedSlotId}
        variant="inline"
        viewModel={mapViewModel}
      />
    </View>
  ) : null;

  const timelineContentBlocks = (
    <>
      {/* Day Selector Tabs */}
      {availableDays.length > 0 ? (
        <DaySelectorTabs
          activeDayNumber={resolvedDayNumber}
          availableDays={availableDays}
          onSelectDay={(dayNum) => setActiveDayNumber(dayNum)}
        />
      ) : null}

      {/* Budget & Cost Summary Card */}
      <CostSummaryCard
        activeDayNumber={resolvedDayNumber}
        summary={validationSummary}
        totalStops={activeDayPlan?.slots.length ?? 0}
      />

      {/* Weather & Tool Faults Banner */}
      <WeatherAndToolBanner routingNotice={routingNotice} weather={weatherDayInfo} />

      {/* Validator Violations Header Banner */}
      <ViolationBanner
        plannerRoundsExhausted={itinerary.planner_rounds >= 4}
        plannerRoundsUsed={itinerary.planner_rounds}
        violations={violations}
      />

      {/* Day Overview Card */}
      {activeDayPlan ? (
        <View style={styles.dayOverviewCard}>
          <View style={styles.dayOverviewTitleRow}>
            <Text style={styles.dayThemeText}>
              Ngày {activeDayPlan.day_number} — Khám phá điểm đến
            </Text>
          </View>
          <View style={styles.dayMetricsRow}>
            <Text style={styles.dayMetricItem}>
              {activeDayPlan.slots.length} điểm dừng
            </Text>
            <Text style={styles.dayMetricItem}>•</Text>
            <Text style={styles.dayMetricItem}>
              Hoạt động:{" "}
              {validationSummary.total_activity_minutes[activeDayPlan.day_number] === undefined
                ? "Chưa rõ"
                : `${validationSummary.total_activity_minutes[activeDayPlan.day_number]} phút`}
            </Text>
            <Text style={styles.dayMetricItem}>•</Text>
            <Text style={styles.dayMetricItem}>
              {formatWalkingMetersLabel(
                validationSummary.total_walking_distance_m[activeDayPlan.day_number],
                validationSummary.unverified_walking_legs
              )}
            </Text>
          </View>
        </View>
      ) : null}

      {/* Timeline Slot Cards & Transit Pills */}
      <View style={styles.slotsList}>
        {activeDayPlan?.slots.map((slot, index) => {
          const poi = resolvePoi(slot.poi_id);
          const orderNumber = index + 1;
          const isSlotSelected = selectedSlotId === slot.slot_id;
          const isLast = index === (activeDayPlan?.slots.length ?? 0) - 1;
          const slotContract: SlotContract = {
            slot_id: slot.slot_id,
            poi_id: slot.poi_id,
            destination_id: destinationId,
            start_time: slot.start_time.slice(0, 5),
            end_time: slot.end_time.slice(0, 5),
            travel_minutes_from_prev: slot.travel_minutes_from_prev ?? null,
            walking_distance_m_from_prev: slot.walking_distance_m_from_prev ?? null,
            travel_mode: mapTravelMode(slot.travel_mode),
            route_status:
              slot.travel_status === "unverified" || slot.travel_minutes_from_prev == null
                ? "unverified"
                : "verified",
            route_source: "openrouteservice",
            route_verified_at: null,
            cost_vnd: slot.cost_vnd ?? null,
            cost_source: slot.cost_source ?? null,
            price_status:
              slot.price_status === "unverified" || slot.cost_vnd == null
                ? "unverified"
                : "verified",
            is_outdoor: slot.is_outdoor ?? true,
            opening_hours: slot.opening_hours ?? null,
            opening_hours_status:
              slot.opening_hours_status === "unverified" || slot.opening_hours == null
                ? "unverified"
                : "verified",
            note: slot.note ?? null
          };

          return (
            <View key={slot.slot_id}>
              {index > 0 ? <TransitPill slot={slotContract} /> : null}
              <View style={styles.timelineSlotRow}>
                <View style={styles.timelineRailCol}>
                  <View
                    style={[
                      styles.timelineRailDot,
                      isSlotSelected && styles.timelineRailDotSelected
                    ]}
                  />
                  {!isLast ? <View style={styles.timelineRailLine} /> : null}
                </View>
                <View style={styles.timelineCardWrapper}>
                  <TimelineSlotCard
                    isSelected={isSlotSelected}
                    onFocusMap={handleSelectSlot}
                    onOpenDetail={(detailPoi) =>
                      setSelectedDetailContext({ poi: detailPoi, slotId: slot.slot_id })
                    }
                    orderNumber={orderNumber}
                    poi={poi}
                    slot={slotContract}
                    violations={violations}
                  />
                </View>
              </View>
            </View>
          );
        })}
      </View>
    </>
  );

  return (
    <SafeAreaView edges={["top", "bottom"]} style={styles.root} testID="itinerary-result-screen">
      {/* Top Header */}
      <View style={styles.topNav}>
        <View style={styles.navHeaderRow}>
          <Pressable
            accessibilityLabel="Quay lại hồ sơ"
            accessibilityRole="button"
            onPress={() => navigation.navigate("TripProfileSummary")}
            style={styles.backButton}
          >
            <ArrowLeft color="#111527" size={20} />
          </Pressable>

          <View style={styles.navTitles}>
            <Text style={styles.destinationTitle}>{destinationNameVi}</Text>
            {dateRangeLabel ? <Text style={styles.dateSubtitle}>{dateRangeLabel}</Text> : null}
          </View>

          <Pressable
            accessibilityLabel="Chọn kịch bản kiểm thử"
            accessibilityRole="button"
            onPress={() => setIsScenarioModalOpen(true)}
            style={styles.scenarioButton}
            testID="scenario-switcher-button"
          >
            <Sparkles color={tokens.color.primary} size={13} />
            <Text style={styles.scenarioButtonText}>Kịch bản</Text>
            <ChevronDown color={tokens.color.primary} size={13} />
          </Pressable>
        </View>

        {/* Tab Switcher: Timeline (with Integrated Map) vs Fullscreen Map */}
        <View style={styles.modeToggleRow}>
          <Pressable
            accessibilityLabel="Xem Lịch trình"
            accessibilityRole="button"
            accessibilityState={{ selected: activeTab === "timeline" }}
            onPress={() => setActiveTab("timeline")}
            testID="tab-timeline"
            style={[styles.modeTab, activeTab === "timeline" && styles.activeModeTab]}
          >
            <List color={activeTab === "timeline" ? tokens.color.primary : "#687087"} size={16} />
            <Text style={[styles.modeTabText, activeTab === "timeline" && styles.activeModeTabText]}>
              Lịch trình
            </Text>
          </Pressable>

          <Pressable
            accessibilityLabel="Xem Bản đồ"
            accessibilityRole="button"
            accessibilityState={{ selected: activeTab === "map" }}
            onPress={() => setActiveTab("map")}
            testID="tab-map"
            style={[styles.modeTab, activeTab === "map" && styles.activeModeTab]}
          >
            <MapIcon color={activeTab === "map" ? tokens.color.primary : "#687087"} size={16} />
            <Text style={[styles.modeTabText, activeTab === "map" && styles.activeModeTabText]}>
              Bản đồ
            </Text>
          </Pressable>
        </View>
      </View>

      {/* Main Body */}
      {activeTab === "timeline" ? (
        isTablet ? (
          <View style={styles.tabletSplitContainer}>
            <ScrollView
              contentContainerStyle={styles.tabletTimelineContent}
              showsVerticalScrollIndicator={false}
              style={styles.tabletMapPane}
            >
              {inlineMapNode}
            </ScrollView>
            <ScrollView
              contentContainerStyle={styles.tabletTimelineContent}
              refreshControl={
                <RefreshControl onRefresh={() => void handleRefresh()} refreshing={isRefreshing} />
              }
              style={styles.tabletTimelinePane}
            >
              {timelineContentBlocks}
            </ScrollView>
          </View>
        ) : (
          <ScrollView
            contentContainerStyle={styles.scrollContent}
            refreshControl={<RefreshControl onRefresh={() => void handleRefresh()} refreshing={isRefreshing} />}
            style={styles.scrollBody}
          >
            {inlineMapNode}
            {timelineContentBlocks}
          </ScrollView>
        )
      ) : mapViewModel ? (
        <ScrollView contentContainerStyle={styles.scrollContent} style={styles.scrollBody}>
          <TripMapView
            onOpenSlotDetail={handleOpenDetailBySlotId}
            onSelectDay={(dayNum) => setActiveDayNumber(dayNum)}
            onSelectSlot={handleSelectSlot}
            onToggleExpand={() => setActiveTab("timeline")}
            selectedSlotId={selectedSlotId}
            variant="fullscreen"
            viewModel={mapViewModel}
          />
        </ScrollView>
      ) : null}

      {/* POI Detail Sheet Modal */}
      <PoiDetailSheet
        onClose={() => setSelectedDetailContext(null)}
        onLocateOnMap={handleLocateOnMapFromSheet}
        poi={
          selectedDetailContext
            ? (poiCatalogById[selectedDetailContext.poi.poi_id] ?? selectedDetailContext.poi)
            : null
        }
        visible={selectedDetailContext !== null}
      />

      {/* Scenario / QA Switcher Modal */}
      {scenarioModal}

      {/* Bottom Navigator */}
      <BottomNavigator
        activeTab="plan"
        onSelect={(tab) => {
          if (tab === "explore") navigation.navigate("CreateTrip");
          if (tab === "sessions") navigation.navigate("AgentSessions");
          if (tab === "plan") navigation.navigate("PlansList");
          if (tab === "profile") navigation.navigate("Profile");
        }}
      />
    </SafeAreaView>
  );
}

function mergeDestinationPoiSummary(
  destinationId: DestinationId,
  item: DestinationPoiSummary,
  fallback: PoiDisplayInfo | null
): PoiMetadata {
  const primaryImage = item.primary_image ?? null;
  const imageStatus = primaryImage?.image_status ?? "unavailable";
  const verifiedUrl =
    imageStatus === "verified" &&
    typeof primaryImage?.image_url === "string" &&
    primaryImage.image_url.trim().length > 0
      ? primaryImage.image_url.trim()
      : null;

  return {
    poi_id: item.poi_id,
    destination_id: toDestinationId(item.destination_id || destinationId),
    name_vi: item.name_vi || fallback?.name_vi || item.poi_id,
    name_en: item.name_en || fallback?.name_en || item.poi_id,
    category: item.category || fallback?.category || "sightseeing",
    lat: item.lat,
    lon: item.lon,
    opening_hours: item.opening_hours ?? fallback?.opening_hours ?? null,
    opening_hours_status: item.opening_hours_status,
    ticket_price_vnd: item.ticket_price_vnd ?? fallback?.ticket_price_vnd ?? null,
    price_status: item.price_status,
    avg_visit_minutes: item.avg_visit_minutes ?? fallback?.avg_visit_minutes ?? null,
    tags: item.tags ?? fallback?.tags ?? [],
    source_url: item.source_url || fallback?.source_url || "",
    license: item.license || fallback?.license || "",
    verified_at: item.verified_at || fallback?.verified_at || "",
    highlight_note: fallback?.highlight_note,
    best_time_to_visit: fallback?.best_time_to_visit,
    imageUrl: verifiedUrl,
    imageStatus,
    imageSourceUrl: primaryImage?.source_url ?? primaryImage?.attribution ?? null,
    imageLicense: primaryImage?.license ?? null
  };
}

function formatDate(isoDate: string): string {
  if (!isoDate) return "";
  const parts = isoDate.split("-");
  if (parts.length === 3) {
    return `${parts[2]}/${parts[1]}/${parts[0]}`;
  }
  return isoDate;
}
