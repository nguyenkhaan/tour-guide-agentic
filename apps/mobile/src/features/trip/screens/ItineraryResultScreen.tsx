import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type ComponentRef } from "react";
import {
  ActivityIndicator,
  Modal,
  Pressable,
  RefreshControl,
  ScrollView,
  Text,
  TextInput,
  useWindowDimensions,
  View
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { ArrowLeft, Bot, Check, FilePen, Pencil, Plus, UserPen, X, type LucideIcon } from "lucide-react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { ApiClientError, asApiClientError } from "../../../api/client/errors";
import type {
  DayWeatherDTO,
  DestinationRouteLegInput,
  TripAlert,
  TripAlerts,
  TripProfileResponse,
  TripResponse,
  TripReviews,
  TripSummary
} from "../../../api/client/tourGuideApi";
import { EmptyState, RetryState, ScreenLoader } from "../../../components/AsyncState";
import { AppButton } from "../../../components/AppButton";
import { BottomNavigator } from "../../../components/BottomNavigator";
import { navigateFooterTab } from "../../../navigation/footerNavigation";
import type { RootStackParamList } from "../../../navigation/types";
import { tokens } from "../../../theme/tokens";
import { useAuth } from "../../auth/AuthContext";
import { useTripDraft } from "../TripDraftContext";
import { lookupCatalogPoi } from "../data/poiCatalog";
import { getItineraryFixture } from "../fixtures/itineraryFixtures";
import type {
  DestinationId,
  ItineraryResponse,
  PoiDisplayInfo,
  SlotContract,
  SlotDTO,
  ValidationSummaryContract,
  ViolationContract
} from "../models/itineraryContracts";
import {
  formatWalkingMetersLabel,
  mergeDestinationPoiSummary,
  toDestinationId,
  tripResponseToItineraryResponse
} from "../models/itineraryContracts";
import {
  buildMapViewModel,
  type HydratedRouteLeg,
  type RoutePathsOverride
} from "../models/mapViewModel";
import { DaySelectorTabs } from "../components/DaySelectorTabs";
import { CostSummaryCard } from "../components/CostSummaryCard";
import { WeatherAndToolBanner } from "../components/WeatherAndToolBanner";
import { ViolationBanner } from "../components/ViolationBanner";
import { TimelineSlotCard } from "../components/TimelineSlotCard";
import { TransitPill } from "../components/TransitPill";
import { PoiDetailSheet } from "../components/PoiDetailSheet";
import { TripMapView } from "../components/TripMapView";
import { findReviewDetails, HighReviewDetails, ReviewSummary } from "../components/ReviewSummary";
import { TripAlertRow } from "../components/TripAlertRow";
import { StatusRow } from "../../../components/StatusRow";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { featureIcons } from "../../../theme/icons";
import { openGuideFromAnyTab } from "../../../navigation/tripRouting";
import { styles } from "./ItineraryResultScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "ItineraryResult">;
type TripProfileResponseWithCompletion = TripProfileResponse & { completed_slot_ids?: string[] };

type TestState =
  | "ready"
  | "loading"
  | "empty"
  | "error_unauthorized"
  | "error_conflict"
  | "error_unavailable"
  | "error_validation";

const TABLET_BREAKPOINT_PX = 720;
const ROUTE_PATHS_BATCH_SIZE = 25;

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
  const selectedScenario = route?.params?.scenario ?? null;

  const [activeDayNumber, setActiveDayNumber] = useState<number>(1);
  const [focusedSlotId, setSelectedSlotId] = useState<string | null>(null);
  const timelineScroll = useRef<ComponentRef<typeof ScrollView>>(null);
  const selectedTimelineSlot = useRef<ComponentRef<typeof View>>(null);
  const pendingReviewJump = useRef<{ itinerary: ItineraryResponse; day: number; slotId: string } | null>(null);
  const [selectedDetailContext, setSelectedDetailContext] = useState<{
    poi: PoiDisplayInfo;
    slotId: string | null;
  } | null>(null);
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
  const [fetchedWeatherByKey, setFetchedWeatherByKey] = useState<Record<string, DayWeatherDTO>>({});
  const [isDeleteModalOpen, setIsDeleteModalOpen] = useState(false);
  const [isDeletingPlan, setIsDeletingPlan] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [confirmError, setConfirmError] = useState<string | null>(null);
  const [confirmConflict, setConfirmConflict] = useState(false);
  const [requiredReview, setRequiredReview] = useState<{ tripId: string; version: number } | null>(null);
  const [acknowledgedReview, setAcknowledgedReview] = useState<TripReviews | null>(null);
  const [reviewAttempt, setReviewAttempt] = useState(0);
  const [completedSlotIds, setCompletedSlotIds] = useState<string[]>(
    () => (draft.trip as (TripProfileResponseWithCompletion | null))?.completed_slot_ids ?? []
  );
  const hydratedTripIdRef = useRef<string | null>(null);
  const [loadedTripState, setLoadedTrip] = useState<TripResponse | null>(null);
  const loadedTrip = loadedTripState?.trip_id === tripId ? loadedTripState : null;
  const [tripAlerts, setTripAlerts] = useState<TripAlerts | null>(null);
  const [tripSummary, setTripSummary] = useState<TripSummary | null>(null);
  const [tripStatusState, setTripStatusState] = useState<"idle" | "loading" | "ready" | "unavailable">("idle");
  const [tripStatusError, setTripStatusError] = useState<string | null>(null);
  const [resolvingAlertId, setResolvingAlertId] = useState<string | null>(null);
  const [completedUpdatingSlotId, setCompletedUpdatingSlotId] = useState<string | null>(null);
  const [tripVersionState, setTripVersion] = useState<{ tripId: string; version: number } | null>(null);
  const tripVersion = tripVersionState?.tripId === tripId ? tripVersionState?.version ?? null : null;
  const [isEditingTitle, setIsEditingTitle] = useState(false);
  const [editingTitle, setEditingTitle] = useState("");
  const [isSavingTitle, setIsSavingTitle] = useState(false);
  const [titleEditError, setTitleEditError] = useState<string | null>(null);
  const draftTripRef = useRef(draft.trip);
  draftTripRef.current = draft.trip;

  const itinerary: ItineraryResponse | null = useMemo(() => {
    if (selectedScenario) {
      return getItineraryFixture(selectedScenario, destinationId);
    }
    return hasMatchingDraftItinerary ? (draft.itinerary ?? null) : null;
  }, [selectedScenario, destinationId, hasMatchingDraftItinerary, draft.itinerary]);

  const days = useMemo(() => itinerary?.itinerary?.days || [], [itinerary]);
  useEffect(() => {
    if (!selectedScenario && tripId && itinerary && itinerary.trip_id === tripId) {
      const { version } = itinerary;
      setTripVersion((current) => ({ tripId, version: Math.max(current?.tripId === tripId ? current.version : 0, version) }));
    }
  }, [itinerary, selectedScenario, tripId]);
  const itineraryVersion = itinerary?.version;
  const reviewRequest = useMemo(() => ({
    tripId, version: itineraryVersion, destinationId, selectedScenario, attempt: reviewAttempt, tripApi
  }), [tripId, itineraryVersion, destinationId, selectedScenario, reviewAttempt, tripApi]);
  const [reviewResult, setReviewResult] = useState<{ request: typeof reviewRequest; reviews: TripReviews | null } | null>(null);
  const fetchedReviews = reviewResult?.request === reviewRequest ? reviewResult.reviews : null;
  const ownReviews = fetchedReviews?.trip_id === tripId &&
    fetchedReviews?.destination_id === destinationId ? fetchedReviews : null;
  const needsItineraryReload = Boolean(itinerary && tripId && (
    itinerary.trip_id !== tripId ||
    (ownReviews && ownReviews.version !== itinerary.version) ||
    (tripVersion !== null && tripVersion > itinerary.version)
  ));
  const tripReviews = itinerary?.trip_id === tripId && !needsItineraryReload ? ownReviews : null;
  const canLoadReviews = Boolean(tripId && itineraryVersion !== undefined && !selectedScenario && tripApi.getTripReviews);
  const loadingReviews = canLoadReviews && reviewResult?.request !== reviewRequest;
  const reviewDetails = useMemo(() => findReviewDetails(tripReviews, days), [tripReviews, days]);
  const highDetails = reviewDetails.filter((detail) => detail.severity === "high");
  const hasKnownHighFindings = Boolean(itinerary?.has_high_findings || tripReviews?.has_high_findings || highDetails.length);
  const needsAcknowledgement = hasKnownHighFindings ||
    (requiredReview !== null && requiredReview.tripId === tripId && requiredReview.version === itineraryVersion);
  const canAcknowledge = needsAcknowledgement && highDetails.length > 0 &&
    !confirmConflict && highDetails.every(({ copy, slot }) => copy && slot);
  const acknowledged = canAcknowledge && tripReviews === acknowledgedReview;

  useEffect(() => {
    if (!hasKnownHighFindings || !tripId || itineraryVersion === undefined) return;
    setRequiredReview((current) => current?.tripId === tripId && current.version === itineraryVersion
      ? current
      : { tripId, version: itineraryVersion });
  }, [hasKnownHighFindings, tripId, itineraryVersion]);

  const retryReviews = useCallback(() => {
    setAcknowledgedReview(null);
    setReviewAttempt((attempt) => attempt + 1);
  }, []);

  useEffect(() => {
    setAcknowledgedReview(null);
    setConfirmConflict(false);
    setConfirmError(null);
  }, [tripId, itineraryVersion]);

  const activeDayPlan = useMemo(
    () => days.find((d) => d.day_number === activeDayNumber) || days[0],
    [days, activeDayNumber]
  );

  const resolvedDayNumber = activeDayPlan?.day_number ?? 1;
  const selectedSlotId = activeDayPlan?.slots.some((slot) => slot.slot_id === focusedSlotId)
    ? focusedSlotId
    : null;

  const scrollToReviewSlot = useCallback(() => {
    const target = pendingReviewJump.current;
    if (!target || target.itinerary !== itinerary || target.day !== resolvedDayNumber ||
      target.slotId !== selectedSlotId) return;
    const scroll = timelineScroll.current;
    const content = scroll?.getInnerViewRef();
    if (!scroll || !content) return;
    selectedTimelineSlot.current?.measureLayout(content, (_x, y) => {
      if (pendingReviewJump.current !== target || timelineScroll.current !== scroll) return;
      pendingReviewJump.current = null;
      scroll.scrollTo({ y: Math.max(0, y - tokens.spacing.sm), animated: true });
    }, () => {
      // If the new day's row has not laid out, its onLayout retries the jump.
    });
  }, [itinerary, resolvedDayNumber, selectedSlotId]);

  useLayoutEffect(() => {
    if (pendingReviewJump.current && pendingReviewJump.current.itinerary !== itinerary) {
      pendingReviewJump.current = null;
    }
    scrollToReviewSlot();
  }, [scrollToReviewSlot, isTablet, itinerary]);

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
    pendingReviewJump.current = null;
    setSelectedSlotId(null);
  }, [tripId, selectedScenario, destinationId]);

  useEffect(() => {
    if (selectedScenario || !tripId || !tripApi.getTrip) {
      setIsHydrating(false);
      return;
    }
    if (hydratedTripIdRef.current === tripId) {
      setIsHydrating(false);
      return;
    }

    let cancelled = false;
    const blockingHydration = !hasMatchingDraftItinerary;
    if (blockingHydration) {
      setIsHydrating(true);
      setTestState("ready");
    }

    void (async () => {
      try {
        const updatedTrip = await tripApi.getTrip!(tripId);
        if (cancelled) return;
        hydratedTripIdRef.current = tripId;
        if (!updatedTrip || typeof updatedTrip !== "object" || !updatedTrip.trip_id) {
          return;
        }
        setLoadedTrip(updatedTrip);
        setTripVersion({ tripId, version: updatedTrip.version });
        if (blockingHydration) {
          setCompletedSlotIds(updatedTrip.completed_slot_ids ?? []);
        }
        const currentDraftTrip = draftTripRef.current;
        const shouldSyncDraftTrip =
          currentDraftTrip?.trip_id === updatedTrip.trip_id &&
          (currentDraftTrip.title !== updatedTrip.title ||
            currentDraftTrip.version !== updatedTrip.version);
        const syncedDraftTrip = shouldSyncDraftTrip && currentDraftTrip
          ? { ...currentDraftTrip, title: updatedTrip.title, version: updatedTrip.version }
          : currentDraftTrip;
        if (blockingHydration) {
          const updatedItinerary = tripResponseToItineraryResponse(updatedTrip);
          if (updatedItinerary) {
            updateDraft({
              itinerary: updatedItinerary,
              trip: syncedDraftTrip
            });
          } else if (shouldSyncDraftTrip) {
            updateDraft({ trip: syncedDraftTrip });
          }
        } else if (shouldSyncDraftTrip) {
          updateDraft({ trip: syncedDraftTrip });
        }
      } catch (err) {
        if (cancelled) return;
        hydratedTripIdRef.current = tripId;
        if (blockingHydration) {
          if (err instanceof ApiClientError) {
            if (err.kind === "unauthorized") setTestState("error_unauthorized");
            else if (err.kind === "conflict") setTestState("error_conflict");
            else setTestState("error_unavailable");
          } else {
            setTestState("error_unavailable");
          }
        }
      } finally {
        if (!cancelled && blockingHydration) {
          setIsHydrating(false);
        }
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [selectedScenario, hasMatchingDraftItinerary, tripId, tripApi, updateDraft]);

  useEffect(() => {
    if (!reviewRequest.tripId || reviewRequest.version === undefined || reviewRequest.selectedScenario || !reviewRequest.tripApi.getTripReviews) return;
    let cancelled = false;
    void reviewRequest.tripApi.getTripReviews(reviewRequest.tripId).then(
      (reviews) => { if (!cancelled) setReviewResult({ request: reviewRequest, reviews }); },
      () => { if (!cancelled) setReviewResult({ request: reviewRequest, reviews: null }); }
    );
    return () => { cancelled = true; };
  }, [reviewRequest]);

  useEffect(() => {
    if (selectedScenario || !tripId) {
      setTripStatusState("idle");
      return;
    }
    if (!tripApi.getTripAlerts && !tripApi.getTripSummary) {
      setTripStatusState("idle");
      return;
    }
    setTripStatusState("loading");
    setTripStatusError(null);
    setTripAlerts(null);
    setTripSummary(null);
    const alertRequest = tripApi.getTripAlerts ? tripApi.getTripAlerts(tripId, "open") : Promise.resolve(null);
    const summaryRequest = tripApi.getTripSummary ? tripApi.getTripSummary(tripId) : Promise.resolve(null);
    let cancelled = false;
    void Promise.allSettled([alertRequest, summaryRequest]).then(([alerts, summary]) => {
      if (cancelled) return;
      if (alerts.status === "fulfilled" && alerts.value) setTripAlerts(alerts.value);
      if (summary.status === "fulfilled" && summary.value) setTripSummary(summary.value);
      const rejected = [alerts, summary].filter((result) => result.status === "rejected");
      setTripStatusError(rejected.length ? "Một số trạng thái chưa khả dụng." : null);
      setTripStatusState("ready");
    });
    return () => { cancelled = true; };
  }, [destinationId, selectedScenario, tripApi, tripId, itinerary?.version]);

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
    const seenLegs = new Set<string>();
    const legs: DestinationRouteLegInput[] = [];

    for (const day of itineraryDays) {
      const slots = day.slots ?? [];
      for (let idx = 0; idx < slots.length - 1; idx++) {
        const fromSlot = slots[idx];
        const toSlot = slots[idx + 1];
        if (!fromSlot?.poi_id || !toSlot?.poi_id || fromSlot.poi_id === toSlot.poi_id) {
          continue;
        }
        const mode: "walking" | "driving" =
          toSlot.travel_mode === "driving-car" ? "driving" : "walking";
        const dedupeKey = `${fromSlot.poi_id}->${toSlot.poi_id}:${mode}`;
        if (seenLegs.has(dedupeKey)) {
          continue;
        }
        seenLegs.add(dedupeKey);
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

    const batches: DestinationRouteLegInput[][] = [];
    for (let i = 0; i < legs.length; i += ROUTE_PATHS_BATCH_SIZE) {
      batches.push(legs.slice(i, i + ROUTE_PATHS_BATCH_SIZE));
    }

    let cancelled = false;

    void (async () => {
      try {
        const responses = await Promise.allSettled(
          batches.map((batch) => tripApi.getDestinationRoutePaths!(destinationId, batch))
        );
        if (cancelled) return;

        const nextPaths: RoutePathsOverride = {};
        for (const result of responses) {
          if (result.status !== "fulfilled" || !result.value?.items) {
            continue;
          }
          for (const item of result.value.items) {
            if (item.path_status !== "verified") {
              continue;
            }
            const waypoints = Array.isArray(item.route_coordinates)
              ? item.route_coordinates
                  .filter(
                    (pair) =>
                      Array.isArray(pair) &&
                      pair.length >= 2 &&
                      Number.isFinite(pair[0]) &&
                      Number.isFinite(pair[1])
                  )
                  .map(([lat, lon]) => ({ lat, lon }))
              : [];
            if (
              waypoints.length >= 2 ||
              item.distance_m != null ||
              item.travel_minutes != null
            ) {
              const legData: HydratedRouteLeg = {
                waypoints,
                distanceMeters: item.distance_m ?? null,
                durationMinutes: item.travel_minutes ?? null,
                source: item.source ?? null,
                calculatedAt: item.calculated_at ?? null
              };
              const modeKey = `${item.from_poi_id}->${item.to_poi_id}:${item.mode}`;
              const baseKey = `${item.from_poi_id}->${item.to_poi_id}`;
              nextPaths[modeKey] = legData;
              if (!(baseKey in nextPaths)) {
                nextPaths[baseKey] = legData;
              }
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

  const activeDate = activeDayPlan?.date ?? null;
  const embeddedDayWeather: DayWeatherDTO | null = useMemo(() => {
    if (activeDayPlan?.weather) {
      return activeDayPlan.weather;
    }
    if (activeDate && itinerary?.daily_weather?.[activeDate]) {
      return itinerary.daily_weather[activeDate];
    }
    return null;
  }, [activeDayPlan, activeDate, itinerary]);

  useEffect(() => {
    if (
      !activeDate ||
      embeddedDayWeather ||
      !tripApi.getDestinationWeather ||
      itinerary?.weather_status?.[activeDate] === "unavailable"
    ) {
      return;
    }
    const cacheKey = `${destinationId}:${activeDate}`;
    if (fetchedWeatherByKey[cacheKey]) {
      return;
    }

    let cancelled = false;
    void (async () => {
      try {
        const res = await tripApi.getDestinationWeather!(destinationId, activeDate);
        if (cancelled || !res?.weather) return;
        setFetchedWeatherByKey((prev) => ({
          ...prev,
          [cacheKey]: res.weather
        }));
      } catch {
        // Non-fatal: keep honest WeatherDayInfo fallback
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [
    activeDate,
    destinationId,
    embeddedDayWeather,
    fetchedWeatherByKey,
    itinerary,
    tripApi
  ]);

  const resolvedDayWeather: DayWeatherDTO | null =
    embeddedDayWeather ??
    (activeDate ? fetchedWeatherByKey[`${destinationId}:${activeDate}`] ?? null : null);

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
  const compactDateRangeLabel =
    days.length > 0 ? formatCompactDateRange(days[0].date, days[days.length - 1].date) : "";

  const handleRefresh = useCallback(async () => {
    if (!tripId || !tripApi.getTrip) {
      setIsRefreshing(false);
      return;
    }
    setIsRefreshing(true);
    setAcknowledgedReview(null);
    try {
      const updatedTrip = await tripApi.getTrip(tripId);
      setLoadedTrip(updatedTrip);
      setTripVersion({ tripId, version: updatedTrip.version });
      setCompletedSlotIds(updatedTrip.completed_slot_ids ?? []);
      const updatedItinerary = tripResponseToItineraryResponse(updatedTrip);
      setConfirmConflict(false);
      setConfirmError(null);
      if (updatedItinerary?.version === itineraryVersion) retryReviews();
      updateDraft({
        ...(updatedItinerary ? { itinerary: updatedItinerary } : {}),
        trip: draft.trip?.trip_id === updatedTrip.trip_id
          ? { ...draft.trip, title: updatedTrip.title, version: updatedTrip.version }
          : draft.trip
      });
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
  }, [tripId, tripApi, updateDraft, draft.trip, itineraryVersion, retryReviews]);

  const handleConfirmItinerary = useCallback(async () => {
    if (!tripId || !itinerary || itinerary.status !== "draft" || !tripApi.confirmItinerary ||
      confirming || isRefreshing || confirmConflict || needsItineraryReload || (needsAcknowledgement && !acknowledged)) return;
    setConfirming(true);
    setConfirmError(null);
    try {
      const confirmedTrip = acknowledged
        ? await tripApi.confirmItinerary(tripId, itinerary.version, true)
        : await tripApi.confirmItinerary(tripId, itinerary.version);
      const confirmedItinerary = tripResponseToItineraryResponse(confirmedTrip);
      updateDraft({
        itinerary: confirmedItinerary,
        trip: draft.trip?.trip_id === confirmedTrip.trip_id
          ? { ...draft.trip, version: confirmedTrip.version }
          : draft.trip
      });
      navigateFooterTab(navigation, "explore", "plan");
    } catch (err) {
      const clientError = asApiClientError(err);
      if (clientError.kind === "conflict" && clientError.message === "High review findings require explicit acknowledgement") {
        setRequiredReview({ tripId, version: itinerary.version });
        retryReviews();
      } else {
        if (clientError.kind === "conflict") setAcknowledgedReview(null);
        setConfirmConflict(clientError.kind === "conflict");
        setConfirmError(clientError.kind === "conflict" ? "Chưa thể xác nhận bản đang hiển thị. Hãy tải lại lịch trình mới nhất, kiểm tra rồi bấm lưu lại." : "Không thể lưu lịch trình. Hãy thử lại.");
      }
    } finally {
      setConfirming(false);
    }
  }, [tripId, itinerary, tripApi, confirming, isRefreshing, confirmConflict, needsItineraryReload, updateDraft,
    draft.trip, navigation, needsAcknowledgement, acknowledged, retryReviews]);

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
    pendingReviewJump.current = null;
    setSelectedSlotId(slotId);
  }, []);

  const handleSelectDay = (day: number) => {
    if (day === resolvedDayNumber) return;
    pendingReviewJump.current = null;
    setSelectedSlotId(null);
    setActiveDayNumber(day);
  };

  const handleSelectReviewSlot = (slotId: string) => {
    const targetDay = days.find((day) => day.slots.some((slot) => slot.slot_id === slotId));
    if (!targetDay || !itinerary) return;
    pendingReviewJump.current = { itinerary, day: targetDay.day_number, slotId };
    if (targetDay.day_number === resolvedDayNumber && selectedSlotId === slotId) {
      scrollToReviewSlot();
      return;
    }
    setActiveDayNumber(targetDay.day_number);
    setSelectedSlotId(slotId);
  };

  const handleEditSlot = useCallback((slotId: string) => {
    if (!tripId || selectedScenario) return;
    navigation.navigate("ItineraryEdit", { tripId, slotId, dayNumber: resolvedDayNumber });
  }, [navigation, resolvedDayNumber, selectedScenario, tripId]);

  const handleReplaceSlotPoi = useCallback((slotId: string) => {
    if (!tripId || selectedScenario) return;
    navigation.navigate("ItineraryEdit", {
      tripId,
      slotId,
      dayNumber: resolvedDayNumber,
      initialMode: "replace_poi",
      openPoiPicker: true
    });
  }, [navigation, resolvedDayNumber, selectedScenario, tripId]);

  const handleOpenDetailBySlotId = useCallback(
    (slotId: string) => {
      const matchedSlot = activeDayPlan?.slots.find((s) => s.slot_id === slotId);
      if (!matchedSlot) return;
      const poi = resolvePoi(matchedSlot.poi_id) ?? {
        poi_id: matchedSlot.poi_id,
        destination_id: toDestinationId(matchedSlot.destination_id || destinationId),
        name_vi: matchedSlot.poi_name || matchedSlot.poi_id,
        name_en: "",
        category: "sightseeing",
        lat: Number.NaN,
        lon: Number.NaN,
        opening_hours: matchedSlot.opening_hours ?? null,
        opening_hours_status: matchedSlot.opening_hours_status ?? "unverified",
        ticket_price_vnd: matchedSlot.price_status === "verified" ? matchedSlot.cost_vnd ?? null : null,
        price_status: matchedSlot.price_status ?? "unverified",
        avg_visit_minutes: null,
        tags: [],
        source_url: matchedSlot.cost_source ?? null,
        license: null,
        verified_at: ""
      };
      setSelectedDetailContext({ poi, slotId });
    },
    [activeDayPlan, destinationId, resolvePoi]
  );

  const handleLocateOnMapFromSheet = useCallback(
    (poi: PoiDisplayInfo) => {
      const targetSlotId =
        selectedDetailContext?.slotId ??
        activeDayPlan?.slots.find((s) => s.poi_id === poi.poi_id)?.slot_id ??
        null;
      if (targetSlotId) {
        handleSelectSlot(targetSlotId);
      }
      setSelectedDetailContext(null);
    },
    [selectedDetailContext, activeDayPlan, handleSelectSlot]
  );

  const handleConfirmDeletePlan = useCallback(async () => {
    if (!tripId || !tripApi.deleteTrip || isDeletingPlan) return;
    setIsDeletingPlan(true);
    setDeleteError(null);
    try {
      await tripApi.deleteTrip(tripId);
      setIsDeleteModalOpen(false);
      if (draft.trip?.trip_id === tripId || draft.itinerary?.trip_id === tripId) {
        updateDraft({ trip: null, itinerary: null });
      }
      navigation.navigate("PlansList");
    } catch {
      setDeleteError("Không thể xóa kế hoạch. Vui lòng thử lại.");
    } finally {
      setIsDeletingPlan(false);
    }
  }, [tripId, tripApi, isDeletingPlan, draft.trip, draft.itinerary, updateDraft, navigation]);

  const handleResolveTripAlert = useCallback(async (alertId: string) => {
    if (!tripId || !tripApi.resolveTripAlert || resolvingAlertId) return;
    setResolvingAlertId(alertId);
    try {
      const resolved = await tripApi.resolveTripAlert(tripId, alertId, { status: "resolved" });
      setTripAlerts((current) => current ? { items: current.items.map((item) => item.trip_alert_id === resolved.trip_alert_id ? resolved : item) } : current);
    } catch (error) {
      setTripStatusError(asApiClientError(error).message || "Không thể cập nhật cảnh báo.");
    } finally {
      setResolvingAlertId(null);
    }
  }, [resolvingAlertId, tripApi, tripId]);

  const handleToggleCompletedSlot = useCallback(async (slotId: string, completed: boolean) => {
    if (!tripId || !itinerary || !tripApi.updateCompletedSlots || completedUpdatingSlotId) return;
    setCompletedUpdatingSlotId(slotId);
    try {
      const expectedVersion = tripVersion ?? itinerary.version;
      const response = await tripApi.updateCompletedSlots(tripId, {
        completed,
        expected_version: expectedVersion,
        slot_id: slotId
      });
      setCompletedSlotIds(response.completed_slot_ids);
      setTripVersion({ tripId, version: response.version });
      updateDraft({
        ...(itinerary.version === expectedVersion ? { itinerary: { ...itinerary, version: response.version } } : {}),
        ...(draft.trip?.trip_id === tripId ? { trip: { ...draft.trip, version: response.version } } : {})
      });
    } catch (error) {
      setTripStatusError(asApiClientError(error).kind === "conflict" ? "Lịch trình đã thay đổi. Hãy tải lại trước khi cập nhật điểm đã đi." : "Chưa cập nhật được điểm đã đi. Hãy thử lại.");
    } finally {
      setCompletedUpdatingSlotId(null);
    }
  }, [completedUpdatingSlotId, draft.trip, itinerary, tripApi, tripId, tripVersion, updateDraft]);

  const canEditTitle = Boolean(tripId && !selectedScenario);
  const draftTrip = draft.trip;
  const planTitle = canEditTitle
    ? loadedTrip?.title ||
      (draftTrip && draftTrip.trip_id === tripId ? draftTrip.title : undefined) ||
      `Chuyến đi ${destinationNameVi}`
    : destinationNameVi;

  const cancelTitleEdit = () => {
    setIsEditingTitle(false);
    setTitleEditError(null);
  };

  const handleSaveTitle = useCallback(async () => {
    if (!tripId || isSavingTitle) return;
    const trimmed = editingTitle.trim();
    if (!trimmed) {
      setTitleEditError("Tên kế hoạch không được để trống.");
      return;
    }
    if (!tripApi.updateTripTitle) {
      setTitleEditError("Chức năng đổi tên hiện chưa sẵn sàng.");
      return;
    }
    const expectedVersion =
      tripVersion ??
      loadedTrip?.version ??
      (draftTrip && draftTrip.trip_id === tripId ? draftTrip.version : undefined) ??
      itinerary?.version ??
      1;
    setIsSavingTitle(true);
    setTitleEditError(null);
    try {
      const updatedTrip = await tripApi.updateTripTitle(tripId, {
        expected_version: expectedVersion,
        title: trimmed
      });
      setLoadedTrip(updatedTrip);
      setTripVersion({ tripId, version: updatedTrip.version });
      // Renaming advances the version even though the displayed itinerary is unchanged.
      const updatedItinerary = itinerary?.trip_id === updatedTrip.trip_id && itinerary.version === expectedVersion
        ? { ...itinerary, version: updatedTrip.version }
        : tripResponseToItineraryResponse(updatedTrip);
      updateDraft({
        ...(updatedItinerary ? { itinerary: updatedItinerary } : {}),
        ...(draftTrip?.trip_id === updatedTrip.trip_id
          ? { trip: { ...draftTrip, title: updatedTrip.title, version: updatedTrip.version } }
          : {})
      });
      setIsEditingTitle(false);
      setEditingTitle("");
    } catch (err) {
      const clientError = asApiClientError(err);
      if (clientError.kind === "conflict") {
        setTitleEditError("Kế hoạch vừa thay đổi. Hãy tải lại rồi thử đổi tên lại.");
      } else if (clientError.kind === "validation_error") {
        setTitleEditError("Tên kế hoạch không hợp lệ (1-255 ký tự).");
      } else if (clientError.kind === "unauthorized") {
        setTitleEditError("Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại.");
      } else {
        setTitleEditError("Chưa lưu được tên kế hoạch. Hãy thử lại.");
      }
    } finally {
      setIsSavingTitle(false);
    }
  }, [
    draftTrip,
    editingTitle,
    isSavingTitle,
    itinerary,
    loadedTrip?.version,
    tripApi,
    tripId,
    tripVersion,
    updateDraft
  ]);

  if (testState === "loading" || isHydrating) {
    return (
      <SafeAreaView edges={["top", "bottom"]} style={styles.root}>
        <ScreenLoader label="Đang tải và tối ưu lịch trình AI..." />
      </SafeAreaView>
    );
  }

  const backToPlans = () => navigation.navigate("PlansList");
  /** Rebuild the in-memory draft from the saved trip so profile/planner screens act on this trip. */
  const hydrateDraftFromLoadedTrip = () => {
    if (!loadedTrip || draft.trip?.trip_id === loadedTrip.trip_id) return;
    updateDraft({
      trip: {
        trip_id: loadedTrip.trip_id,
        destination_id: loadedTrip.destination_id,
        profile: loadedTrip.profile as TripProfileResponse["profile"],
        status: "ready_for_plan",
        title: loadedTrip.title,
        version: loadedTrip.version,
        agent_session_id: null,
        run_id: "",
        clarification_questions: []
      }
    });
  };
  const openProfileEditor = () => {
    hydrateDraftFromLoadedTrip();
    navigation.navigate("TripProfileSummary");
  };
  const errorCopy: Partial<Record<TestState, { title: string; message: string; action: string }>> = {
    error_unauthorized: { title: "Cần đăng nhập lại", message: "Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại để xem lịch trình.", action: "Thử lại" },
    error_conflict: { title: "Lịch trình vừa thay đổi", message: "Lịch trình đã được cập nhật ở nơi khác. Hãy tải bản mới nhất.", action: "Tải bản mới nhất" },
    error_unavailable: { title: "Chưa tải được lịch trình", message: "Dịch vụ tạm thời không khả dụng. Lịch trình của bạn vẫn được giữ nguyên.", action: "Thử lại" },
    error_validation: { title: "Dữ liệu chuyến đi chưa hợp lệ", message: "Thông tin chuyến đi chưa đủ để hiển thị lịch trình.", action: "Thử lại" }
  };
  const stateError = errorCopy[testState];
  if (stateError) {
    return (
      <SafeAreaView edges={["top", "bottom"]} style={[styles.root, styles.statePad]}>
        <ScreenHeader backLabel="Về danh sách kế hoạch" onBack={backToPlans} title="Lịch trình" />
        <RetryState actionLabel={stateError.action} message={stateError.message} onRetry={handleRetryFromError} title={stateError.title} />
      </SafeAreaView>
    );
  }

  if (testState === "empty" || !itinerary || days.length === 0) {
    const resumeTrip = loadedTrip ?? null;
    const resumePlanning = () => {
      hydrateDraftFromLoadedTrip();
      if (tripId) navigation.navigate("PlanGenerating", { mode: "create", tripId });
    };
    const destinationName = resumeTrip?.destination_id === "nha-trang" ? "Nha Trang" : resumeTrip?.destination_id === "da-lat" ? "Đà Lạt" : null;
    return (
      <SafeAreaView edges={["top", "bottom"]} style={[styles.root, styles.statePad]}>
        <ScreenHeader backLabel="Về danh sách kế hoạch" onBack={backToPlans} subtitle={destinationName ?? undefined} title={resumeTrip?.title ?? "Kế hoạch nháp"} />
        <View style={styles.emptyWrapper} testID="itinerary-continue-planning">
          <EmptyState
            Icon={FilePen}
            actionLabel={tripId ? "Tạo lịch trình với AI" : "Về danh sách kế hoạch"}
            message="Chuyến đi này mới có thông tin cơ bản. Tiếp tục để AI tạo lịch trình chi tiết."
            onRetry={tripId ? resumePlanning : backToPlans}
            title="Tiếp tục lập kế hoạch"
            tone="primary"
          />
          {tripId ? <AppButton fullWidth={false} icon={UserPen} label="Sửa hồ sơ chuyến đi" onPress={openProfileEditor} variant="outline" /> : null}
        </View>
      </SafeAreaView>
    );
  }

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
    source: mapViewModel?.attribution.routing || "Dịch vụ định tuyến",
    verified_at: null,
    message_vi: validationSummary.unverified_walking_legs > 0 ? "Khoảng cách/tuyến đường chưa xác minh" : null,
    next_action_vi: validationSummary.unverified_walking_legs > 0
      ? "Hành động tiếp theo: Kiểm tra lộ trình thực tế tại điểm đến hoặc chọn phương tiện taxi/xe máy"
      : null
  };

  const daySelectorNode = availableDays.length > 0 ? (
    <DaySelectorTabs
      activeDayNumber={resolvedDayNumber}
      availableDays={availableDays}
      onSelectDay={handleSelectDay}
    />
  ) : null;

  const inlineMapNode = mapViewModel ? (
    <View style={styles.inlineMapSection} testID="inline-trip-map-section">
      <Text style={styles.sectionHeading}>Bản đồ</Text>
      <TripMapView
        onOpenSlotDetail={handleOpenDetailBySlotId}
        onSelectSlot={handleSelectSlot}
        selectedSlotId={selectedSlotId}
        variant="inline"
        viewModel={mapViewModel}
      />
    </View>
  ) : null;

  const timelineContentBlocks = (
    <>
      {tripId && !selectedScenario ? (
        <View style={styles.quickActions} testID="itinerary-quick-actions">
          <QuickAction Icon={featureIcons.assistant} label="Hỏi đáp có nguồn" onPress={() => navigation.navigate("TripAssistant", { tripId, destinationId })} />
          <QuickAction Icon={featureIcons.assistant} label="Hỏi về chuyến đi" onPress={() => navigation.navigate("TripCompanion", { tripId, destinationId })} />
          <QuickAction Icon={featureIcons.incident} label="Báo sự cố" onPress={() => navigation.navigate("IncidentReport", { tripId, destinationId })} tone="danger" />
          <QuickAction Icon={featureIcons.booking} label="Đặt chỗ giả lập" onPress={() => navigation.navigate("Booking", { tripId })} />
          <QuickAction Icon={featureIcons.trace} label="Tiến trình xử lý" onPress={() => navigation.navigate("TraceSummary", { tripId })} />
        </View>
      ) : null}
      {tripStatusState === "loading" || loadingReviews ? <StatusRow label="Đang cập nhật trạng thái chuyến đi" variant="info" /> : null}
      {tripStatusError || (canLoadReviews && !loadingReviews && !ownReviews)
        ? <StatusRow label="Một số trạng thái chưa khả dụng." consequence="Bạn vẫn có thể xem lịch trình" /> : null}
      {tripSummary?.is_stale ? <StatusRow label="Tóm tắt chuyến đi chưa cập nhật" consequence="Lịch trình hiện tại vẫn là nguồn chính" /> : null}
      {tripReviews ? <ReviewSummary details={reviewDetails} onSelectSlot={handleSelectReviewSlot} reviews={tripReviews} /> : null}
      {tripAlerts?.items.map((alert: TripAlert) => <TripAlertRow alert={alert} key={alert.trip_alert_id} onResolve={handleResolveTripAlert} resolving={resolvingAlertId === alert.trip_alert_id} />)}
      {/* Daily Weather Forecast Card & Routing Notices (Directly below map) */}
      <WeatherAndToolBanner
        dayWeather={resolvedDayWeather}
        destinationName={destinationNameVi}
        routingNotice={routingNotice}
        weather={weatherDayInfo}
      />

      {/* Budget & Cost Summary Card */}
      <CostSummaryCard
        activeDayNumber={resolvedDayNumber}
        summary={validationSummary}
        totalStops={activeDayPlan?.slots.length ?? 0}
      />

      {/* Day Overview Card (Travel & Activity Info) */}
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

      <View style={styles.sectionHeadingRow}>
        <Text style={styles.sectionHeading}>Lịch trình</Text>
        {tripId && !selectedScenario ? (
          <Pressable
            accessibilityLabel="Thêm địa điểm"
            accessibilityRole="button"
            onPress={() =>
              navigation.navigate("ItineraryEdit", {
                tripId,
                dayNumber: resolvedDayNumber,
                initialMode: "add_slot",
                openPoiPicker: true
              })
            }
            style={styles.addSlotDayButton}
            testID="add-slot-day-btn"
          >
            <Plus color={tokens.color.primary} size={15} />
            <Text style={styles.addSlotDayButtonText}>Thêm địa điểm</Text>
          </Pressable>
        ) : null}
      </View>

      {/* Timeline Slot Cards & Transit Pills */}
      <View style={styles.slotsList}>
        {activeDayPlan?.slots.map((slot, index) => {
          const poi = resolvePoi(slot.poi_id);
          const orderNumber = index + 1;
          const isSlotSelected = selectedSlotId === slot.slot_id;
          const isLast = index === (activeDayPlan?.slots.length ?? 0) - 1;
          const prevSlot = index > 0 ? activeDayPlan.slots[index - 1] : null;
          const rawOverride = prevSlot
            ? routePathsByKey[`${prevSlot.poi_id}->${slot.poi_id}`]
            : undefined;
          const hydratedLeg =
            rawOverride && !Array.isArray(rawOverride) ? rawOverride : null;

          const slotContract: SlotContract = {
            slot_role: slot.slot_role ?? null,
            slot_id: slot.slot_id,
            poi_id: slot.poi_id,
            poi_name: slot.poi_name ?? null,
            destination_id: destinationId,
            start_time: slot.start_time.slice(0, 5),
            end_time: slot.end_time.slice(0, 5),
            travel_minutes_from_prev: slot.travel_minutes_from_prev ?? null,
            walking_distance_m_from_prev: slot.walking_distance_m_from_prev ?? null,
            travel_distance_m_from_prev: slot.travel_distance_m_from_prev ?? null,
            travel_mode: mapTravelMode(slot.travel_mode),
            route_status:
              slot.travel_status === "unverified" || slot.travel_minutes_from_prev == null
                ? "unverified"
                : "verified",
            route_source: hydratedLeg?.source ?? null,
            route_verified_at: hydratedLeg?.calculatedAt ?? null,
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
              {index > 0 ? (
                <TransitPill
                  hydratedDistanceMeters={hydratedLeg?.distanceMeters ?? null}
                  hydratedDurationMinutes={hydratedLeg?.durationMinutes ?? null}
                  slot={slotContract}
                />
              ) : null}
              <View
                collapsable={!isSlotSelected}
                ref={isSlotSelected ? selectedTimelineSlot : undefined}
                onLayout={isSlotSelected ? scrollToReviewSlot : undefined}
                style={styles.timelineSlotRow}
                testID={isSlotSelected ? "selected-timeline-slot-row" : undefined}
              >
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
                    isCompleted={completedSlotIds.includes(slot.slot_id)}
                    isSelected={isSlotSelected}
                    onEdit={tripId && !selectedScenario ? handleEditSlot : undefined}
                    onFocusMap={handleSelectSlot}
                    onOpenDetail={(detailPoi) =>
                      setSelectedDetailContext({ poi: detailPoi, slotId: slot.slot_id })
                    }
                    onReplacePoi={tripId && !selectedScenario ? handleReplaceSlotPoi : undefined}
                    onToggleComplete={tripId && !selectedScenario ? handleToggleCompletedSlot : undefined}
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

      {/* Collapsible Validator Violations Banner (Bottom, collapsed by default) */}
      <ViolationBanner
        defaultExpanded={false}
        onSelectSlot={handleSelectSlot}
        plannerRoundsExhausted={itinerary.planner_rounds >= 4}
        plannerRoundsUsed={itinerary.planner_rounds}
        validationStatus={itinerary.validation_status}
        violations={violations}
      />

      {itinerary.status === "draft" && !selectedScenario ? (
        <View style={styles.saveSection}>
          <Text style={styles.saveNotice}>Đây là bản nháp. Lưu lịch trình để mở lại từ danh sách kế hoạch.</Text>
          {confirmError ? <Text style={styles.deleteErrorText}>{confirmError}</Text> : null}
          {needsItineraryReload ? (
            <StatusRow label="Kết quả kiểm tra và lịch trình chưa khớp." consequence="Tải lịch trình mới nhất để tiếp tục" />
          ) : null}
          {needsAcknowledgement && !confirmConflict && !needsItineraryReload ? (
            <>
              {highDetails.length ? <HighReviewDetails details={highDetails} onSelectSlot={handleSelectReviewSlot} /> : null}
              {canAcknowledge ? (
                <Pressable accessibilityRole="checkbox" accessibilityState={{ checked: acknowledged, disabled: confirming || isRefreshing }}
                  disabled={confirming || isRefreshing} onPress={() => setAcknowledgedReview(acknowledged ? null : tripReviews)}
                  testID="acknowledge-review-findings">
                  <Text style={styles.saveNotice}>{acknowledged ? "☑" : "☐"} Tôi đã đọc các cảnh báo mức cao và đồng ý lưu lịch trình này.</Text>
                </Pressable>
              ) : (
                <>
                  <StatusRow
                    label={loadingReviews ? "Đang tải các cảnh báo mức cao" : "Chưa có đủ chi tiết các cảnh báo mức cao để xác nhận."}
                    variant={loadingReviews ? "info" : "danger"}
                  />
                  {canLoadReviews ? <AppButton label="Tải lại kết quả kiểm tra" loading={loadingReviews}
                    onPress={retryReviews} testID="reload-review-before-confirm" variant="outline" /> : null}
                </>
              )}
            </>
          ) : null}
          {(confirmConflict || needsItineraryReload) && tripApi.getTrip ? (
            <AppButton label="Tải lại lịch trình mới nhất" loading={isRefreshing}
              onPress={() => void handleRefresh()} testID="reload-itinerary-before-confirm" variant="outline" />
          ) : null}
          <AppButton
            disabled={confirming || isRefreshing || confirmConflict || needsItineraryReload ||
              itinerary.validation_status === "invalid" || (needsAcknowledgement && !acknowledged)}
            label="Lưu lịch trình"
            loading={confirming}
            onPress={() => void handleConfirmItinerary()}
            testID="confirm-itinerary-button"
          />
        </View>
      ) : null}

      {tripId && !selectedScenario ? (
        <View style={styles.saveSection}>
          <AppButton
            label="Tối ưu lại lịch"
            onPress={() => navigation.navigate("ItineraryEdit", { tripId })}
            testID="replan-itinerary-entry"
            variant="soft"
          />
        </View>
      ) : null}

      {/* Delete Plan Action */}
      {tripId ? (
        <View style={styles.deleteSection}>
          <Pressable
            accessibilityLabel="Xóa kế hoạch"
            accessibilityRole="button"
            onPress={() => {
              setDeleteError(null);
              setIsDeleteModalOpen(true);
            }}
            style={styles.deletePlanButton}
            testID="delete-plan-button"
          >
            <Text style={styles.deletePlanButtonText}>Xóa kế hoạch</Text>
          </Pressable>
        </View>
      ) : null}
    </>
  );

  const assistantEntry = tripId && !selectedScenario ? (
    <Pressable
      accessibilityLabel="Mở trợ lý chuyến đi"
      accessibilityRole="button"
      onPress={() => navigation.navigate("TripCompanion", { tripId, destinationId })}
      style={isTablet ? styles.headerEditButton : styles.assistantButton}
      testID="trip-assistant-entry"
    >
      <Bot color={isTablet ? tokens.color.primary : tokens.color.white} size={18} />
      <Text style={isTablet ? styles.headerEditButtonText : styles.assistantButtonText}>Hỏi về chuyến đi</Text>
    </Pressable>
  ) : null;

  const headerTitlesNode = canEditTitle ? (
    <View style={isTablet ? styles.navTitles : styles.mobileHeaderTitles}>
      <View style={[styles.titleEditRow, !isTablet && styles.titleEditRowMobile]}>
        {isEditingTitle ? (
          <>
            <TextInput
              accessibilityLabel="Tên kế hoạch"
              autoFocus
              editable={!isSavingTitle}
              maxLength={255}
              onChangeText={(text) => {
                setEditingTitle(text);
                if (titleEditError) setTitleEditError(null);
              }}
              onSubmitEditing={() => void handleSaveTitle()}
              returnKeyType="done"
              style={styles.titleInput}
              testID="itinerary-title-input"
              value={editingTitle}
            />
            <View style={styles.titleEditActions}>
              <Pressable
                accessibilityLabel="Hủy đổi tên"
                accessibilityRole="button"
                disabled={isSavingTitle}
                onPress={cancelTitleEdit}
                style={styles.titleIconHit}
                testID="itinerary-title-cancel-btn"
              >
                {({ pressed }) => (
                  <View style={[styles.titleIconButton, pressed && styles.titleIconButtonPressed]}>
                    <X color={tokens.color.muted} size={14} strokeWidth={2.5} />
                  </View>
                )}
              </Pressable>
              <Pressable
                accessibilityLabel="Lưu tên kế hoạch"
                accessibilityRole="button"
                disabled={isSavingTitle}
                onPress={() => void handleSaveTitle()}
                style={styles.titleIconHit}
                testID="itinerary-title-save-btn"
              >
                {({ pressed }) => (
                  <View style={[styles.titleIconButton, styles.titleSaveButton, pressed && styles.titleSaveButtonPressed]}>
                    {isSavingTitle ? (
                      <ActivityIndicator color={tokens.color.white} size="small" />
                    ) : (
                  <Check color={tokens.color.white} size={14} strokeWidth={2.5} />
                )}
                </View>
              )}
              </Pressable>
            </View>
          </>
        ) : (
          <>
            <Text numberOfLines={2} style={styles.destinationTitle}>
              {planTitle}
            </Text>
            <Pressable
              accessibilityLabel="Đổi tên kế hoạch"
              accessibilityRole="button"
              onPress={() => {
                setIsEditingTitle(true);
                setEditingTitle(planTitle);
                setTitleEditError(null);
              }}
              style={styles.titleIconHit}
              testID="itinerary-title-edit-btn"
            >
              {({ pressed }) => (
                <View style={[styles.titleIconButton, pressed && styles.titleIconButtonPressed]}>
                  <Pencil color={tokens.color.muted} size={14} />
                </View>
              )}
            </Pressable>
          </>
        )}
      </View>
      <View style={styles.headerSubtitleRow}>
        <Text numberOfLines={1} style={styles.destinationSubtitle}>
          {destinationNameVi}
        </Text>
        {dateRangeLabel ? (
          <Text
            numberOfLines={1}
            style={[styles.dateSubtitle, viewportWidth < 390 && styles.compactDateSubtitle]}
          >
            {viewportWidth < 390 ? compactDateRangeLabel : dateRangeLabel}
          </Text>
        ) : null}
      </View>
      {isEditingTitle && titleEditError ? (
        <Text style={styles.titleEditError}>{titleEditError}</Text>
      ) : null}
    </View>
  ) : (
    <View style={styles.navTitles}>
      <Text style={styles.destinationTitle}>{destinationNameVi}</Text>
      {dateRangeLabel ? (
        <Text
          numberOfLines={1}
          style={[styles.dateSubtitle, viewportWidth < 390 && styles.compactDateSubtitle]}
        >
          {viewportWidth < 390 ? compactDateRangeLabel : dateRangeLabel}
        </Text>
      ) : null}
    </View>
  );

  return (
    <SafeAreaView edges={["top", "bottom"]} style={styles.root} testID="itinerary-result-screen">
      {/* Top Header */}
      <View style={styles.topNav}>
        <View style={styles.navHeaderRow}>
          <Pressable
            accessibilityLabel="Về danh sách kế hoạch"
            accessibilityRole="button"
            hitSlop={8}
            onPress={backToPlans}
            style={styles.backButton}
            testID="itinerary-back-to-plans"
          >
            <ArrowLeft color={tokens.color.textStrong} size={20} />
          </Pressable>

          {!canEditTitle || isTablet ? headerTitlesNode : <View style={styles.navTitles} />}

          {tripId && !selectedScenario ? (
            <Pressable
              accessibilityLabel="Sửa hồ sơ chuyến đi"
              accessibilityRole="button"
              hitSlop={6}
              onPress={openProfileEditor}
              style={[styles.headerEditButton, viewportWidth < 390 && styles.headerEditButtonCompact]}
              testID="edit-trip-profile-btn"
            >
              <UserPen color={tokens.color.primary} size={15} />
              {viewportWidth < 390 ? null : <Text style={styles.headerEditButtonText}>Sửa hồ sơ</Text>}
            </Pressable>
          ) : null}
          {tripId && !selectedScenario ? (
            <Pressable
              accessibilityLabel="Chỉnh sửa kế hoạch"
              accessibilityRole="button"
              onPress={() =>
                navigation.navigate("ItineraryEdit", {
                  tripId,
                  dayNumber: resolvedDayNumber,
                  initialMode: "note"
                })
              }
              style={[styles.headerEditButton, viewportWidth < 390 && styles.headerEditButtonCompact]}
              testID="edit-plan-header-btn"
            >
              <Pencil color={tokens.color.primary} size={15} />
              {viewportWidth < 390 ? null : <Text style={styles.headerEditButtonText}>Sửa lịch</Text>}
            </Pressable>
          ) : (
            <View style={styles.navSpacer} />
          )}
          {isTablet ? assistantEntry : null}
        </View>
        {canEditTitle && !isTablet ? headerTitlesNode : null}
      </View>

      {/* Day Selector Tabs above per-day content on Tablet */}
      {isTablet && daySelectorNode ? (
        <View style={styles.tabletDayTabsBar}>{daySelectorNode}</View>
      ) : null}

      {/* Unified Main Body (Day tabs -> Map -> Weather -> Timeline) */}
      {isTablet ? (
        <View style={styles.tabletSplitContainer}>
          <ScrollView
            contentContainerStyle={styles.tabletTimelineContent}
            showsVerticalScrollIndicator={false}
            style={styles.tabletMapPane}
          >
            {inlineMapNode}
          </ScrollView>
          <ScrollView
            ref={timelineScroll}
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
          ref={timelineScroll}
          contentContainerStyle={styles.scrollContent}
          refreshControl={<RefreshControl onRefresh={() => void handleRefresh()} refreshing={isRefreshing} />}
          style={styles.scrollBody}
        >
          {daySelectorNode}
          {inlineMapNode}
          {timelineContentBlocks}
        </ScrollView>
      )}

      {/* POI Detail Sheet Modal */}
      <PoiDetailSheet
        onClose={() => setSelectedDetailContext(null)}
        onLocateOnMap={handleLocateOnMapFromSheet}
        onNarrate={selectedScenario ? undefined : (poi) => {
          setSelectedDetailContext(null);
          navigation.navigate("NarrationReader", { destinationId, poiId: poi.poi_id, title: poi.name_vi, ...(tripId ? { tripId } : {}) });
        }}
        onAsk={selectedScenario ? undefined : (poi) => {
          setSelectedDetailContext(null);
          navigation.navigate("NarrationChat", { destinationId, poiId: poi.poi_id, ...(tripId ? { tripId } : {}) });
        }}
        onOpenGuide={selectedScenario ? undefined : (poi) => {
          setSelectedDetailContext(null);
          openGuideFromAnyTab(navigation, destinationId, poi.poi_id);
        }}
        poi={
          selectedDetailContext
            ? (poiCatalogById[selectedDetailContext.poi.poi_id] ?? selectedDetailContext.poi)
            : null
        }
        visible={selectedDetailContext !== null}
      />

      {/* Delete Plan Confirmation Modal */}
      {isDeleteModalOpen ? (
        <Modal
          animationType="none"
          transparent
          visible
          onRequestClose={() => {
            if (!isDeletingPlan) setIsDeleteModalOpen(false);
          }}
        >
          <View style={styles.confirmModalOverlay} testID="delete-plan-confirm-modal">
            <Pressable
              style={styles.confirmModalBackdrop}
              onPress={() => {
                if (!isDeletingPlan) setIsDeleteModalOpen(false);
              }}
            />
            <View style={styles.confirmModalCard}>
              <Text style={styles.confirmModalTitle}>Xóa kế hoạch này?</Text>
              <Text style={styles.confirmModalMessage}>
                Kế hoạch sẽ bị xóa khỏi danh sách của bạn và không thể khôi phục.
              </Text>

              {deleteError ? (
                <View accessibilityRole="alert" style={styles.deleteErrorBanner}>
                  <Text style={styles.deleteErrorText}>{deleteError}</Text>
                </View>
              ) : null}

              <View style={styles.confirmModalActions}>
                <Pressable
                  accessibilityLabel="Hủy xóa kế hoạch"
                  accessibilityRole="button"
                  disabled={isDeletingPlan}
                  onPress={() => setIsDeleteModalOpen(false)}
                  style={styles.confirmCancelBtn}
                  testID="delete-plan-cancel-btn"
                >
                  <Text style={styles.confirmCancelBtnText}>Hủy</Text>
                </Pressable>

                <Pressable
                  accessibilityLabel="Xác nhận xóa kế hoạch"
                  accessibilityRole="button"
                  disabled={isDeletingPlan}
                  onPress={() => void handleConfirmDeletePlan()}
                  style={[
                    styles.confirmDeleteBtn,
                    isDeletingPlan && styles.confirmDeleteBtnDisabled
                  ]}
                  testID="delete-plan-confirm-btn"
                >
                  <Text style={styles.confirmDeleteBtnText}>
                    {isDeletingPlan ? "Đang xóa..." : "Xác nhận xóa"}
                  </Text>
                </Pressable>
              </View>
            </View>
          </View>
        </Modal>
      ) : null}

      {!isTablet ? assistantEntry : null}

      {/* Bottom Navigator */}
      <BottomNavigator
        activeTab="plan"
        onSelect={(tab) => navigateFooterTab(navigation, tab, "plan")}
      />
    </SafeAreaView>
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

function formatCompactDateRange(startIsoDate: string, endIsoDate: string): string {
  const start = startIsoDate.split("-");
  const end = endIsoDate.split("-");
  if (start.length !== 3 || end.length !== 3) {
    return `${formatDate(startIsoDate)}–${formatDate(endIsoDate)}`;
  }
  if (start[0] === end[0] && start[1] === end[1]) {
    return `${start[2]}–${end[2]}/${end[1]}/${end[0]}`;
  }
  if (start[0] === end[0]) {
    return `${start[2]}/${start[1]}–${end[2]}/${end[1]}/${end[0]}`;
  }
  return `${start[2]}/${start[1]}/${start[0]}–${end[2]}/${end[1]}/${end[0]}`;
}

function QuickAction({ Icon, label, onPress, tone = "primary" }: { Icon: LucideIcon; label: string; onPress: () => void; tone?: "primary" | "danger" }) {
  const color = tone === "danger" ? tokens.color.danger : tokens.color.primary;
  return (
    <Pressable accessibilityLabel={label} accessibilityRole="button" onPress={onPress} style={({ pressed }) => [styles.quickAction, pressed && styles.quickActionPressed]}>
      <View style={[styles.quickActionIcon, tone === "danger" && styles.quickActionIconDanger]}><Icon color={color} size={20} /></View>
      <Text numberOfLines={2} style={styles.quickActionText}>{label}</Text>
    </Pressable>
  );
}
