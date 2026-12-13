import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { TabActions } from "@react-navigation/native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Pressable, ScrollView, Text, View } from "react-native";
import { fetchPoiCatalog } from "../../../api/client/poiCatalogCache";

import { asApiClientError, type ApiClientError, type ApiErrorKind } from "../../../api/client/errors";
import type {
  DestinationSummary,
  DestinationWeatherResponse,
  DestinationPoiSummary,
  TripResponse
} from "../../../api/client/tourGuideApi";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { EmptyState, RetryState } from "../../../components/AsyncState";
import { BottomNavigator, type FooterTab } from "../../../components/BottomNavigator";
import { DemoBanner } from "../../../components/DemoBanner";
import { ChoiceChip } from "../../../components/FormControls";
import { VerifiedImage } from "../../../components/VerifiedImage";
import { tripStops } from "../../../components/trip/StopStrip";
import { useDestinationCovers, type DestinationCover } from "../../../components/trip/useDestinationCovers";
import { useUiLanguage } from "../../../config/uiLanguage";
import { navigateFooterTab, startTripFlow } from "../../../navigation/footerNavigation";
import { openTripFromAnyTab } from "../../../navigation/tripRouting";
import type { RootStackParamList } from "../../../navigation/types";
import { materialIcon, type MaterialIconName } from "../../../theme/icons";
import { tokens } from "../../../theme/tokens";
import { useAuth } from "../../auth/AuthContext";
import { useTripDraft } from "../TripDraftContext";
import { HOME_DEMO_DESTINATIONS } from "../home.demo";
import { styles } from "./HomeScreen.styles";
import { SkeletonBlock, SkeletonGroup, SkeletonRowCard } from "../../../components/Skeleton";

const LandscapeIcon = materialIcon("landscape");
const BeachIcon = materialIcon("beach-access");
const MapIcon = materialIcon("map");
const ArrowForwardIcon = materialIcon("arrow-forward");
const LuggageIcon = materialIcon("luggage");
const PlaceIcon = materialIcon("location-on");
const CloudOffIcon = materialIcon("cloud-off");
const LockClockIcon = materialIcon("lock-clock");

type Props = NativeStackScreenProps<RootStackParamList, "Home">;
type LoadState = "loading" | "ready" | "demo" | ApiErrorKind;
type DestinationFilter = "all" | "highland" | "beach";

export function selectPriorityTrip(trips: TripResponse[], now = Date.now()): TripResponse | null {
  const newest = (items: TripResponse[]) =>
    [...items].sort((a, b) => Date.parse(b.updated_at) - Date.parse(a.updated_at))[0] ?? null;
  const inProgress = newest(trips.filter((trip) => trip.status === "in_progress"));
  if (inProgress) return inProgress;
  const planned =
    [...trips.filter((trip) => trip.status === "planned")].sort((a, b) => {
      const distance = (trip: TripResponse) => {
        const timestamp = trip.start_date ? Date.parse(trip.start_date) : Number.POSITIVE_INFINITY;
        return Number.isFinite(timestamp) ? Math.abs(timestamp - now) : Number.POSITIVE_INFINITY;
      };
      return distance(a) - distance(b);
    })[0] ?? null;
  if (planned) return planned;
  return newest(trips.filter((trip) => trip.status === "draft"));
}

function isDemoFallback(error: ApiClientError): boolean {
  return error.kind === "unavailable" || error.kind === "server" || (error.kind === "unexpected" && error.status === 404);
}

const destinationLabel = (destination: DestinationSummary) => destination.name_vi || destination.name_en;

type TripStatusMeta = { label: string; tone: "primary" | "blue" | "mist" };
const tripStatusMeta = (status: TripResponse["status"], en = false): TripStatusMeta =>
  status === "in_progress"
    ? { label: en ? "In progress" : "Đang diễn ra", tone: "primary" }
    : status === "planned"
      ? { label: en ? "Upcoming" : "Sắp khởi hành", tone: "blue" }
      : { label: en ? "Draft" : "Bản nháp", tone: "mist" };

function matchesDestinationFilter(destination: DestinationSummary, filter: DestinationFilter): boolean {
  if (filter === "all") return true;
  const text = `${destination.destination_id} ${destination.name_vi} ${destination.name_en}`.toLocaleLowerCase("vi");
  if (filter === "beach") return text.includes("nha-trang") || text.includes("nha trang") || text.includes("biển");
  return text.includes("da-lat") || text.includes("đà lạt") || text.includes("cao nguyên");
}

function findNextStop(trip: TripResponse): { time: string; name: string } | null {
  const completed = new Set(trip.completed_slot_ids ?? []);
  for (const day of trip.itinerary?.days ?? []) {
    for (const slot of day.slots ?? []) {
      if (!completed.has(slot.slot_id) && slot.poi_name) {
        return { time: slot.start_time, name: slot.poi_name };
      }
    }
  }
  return null;
}

