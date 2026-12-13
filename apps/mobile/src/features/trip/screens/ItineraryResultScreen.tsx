import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type ComponentProps, type ComponentRef } from "react";
import {
  ActivityIndicator,
  Modal,
  Platform,
  Pressable,
  RefreshControl,
  ScrollView,
  Text,
  TextInput,
  View
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { Check, FilePen, Trash2, UserPen, X } from "lucide-react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import { fetchPoiCatalog } from "../../../api/client/poiCatalogCache";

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
import { EmptyState, RetryState } from "../../../components/AsyncState";
import { AppButton } from "../../../components/AppButton";
import { BottomNavigator } from "../../../components/BottomNavigator";
import { navigateFooterTab } from "../../../navigation/footerNavigation";
import type { RootStackParamList } from "../../../navigation/types";
import { tokens } from "../../../theme/tokens";
import { materialIcon } from "../../../theme/icons";
import { useUiLanguage, type UiLanguage } from "../../../config/uiLanguage";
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
  getItinerarySlotLabels,
  mergeDestinationPoiSummary,
  toDestinationId,
  tripResponseToItineraryResponse
} from "../models/itineraryContracts";
import {
  buildMapViewModel,
  type HydratedRouteLeg,
  type MapRestrictedAreaViewModel,
  type RoutePathsOverride
} from "../models/mapViewModel";
import { WeatherAndToolBanner } from "../components/WeatherAndToolBanner";
import { ViolationBanner } from "../components/ViolationBanner";
import { TimelineSlotCard } from "../components/TimelineSlotCard";
import { TransitPill } from "../components/TransitPill";
import { PoiDetailSheet } from "../components/PoiDetailSheet";
import { TripMapScreen, type TripMapStop } from "../components/TripMapScreen";
import { Badge } from "../../../components/Badge";
import { MonoLabel } from "../../../components/MonoLabel";
import { findReviewDetails, HighReviewDetails, ReviewSummary } from "../components/ReviewSummary";
import { TripAlertRow } from "../components/TripAlertRow";
import { StatusRow } from "../../../components/StatusRow";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { styles } from "./ItineraryResultScreen.styles";
import { SkeletonBlock, SkeletonGroup, SkeletonRowCard } from "../../../components/Skeleton";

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

const ROUTE_PATHS_BATCH_SIZE = 25;