const TRIP_PAGE_LIMIT = 50;
const FOCUS_REFETCH_GAP_MS = 1000;

export function HomeScreen({ navigation }: Props) {
  const { api, identity, logout } = useAuth();
  const { language } = useUiLanguage();
  const en = language === "en";
  const { resetForDestination } = useTripDraft();
  const [destinations, setDestinations] = useState<DestinationSummary[]>([]);
  const [trips, setTrips] = useState<TripResponse[]>([]);
  const [state, setState] = useState<LoadState>("loading");
  const [attempt, setAttempt] = useState(0);
  const [destFilter, setDestFilter] = useState<DestinationFilter>("all");
  const [refreshFailed, setRefreshFailed] = useState(false);
  const request = useRef(0);
  const lastLoadAt = useRef(0);
  const showingData = useRef(false);

  const load = useCallback(async (silent = false) => {
    const id = ++request.current;
    lastLoadAt.current = Date.now();
    if (!silent) {
      showingData.current = false;
      setRefreshFailed(false);
      setState("loading");
    }
    try {
      const [destinationResponse, tripResponse] = await Promise.all([
        api.getDestinations(),
        api.listTrips({ limit: TRIP_PAGE_LIMIT })
      ]);
      if (request.current !== id) return;
      setDestinations(destinationResponse.items);
      const items = [...tripResponse.items];
      const seen = new Set<string>();
      let cursor = tripResponse.next_cursor ?? undefined;
      while (cursor) {
        if (seen.has(cursor)) throw new Error("Invalid trip pagination");
        seen.add(cursor);
        const page = await api.listTrips({ cursor, limit: TRIP_PAGE_LIMIT });
        if (request.current !== id) return;
        items.push(...page.items);
        cursor = page.next_cursor ?? undefined;
      }
      setTrips(items);
      setRefreshFailed(false);
      setState("ready");
      showingData.current = true;
    } catch (caught) {
      if (request.current !== id) return;
      const error = asApiClientError(caught);
      if (silent && error.kind !== "unauthorized") {
        setRefreshFailed(true);
        return;
      }
      if (error.kind === "unauthorized") {
        showingData.current = false;
        setRefreshFailed(false);
      }
      setState(isDemoFallback(error) ? "demo" : error.kind);
    }
  }, [api]);

  useEffect(() => {
    void load();
    const unsubscribe = navigation.addListener?.("focus", () => {
      if (Date.now() - lastLoadAt.current < FOCUS_REFETCH_GAP_MS) return;
      void load(showingData.current);
    });
    return () => {
      request.current++;
      unsubscribe?.();
    };
  }, [attempt, load, navigation]);

  const retry = () => setAttempt((value) => value + 1);

  const priorityTrip = useMemo(() => selectPriorityTrip(trips), [trips]);
  const otherTrips = useMemo(
    () =>
      trips
        .filter((trip) => trip.trip_id !== priorityTrip?.trip_id && ["in_progress", "planned", "draft"].includes(trip.status))
        .sort((a, b) => Date.parse(b.updated_at) - Date.parse(a.updated_at))
        .slice(0, 2),
    [priorityTrip, trips]
  );
  const coverIds = useMemo(
    () =>
      [...destinations.slice(0, 4).map((item) => item.destination_id), ...[priorityTrip, ...otherTrips].map((trip) => trip?.destination_id ?? "")].filter(
        Boolean
      ),
    [destinations, otherTrips, priorityTrip]
  );
  const covers = useDestinationCovers(state === "ready" ? api : null, coverIds);
  const filteredDestinations = useMemo(
    () => destinations.filter((destination) => matchesDestinationFilter(destination, destFilter)),
    [destFilter, destinations]
  );

  const tripDestinationName = (trip: TripResponse) => {
    const known = destinations.find((item) => item.destination_id === trip.destination_id);
    return known ? destinationLabel(known) : trip.requested_destination ?? (en ? "Unknown destination" : "Điểm đến chưa xác định");
  };
  const selectTab = (tab: FooterTab) => navigateFooterTab(navigation, tab, "explore");
  const openTrip = (tripId: string) => openTripFromAnyTab(navigation, tripId);
  const startWithDestination = (destination: DestinationSummary) => {
    resetForDestination(destination);
    startTripFlow(navigation, destination.destination_id);
  };

  const fullName = identity?.display_name?.trim() || (en ? "Traveler" : "bạn");
  const shortName = fullName.split(/\s+/).slice(-1)[0] || fullName;
  const featuredDestination = destinations.find((item) => item.destination_id === priorityTrip?.destination_id) ?? destinations[0] ?? null;
  const weather = useTodayWeather(state === "ready" ? api : null, featuredDestination?.destination_id ?? null);
  const featuredPois = useFeaturedPois(state === "ready" ? api : null, featuredDestination?.destination_id ?? null);

  const openAssistant = (initialQuestion?: string, chatIntent: "auto" | "knowledge" = "knowledge") =>
    navigation.getParent()?.dispatch(TabActions.jumpTo("SessionsTab", {
      screen: "NarrationChat", params: { ...(initialQuestion ? { initialQuestion } : {}), chatIntent }, initial: false
    }));

  const openIncidentOrPlans = () => {
    if (priorityTrip?.itinerary && priorityTrip.destination_id) {
      navigation.navigate("IncidentReport", {
        tripId: priorityTrip.trip_id,
        destinationId: priorityTrip.destination_id
      });
      return;
    }
    selectTab("plan");
  };

  return (
    <AppScreen footer={<BottomNavigator activeTab="explore" onSelect={selectTab} />}>
      <View testID="home-screen">
        {/* Header: EXP-01 / EXP-02 */}
        <View style={styles.homeHead}>
          <View style={styles.headCopy}>
            <Text accessibilityRole="header" numberOfLines={1} style={styles.brandGreeting}>
              {en ? `Hi ${shortName},` : `Chào ${shortName},`}
            </Text>
            <Text numberOfLines={1} style={styles.brandTag}>
              {priorityTrip
                ? (en ? "Where are we heading today?" : "Hôm nay mình đi đâu?")
                : (en ? "Let's start your first trip." : "Bắt đầu chuyến đầu tiên nhé.")}
            </Text>
          </View>
          <Pressable
            accessibilityLabel={en ? "Open profile" : "Mở hồ sơ"}
            accessibilityRole="button"
            onPress={() => selectTab("profile")}
            style={({ pressed }) => [styles.avatarBtn, pressed && styles.pressed]}
          >
            <MaterialIcons color={tokens.color.roamBlue} name="person" size={24} />
          </Pressable>
        </View>

        {/* Search / Ask pill bar */}
        <View style={styles.searchWrap} testID="home-hero">
          <Pressable
            accessibilityLabel={en ? "Ask anything about your trip" : "Hỏi bất cứ điều gì về chuyến đi"}
            accessibilityRole="button"
            onPress={() => openAssistant(undefined, "auto")}
            style={({ pressed }) => [styles.searchBar, pressed && styles.pressed]}
            testID="home-quick-assistant"
          >
            <MaterialIcons color={tokens.color.slateMuted} name="search" size={22} />
            <Text numberOfLines={1} style={styles.searchPlaceholder}>
              {en ? "Ask anything about your trip…" : "Hỏi bất cứ điều gì về chuyến đi…"}
            </Text>
            <View importantForAccessibility="no" style={styles.searchMic}>
              <MaterialIcons color={tokens.color.roamBlue} name="mic" size={18} />
            </View>
          </Pressable>
        </View>

        {state === "demo" ? (
          <View style={styles.bannerGap}>
            <DemoBanner actionLabel={en ? "Retry connection" : "Thử kết nối lại"} onAction={retry} />
          </View>
        ) : null}

        {state === "loading" ? (
          // Header, search and quick actions are already on screen; only the trip/feed area waits.
          <SkeletonGroup label={en ? "Preparing home…" : "Đang chuẩn bị trang chủ…"} style={styles.homeSkeleton}>
            <SkeletonBlock height={22} width="45%" />
            <SkeletonBlock height={220} radius={32} />
            <SkeletonBlock height={22} width="35%" style={styles.homeSkeletonGap} />
            <SkeletonRowCard tile={76} />
            <SkeletonRowCard tile={76} />
          </SkeletonGroup>
        ) : null}

        {state === "ready" ? (
          <View>
            {refreshFailed ? (
              <View accessibilityRole="alert" style={styles.refreshBanner} testID="home-refresh-error">
                <MaterialIcons color={tokens.color.cautionAmber} name="wifi-off" size={18} />
                <Text style={styles.refreshBannerText}>
                  {en
                    ? "Could not refresh latest data. Showing previously loaded info."
                    : "Không thể cập nhật dữ liệu mới. Đang hiển thị thông tin đã tải trước đó."}
                </Text>
                <Pressable
                  accessibilityRole="button"
                  hitSlop={8}
                  onPress={() => void load(true)}
                  style={styles.refreshRetryBtn}
                  testID="home-refresh-retry"
                >
                  <Text style={styles.refreshRetryText}>{en ? "Retry" : "Thử lại"}</Text>
                </Pressable>
              </View>
            ) : null}
            {/* Section 1: Priority Trip (EXP-01) OR Promo Banner (EXP-02) */}
            {priorityTrip ? (
              <>
                <View style={styles.secTitleRow}>
                  <Text accessibilityRole="header" style={styles.secTitle}>
                    {en ? "Your trip" : "Chuyến đi của bạn"}
                  </Text>
                  <Pressable accessibilityRole="button" hitSlop={8} onPress={() => selectTab("plan")}>
                    <Text style={styles.secLink}>{en ? "View all" : "Xem tất cả"}</Text>
                  </Pressable>
                </View>

                <PriorityTripCard
                  cover={covers[priorityTrip.destination_id ?? ""]}
                  destinationName={tripDestinationName(priorityTrip)}
                  onPress={() => openTrip(priorityTrip.trip_id)}
                  trip={priorityTrip}
                  weather={weather}
                />

                {/* 4 Quick Actions matching .qa in EXP-01 */}
                <View style={styles.qaRow}>
                  <QuickActionCard
                    icon="menu-book"
                    label={en ? "Guide" : "Cẩm nang"}
                    onPress={() => navigation.navigate("GuideList")}
                    testID="home-quick-guide"
                    tone="blue"
                  />
                  <QuickActionCard
                    icon="forum"
                    label={en ? "Ask place" : "Hỏi địa điểm"}
                    onPress={() => navigation.navigate("NarrationChat", {
                      chatIntent: "knowledge",
                      ...(featuredDestination ? { destinationId: featuredDestination.destination_id } : {})
                    })}
                    testID="home-quick-sessions"
                    tone="lagoon"
                  />
                  <QuickActionCard
                    icon="psychology"
                    label={en ? "Preferences" : "Sở thích"}
                    onPress={() => navigation.navigate("MemoryList")}
                    testID="home-quick-preferences"
                    tone="ok"
                  />
                  <QuickActionCard
                    icon={priorityTrip.itinerary ? "report" : "map"}
                    label={priorityTrip.itinerary ? (en ? "Incident" : "Báo sự cố") : (en ? "Plans" : "Kế hoạch")}
                    onPress={openIncidentOrPlans}
                    testID="home-quick-plans"
                    tone={priorityTrip.itinerary ? "warn" : "blue"}
                  />
                </View>
              </>
            ) : (
              <View style={styles.promoWrap}>
                <View style={styles.promoCard}>
                  <View importantForAccessibility="no" pointerEvents="none" style={styles.promoDeco}>
                    <MaterialIcons color="rgba(255,255,255,0.14)" name="travel-explore" size={140} />
                  </View>
                  <Text style={styles.promoTitle}>
                    {en ? "Let AI plan your trip" : "Để AI lên lịch trình cho bạn"}
                  </Text>
                  <Text style={styles.promoBody}>
                    {en
                      ? "Pick a destination, share your needs, and get an itinerary checked by three reviewers."
                      : "Chọn điểm đến, kể nhu cầu, nhận lịch trình đã qua ba người kiểm tra."}
                  </Text>
                  <Pressable
                    accessibilityRole="button"
                    onPress={() => startTripFlow(navigation)}
                    style={({ pressed }) => [styles.promoBtn, pressed && styles.pressed]}
                    testID="home-start-trip"
                  >
                    <Text style={styles.promoBtnText}>{en ? "Plan a trip" : "Lên kế hoạch"}</Text>
                    <MaterialIcons color={tokens.color.roamBlue} name="arrow-forward" size={18} />
                  </Pressable>
                </View>
              </View>
            )}

            {/* Section 2: Destinations ("Điểm đến" + "N điểm được hỗ trợ" → CreateTrip) */}
            <View style={styles.secTitleRowLg}>
              <Text accessibilityRole="header" style={styles.secTitle}>
                {en ? "Destinations" : "Điểm đến"}
              </Text>
              <Pressable
                accessibilityLabel={en ? `${destinations.length} supported destinations` : `${destinations.length} điểm được hỗ trợ`}
                accessibilityRole="button"
                hitSlop={8}
                onPress={() => navigation.navigate("CreateTrip")}
              >
                <Text style={styles.secMeta}>
                  {en ? `${destinations.length} supported` : `${destinations.length} điểm được hỗ trợ`}
                </Text>
              </Pressable>
            </View>

            <ScrollView contentContainerStyle={styles.filterRow} horizontal showsHorizontalScrollIndicator={false} style={styles.bleed}>
              <ChoiceChip label={en ? "All" : "Tất cả"} onPress={() => setDestFilter("all")} selected={destFilter === "all"} />
              <ChoiceChip Icon={LandscapeIcon} label={en ? "Highlands" : "Cao nguyên"} onPress={() => setDestFilter("highland")} selected={destFilter === "highland"} />
              <ChoiceChip Icon={BeachIcon} label={en ? "Beach" : "Biển"} onPress={() => setDestFilter("beach")} selected={destFilter === "beach"} />
            </ScrollView>

            {!filteredDestinations.length ? (
              <EmptyState
                Icon={PlaceIcon}
                message={en ? "The destination list is unavailable." : "Danh sách điểm đến chưa khả dụng."}
                title={en ? "No destinations yet" : "Chưa có điểm đến"}
              />
            ) : (
              <ScrollView contentContainerStyle={styles.posterList} horizontal showsHorizontalScrollIndicator={false} style={styles.bleed}>
                {filteredDestinations.map((destination) => (
                  <DestinationPosterCard
                    cover={covers[destination.destination_id]}
                    hint={destinationKind(destination, en)}
                    key={destination.destination_id}
                    name={destinationLabel(destination)}
                    onPress={() => startWithDestination(destination)}
                    showCta={!priorityTrip}
                    weather={featuredDestination?.destination_id === destination.destination_id ? weather : null}
                  />
                ))}
              </ScrollView>
            )}

            {/* Section 3: Places to experience ("Địa điểm nên trải nghiệm" + "Cẩm nang") */}
            {featuredDestination && featuredPois.length > 0 ? (
              <>
                <View style={styles.secTitleRowSm}>
                  <Text accessibilityRole="header" style={styles.secTitle}>
                    {en ? "Places to experience" : "Địa điểm nên trải nghiệm"}
                  </Text>
                  <Pressable accessibilityRole="button" hitSlop={8} onPress={() => navigation.navigate("GuideList")}>
                    <Text style={styles.secLink}>{en ? "Guide" : "Cẩm nang"}</Text>
                  </Pressable>
                </View>

                <ScrollView contentContainerStyle={styles.foodList} horizontal showsHorizontalScrollIndicator={false} style={styles.bleed}>
                  {featuredPois.map((poi) => (
                    <FeaturedPoiCard
                      en={en}
                      key={poi.poi_id}
                      onPress={() =>
                        navigation.navigate("NarrationChat", {
                          chatIntent: "knowledge",
                          destinationId: featuredDestination.destination_id,
                          poiId: poi.poi_id,
                          title: poi.name_vi || poi.name_en
                        })
                      }
                      poi={poi}
                    />
                  ))}
                </ScrollView>
              </>
            ) : null}

            {/* Section 4: My trips ("Chuyến đi của tôi" + "Kế hoạch") OR Empty state (EXP-02) */}
            {priorityTrip ? (
              otherTrips.length > 0 ? (
                <>
                  <View style={styles.secTitleRowLg}>
                    <Text accessibilityRole="header" style={styles.secTitle}>
                      {en ? "My trips" : "Chuyến đi của tôi"}
                    </Text>
                    <Pressable accessibilityRole="button" hitSlop={8} onPress={() => selectTab("plan")}>
                      <Text style={styles.secLink}>{en ? "Plans" : "Kế hoạch"}</Text>
                    </Pressable>
                  </View>
                  <View style={styles.otherTripsList}>
                    {otherTrips.map((trip) => (
                      <CompactTripRow
                        cover={covers[trip.destination_id ?? ""]}
                        destinationName={tripDestinationName(trip)}
                        key={trip.trip_id}
                        onPress={() => openTrip(trip.trip_id)}
                        trip={trip}
                      />
                    ))}
                  </View>
                </>
              ) : null
            ) : (
              <View style={styles.emptyGap}>
                <EmptyState
                  Icon={LuggageIcon}
                  message={en ? "Choose a destination above or tap “Plan a trip” to create your first itinerary." : "Chọn một điểm đến ở trên hoặc nhấn “Lên kế hoạch” để tạo lịch trình đầu tiên."}
                  title={en ? "No active trips" : "Chưa có chuyến đi đang hoạt động"}
                  tone="neutral"
                />
              </View>
            )}
          </View>
        ) : null}

        {/* EXP-03 Error / Unauthorized state */}
        {state !== "loading" && state !== "ready" && state !== "demo" ? (
          <View style={styles.emptyGap}>
            <RetryState
              Icon={state === "unauthorized" ? LockClockIcon : CloudOffIcon}
              actionLabel={state === "unauthorized" ? (en ? "Sign in again" : "Đăng nhập lại") : (en ? "Retry connection" : "Thử kết nối lại")}
              message={homeErrorMessage(state, en)}
              onRetry={state === "unauthorized" ? () => void (logout ? logout() : retry()) : retry}
              title={en ? (state === "unauthorized" ? "Sign in again" : "Could not load home") : (state === "unauthorized" ? "Cần đăng nhập lại" : "Chưa tải được trang chủ")}
              tone={state === "unauthorized" ? "warning" : "danger"}
            />
          </View>
        ) : null}

        {state === "demo" ? (
          <View testID="home-demo-destinations">
            <View style={styles.secTitleRowLg}>
              <Text accessibilityRole="header" style={styles.secTitle}>
                {en ? "Destinations" : "Điểm đến"}
              </Text>
            </View>
            <ScrollView contentContainerStyle={styles.posterList} horizontal showsHorizontalScrollIndicator={false} style={styles.bleed}>
              {HOME_DEMO_DESTINATIONS.map((destination) => (
                <DestinationPosterCard
                  category={destination.category}
                  hint={en ? (destination.key.includes("nha-trang") ? "Beaches, islands and Cham heritage" : "Highlands, lakes and pine forests") : destination.hint}
                  key={destination.key}
                  name={destination.name}
                  onPress={() => startTripFlow(navigation)}
                  showCta
                />
              ))}
            </ScrollView>
          </View>
        ) : null}
      </View>
    </AppScreen>
  );
}

function poiCategoryBadge(category: string, en: boolean): string {
  if (category === "sightseeing") return en ? "Sightseeing" : "Tham quan";
  if (category === "restaurant") return en ? "Dining" : "Quán ăn";
  if (category === "cafe") return en ? "Cafe" : "Cà phê";
  if (category === "accommodation") return en ? "Stay" : "Lưu trú";
  return en ? "Place" : "Địa điểm";
}

function FeaturedPoiCard({ poi, en, onPress }: { poi: DestinationPoiSummary; en: boolean; onPress: () => void }) {
  const firstImageUrl = poi.images?.[0]?.url;
  const image = poi.primary_image?.image_url
    ? poi.primary_image
    : firstImageUrl
      ? { image_url: firstImageUrl, image_status: "verified" as const }
      : undefined;
  const label = (en ? poi.name_en : poi.name_vi) || poi.name_vi || poi.name_en;
  const verifiedHours = poi.opening_hours_status === "verified" && poi.opening_hours ? poi.opening_hours : null;
  const tag = poiCategoryBadge(poi.category, en);

  return (
    <Pressable
      accessibilityLabel={label}
      accessibilityRole="button"
      onPress={onPress}
      style={({ pressed }) => [styles.foodCard, pressed && styles.pressed]}
      testID={`home-poi-${poi.poi_id}`}
    >
      <View style={styles.foodPhotoWrap}>
        <VerifiedImage category={poi.category} compact fallbackLabel={label} fill image={image} />
        <View style={styles.foodPill}>
          <Text style={styles.foodPillText}>{tag}</Text>
        </View>
      </View>
      <View style={styles.foodBody}>
        <Text numberOfLines={1} style={styles.foodName}>{label}</Text>
        <View style={styles.foodHoursRow}>
          <MaterialIcons
            color={verifiedHours ? tokens.color.verifiedGreen : tokens.color.cautionAmber}
            name="schedule"
            size={13}
          />
          <Text numberOfLines={1} style={[styles.foodHours, !verifiedHours && styles.foodHoursUnverified]}>
            {verifiedHours ?? (en ? "Unverified" : "Chưa xác minh")}
          </Text>
        </View>
      </View>
    </Pressable>
  );
}