const FactCheckIcon = materialIcon("fact-check");
const BookmarkIcon = materialIcon("bookmark");
const WeatherDayIcon = materialIcon("wb-cloudy");
const RouteMatIcon = materialIcon("route");
const PaymentsIcon = materialIcon("payments");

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
  const { language } = useUiLanguage();
  const en = language === "en";

  const paramTripId = route?.params?.tripId;
  const tripId = paramTripId ?? draft.trip?.trip_id;
  const selectedScenario = route?.params?.scenario ?? null;
  const activeFooterTab = route?.params?.returnToChat ? "sessions" : "plan";

  const [activeDayNumber, setActiveDayNumber] = useState<number>(1);
  const [mapOpen, setMapOpen] = useState(route?.params?.initialTab === "map");
  const [saveOpen, setSaveOpen] = useState(false);
  const [focusedSlotId, setSelectedSlotId] = useState<string | null>(null);
  const timelineScroll = useRef<ComponentRef<typeof ScrollView>>(null);
  const selectedTimelineSlot = useRef<ComponentRef<typeof View>>(null);
  const pendingSlotJump = useRef<{
    itinerary: ItineraryResponse; day: number; slotId: string; waitForSaveDismiss: boolean;
  } | null>(null);
  const [selectedDetailContext, setSelectedDetailContext] = useState<{
    poi: PoiDisplayInfo;
    slotId: string | null;
  } | null>(null);
  // The place sheet stays open under screens and the map opened from it, so Back returns to it; only this screen handles Back for it.
  const [screenFocused, setScreenFocused] = useState(true);
  useEffect(() => {
    const offFocus = navigation.addListener("focus", () => setScreenFocused(true));
    const offBlur = navigation.addListener("blur", () => setScreenFocused(false));
    return () => { offFocus?.(); offBlur?.(); };
  }, [navigation]);
  const [testState, setTestState] = useState<TestState>("ready");
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [reviewReloadFailed, setReviewReloadFailed] = useState(false);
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
  const statusTripRef = useRef<string | null>(null);
  const [resolvingAlertId, setResolvingAlertId] = useState<string | null>(null);
  const [completedUpdatingSlotId, setCompletedUpdatingSlotId] = useState<string | null>(null);
  const [tripVersionState, setTripVersion] = useState<{ tripId: string; version: number } | null>(null);
  const tripVersion = tripVersionState?.tripId === tripId ? tripVersionState?.version ?? null : null;
  const [isEditingTitle, setIsEditingTitle] = useState(false);
  const [editingTitle, setEditingTitle] = useState("");
  const [isSavingTitle, setIsSavingTitle] = useState(false);
  const [titleEditError, setTitleEditError] = useState<string | null>(null);
  const [restrictedAreas, setRestrictedAreas] = useState<MapRestrictedAreaViewModel[]>([]);
  const draftTripRef = useRef(draft.trip);
  draftTripRef.current = draft.trip;

  const itinerary: ItineraryResponse | null = useMemo(() => {
    if (selectedScenario) {
      return getItineraryFixture(selectedScenario, destinationId);
    }
    return hasMatchingDraftItinerary ? (draft.itinerary ?? null) : null;
  }, [selectedScenario, destinationId, hasMatchingDraftItinerary, draft.itinerary]);

  const itineraryDays = itinerary?.itinerary?.days;
  const days = useMemo(() => itineraryDays ?? [], [itineraryDays]);
  const slotLabels = useMemo(() => getItinerarySlotLabels(days), [days]);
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
    !confirmConflict && highDetails.every(({ copy, slotLabel }) => copy && slotLabel);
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
    setReviewReloadFailed(false);
  }, [tripId, itineraryVersion]);

  const activeDayPlan = useMemo(
    () => days.find((d) => d.day_number === activeDayNumber) || days[0],
    [days, activeDayNumber]
  );

  const resolvedDayNumber = activeDayPlan?.day_number ?? 1;
  const selectedSlotId = activeDayPlan?.slots.some((slot) => slot.slot_id === focusedSlotId)
    ? focusedSlotId
    : null;

  const scrollToSelectedSlot = useCallback(() => {
    const target = pendingSlotJump.current;
    if (!target || target.waitForSaveDismiss || target.itinerary !== itinerary || target.day !== resolvedDayNumber ||
      target.slotId !== selectedSlotId) return;
    const scroll = timelineScroll.current;
    const content = scroll?.getInnerViewRef();
    if (!scroll || !content) return;
    selectedTimelineSlot.current?.measureLayout(content, (_x, y) => {
      if (pendingSlotJump.current !== target || timelineScroll.current !== scroll) return;
      pendingSlotJump.current = null;
      scroll.scrollTo({ y: Math.max(0, y - tokens.spacing.sm), animated: true });
    }, () => {
      // If the new day's row has not laid out, its onLayout retries the jump.
    });
  }, [itinerary, resolvedDayNumber, selectedSlotId]);

  const handleSaveDismiss = () => {
    const target = pendingSlotJump.current;
    if (!target?.waitForSaveDismiss) return;
    target.waitForSaveDismiss = false;
    scrollToSelectedSlot();
  };

  useLayoutEffect(() => {
    if (pendingSlotJump.current && pendingSlotJump.current.itinerary !== itinerary) {
      pendingSlotJump.current = null;
    }
    scrollToSelectedSlot();
  }, [scrollToSelectedSlot, itinerary]);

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
    pendingSlotJump.current = null;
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
    if (selectedScenario || !tripId || (!tripApi.getTripAlerts && !tripApi.getTripSummary)) {
      statusTripRef.current = null;
      setTripStatusState("idle");
      return;
    }
    // Same trip (e.g. a stop marked done or a save): refresh in place so the weather/alert banners
    // do not blank out; only a different trip resets them and shows the loading row.
    const sameTrip = statusTripRef.current === tripId;
    statusTripRef.current = tripId;
    if (!sameTrip) {
      setTripStatusState("loading");
      setTripAlerts(null);
      setTripSummary(null);
    }
    setTripStatusError(null);
    const alertRequest = tripApi.getTripAlerts ? tripApi.getTripAlerts(tripId, "open") : Promise.resolve(null);
    const summaryRequest = tripApi.getTripSummary ? tripApi.getTripSummary(tripId) : Promise.resolve(null);
    let cancelled = false;
    void Promise.allSettled([alertRequest, summaryRequest]).then(([alerts, summary]) => {
      if (cancelled) return;
      if (alerts.status === "fulfilled" && alerts.value) setTripAlerts(alerts.value);
      if (summary.status === "fulfilled" && summary.value) setTripSummary(summary.value);
      setTripStatusState("ready");
    });
    return () => { cancelled = true; };
  }, [destinationId, selectedScenario, tripApi, tripId, itineraryDays]);

  useEffect(() => {
    setPoiCatalogById({});
    if (!tripApi.getDestinationPois) {
      return;
    }

    let cancelled = false;

    void (async () => {
      try {
        const catalog = await fetchPoiCatalog(tripApi, destinationId);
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
    setRestrictedAreas([]);
    if (!tripApi.getDestinationRestrictions) {
      return;
    }

    let cancelled = false;

    void (async () => {
      try {
        const catalog = await tripApi.getDestinationRestrictions!(destinationId);
        if (cancelled || !catalog?.items) return;
        setRestrictedAreas(
          catalog.items.map((item) => ({
            areaId: item.area_id,
            name: item.name,
            warningLevel: item.warning_level ?? null,
            warningDescription: item.warning_description ?? null,
            geometryType: item.geometry_type,
            center: item.center ? { lat: item.center.lat, lon: item.center.lon } : null,
            radiusMeters: item.radius_meters ?? null,
            polygon: item.polygon ? item.polygon.map((pt) => ({ lat: pt.lat, lon: pt.lon })) : null,
            effectiveUntil: item.effective_until ?? null
          }))
        );
      } catch {
        // Non-fatal: map still renders stops and validator violations without zone overlays
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [destinationId, tripApi]);

  useEffect(() => {
    setRoutePathsByKey({});
    if (!itineraryDays || !tripApi.getDestinationRoutePaths) {
      return;
    }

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
  }, [destinationId, itineraryDays, tripApi]);

  const activeDate = activeDayPlan?.date ?? null;
  const embeddedDayWeather = activeDayPlan?.weather ?? (activeDate ? itinerary?.daily_weather?.[activeDate] : null);
  const weatherStatus = activeDate ? itinerary?.weather_status?.[activeDate] : null;

  useEffect(() => {
    if (
      !activeDate ||
      embeddedDayWeather ||
      !tripApi.getDestinationWeather ||
      weatherStatus === "unavailable"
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
    weatherStatus,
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

  // The place sheet stays open while its stop is edited. If the edit replaced or removed that
  // stop, show the new place or close the sheet instead of the stale one.
  useEffect(() => {
    const slotId = selectedDetailContext?.slotId;
    if (!slotId || days.length === 0) return;
    const slot = days.flatMap((day) => day.slots).find((candidate) => candidate.slot_id === slotId);
    if (!slot) {
      setSelectedDetailContext(null);
      return;
    }
    if (slot.poi_id === selectedDetailContext.poi.poi_id) return;
    const replacement = resolvePoi(slot.poi_id);
    setSelectedDetailContext(replacement ? { poi: replacement, slotId } : null);
  }, [days, resolvePoi, selectedDetailContext]);

  const availableDays = useMemo(
    () =>
      days.map((d) => {
        const parts = d.date.split("-");
        const shortDate = parts.length === 3 ? `${parts[2]}/${parts[1]}` : d.date;
        return {
          dayNumber: d.day_number,
          dateLabel: en ? `Day ${d.day_number} (${shortDate})` : `Ngày ${d.day_number} (${shortDate})`
        };
      }),
    [days, en]
  );

  const restrictionReviewSlots = useMemo(() => {
    const slotIds = new Set<string>();
    for (const report of tripReviews?.reports ?? []) {
      if (report.reviewer !== "safety_reviewer") continue;
      for (const finding of report.findings) {
        if (
          finding.rule === "active_restriction" ||
          finding.rule === "restricted_area" ||
          finding.rule === "restricted_area_active"
        ) {
          slotIds.add(finding.slot_ref);
        }
      }
    }
    return slotIds;
  }, [tripReviews]);

  const mapViewModel = useMemo(
    () =>
      itinerary
        ? buildMapViewModel(
            itinerary,
            resolvedDayNumber,
            undefined,
            poiCatalogById,
            undefined,
            routePathsByKey,
            restrictedAreas
          )
        : null,
    [itinerary, resolvedDayNumber, poiCatalogById, routePathsByKey, restrictedAreas]
  );

  const destinationNameVi =
    (draft.destination?.destination_id === destinationId ? draft.destination.name_vi : undefined) ||
    (destinationId === "nha-trang" ? "Nha Trang" : "Đà Lạt");

  const dateRangeLabel =
    days.length > 0
      ? shortDateRange(days[0].date, days[days.length - 1].date, language)
      : "";

  const handleRefresh = useCallback(async (fromReviewMismatch = false) => {
    if (!tripId || !tripApi.getTrip) {
      setIsRefreshing(false);
      return;
    }
    setIsRefreshing(true);
    setReviewReloadFailed(false);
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
      if (fromReviewMismatch && (!(err instanceof ApiClientError) ||
        ["unavailable", "server", "conflict"].includes(err.kind))) {
        setReviewReloadFailed(true);
        return;
      }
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

  const saveBlocked = !tripReviews || itinerary?.validation_status === "invalid" ||
    confirming || isRefreshing || confirmConflict || needsItineraryReload || (needsAcknowledgement && !acknowledged);
  const showHighDetails = needsAcknowledgement && !confirmConflict && !needsItineraryReload && highDetails.length > 0;

  const handleConfirmItinerary = useCallback(async () => {
    if (!tripId || !itinerary || itinerary.status !== "draft" || !tripApi.confirmItinerary || saveBlocked) return;
    setConfirming(true);
    setConfirmError(null);
    try {
      const confirmedTrip = acknowledged
        ? await tripApi.confirmItinerary(tripId, itinerary.version, true)
        : await tripApi.confirmItinerary(tripId, itinerary.version);
      const confirmedItinerary = tripResponseToItineraryResponse(confirmedTrip);
      setLoadedTrip(confirmedTrip);
      setTripVersion({ tripId: confirmedTrip.trip_id, version: confirmedTrip.version });
      updateDraft({
        itinerary: confirmedItinerary,
        trip: draft.trip?.trip_id === confirmedTrip.trip_id
          ? { ...draft.trip, version: confirmedTrip.version }
          : draft.trip
      });
      setSaveOpen(false);
    } catch (err) {
      const clientError = asApiClientError(err);
      if (clientError.kind === "conflict" && clientError.message === "High review findings require explicit acknowledgement") {
        setRequiredReview({ tripId, version: itinerary.version });
        retryReviews();
      } else {
        if (clientError.kind === "conflict") setAcknowledgedReview(null);
        setConfirmConflict(clientError.kind === "conflict");
        setConfirmError(clientError.kind === "conflict"
          ? (en ? "Cannot confirm this version yet. Reload the latest itinerary, review it, and save again." : "Chưa thể xác nhận bản đang hiển thị. Hãy tải lại lịch trình mới nhất, kiểm tra rồi bấm lưu lại.")
          : (en ? "Could not save itinerary. Please try again." : "Không thể lưu lịch trình. Hãy thử lại."));
      }
    } finally {
      setConfirming(false);
    }
  }, [tripId, itinerary, tripApi, saveBlocked, confirming, updateDraft, draft.trip, navigation, needsAcknowledgement, acknowledged, activeFooterTab, retryReviews, en]);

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
    pendingSlotJump.current = null;
    setSelectedSlotId(slotId);
  }, []);

  const handleSelectDay = (day: number) => {
    if (day === resolvedDayNumber) return;
    pendingSlotJump.current = null;
    setSelectedSlotId(null);
    setActiveDayNumber(day);
  };

  const jumpToSlot = (slotId: string) => {
    const targetDay = days.find((day) => day.slots.some((slot) => slot.slot_id === slotId));
    if (!targetDay || !itinerary) return;
    // Web restores focus to the modal's trigger on dismissal, which can scroll the timeline again.
    // React Native exposes onDismiss on iOS; Android can scroll while the modal closes.
    const waitForSaveDismiss = saveOpen && (Platform.OS === "web" || Platform.OS === "ios");
    pendingSlotJump.current = { itinerary, day: targetDay.day_number, slotId, waitForSaveDismiss };
    setSaveOpen(false);
    if (targetDay.day_number === resolvedDayNumber && selectedSlotId === slotId) {
      scrollToSelectedSlot();
      return;
    }
    setActiveDayNumber(targetDay.day_number);
    setSelectedSlotId(slotId);
  };

  const handleEditSlot = useCallback((slotId: string) => {
    if (!tripId || selectedScenario) return;
    navigation.navigate("ItineraryEdit", { tripId, slotId, dayNumber: resolvedDayNumber });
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
      setDeleteError(en ? "Could not delete plan. Please try again." : "Không thể xóa kế hoạch. Vui lòng thử lại.");
    } finally {
      setIsDeletingPlan(false);
    }
  }, [tripId, tripApi, isDeletingPlan, draft.trip, draft.itinerary, updateDraft, navigation, en]);

  const handleResolveTripAlert = useCallback(async (alertId: string) => {
    if (!tripId || !tripApi.resolveTripAlert || resolvingAlertId) return;
    setResolvingAlertId(alertId);
    try {
      const resolved = await tripApi.resolveTripAlert(tripId, alertId, { status: "resolved" });
      setTripAlerts((current) => current ? { items: current.items.map((item) => item.trip_alert_id === resolved.trip_alert_id ? resolved : item) } : current);
    } catch (error) {
      setTripStatusError(asApiClientError(error).message || (en ? "Could not update alert." : "Không thể cập nhật cảnh báo."));
    } finally {
      setResolvingAlertId(null);
    }
  }, [en, resolvingAlertId, tripApi, tripId]);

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
      setTripStatusError(asApiClientError(error).kind === "conflict"
        ? (en ? "Itinerary has changed. Reload before updating visited stops." : "Lịch trình đã thay đổi. Hãy tải lại trước khi cập nhật điểm đã đi.")
        : (en ? "Could not update visited stop. Please try again." : "Chưa cập nhật được điểm đã đi. Hãy thử lại."));
    } finally {
      setCompletedUpdatingSlotId(null);
    }
  }, [completedUpdatingSlotId, draft.trip, en, itinerary, tripApi, tripId, tripVersion, updateDraft]);

  const canEditTitle = Boolean(tripId && !selectedScenario);
  const draftTrip = draft.trip;
  const planTitle = canEditTitle
    ? loadedTrip?.title ||
      (draftTrip && draftTrip.trip_id === tripId ? draftTrip.title : undefined) ||
      (en ? `${destinationNameVi} trip` : `Chuyến đi ${destinationNameVi}`)
    : destinationNameVi;

  const cancelTitleEdit = () => {
    setIsEditingTitle(false);
    setTitleEditError(null);
  };

  const handleSaveTitle = useCallback(async () => {
    if (!tripId || isSavingTitle) return;
    const trimmed = editingTitle.trim();
    if (!trimmed) {
      setTitleEditError(en ? "Plan title cannot be empty." : "Tên kế hoạch không được để trống.");
      return;
    }
    if (!tripApi.updateTripTitle) {
      setTitleEditError(en ? "Renaming is not available right now." : "Chức năng đổi tên hiện chưa sẵn sàng.");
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
        setTitleEditError(en ? "This plan was updated elsewhere. Reload and try renaming again." : "Kế hoạch vừa thay đổi. Hãy tải lại rồi thử đổi tên lại.");
      } else if (clientError.kind === "validation_error") {
        setTitleEditError(en ? "Invalid plan title (1–255 characters)." : "Tên kế hoạch không hợp lệ (1-255 ký tự).");
      } else if (clientError.kind === "unauthorized") {
        setTitleEditError(en ? "Your session has expired. Please sign in again." : "Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại.");
      } else {
        setTitleEditError(en ? "Could not save plan title. Please try again." : "Chưa lưu được tên kế hoạch. Hãy thử lại.");
      }
    } finally {
      setIsSavingTitle(false);
    }
  }, [
    draftTrip,
    editingTitle,
    en,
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
        {/* The header and back action work immediately; only the itinerary body waits for data. */}
        <View style={styles.skeletonWrap}>
          <ScreenHeader backLabel={en ? "Back to plans" : "Về danh sách kế hoạch"} onBack={() => navigation.navigate("PlansList")} title={en ? "Itinerary" : "Lịch trình"} />
          <SkeletonGroup label={en ? "Loading and optimizing AI itinerary..." : "Đang tải và tối ưu lịch trình AI..."}>
            <SkeletonBlock height={26} width="65%" />
            <SkeletonBlock height={14} width="40%" />
            <View style={styles.skeletonChips}>
              {[0, 1, 2].map((index) => <SkeletonBlock height={40} key={index} radius={999} width={88} />)}
            </View>
            <SkeletonRowCard tile={56} />
            <SkeletonRowCard tile={56} />
            <SkeletonRowCard tile={56} />
          </SkeletonGroup>
        </View>
      </SafeAreaView>
    );
  }

  const backToPlans = () => navigation.navigate("PlansList");
  const returnToChat = route.params?.returnToChat && navigation.canGoBack?.();
  const backLabel = returnToChat ? (en ? "Back" : "Quay lại") : (en ? "Back to plans" : "Về danh sách kế hoạch");
  const handleBack = returnToChat ? () => navigation.goBack() : backToPlans;
  /** Rebuild the in-memory draft from the saved trip so profile/planner screens act on this trip. */
  const hydrateDraftFromLoadedTrip = () => {
    if (!loadedTrip) return;
    const matchingPlan = draft.itinerary?.trip_id === loadedTrip.trip_id &&
      draft.itinerary.version === loadedTrip.version ? draft.itinerary : null;
    if (draft.trip?.trip_id === loadedTrip.trip_id && draft.trip.version > loadedTrip.version) return;
    updateDraft({
      ...(draft.trip?.trip_id !== loadedTrip.trip_id ? {
        additionalAnswer: "", clarificationAnswers: {}, selectedSuggestionIds: [],
        planningMemorySelection: null, submittedRequest: null, tripSuggestions: null
      } : {}),
      itinerary: matchingPlan?.planning_profile ? matchingPlan : tripResponseToItineraryResponse(loadedTrip) ?? matchingPlan,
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
  const errorCopy: Partial<Record<TestState, { title: string; message: string; action: string }>> = en
    ? {
        error_unauthorized: { title: "Sign in again", message: "Your session has expired. Sign in again to view your itinerary.", action: "Retry" },
        error_conflict: { title: "Itinerary updated", message: "This itinerary was updated elsewhere. Reload the latest version.", action: "Reload latest" },
        error_unavailable: { title: "Could not load itinerary", message: "Service is temporarily unavailable. Your itinerary is still saved.", action: "Retry" },
        error_validation: { title: "Invalid trip data", message: "Trip details are incomplete to display an itinerary.", action: "Retry" }
      }
    : {
        error_unauthorized: { title: "Cần đăng nhập lại", message: "Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại để xem lịch trình.", action: "Thử lại" },
        error_conflict: { title: "Lịch trình vừa thay đổi", message: "Lịch trình đã được cập nhật ở nơi khác. Hãy tải bản mới nhất.", action: "Tải bản mới nhất" },
        error_unavailable: { title: "Chưa tải được lịch trình", message: "Dịch vụ tạm thời không khả dụng. Lịch trình của bạn vẫn được giữ nguyên.", action: "Thử lại" },
        error_validation: { title: "Dữ liệu chuyến đi chưa hợp lệ", message: "Thông tin chuyến đi chưa đủ để hiển thị lịch trình.", action: "Thử lại" }
      };
  const stateError = errorCopy[testState];
  if (stateError) {
    return (
      <SafeAreaView edges={["top", "bottom"]} style={[styles.root, styles.statePad]}>
        <ScreenHeader backLabel={backLabel} onBack={handleBack} title={en ? "Itinerary" : "Lịch trình"} />
        <RetryState actionLabel={stateError.action} message={stateError.message} onRetry={handleRetryFromError} title={stateError.title} />
      </SafeAreaView>
    );
  }

  if (testState === "empty" || !itinerary || days.length === 0) {
    const resumeTrip = loadedTrip ?? null;
    const resumePlanning = () => {
      hydrateDraftFromLoadedTrip();
      if (tripId) navigation.navigate("TripProfileSummary");
    };
    const destinationName = resumeTrip?.destination_id === "nha-trang" ? "Nha Trang" : resumeTrip?.destination_id === "da-lat" ? "Đà Lạt" : null;
    return (
      <SafeAreaView edges={["top", "bottom"]} style={[styles.root, styles.statePad]}>
        <ScreenHeader backLabel={backLabel} onBack={handleBack} subtitle={destinationName ?? undefined} title={resumeTrip?.title ?? (en ? "Draft plan" : "Kế hoạch nháp")} />
        <View style={styles.emptyWrapper} testID="itinerary-continue-planning">
          <EmptyState
            Icon={FilePen}
            actionLabel={tripId ? (en ? "Continue planning" : "Tiếp tục lập lịch trình") : (en ? "Back to plans" : "Về danh sách kế hoạch")}
            message={en ? "This trip only has basic details so far. Continue so AI can generate a full itinerary." : "Chuyến đi này mới có thông tin cơ bản. Tiếp tục để AI tạo lịch trình chi tiết."}
            onRetry={tripId ? resumePlanning : backToPlans}
            title={en ? "Continue planning" : "Tiếp tục lập kế hoạch"}
            tone="primary"
          />
          {tripId ? <AppButton fullWidth={false} icon={UserPen} label={en ? "Edit trip profile" : "Sửa hồ sơ chuyến đi"} onPress={openProfileEditor} variant="outline" /> : null}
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
  const blockedByRestriction = itinerary.validation_status === "invalid" &&
    violations.some((v) => v.rule === "restricted_area_active" && v.severity === "error");
  const waitingForRestrictionFix = blockedByRestriction && (!tripReviews || tripReviews.review_round === 0);
  const validationBanner = <ViolationBanner
    onSelectSlot={jumpToSlot} plannerRoundsExhausted={itinerary.planner_rounds >= 4}
    plannerRoundsUsed={itinerary.planner_rounds} slotLabels={slotLabels}
    validationStatus={itinerary.validation_status} violations={violations}
  />;
  const restrictionReviewStatus = <StatusRow
    label={en ? "Replace restricted-area stops before the review panel checks the itinerary." : "Cần đổi điểm dừng trước khi hội đồng kiểm tra lịch trình."} variant="danger"
  />;

  const isWeatherAvailable = Boolean(
    activeDayPlan && itinerary.weather_status?.[activeDayPlan.date] === "available"
  );

  const weatherDayInfo = {
    status: (isWeatherAvailable ? "ok" : "unavailable") as "ok" | "unavailable",
    temp_c: null,
    condition_vi: isWeatherAvailable
      ? (en ? "Weather forecast available" : "Dự báo thời tiết khả dụng")
      : (en ? "No weather forecast" : "Không có dự báo thời tiết"),
    humidity_pct: null,
    precipitation_mm_3h: null,
    source: "Open-Meteo",
    verified_at: null,
    error_detail: isWeatherAvailable ? null : (en ? "No response from Open-Meteo" : "Không nhận được phản hồi từ Open-Meteo"),
    next_action_vi: isWeatherAvailable
      ? null
      : (en ? "Next step: Retry loading forecast or prioritize indoor places" : "Hành động tiếp theo: Thử tải lại dự báo hoặc ưu tiên điểm tham quan trong nhà")
  };

  const routingNotice = {
    status: (validationSummary.unverified_walking_legs > 0 ? "unavailable" : "ok") as "ok" | "unavailable",
    source: mapViewModel?.attribution.routing || (en ? "Routing service" : "Dịch vụ định tuyến"),
    verified_at: null,
    message_vi: validationSummary.unverified_walking_legs > 0 ? (en ? "Unverified distance/route" : "Khoảng cách/tuyến đường chưa xác minh") : null,
    next_action_vi: validationSummary.unverified_walking_legs > 0
      ? (en ? "Next step: Check actual routes on site or choose taxi/motorbike" : "Hành động tiếp theo: Kiểm tra lộ trình thực tế tại điểm đến hoặc chọn phương tiện taxi/xe máy")
      : null
  };

  const canEdit = Boolean(tripId && !selectedScenario);
  const dayStops = activeDayPlan?.slots ?? [];
  const dayDistanceM = computeDayDistanceMeters(
    dayStops,
    routePathsByKey,
    validationSummary.total_walking_distance_m[resolvedDayNumber],
    validationSummary.unverified_walking_legs
  );
  const routeSummary = en
    ? `${dayStops.length} ${dayStops.length === 1 ? "stop" : "stops"}${dayDistanceM === null ? "" : ` · ${formatKm(dayDistanceM, language)}`}`
    : `${dayStops.length} điểm${dayDistanceM === null ? "" : ` · ${formatKm(dayDistanceM, language)}`}`;
  const weatherTemp = resolvedDayWeather?.status === "available" ? resolvedDayWeather.temp_max_c ?? resolvedDayWeather.temp_min_c ?? null : null;
  const weatherBadge = weatherTemp !== null && weatherTemp !== undefined ? `${Math.round(weatherTemp)}°C · ${resolvedDayWeather?.source ?? "Open-Meteo"}` : (en ? "No forecast" : "Chưa có dự báo");
  const costBadge = validationSummary.has_incomplete_budget || !validationSummary.total_cost_vnd
    ? (en ? "Cost: incomplete data" : "Chi phí: chưa đủ dữ liệu")
    : `${en ? "Cost" : "Chi phí"} ${validationSummary.total_cost_vnd.toLocaleString(en ? "en-US" : "vi-VN")} ₫`;
  const mapStops: TripMapStop[] = dayStops.map((slot) => ({
    slotId: slot.slot_id,
    title: resolvePoi(slot.poi_id)?.name_vi || slot.poi_name || (en ? "Unnamed stop" : "Điểm chưa có tên"),
    startTime: slot.start_time.slice(0, 5),
    endTime: slot.end_time.slice(0, 5),
    completed: completedSlotIds.includes(slot.slot_id)
  }));
  const isDraft = itinerary.status === "draft" && !selectedScenario;
  const showWeatherBanner = weatherDayInfo.status === "unavailable" || routingNotice.status === "unavailable";

  const titleNode = isEditingTitle ? (
    <View style={styles.titleEditRow}>
      <TextInput
        accessibilityLabel={en ? "Plan title" : "Tên kế hoạch"}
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
      <Pressable accessibilityLabel={en ? "Cancel rename" : "Hủy đổi tên"} accessibilityRole="button" disabled={isSavingTitle} onPress={cancelTitleEdit} style={styles.titleIconButton} testID="itinerary-title-cancel-btn">
        <X color={tokens.color.muted} size={16} strokeWidth={2.2} />
      </Pressable>
      <Pressable accessibilityLabel={en ? "Save plan title" : "Lưu tên kế hoạch"} accessibilityRole="button" disabled={isSavingTitle} onPress={() => void handleSaveTitle()} style={[styles.titleIconButton, styles.titleSaveButton]} testID="itinerary-title-save-btn">
        {isSavingTitle ? <ActivityIndicator color={tokens.color.white} size="small" /> : <Check color={tokens.color.white} size={16} strokeWidth={2.2} />}
      </Pressable>
    </View>
  ) : canEditTitle ? (
    <Pressable
      accessibilityHint={en ? "Tap to rename plan" : "Nhấn để đổi tên kế hoạch"}
      accessibilityLabel={en ? "Rename plan" : "Đổi tên kế hoạch"}
      accessibilityRole="button"
      onPress={() => {
        setIsEditingTitle(true);
        setEditingTitle(planTitle);
        setTitleEditError(null);
      }}
      hitSlop={6}
      style={styles.titlePress}
      testID="itinerary-title-edit-btn"
    >
      <View style={styles.titleRowInline}>
        <Text numberOfLines={1} style={styles.destinationTitle}>{planTitle}</Text>
        <MaterialIcons color={tokens.color.slateMuted} name="edit" size={17} />
      </View>
    </Pressable>
  ) : (
    <Text numberOfLines={1} style={styles.destinationTitle}>{destinationNameVi}</Text>
  );

  const firstOpenSlotId = !isDraft
    ? dayStops.find((slot) => !completedSlotIds.includes(slot.slot_id))?.slot_id ?? null
    : null;

  return (
    <>
    <SafeAreaView edges={["top", "bottom"]} style={styles.root} testID="itinerary-result-screen">
      <View style={styles.body}>
        <ScrollView
          ref={timelineScroll}
          contentContainerStyle={[styles.scrollContent, isDraft && styles.scrollContentWithDock]}
          refreshControl={<RefreshControl onRefresh={() => void handleRefresh()} refreshing={isRefreshing} />}
          style={styles.scrollBody}
        >
          {/* `.iti-head`: back · date range + title · forum assistant */}
          <View style={styles.topNav}>
            <Pressable accessibilityLabel={backLabel} accessibilityRole="button" hitSlop={8} onPress={handleBack} style={styles.iconButton} testID="itinerary-back-to-plans">
              <MaterialIcons color={tokens.color.inkSoft} name="arrow-back-ios-new" size={18} />
            </Pressable>
            <View style={styles.navTitles}>
              {dateRangeLabel ? <MonoLabel style={styles.dateSubtitle}>{dateRangeLabel}</MonoLabel> : null}
              {titleNode}
              {isEditingTitle && titleEditError ? <Text style={styles.titleEditError}>{titleEditError}</Text> : null}
            </View>
            {canEdit ? (
              <Pressable accessibilityLabel={en ? "Open trip assistant" : "Mở trợ lý chuyến đi"} accessibilityRole="button" onPress={() => navigation.navigate("TripCompanion", { tripId: tripId!, destinationId })} style={styles.iconButton} testID="trip-assistant-entry">
                <MaterialIcons color={tokens.color.inkSoft} name="forum" size={22} />
              </Pressable>
            ) : null}
          </View>

          {/* ITI-01 draft info banner right below header, above day tabs */}
          {isDraft ? (
            <Pressable accessibilityRole="button" onPress={() => setSaveOpen(true)} style={styles.draftCard} testID="draft-info-banner">
              <View style={styles.draftIcon}><MaterialIcons color={tokens.color.roamBlue} name="edit-note" size={22} /></View>
              <View style={styles.draftCopy}>
                <Text style={styles.draftTitle}>{en ? "Draft · unsaved" : "Kế hoạch nháp · chưa lưu"}</Text>
                <Text style={styles.draftText}>{blockedByRestriction
                  ? (en ? "Replace stops in restricted areas before saving." : "Đổi các điểm dừng trong vùng hạn chế trước khi lưu.")
                  : (en ? "Review notes from 3 reviewers before saving your itinerary." : "Xem lưu ý của 3 người kiểm tra rồi lưu lịch trình.")}</Text>
              </View>
            </Pressable>
          ) : null}

          {/* Horizontal quick-action chips row (`.act-row`) at the top for both draft and saved itineraries */}
          {canEdit ? (
            <ScrollView
              contentContainerStyle={styles.actRow}
              horizontal
              showsHorizontalScrollIndicator={false}
              style={styles.actRowScroll}
              testID="itinerary-quick-actions"
            >
              <Pressable accessibilityLabel={en ? "Assistant" : "Trợ lý"} accessibilityRole="button" onPress={() => navigation.navigate("TripCompanion", { tripId: tripId!, destinationId })} style={[styles.actChip, styles.actChipSoft]}>
                <MaterialIcons color={tokens.color.roamBlue} name="smart-toy" size={16} />
                <Text style={[styles.actChipText, styles.actChipTextSoft]}>{en ? "Assistant" : "Trợ lý"}</Text>
              </Pressable>
              <Pressable accessibilityLabel={en ? "Mock booking" : "Đặt chỗ"} accessibilityRole="button" onPress={() => navigation.navigate("Booking", { tripId: tripId! })} style={styles.actChip}>
                <MaterialIcons color={tokens.color.inkSoft} name="hotel" size={16} />
                <Text style={styles.actChipText}>{en ? "Booking" : "Đặt chỗ"}</Text>
              </Pressable>
              <Pressable accessibilityLabel={en ? "Report incident" : "Báo sự cố"} accessibilityRole="button" onPress={() => navigation.navigate("IncidentReport", { tripId, destinationId })} style={styles.actChip}>
                <MaterialIcons color={tokens.color.inkSoft} name="report" size={16} />
                <Text style={styles.actChipText}>{en ? "Incident" : "Báo sự cố"}</Text>
              </Pressable>
              <Pressable accessibilityLabel={en ? "Activity trace" : "Tiến trình"} accessibilityRole="button" onPress={() => navigation.navigate("TraceSummary", { tripId, destinationId })} style={styles.actChip}>
                <MaterialIcons color={tokens.color.inkSoft} name="timeline" size={16} />
                <Text style={styles.actChipText}>{en ? "Trace" : "Tiến trình"}</Text>
              </Pressable>
              <Pressable accessibilityLabel={en ? "Cited Q&A" : "Hỏi đáp có nguồn"} accessibilityRole="button" onPress={() => navigation.navigate("TripAssistant", { tripId: tripId!, destinationId })} style={styles.actChip}>
                <MaterialIcons color={tokens.color.inkSoft} name="menu-book" size={16} />
                <Text style={styles.actChipText}>{en ? "Cited Q&A" : "Hỏi đáp có nguồn"}</Text>
              </Pressable>
              <Pressable accessibilityLabel={en ? "Edit profile" : "Sửa hồ sơ"} accessibilityRole="button" onPress={openProfileEditor} style={styles.actChip} testID="edit-trip-profile-btn">
                <MaterialIcons color={tokens.color.inkSoft} name="manage-accounts" size={16} />
                <Text style={styles.actChipText}>{en ? "Edit profile" : "Sửa hồ sơ"}</Text>
              </Pressable>
              <Pressable accessibilityLabel={en ? "Re-optimize plan" : "Tối ưu lại lịch"} accessibilityRole="button" onPress={() => navigation.navigate("ItineraryEdit", { tripId: tripId!, initialMode: "replan" })} style={styles.actChip} testID="replan-itinerary-entry">
                <MaterialIcons color={tokens.color.inkSoft} name="auto-awesome" size={16} />
                <Text style={styles.actChipText}>{en ? "Re-optimize" : "Tối ưu lại"}</Text>
              </Pressable>
            </ScrollView>
          ) : null}

          {/* Day tabs: rounded blue/white tiles `.dtabs` + map tab */}
          {availableDays.length > 0 ? (
            <View accessibilityRole="tablist" style={styles.dayTabs}>
              {availableDays.map((day) => {
                const active = day.dayNumber === resolvedDayNumber;
                return (
                  <Pressable accessibilityLabel={day.dateLabel} accessibilityRole="tab" accessibilityState={{ selected: active }} key={day.dayNumber} onPress={() => handleSelectDay(day.dayNumber)} style={[styles.dayTab, active && styles.dayTabActive]} testID={`day-tab-${day.dayNumber}`}>
                    <MonoLabel color={active ? tokens.color.white : tokens.color.slateMuted} style={styles.dayTabLabel}>{en ? "Day" : "Ngày"}</MonoLabel>
                    <Text style={[styles.dayTabNumber, active && styles.dayTabNumberActive]}>{String(day.dayNumber).padStart(2, "0")}</Text>
                  </Pressable>
                );
              })}
              {mapViewModel ? (
                <Pressable accessibilityLabel={en ? "View itinerary map" : "Xem bản đồ lịch trình"} accessibilityRole="button" onPress={() => setMapOpen(true)} style={[styles.dayTab, styles.dayTabMap]} testID="open-trip-map">
                  <MaterialIcons color={tokens.color.roamBlue} name="map" size={24} />
                  <MonoLabel color={tokens.color.roamBlueDeep} style={styles.dayTabLabel}>{en ? "Map" : "Bản đồ"}</MonoLabel>
                </Pressable>
              ) : null}
            </View>
          ) : null}

          {activeDayPlan ? (
            <>
              <View style={styles.dayHeaderRow}>
                <View style={styles.dayHeaderCopy}>
                  <MonoLabel>{`${en ? "Day" : "Ngày"} ${String(activeDayPlan.day_number).padStart(2, "0")} · ${destinationNameVi}`}</MonoLabel>
                  <Text accessibilityRole="header" style={styles.dayTitle}>{longDateLabel(activeDayPlan.date, language)}</Text>
                </View>
                {canEdit ? (
                  <Pressable
                    accessibilityLabel={en ? "Edit plan" : "Chỉnh sửa kế hoạch"}
                    accessibilityRole="button"
                    onPress={() => navigation.navigate("ItineraryEdit", { tripId: tripId!, dayNumber: resolvedDayNumber, initialMode: "note" })}
                    style={({ pressed }) => [styles.editButton, pressed && styles.pressed]}
                    testID="edit-plan-header-btn"
                  >
                    <MaterialIcons color={tokens.color.white} name="edit" size={16} />
                    <Text style={styles.editButtonText}>{en ? "Edit" : "Chỉnh sửa"}</Text>
                  </Pressable>
                ) : null}
              </View>
              <View style={styles.dayBadges}>
                <Badge Icon={WeatherDayIcon} label={weatherBadge} style={styles.shadowBadge} tone="white" />
                <Badge Icon={RouteMatIcon} label={routeSummary} style={styles.shadowBadge} tone="white" />
                <Badge Icon={PaymentsIcon} label={costBadge} style={styles.shadowBadge} tone="white" />
              </View>
            </>
          ) : canEdit ? (
            <View style={styles.dayHeaderRow}>
              <Pressable
                accessibilityLabel={en ? "Edit plan" : "Chỉnh sửa kế hoạch"}
                accessibilityRole="button"
                onPress={() => navigation.navigate("ItineraryEdit", { tripId: tripId!, dayNumber: resolvedDayNumber, initialMode: "note" })}
                style={({ pressed }) => [styles.editButton, pressed && styles.pressed]}
                testID="edit-plan-header-btn"
              >
                <MaterialIcons color={tokens.color.white} name="edit" size={16} />
                <Text style={styles.editButtonText}>{en ? "Edit" : "Chỉnh sửa"}</Text>
              </Pressable>
            </View>
          ) : null}
          {blockedByRestriction ? <View style={styles.gapTop}>{validationBanner}</View> : null}
          {waitingForRestrictionFix ? <View style={styles.gapTop}>{restrictionReviewStatus}</View> : null}

          {tripStatusState === "loading" || loadingReviews ? <View style={styles.gapTop}><StatusRow label={en ? "Updating trip status" : "Đang cập nhật trạng thái chuyến đi"} variant="info" /></View> : null}
          {tripStatusError ? <View style={styles.gapTop}><StatusRow label={tripStatusError} /></View> : null}
          {tripSummary && (tripSummary.is_stale || tripSummary.generated_from_version < (tripVersion ?? itinerary.version)) ? <View style={styles.gapTop}><StatusRow label={en ? "Trip summary is out of date" : "Tóm tắt chuyến đi chưa cập nhật"} consequence={en ? "The current itinerary remains the primary source" : "Lịch trình hiện tại vẫn là nguồn chính"} /></View> : null}
          {tripAlerts?.items.map((alert: TripAlert) => <View key={alert.trip_alert_id} style={styles.gapTop}><TripAlertRow alert={alert} onResolve={handleResolveTripAlert} resolving={resolvingAlertId === alert.trip_alert_id} /></View>)}
          {!isDraft && !selectedScenario && needsItineraryReload ? (
            <View style={styles.gapTop}>
              <StatusRow label={en ? "Review results and itinerary versions do not match." : "Kết quả kiểm tra và lịch trình chưa khớp phiên bản."} />
              {reviewReloadFailed ? <StatusRow label={en ? "Could not load the latest itinerary. Please try again." : "Chưa tải được lịch trình mới nhất. Hãy thử lại."} variant="danger" /> : null}
              {tripApi.getTrip ? <AppButton label={en ? "Reload latest itinerary" : "Tải lại lịch trình mới nhất"} loading={isRefreshing}
                onPress={() => void handleRefresh(true)} testID="reload-reviewed-itinerary" variant="outline" /> : null}
            </View>
          ) : null}
          {!isDraft && canLoadReviews && !loadingReviews && !ownReviews && !needsItineraryReload ? (
            <AppButton label={en ? "Reload review results" : "Tải lại kết quả kiểm tra"} onPress={retryReviews} variant="outline" />
          ) : null}
          {!isDraft && tripReviews && !waitingForRestrictionFix ? <View style={styles.gapTop}><ReviewSummary details={reviewDetails} onSelectSlot={jumpToSlot} reviews={tripReviews} /></View> : null}
          {showWeatherBanner ? <View style={styles.gapTop}><WeatherAndToolBanner dayWeather={resolvedDayWeather} destinationName={destinationNameVi} routingNotice={routingNotice} weather={weatherDayInfo} /></View> : null}

          {/* `.tl` timeline: time header, stop card, transit line */}
          <View style={styles.timeline}>
            <View style={styles.timelineDash} />
            {dayStops.map((slot, index) => {
              const poi = resolvePoi(slot.poi_id);
              const isSlotSelected = selectedSlotId === slot.slot_id;
              const isCompleted = completedSlotIds.includes(slot.slot_id);
              const prevSlot = index > 0 ? dayStops[index - 1] : null;
              const rawOverride = prevSlot ? routePathsByKey[`${prevSlot.poi_id}->${slot.poi_id}`] : undefined;
              const hydratedLeg = rawOverride && !Array.isArray(rawOverride) ? rawOverride : null;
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
                route_status: slot.travel_status === "unverified" || slot.travel_minutes_from_prev == null ? "unverified" : "verified",
                route_source: hydratedLeg?.source ?? null,
                route_verified_at: hydratedLeg?.calculatedAt ?? null,
                cost_vnd: slot.cost_vnd ?? null,
                cost_source: slot.cost_source ?? null,
                price_status: slot.price_status === "unverified" || slot.cost_vnd == null ? "unverified" : "verified",
                is_outdoor: slot.is_outdoor ?? true,
                opening_hours: slot.opening_hours ?? null,
                opening_hours_status: slot.opening_hours_status === "unverified" || slot.opening_hours == null ? "unverified" : "verified",
                note: slot.note ?? null
              };
              const titleVi = poi?.name_vi || slot.poi_name || slot.poi_id;
              const isCurrentSlot = !isDraft && !isCompleted && firstOpenSlotId === slot.slot_id;
              return (
                <View key={slot.slot_id}>
                  {index > 0 ? <TransitPill hydratedDistanceMeters={hydratedLeg?.distanceMeters ?? null} hydratedDurationMinutes={hydratedLeg?.durationMinutes ?? null} slot={slotContract} /> : null}
                  <View style={styles.tlh}>
                    <View style={[styles.tlDot, isCompleted && styles.tlDotOn, isCurrentSlot && styles.tlDotNow]} />
                    <MonoLabel color={isCurrentSlot ? tokens.color.roamBlue : isCompleted ? tokens.color.slateMuted : tokens.color.inkSoft}>
                      {slotContract.start_time}
                    </MonoLabel>
                    {isCurrentSlot ? (
                      <MonoLabel color={tokens.color.roamBlue}>{en ? "· Now" : "· Bây giờ"}</MonoLabel>
                    ) : null}
                    <View style={styles.tlLine} />
                    {canEdit ? (
                      <Pressable
                        accessibilityLabel={isCompleted ? (en ? `${titleVi} completed` : `${titleVi} đã hoàn tất`) : (en ? `Mark ${titleVi} as visited` : `Đánh dấu đã đi ${titleVi}`)}
                        accessibilityRole="checkbox"
                        accessibilityState={{ checked: isCompleted }}
                        hitSlop={10}
                        onPress={() => void handleToggleCompletedSlot(slot.slot_id, !isCompleted)}
                        style={[styles.tlCheck, isCompleted && styles.tlCheckOn]}
                        testID={`slot-complete-btn-${slot.slot_id}`}
                      >
                        {isCompleted ? <Check color={tokens.color.white} size={14} strokeWidth={2.4} /> : null}
                      </Pressable>
                    ) : null}
                  </View>
                  <View
                    collapsable={!isSlotSelected}
                    onLayout={isSlotSelected ? scrollToSelectedSlot : undefined}
                    ref={isSlotSelected ? selectedTimelineSlot : undefined}
                    testID={isSlotSelected ? "selected-timeline-slot-row" : undefined}
                  >
                    <TimelineSlotCard
                      hasRestrictionFinding={restrictionReviewSlots.has(slot.slot_id)}
                      isCompleted={isCompleted}
                      isCurrent={isCurrentSlot}
                      isSelected={isSlotSelected}
                      onEdit={canEdit ? handleEditSlot : undefined}
                      onMarkVisited={canEdit && isCurrentSlot ? () => void handleToggleCompletedSlot(slot.slot_id, true) : undefined}
                      onNarrate={!selectedScenario && isCurrentSlot ? (detailPoi) => navigation.navigate("NarrationReader", { destinationId, poiId: detailPoi.poi_id, title: detailPoi.name_vi, ...(tripId ? { tripId } : {}) }) : undefined}
                      onOpenDetail={(detailPoi) => setSelectedDetailContext({ poi: detailPoi, slotId: slot.slot_id })}
                      orderNumber={index + 1}
                      poi={poi}
                      slot={slotContract}
                      violations={violations}
                    />
                  </View>
                </View>
              );
            })}
          </View>

          {!isDraft && !blockedByRestriction ? <View style={styles.timelineFooterGap}>{validationBanner}</View> : null}

          {canEdit ? (
            <Pressable accessibilityLabel={en ? "Delete plan" : "Xóa kế hoạch"} accessibilityRole="button" onPress={() => { setDeleteError(null); setIsDeleteModalOpen(true); }} style={styles.deletePlanButton} testID="delete-plan-button">
              <Trash2 color={tokens.color.red} size={16} strokeWidth={1.9} />
              <Text style={styles.deletePlanButtonText}>{en ? "Delete plan" : "Xóa kế hoạch"}</Text>
            </Pressable>
          ) : null}
        </ScrollView>

        {/* ITI-01 docked CTA: "Xem lưu ý & lưu lịch trình" */}
        {isDraft ? (
          <View style={styles.draftDock}>
            <AppButton
              icon={FactCheckIcon}
              label={en ? "Review notes & save itinerary" : "Xem lưu ý & lưu lịch trình"}
              onPress={() => setSaveOpen(true)}
              testID="open-save-itinerary"
            />
          </View>
        ) : null}
      </View>

      {mapViewModel ? (
        <TripMapScreen
          dayNumber={resolvedDayNumber}
          model={mapViewModel}
          onClose={() => setMapOpen(false)}
          onOpenDetail={(slotId) => { setMapOpen(false); handleOpenDetailBySlotId(slotId); }}
          onOptimize={canEdit ? () => { setMapOpen(false); navigation.navigate("ItineraryEdit", { tripId: tripId!, initialMode: "replan" }); } : undefined}
          onSelectSlot={handleSelectSlot}
          selectedSlotId={selectedSlotId}
          stops={mapStops}
          summary={routeSummary}
          visible={mapOpen}
        />
      ) : null}

      {/* ITI-01b Lưu lịch trình · 3 người kiểm tra */}
      <Modal animationType="slide" onDismiss={handleSaveDismiss} onRequestClose={() => setSaveOpen(false)} presentationStyle="fullScreen" visible={saveOpen && isDraft}>
        <SafeAreaView edges={["top", "bottom"]} style={styles.root} testID="save-itinerary-screen">
          <ScrollView contentContainerStyle={styles.scrollContent} style={styles.scrollBody}>
            <View style={styles.topNav}>
              <Pressable accessibilityLabel={en ? "Back to itinerary" : "Quay lại lịch trình"} accessibilityRole="button" onPress={() => setSaveOpen(false)} style={styles.iconButton}>
                <MaterialIcons color={tokens.color.inkSoft} name="arrow-back-ios-new" size={18} />
              </Pressable>
              <View style={styles.navTitles}>
                <MonoLabel style={styles.dateSubtitle}>{en ? "Draft" : "Bản nháp"}</MonoLabel>
                <Text style={styles.destinationTitle}>{en ? "Save itinerary" : "Lưu lịch trình"}</Text>
              </View>
            </View>
            <Text style={styles.saveHeadline}>
              {en ? "3 reviewers\n" : "3 người kiểm tra\n"}
              <Text style={styles.saveHeadlineSub}>{en ? "have checked your itinerary" : "đã đọc lịch trình"}</Text>
            </Text>
            <Text style={styles.saveLead}>{blockedByRestriction
              ? (en ? "This itinerary can only be saved after replacing stops in restricted areas." : "Lịch trình chỉ lưu được sau khi đổi các điểm dừng trong vùng hạn chế.")
              : (en ? "Please review the notes and confirm before saving." : "Hãy đọc các lưu ý và xác nhận trước khi lưu.")}</Text>
            {waitingForRestrictionFix ? restrictionReviewStatus : tripReviews ? <SaveStats dayCount={days.length} language={language} reviews={tripReviews} /> :
              loadingReviews ? <StatusRow label={en ? "Loading itinerary review results" : "Đang tải kết quả kiểm tra lịch trình"} variant="info" /> :
              !needsItineraryReload ? <View>
                <StatusRow label={en ? "Could not load review results for this itinerary." : "Không thể tải kết quả kiểm tra cho lịch trình này."} variant="danger" />
                {canLoadReviews ? <AppButton label={en ? "Reload review results" : "Tải lại kết quả kiểm tra"} onPress={retryReviews}
                  testID="reload-review-before-confirm" variant="outline" /> : null}
              </View> : null}
            <View style={styles.findings}>
              {tripReviews && !waitingForRestrictionFix ? <ReviewSummary details={reviewDetails} highDetailsShownSeparately={showHighDetails} onSelectSlot={jumpToSlot} reviews={tripReviews} /> : null}
              <ViolationBanner defaultExpanded onSelectSlot={jumpToSlot} plannerRoundsExhausted={itinerary.planner_rounds >= 4}
                plannerRoundsUsed={itinerary.planner_rounds} slotLabels={slotLabels} validationStatus={itinerary.validation_status} violations={violations} />
            </View>
            {confirmError ? <Text style={styles.deleteErrorText}>{confirmError}</Text> : null}
            {needsItineraryReload ? (
              <StatusRow label={en ? "Review results and itinerary do not match." : "Kết quả kiểm tra và lịch trình chưa khớp."} consequence={en ? "Reload the latest itinerary to continue" : "Tải lịch trình mới nhất để tiếp tục"} />
            ) : null}
            {needsAcknowledgement && !confirmConflict && !needsItineraryReload ? (
              <View style={styles.findings}>
                {showHighDetails ? <HighReviewDetails details={highDetails} onSelectSlot={jumpToSlot} /> : null}
                {canAcknowledge ? (
                  <Pressable accessibilityRole="checkbox" accessibilityState={{ checked: acknowledged, disabled: confirming || isRefreshing }}
                    disabled={confirming || isRefreshing} onPress={() => setAcknowledgedReview(acknowledged ? null : tripReviews)}
                    style={[styles.ackOption, acknowledged && styles.ackOptionOn]} testID="acknowledge-review-findings">
                    <View style={[styles.ackRadio, acknowledged && styles.ackRadioOn]}>{acknowledged ? <MaterialIcons color={tokens.color.white} name="check" size={16} /> : null}</View>
                    <Text style={styles.ackText}>{en ? "I have read the high-severity alerts and agree to save this itinerary." : "Tôi đã đọc các cảnh báo mức cao và đồng ý lưu lịch trình này."}</Text>
                  </Pressable>
                ) : (
                  tripReviews ? <>
                    <StatusRow label={en ? "Not enough details for high-severity alerts to confirm." : "Chưa có đủ chi tiết các cảnh báo mức cao để xác nhận."} variant="danger" />
                    <AppButton label={en ? "Reload review results" : "Tải lại kết quả kiểm tra"} onPress={retryReviews}
                      testID="reload-review-before-confirm" variant="outline" />
                    <AppButton label={en ? "Re-optimize plan" : "Tối ưu lại lịch"} onPress={() => {
                      if (!tripId) return;
                      setSaveOpen(false);
                      navigation.navigate("ItineraryEdit", { tripId, initialMode: "replan" });
                    }} testID="replan-before-confirm" variant="outline" />
                  </> : null
                )}
              </View>
            ) : null}
            {(confirmConflict || needsItineraryReload) && tripApi.getTrip ? <AppButton label={en ? "Reload latest itinerary" : "Tải lại lịch trình mới nhất"} loading={isRefreshing} onPress={() => void handleRefresh()} style={styles.gapTop} testID="reload-itinerary-before-confirm" variant="outline" /> : null}
          </ScrollView>
          <View style={styles.saveDock}>
            <AppButton
              disabled={saveBlocked}
              icon={BookmarkIcon}
              label={en ? "Save itinerary" : "Lưu lịch trình"}
              loading={confirming}
              onPress={() => void handleConfirmItinerary()}
              testID="confirm-itinerary-button"
            />
            {tripId ? (
              <Pressable
                accessibilityRole="button"
                onPress={() => {
                  setSaveOpen(false);
                  navigation.navigate("ItineraryEdit", { tripId, initialMode: "replan" });
                }}
                style={styles.saveSecondaryBtn}
                testID="replan-from-save-dock"
              >
                <Text style={styles.saveSecondaryBtnText}>{en ? "Re-optimize from feedback" : "Tối ưu lại theo góp ý"}</Text>
              </Pressable>
            ) : null}
          </View>
        </SafeAreaView>
      </Modal>

      {isDeleteModalOpen ? (
        <Modal animationType="none" transparent visible onRequestClose={() => { if (!isDeletingPlan) setIsDeleteModalOpen(false); }}>
          <View style={styles.confirmModalOverlay} testID="delete-plan-confirm-modal">
            <Pressable style={styles.confirmModalBackdrop} onPress={() => { if (!isDeletingPlan) setIsDeleteModalOpen(false); }} />
            <View style={styles.confirmModalCard}>
              <Text style={styles.confirmModalTitle}>{en ? "Delete this plan?" : "Xóa kế hoạch này?"}</Text>
              <Text style={styles.confirmModalMessage}>{en ? "This plan will be removed from your list and cannot be recovered." : "Kế hoạch sẽ bị xóa khỏi danh sách của bạn và không thể khôi phục."}</Text>
              {deleteError ? <View accessibilityRole="alert" style={styles.deleteErrorBanner}><Text style={styles.deleteErrorText}>{deleteError}</Text></View> : null}
              <View style={styles.confirmModalActions}>
                <Pressable accessibilityLabel={en ? "Cancel deleting plan" : "Hủy xóa kế hoạch"} accessibilityRole="button" disabled={isDeletingPlan} onPress={() => setIsDeleteModalOpen(false)} style={styles.confirmCancelBtn} testID="delete-plan-cancel-btn">
                  <Text style={styles.confirmCancelBtnText}>{en ? "Cancel" : "Hủy"}</Text>
                </Pressable>
                <Pressable accessibilityLabel={en ? "Confirm deleting plan" : "Xác nhận xóa kế hoạch"} accessibilityRole="button" disabled={isDeletingPlan} onPress={() => void handleConfirmDeletePlan()} style={[styles.confirmDeleteBtn, isDeletingPlan && styles.confirmDeleteBtnDisabled]} testID="delete-plan-confirm-btn">
                  <Text style={styles.confirmDeleteBtnText}>{isDeletingPlan ? (en ? "Deleting..." : "Đang xóa...") : (en ? "Confirm delete" : "Xác nhận xóa")}</Text>
                </Pressable>
              </View>
            </View>
          </View>
        </Modal>
      ) : null}
      <BottomNavigator activeTab={activeFooterTab} onSelect={(tab) => navigateFooterTab(navigation, tab, activeFooterTab)} />
    </SafeAreaView>
      <PoiDetailSheet
        onCheckNearbyRestrictions={
          tripApi.getDestinationRestrictions
            ? async (poi, radiusM) => {
                const res = await tripApi.getDestinationRestrictions!(destinationId, {
                  poiId: poi.poi_id,
                  radiusM
                });
                return res.items ?? [];
              }
            : undefined
        }
        onClose={() => setSelectedDetailContext(null)}
        onLocateOnMap={(poi) => {
          handleLocateOnMapFromSheet(poi);
          // The map opens above the sheet, so closing it returns to this place. Without a map,
          // the place is located on the timeline, which the sheet would hide.
          if (mapViewModel) setMapOpen(true);
          else setSelectedDetailContext(null);
        }}
        onNarrate={selectedScenario ? undefined : (poi) => {
          navigation.navigate("NarrationReader", { destinationId, poiId: poi.poi_id, title: poi.name_vi, ...(tripId ? { tripId } : {}) });
        }}
        onAsk={selectedScenario ? undefined : (poi) => {
          navigation.navigate("NarrationChat", { destinationId, poiId: poi.poi_id, ...(tripId ? { tripId } : {}) });
        }}
        onEdit={canEdit && selectedDetailContext?.slotId ? () => {
          const targetSlotId = selectedDetailContext.slotId;
          if (targetSlotId) handleEditSlot(targetSlotId);
        } : undefined}
        onOpenGuide={selectedScenario ? undefined : (poi) => {
          navigation.navigate("GuideDetail", { destinationId, docId: poi.poi_id });
        }}
        captureHardwareBack={screenFocused}
        poi={selectedDetailContext ? (poiCatalogById[selectedDetailContext.poi.poi_id] ?? selectedDetailContext.poi) : null}
        visible={selectedDetailContext !== null}
      />
    </>
  );
}

/** Stat grid of ITI-01b: worst finding per reviewer plus trip length; unknown stays explicit. */
function SaveStats({ reviews, dayCount, language }: { reviews: TripReviews; dayCount: number; language: UiLanguage }) {
  const en = language === "en";
  const inspect = (key: TripReviews["reports"][number]["reviewer"]): { text: string; color: string; bg: string; iconColor: string } => {
    const report = reviews?.reports.find((item) => item.reviewer === key);
    if (!report || reviews?.missing_reviewers.includes(key)) {
      return { text: en ? "No result yet" : "Chưa nhận được kết quả", color: tokens.color.slateMuted, bg: tokens.color.mist, iconColor: tokens.color.slateMuted };
    }
    const findings = report.findings;
    const high = findings.filter((item) => item.severity === "high").length;
    const medium = findings.filter((item) => item.severity === "medium").length;
    if (high) {
      return { text: en ? `${high} high` : `${high} mức cao`, color: tokens.color.alertRed, bg: tokens.color.alertWash, iconColor: tokens.color.alertRed };
    }
    if (medium) {
      return { text: en ? `${medium} medium` : `${medium} vừa`, color: tokens.color.cautionAmber, bg: tokens.color.cautionWash, iconColor: tokens.color.cautionAmber };
    }
    if (findings.length) {
      return { text: en ? `${findings.length} low` : `${findings.length} thấp`, color: tokens.color.cautionAmber, bg: tokens.color.cautionWash, iconColor: tokens.color.cautionAmber };
    }
    if (report.verdict === "approve") {
      return { text: en ? "Passed" : "Đạt", color: tokens.color.verifiedGreen, bg: tokens.color.verifiedWash, iconColor: tokens.color.verifiedGreen };
    }
    return { text: en ? "Needs adjustment" : "Cần điều chỉnh", color: tokens.color.cautionAmber, bg: tokens.color.cautionWash, iconColor: tokens.color.cautionAmber };
  };
  const safety = inspect("safety_reviewer");
  const local = inspect("local_expert");
  const budget = inspect("budget_checker");
  return (
    <View style={styles.statGrid}>
      <StatCell bg={safety.bg} iconColor={safety.iconColor} iconName="health-and-safety" label={en ? "Safety" : "An toàn"} value={safety.text} valueColor={safety.color} />
      <StatCell bg={local.bg} iconColor={local.iconColor} iconName="storefront" label={en ? "Local" : "Địa phương"} value={local.text} valueColor={local.color} />
      <StatCell bg={budget.bg} iconColor={budget.iconColor} iconName="savings" label={en ? "Budget" : "Ngân sách"} value={budget.text} valueColor={budget.color} />
      <StatCell bg={tokens.color.roamBlueWash} iconColor={tokens.color.roamBlue} iconName="calendar-month" label={en ? "Duration" : "Tổng thời gian"} value={en ? `${dayCount} ${dayCount === 1 ? "day" : "days"}` : `${dayCount} ngày`} valueColor={tokens.color.ink} />
    </View>
  );
}

function StatCell({
  iconName,
  bg,
  iconColor,
  label,
  value,
  valueColor
}: {
  iconName: ComponentProps<typeof MaterialIcons>["name"];
  bg: string;
  iconColor: string;
  label: string;
  value: string;
  valueColor: string;
}) {
  return (
    <View style={styles.statCell}>
      <View style={styles.statHead}>
        <View style={[styles.statIcon, { backgroundColor: bg }]}>
          <MaterialIcons color={iconColor} name={iconName} size={18} />
        </View>
        <Text style={styles.statLabel}>{label}</Text>
      </View>
      <Text style={[styles.statValue, { color: valueColor }]}>{value}</Text>
    </View>
  );
}

function computeDayDistanceMeters(
  dayStops: NonNullable<ItineraryResponse["itinerary"]>["days"][number]["slots"],
  routePathsByKey: RoutePathsOverride,
  walkingDistanceM: number | undefined,
  unverifiedWalkingLegs: number
): number | null {
  if (dayStops.length <= 1) return null;

  let slotTotal = 0;
  let allLegsVerified = true;
  for (let index = 1; index < dayStops.length; index += 1) {
    const prevSlot = dayStops[index - 1];
    const slot = dayStops[index];
    const rawOverride = routePathsByKey[`${prevSlot.poi_id}->${slot.poi_id}`];
    const hydratedDistance =
      rawOverride && !Array.isArray(rawOverride) && typeof rawOverride.distanceMeters === "number"
        ? rawOverride.distanceMeters
        : null;
    const slotDistance =
      slot.travel_status !== "unverified" && typeof slot.travel_distance_m_from_prev === "number"
        ? slot.travel_distance_m_from_prev
        : slot.travel_status !== "unverified" && typeof slot.walking_distance_m_from_prev === "number"
          ? slot.walking_distance_m_from_prev
          : hydratedDistance;

    if (slotDistance === null || !Number.isFinite(slotDistance) || slotDistance < 0) {
      allLegsVerified = false;
      break;
    }
    slotTotal += slotDistance;
  }

  if (allLegsVerified && slotTotal > 0) {
    return Math.round(slotTotal);
  }
  if (unverifiedWalkingLegs === 0 && typeof walkingDistanceM === "number" && walkingDistanceM > 0) {
    return Math.round(walkingDistanceM);
  }
  return null;
}

function formatKm(meters: number, language: UiLanguage = "vi"): string {
  const km = (Math.round(meters / 100) / 10).toString();
  return meters >= 1000 ? `${language === "en" ? km : km.replace(".", ",")} km` : `${meters} m`;
}

const EN_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** `12 Thg 12 — 14 Thg 12` / `12 Dec — 14 Dec` */
function shortDateRange(start: string, end: string, language: UiLanguage = "vi"): string {
  const fmt = (iso: string) => {
    const [, m, d] = iso.split("-");
    if (!m || !d) return iso;
    return language === "en" ? `${Number(d)} ${EN_MONTHS[Number(m) - 1] ?? m}` : `${Number(d)} Thg ${Number(m)}`;
  };
  return start === end ? fmt(start) : `${fmt(start)} — ${fmt(end)}`;
}

const WEEKDAYS_VI = ["Chủ nhật", "Thứ hai", "Thứ ba", "Thứ tư", "Thứ năm", "Thứ sáu", "Thứ bảy"];
const WEEKDAYS_EN = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];

/** Day heading: `Thứ bảy, 12/12` / `Saturday, 12/12` */
function longDateLabel(iso: string, language: UiLanguage = "vi"): string {
  const date = new Date(`${iso}T00:00:00`);
  if (Number.isNaN(date.getTime())) return iso;
  const [, m, d] = iso.split("-");
  const weekdays = language === "en" ? WEEKDAYS_EN : WEEKDAYS_VI;
  return `${weekdays[date.getDay()]}, ${d}/${m}`;
}