function useFeaturedPois(
  api: { getDestinationPois?: (destinationId: string) => Promise<{ items: DestinationPoiSummary[] }> } | null,
  destinationId: string | null
): DestinationPoiSummary[] {
  const [items, setItems] = useState<DestinationPoiSummary[]>([]);
  useEffect(() => {
    setItems([]);
    const load = api?.getDestinationPois;
    if (!destinationId || typeof load !== "function") return undefined;
    let active = true;
    void fetchPoiCatalog(api!, destinationId)
      .then((res) => {
        if (!active) return;
        const all = (res?.items ?? []).filter((poi) => poi.category !== "accommodation");
        const withImages = all.filter((poi) => Boolean(poi.primary_image?.image_url || poi.images?.[0]?.url));
        const picked = (withImages.length > 0 ? withImages : all).slice(0, 5);
        setItems(picked);
      })
      .catch(() => undefined);
    return () => { active = false; };
  }, [api, destinationId]);
  return items;
}

const qaToneColors = {
  blue: { bg: tokens.color.roamBlueWash, fg: tokens.color.roamBlue },
  lagoon: { bg: tokens.color.lagoonWash, fg: tokens.color.lagoonInk },
  ok: { bg: tokens.color.verifiedWash, fg: tokens.color.verifiedGreen },
  warn: { bg: tokens.color.cautionWash, fg: tokens.color.cautionAmber }
} as const;

function QuickActionCard({
  icon,
  label,
  tone,
  onPress,
  testID
}: {
  icon: MaterialIconName;
  label: string;
  tone: keyof typeof qaToneColors;
  onPress: () => void;
  testID: string;
}) {
  const palette = qaToneColors[tone];
  return (
    <Pressable
      accessibilityLabel={label}
      accessibilityRole="button"
      onPress={onPress}
      style={({ pressed }) => [styles.qaCard, pressed && styles.pressed]}
      testID={testID}
    >
      <View importantForAccessibility="no" style={[styles.qaTile, { backgroundColor: palette.bg }]}>
        <MaterialIcons color={palette.fg} name={icon} size={22} />
      </View>
      <Text numberOfLines={2} style={styles.qaLabel}>{label}</Text>
    </Pressable>
  );
}

function destinationKind(destination: DestinationSummary, en: boolean): string {
  return matchesDestinationFilter(destination, "beach")
    ? (en ? "Beach · islands · Cham heritage" : "Biển · đảo · di sản Chăm")
    : matchesDestinationFilter(destination, "highland")
      ? (en ? "Highlands · lakes · pine forests" : "Cao nguyên · hồ · rừng thông")
      : (en ? "Supported destination" : "Điểm đến được hỗ trợ");
}

function useTodayWeather(
  api: { getDestinationWeather?: (destinationId: string, targetDate: string) => Promise<DestinationWeatherResponse> } | null,
  destinationId: string | null
): string | null {
  const [label, setLabel] = useState<string | null>(null);
  useEffect(() => {
    setLabel(null);
    const load = api?.getDestinationWeather;
    if (!destinationId || typeof load !== "function") return undefined;
    let active = true;
    const now = new Date();
    const today = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
    void Promise.resolve()
      .then(() => load.call(api, destinationId, today))
      .then((response) => {
        const day = response?.weather;
        const temp = day?.temp_max_c ?? day?.temp_min_c;
        if (active && day?.status === "available" && typeof temp === "number") setLabel(`${Math.round(temp)}°C`);
      })
      .catch(() => undefined);
    return () => { active = false; };
  }, [api, destinationId]);
  return label;
}

type TripCardProps = {
  trip: TripResponse;
  destinationName: string;
  cover?: DestinationCover;
  weather?: string | null;
  onPress: () => void;
};

function PriorityTripCard({ trip, destinationName, cover, weather, onPress }: TripCardProps) {
  const { language } = useUiLanguage();
  const en = language === "en";
  const status = tripStatusMeta(trip.status, en);
  const days = trip.itinerary?.days.length ?? 0;
  const nextStop = findNextStop(trip);
  const title = trip.title ?? (en ? `Trip to ${destinationName}` : `Chuyến đi ${destinationName}`);
  const dateText = formatDateRangeShort(trip.start_date, trip.end_date, en);

  return (
    <View style={styles.tripHero} testID="home-priority-trip">
      <VerifiedImage category={cover?.category} fallbackLabel={destinationName} fill image={cover?.image} />
      <View pointerEvents="none" style={styles.heroScrim} />
      <View style={styles.tripHeroBody}>
        <View style={styles.tripHeroTop}>
          <View style={styles.heroStatusPill}>
            <Text style={styles.heroStatusPillText}>{status.label}</Text>
          </View>
          <View style={styles.heroMetaRow}>
            <MaterialIcons color={tokens.color.white} name="calendar-month" size={16} />
            <Text style={styles.heroMetaText}>
              {days ? `${dateText} · ${days} ${en ? "days" : "ngày"}` : dateText}
            </Text>
          </View>
          <Text numberOfLines={2} style={styles.tripHeroTitle}>{title}</Text>
          {weather ? (
            <View style={styles.heroMetaRow} testID="home-weather">
              <MaterialIcons color={tokens.color.white} name="wb-cloudy" size={16} />
              <Text style={styles.heroWeatherText}>{`${weather} · Open-Meteo`}</Text>
            </View>
          ) : null}
        </View>

        <View style={styles.tripHeroBottom}>
          {nextStop ? (
            <Pressable onPress={onPress} style={styles.nextStopGlass}>
              <View style={styles.nextStopIcon}>
                <MaterialIcons color={tokens.color.white} name="near-me" size={18} />
              </View>
              <View style={styles.nextStopCopy}>
                <Text style={styles.nextStopOverline}>
                  {en ? `NEXT STOP · ${nextStop.time}` : `ĐIỂM TIẾP THEO · ${nextStop.time}`}
                </Text>
                <Text numberOfLines={1} style={styles.nextStopName}>{nextStop.name}</Text>
              </View>
              <MaterialIcons color="rgba(255,255,255,0.85)" name="chevron-right" size={20} />
            </Pressable>
          ) : null}
          <AppButton
            accessibilityLabel={`${en ? "Open" : "Mở"} ${title}`}
            icon={MapIcon}
            label={trip.itinerary ? (en ? "View today's itinerary" : "Xem lịch trình hôm nay") : (en ? "Continue planning" : "Tiếp tục lập lịch trình")}
            onPress={onPress}
            testID="home-open-trip"
            variant="primary"
          />
        </View>
      </View>
    </View>
  );
}

function formatDateRangeShort(start: string | null, end: string | null, en = false): string {
  if (!start) return en ? "Unverified" : "Chưa xác minh";
  const [, sm, sd] = start.split("-");
  if (en) {
    const format = (value: string) => {
      const date = new Date(`${value}T00:00:00Z`);
      return Number.isNaN(date.getTime()) ? "Unverified" : new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", timeZone: "UTC" }).format(date);
    };
    return !end || end === start ? format(start) : `${format(start)} – ${format(end)}`;
  }
  if (!end || end === start) return `${Number(sd)}/${Number(sm)}`;
  const [, em, ed] = end.split("-");
  return sm === em ? `${Number(sd)} – ${Number(ed)}/${Number(sm)}` : `${Number(sd)}/${Number(sm)} – ${Number(ed)}/${Number(em)}`;
}

function CompactTripRow({ trip, destinationName, cover, onPress }: TripCardProps) {
  const { language } = useUiLanguage();
  const en = language === "en";
  const meta = tripStatusMeta(trip.status, en);
  const stopCount = tripStops(trip).length;
  const subText = stopCount > 0
    ? `${formatDateRangeShort(trip.start_date, trip.end_date, en)} · ${stopCount} ${en ? "stops" : "điểm dừng"}`
    : (en ? "No itinerary yet" : "Chưa có lịch trình");

  return (
    <Pressable
      accessibilityLabel={`${en ? "Open" : "Mở"} ${trip.title ?? destinationName}`}
      accessibilityRole="button"
      onPress={onPress}
      style={({ pressed }) => [styles.rowCard, pressed && styles.pressed]}
      testID={`home-trip-${trip.trip_id}`}
    >
      <View style={styles.thumb}>
        <VerifiedImage category={cover?.category} compact fallbackLabel={destinationName} fill image={cover?.image} />
      </View>
      <View style={styles.rowCopy}>
        <View style={[styles.rowPill, meta.tone === "blue" ? styles.rowPillBlue : styles.rowPillMist]}>
          <Text style={[styles.rowPillText, meta.tone === "blue" ? styles.rowPillTextBlue : styles.rowPillTextMist]}>
            {meta.label}
          </Text>
        </View>
        <Text numberOfLines={1} style={styles.rowTitle}>{trip.title ?? (en ? `Trip to ${destinationName}` : `Chuyến đi ${destinationName}`)}</Text>
        <Text numberOfLines={1} style={styles.rowCaption}>{subText}</Text>
      </View>
      <MaterialIcons color={tokens.color.slateFaint} name="chevron-right" size={20} />
    </Pressable>
  );
}

type DestinationPosterProps = {
  name: string;
  hint: string;
  cover?: DestinationCover;
  category?: string;
  weather?: string | null;
  showCta?: boolean;
  onPress: () => void;
};

function DestinationPosterCard({ name, hint, cover, category, weather, showCta = false, onPress }: DestinationPosterProps) {
  const { language } = useUiLanguage();
  const en = language === "en";
  return (
    <Pressable
      accessibilityLabel={en ? `Plan a trip to ${name}` : `Lập kế hoạch cho ${name}`}
      accessibilityRole="button"
      onPress={onPress}
      style={({ pressed }) => [styles.destCard, pressed && styles.pressed]}
    >
      <VerifiedImage category={cover?.category ?? category} fallbackLabel={name} fill image={cover?.image} />
      <View pointerEvents="none" style={styles.heroScrim} />
      <View style={styles.destBody}>
        <View style={styles.destTopRow}>
          <View style={styles.verifiedPill}>
            <MaterialIcons color={tokens.color.inkSoft} name="verified" size={14} />
            <Text style={styles.verifiedPillText}>{en ? "Verified" : "Đã kiểm duyệt"}</Text>
          </View>
          {weather ? (
            <View style={styles.glassWeatherPill}>
              <MaterialIcons color={tokens.color.white} name="wb-cloudy" size={14} />
              <Text style={styles.glassWeatherText}>{weather}</Text>
            </View>
          ) : null}
        </View>
        <View style={styles.destBottom}>
          <Text numberOfLines={1} style={styles.destName}>{name}</Text>
          <Text numberOfLines={1} style={styles.destHint}>{hint}</Text>
          {showCta ? (
            <View style={styles.destCtaPill}>
              <Text style={styles.destCtaText}>{en ? "Plan a trip" : "Lên kế hoạch"}</Text>
              <ArrowForwardIcon color={tokens.color.roamBlue} size={14} />
            </View>
          ) : null}
        </View>
      </View>
    </Pressable>
  );
}

function homeErrorMessage(kind: ApiErrorKind, en: boolean): string {
  if (en) {
    if (kind === "unauthorized") return "Your session has expired. Sign in again to view your trips.";
    if (kind === "validation_error" || kind === "conflict") return "The home data is invalid. Please refresh.";
    return "Could not load trips and destinations. Please try again.";
  }
  if (kind === "unauthorized") return "Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại để xem chuyến đi của bạn.";
  if (kind === "validation_error" || kind === "conflict") return "Thông tin trang chủ chưa hợp lệ, hãy tải lại.";
  return "Không thể tải chuyến đi và điểm đến. Hãy thử tải lại.";
}
