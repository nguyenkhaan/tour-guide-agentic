import {
  ArrowUpRight,
  Book,
  Bookmark,
  CalendarCheck,
  ChevronRight,
  FilePen,
  Map,
  MapPin,
  MessageSquare,
  Mic,
  Navigation,
  Sparkles,
  Star,
  Sun,
  type LucideIcon
} from "lucide-react-native";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { TabActions } from "@react-navigation/native";
import { Pressable, ScrollView, Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { asApiClientError, type ApiClientError, type ApiErrorKind } from "../../../api/client/errors";
import type { DestinationSummary, DestinationWeatherResponse, TripResponse } from "../../../api/client/tourGuideApi";
import { ActionTile } from "../../../components/ActionTile";
import { AppScreen } from "../../../components/AppScreen";
import { EmptyState, RetryState, ScreenLoader } from "../../../components/AsyncState";
import { BottomNavigator, type FooterTab } from "../../../components/BottomNavigator";
import { DemoBanner } from "../../../components/DemoBanner";
import { ChoiceChip } from "../../../components/FormControls";
import { MonoLabel } from "../../../components/MonoLabel";
import { SectionHeader } from "../../../components/SectionHeader";
import { VerifiedImage } from "../../../components/VerifiedImage";
import { StopStrip, tripStopSummary } from "../../../components/trip/StopStrip";
import { useDestinationCovers, type DestinationCover } from "../../../components/trip/useDestinationCovers";
import { navigateFooterTab, startTripFlow } from "../../../navigation/footerNavigation";
import { openTripFromAnyTab } from "../../../navigation/tripRouting";
import type { RootStackParamList } from "../../../navigation/types";
import { tokens } from "../../../theme/tokens";
import { useUiLanguage } from "../../../config/uiLanguage";
import { useAuth } from "../../auth/AuthContext";
import { useTripDraft } from "../TripDraftContext";
import { HOME_DEMO_DESTINATIONS } from "../home.demo";
import { styles } from "./HomeScreen.styles";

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

/** API failures that mean "backend not reachable / not implemented": show the labeled demo instead of a dead end. */
function isDemoFallback(error: ApiClientError): boolean {
  return error.kind === "unavailable" || error.kind === "server" || (error.kind === "unexpected" && error.status === 404);
}

const destinationLabel = (destination: DestinationSummary) => destination.name_vi || destination.name_en;

type TripStatusMeta = { label: string; Icon: LucideIcon; tone: "success" | "info" | "neutral" };
const tripStatusMeta = (status: TripResponse["status"]): TripStatusMeta =>
  status === "in_progress"
    ? { label: "Đang đi", Icon: Navigation, tone: "success" }
    : status === "planned"
      ? { label: "Sắp khởi hành", Icon: CalendarCheck, tone: "info" }
      : { label: "Bản nháp", Icon: FilePen, tone: "neutral" };

function matchesDestinationFilter(destination: DestinationSummary, filter: DestinationFilter): boolean {
  if (filter === "all") return true;
  const text = `${destination.destination_id} ${destination.name_vi} ${destination.name_en}`.toLocaleLowerCase("vi");
  if (filter === "beach") return text.includes("nha-trang") || text.includes("nha trang") || text.includes("biển");
  return text.includes("da-lat") || text.includes("đà lạt") || text.includes("cao nguyên");
}

// Backend maximum page size: fewer sequential requests when a user has many trips.
const TRIP_PAGE_LIMIT = 50;
const FOCUS_REFETCH_GAP_MS = 1000;

export function HomeScreen({ navigation }: Props) {
  const { api, identity } = useAuth();
  const { language } = useUiLanguage();
  const en = language === "en";
  const { resetForDestination } = useTripDraft();
  const [destinations, setDestinations] = useState<DestinationSummary[]>([]);
  const [trips, setTrips] = useState<TripResponse[]>([]);
  const [state, setState] = useState<LoadState>("loading");
  const [attempt, setAttempt] = useState(0);
  const [destFilter, setDestFilter] = useState<DestinationFilter>("all");
  const request = useRef(0);
  const lastLoadAt = useRef(0);
  const showingData = useRef(false);

  /** `silent` refreshes on focus while keeping the current content (and keeps it if the refresh fails). */
  const load = useCallback(async (silent = false) => {
    const id = ++request.current;
    lastLoadAt.current = Date.now();
    if (!silent) {
      showingData.current = false;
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
      setState("ready");
      showingData.current = true;
    } catch (caught) {
      if (request.current !== id) return;
      const error = asApiClientError(caught);
      if (silent && error.kind !== "unauthorized") return;
      if (error.kind === "unauthorized") showingData.current = false;
      setState(isDemoFallback(error) ? "demo" : error.kind);
    }
  }, [api]);

  useEffect(() => {
    void load();
    const unsubscribe = navigation.addListener?.("focus", () => {
      // The mount effect already loaded; a focus right after it is not refetched.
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
    return known ? destinationLabel(known) : trip.requested_destination ?? "Điểm đến chưa xác định";
  };
  const selectTab = (tab: FooterTab) => navigateFooterTab(navigation, tab, "explore");
  const openTrip = (tripId: string) => openTripFromAnyTab(navigation, tripId);
  const startWithDestination = (destination: DestinationSummary) => {
    resetForDestination(destination);
    startTripFlow(navigation, destination.destination_id);
  };

  const displayName = identity?.display_name?.trim() || (en ? "Traveler" : "Khách du lịch");
  const initial = displayName.charAt(0).toLocaleUpperCase("vi");
  const weatherDestination = destinations.find((item) => item.destination_id === priorityTrip?.destination_id) ?? destinations[0] ?? null;
  const weather = useTodayWeather(state === "ready" ? api : null, weatherDestination?.destination_id ?? null);
  const openAssistant = (initialQuestion?: string, chatIntent: "auto" | "knowledge" = "knowledge") =>
    navigation.getParent()?.dispatch(TabActions.jumpTo("SessionsTab", {
      screen: "NarrationChat", params: { ...(initialQuestion ? { initialQuestion } : {}), chatIntent }, initial: false
    }));
  const askWeather = () => {
    if (priorityTrip?.destination_id) {
      navigation.getParent()?.dispatch(TabActions.jumpTo("PlanTab", { screen: "TripCompanion", params: { tripId: priorityTrip.trip_id, destinationId: priorityTrip.destination_id }, initial: false }));
      return;
    }
    openAssistant(`Thời tiết ${weatherDestination ? destinationLabel(weatherDestination) : "điểm đến"} hôm nay thế nào?`);
  };

  return (
    <AppScreen footer={<BottomNavigator activeTab="explore" onSelect={selectTab} />}>
      <View testID="home-screen">
        <View style={styles.greetingRow}>
          <View style={styles.greetingLeft}>
            <View accessibilityLabel={en ? `${displayName}'s avatar` : `Ảnh đại diện ${displayName}`} style={styles.avatar}>
              <Text style={styles.avatarText}>{initial}</Text>
            </View>
            <View style={styles.greetingCopy}>
              <Text numberOfLines={1} style={styles.greetingSubtitle}>{en ? "Welcome back" : "Chào mừng trở lại"}</Text>
              <Text accessibilityRole="header" numberOfLines={1} style={styles.greetingTitle}>{displayName}</Text>
            </View>
          </View>
          {weather && weatherDestination ? (
            <View accessibilityLabel={`Thời tiết ${destinationLabel(weatherDestination)} ${weather}`} style={styles.weatherChip} testID="home-weather">
              <View style={styles.weatherIcon}><Sun color={tokens.color.ink} size={16} strokeWidth={1.9} /></View>
              <View>
                <MonoLabel style={styles.weatherPlace}>{destinationLabel(weatherDestination)}</MonoLabel>
                <Text style={styles.weatherTemp}>{weather}</Text>
              </View>
            </View>
          ) : null}
        </View>

        <Text style={styles.displayHeadline}>{en ? <>Let <Text style={styles.displayHeadlineBold}>AI plan</Text>{"\n"}your perfect trip</> : <>Để <Text style={styles.displayHeadlineBold}>AI lên lịch</Text>{"\n"}cho chuyến đi hoàn hảo</>}</Text>

        <View style={styles.hero} testID="home-hero">
          <Pressable accessibilityLabel={en ? "Ask anything about your trip" : "Hỏi bất cứ điều gì về chuyến đi"} accessibilityRole="button" onPress={() => openAssistant(undefined, "auto")} style={styles.heroPromptRow} testID="home-quick-assistant">
            <View importantForAccessibility="no" style={styles.heroSpark}>
              <Sparkles color={tokens.color.ink} size={16} strokeWidth={1.9} />
            </View>
            <Text style={styles.heroPromptText}>{en ? "Ask anything about your trip…" : "Hỏi bất cứ điều gì về chuyến đi…"}</Text>
            <View importantForAccessibility="no" style={styles.heroMic}>
              <Mic color={tokens.color.white} size={16} strokeWidth={1.9} />
            </View>
          </Pressable>
          <View style={styles.heroChipsRow}>
            <Pressable accessibilityRole="button" onPress={() => startTripFlow(navigation)} style={({ pressed }) => [styles.heroChipLime, pressed && styles.heroChipPressed]} testID="home-start-trip">
              <Text style={styles.heroChipLimeText}>{en ? "Plan a trip" : "Lên kế hoạch"}</Text>
            </Pressable>
            <Pressable accessibilityRole="button" onPress={askWeather} style={({ pressed }) => [styles.heroChipGhost, pressed && styles.heroChipPressed]} testID="home-ask-weather">
              <Text style={styles.heroChipGhostText}>{en ? "Weather" : "Thời tiết"}</Text>
            </Pressable>
            <Pressable accessibilityRole="button" onPress={() => openAssistant(`Món nên thử ở ${weatherDestination ? destinationLabel(weatherDestination) : "điểm đến"}?`)} style={({ pressed }) => [styles.heroChipGhost, pressed && styles.heroChipPressed]} testID="home-ask-food">
              <Text style={styles.heroChipGhostText}>{en ? "Food to try" : "Món nên thử"}</Text>
            </Pressable>
          </View>
        </View>

        {state === "demo" ? <View style={styles.bannerGap}><DemoBanner actionLabel="Thử kết nối lại" onAction={retry} /></View> : null}
        {state === "loading" ? <ScreenLoader label="Đang chuẩn bị trang chủ…" /> : null}

        {state === "ready" ? (
          <View>
            <SectionHeader actionLabel="Xem tất cả" onAction={() => selectTab("plan")} spaced title="Chuyến đi của tôi" />
            {priorityTrip ? (
              <PriorityTripCard
                cover={covers[priorityTrip.destination_id ?? ""]}
                destinationName={tripDestinationName(priorityTrip)}
                onPress={() => openTrip(priorityTrip.trip_id)}
                trip={priorityTrip}
              />
            ) : (
              <View style={styles.emptyCard}>
                <EmptyState
                  Icon={Map}
                  message="Chọn một điểm đến bên dưới hoặc nhấn “Lên kế hoạch” để tạo lịch trình đầu tiên."
                  title="Chưa có chuyến đi đang hoạt động"
                  tone="primary"
                />
              </View>
            )}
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
        ) : null}

        {state !== "loading" && state !== "ready" && state !== "demo" ? (
          <View style={styles.emptyCard}>
            <RetryState
              actionLabel="Thử kết nối lại"
              message={homeErrorMessage(state)}
              onRetry={retry}
              title={state === "unauthorized" ? "Cần đăng nhập lại" : "Chưa tải được trang chủ"}
            />
          </View>
        ) : null}

        <SectionHeader spaced title={en ? "Quick access" : "Truy cập nhanh"} />
        <View style={styles.tileGrid}>
          <ActionTile Icon={Map} caption={en ? "Your itineraries" : "Lịch trình đã tạo"} label={en ? "Plans" : "Kế hoạch"} onPress={() => selectTab("plan")} testID="home-quick-plans" tone="green" />
          <ActionTile Icon={Book} caption={en ? "Knowledge with sources" : "Tri thức có nguồn"} label={en ? "Guide" : "Cẩm nang"} onPress={() => selectTab("guide")} testID="home-quick-guide" tone="sky" />
          <ActionTile
            Icon={Star}
            caption={en ? "AI remembers" : "AI ghi nhớ"}
            label={en ? "Preferences" : "Sở thích"}
            onPress={() => navigation.getParent()?.dispatch(TabActions.jumpTo("ProfileTab", { screen: "MemoryList", initial: false }))}
            testID="home-quick-preferences"
            tone="lime"
          />
          <ActionTile Icon={MessageSquare} caption={en ? "Ask about places" : "Hỏi về điểm đến"} label={en ? "Assistant" : "Trợ lý"} onPress={() => selectTab("sessions")} testID="home-quick-sessions" tone="clay" />
        </View>

        {state === "ready" ? (
          <>
            <SectionHeader actionLabel="Xem tất cả" onAction={() => selectTab("guide")} spaced title="Điểm đến" />
            <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.filterRow} style={styles.bleed}>
              <ChoiceChip label="Tất cả" onPress={() => setDestFilter("all")} selected={destFilter === "all"} />
              <ChoiceChip label="Cao nguyên" onPress={() => setDestFilter("highland")} selected={destFilter === "highland"} />
              <ChoiceChip label="Biển" onPress={() => setDestFilter("beach")} selected={destFilter === "beach"} />
            </ScrollView>
            {!filteredDestinations.length ? (
              <EmptyState Icon={MapPin} message="Danh sách điểm đến chưa khả dụng." title="Chưa có điểm đến" />
            ) : (
              <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.posterList} style={styles.bleed}>
                {filteredDestinations.map((destination) => (
                  <DestinationPosterCard
                    cover={covers[destination.destination_id]}
                    hint={destination.name_en && destination.name_en !== destination.name_vi ? destination.name_en : "Điểm đến được hỗ trợ"}
                    key={destination.destination_id}
                    kind={destinationKind(destination)}
                    name={destinationLabel(destination)}
                    onPress={() => startWithDestination(destination)}
                  />
                ))}
              </ScrollView>
            )}
          </>
        ) : null}

        {state === "demo" ? (
          <View testID="home-demo-destinations">
            <SectionHeader spaced title="Điểm đến" />
            <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.posterList} style={styles.bleed}>
              {HOME_DEMO_DESTINATIONS.map((destination) => (
                <DestinationPosterCard
                  category={destination.category}
                  hint={destination.hint}
                  key={destination.key}
                  kind={destination.key.includes("nha-trang") ? "Biển · đảo" : "Cao nguyên"}
                  name={destination.name}
                  onPress={() => startTripFlow(navigation)}
                />
              ))}
            </ScrollView>
          </View>
        ) : null}
      </View>
    </AppScreen>
  );
}

function destinationKind(destination: DestinationSummary): string {
  return matchesDestinationFilter(destination, "beach") ? "Biển · đảo" : matchesDestinationFilter(destination, "highland") ? "Cao nguyên" : "Điểm đến";
}

/** Today's verified forecast as `18°C`; null when the provider has no data (never a guess). */
function useTodayWeather(api: { getDestinationWeather?: (destinationId: string, targetDate: string) => Promise<DestinationWeatherResponse> } | null, destinationId: string | null): string | null {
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

function StatusChip({ status }: { status: TripResponse["status"] }) {
  const meta = tripStatusMeta(status);
  const dotColor =
    meta.tone === "success" ? tokens.color.green : meta.tone === "info" ? tokens.color.green : tokens.color.muted;
  return (
    <View style={styles.statusChip}>
      <View style={[styles.statusDot, { backgroundColor: dotColor }]} />
      <Text style={styles.statusText}>{meta.label}</Text>
    </View>
  );
}

type TripCardProps = { trip: TripResponse; destinationName: string; cover?: DestinationCover; onPress: () => void };

function PriorityTripCard({ trip, destinationName, cover, onPress }: TripCardProps) {
  const summary = tripStopSummary(trip);
  return (
    <View style={styles.tripCard} testID="home-priority-trip">
      <Pressable accessibilityLabel={`Mở ${trip.title ?? destinationName}`} accessibilityRole="button" onPress={onPress} style={({ pressed }) => pressed && styles.pressed} testID="home-open-trip">
        <View style={styles.tripCover}>
          <VerifiedImage category={cover?.category} fallbackLabel={destinationName} fill image={cover?.image} />
          <View style={styles.tripCoverTag}><StatusChip status={trip.status} /></View>
        </View>
        <View style={styles.tripBody}>
          <View style={styles.tripHeaderRow}>
            <Text numberOfLines={1} style={styles.tripTitle}>{trip.title ?? `Chuyến đi ${destinationName}`}</Text>
            <MonoLabel>{formatDateRangeShort(trip.start_date, trip.end_date)}</MonoLabel>
          </View>
          <MonoLabel style={styles.tripMeta}>{summary ?? `${destinationName} · chưa có lịch trình`}</MonoLabel>
          <StopStrip trip={trip} />
        </View>
      </Pressable>
    </View>
  );
}

/** `12–14 Thg 12`, falling back to an explicit unverified label. */
function formatDateRangeShort(start: string | null, end: string | null): string {
  if (!start) return "Chưa xác minh";
  const [, sm, sd] = start.split("-");
  if (!end || end === start) return `${Number(sd)} Thg ${Number(sm)}`;
  const [, em, ed] = end.split("-");
  return sm === em ? `${Number(sd)}–${Number(ed)} Thg ${Number(sm)}` : `${Number(sd)} Thg ${Number(sm)} – ${Number(ed)} Thg ${Number(em)}`;
}

function CompactTripRow({ trip, destinationName, cover, onPress }: TripCardProps) {
  return (
    <Pressable
      accessibilityLabel={`Mở ${trip.title ?? destinationName}`}
      accessibilityRole="button"
      onPress={onPress}
      style={({ pressed }) => [styles.rowCard, pressed && styles.pressed]}
      testID={`home-trip-${trip.trip_id}`}
    >
      <View style={styles.thumb}>
        <VerifiedImage category={cover?.category} compact fallbackLabel={destinationName} fill image={cover?.image} />
      </View>
      <View style={styles.rowCopy}>
        <Text numberOfLines={1} style={styles.rowTitle}>{trip.title ?? `Chuyến đi ${destinationName}`}</Text>
        <Text numberOfLines={1} style={styles.rowCaption}>{`${tripStatusMeta(trip.status).label} · ${formatDateRangeShort(trip.start_date, trip.end_date)}`}</Text>
      </View>
      <ChevronRight color={tokens.color.faint} size={22} strokeWidth={1.9} />
    </Pressable>
  );
}

type DestinationPosterProps = { name: string; hint: string; kind: string; cover?: DestinationCover; category?: string; onPress: () => void };

function DestinationPosterCard({ name, hint, kind, cover, category, onPress }: DestinationPosterProps) {
  return (
    <Pressable
      accessibilityLabel={`Lập kế hoạch cho ${name}`}
      accessibilityRole="button"
      onPress={onPress}
      style={({ pressed }) => [styles.posterCard, pressed && styles.pressed]}
    >
      <VerifiedImage category={cover?.category ?? category} fallbackLabel={name} fill image={cover?.image} />
      <View style={styles.posterTag}>
        <MapPin color={tokens.color.ink} size={16} strokeWidth={1.9} />
        <Text style={styles.posterTagText}>{kind}</Text>
      </View>
      <View importantForAccessibility="no-hide-descendants" pointerEvents="none" style={styles.posterMark}>
        <Bookmark color={tokens.color.ink} size={16} strokeWidth={1.9} />
      </View>
      <View style={styles.posterLabelCard}>
        <View style={styles.posterCopy}>
          <Text numberOfLines={1} style={styles.posterTitle}>{name}</Text>
          <Text numberOfLines={1} style={styles.posterSubtitle}>{cover ? `${hint} · Có nguồn` : hint}</Text>
        </View>
        <View importantForAccessibility="no" style={styles.posterArrow}>
          <ArrowUpRight color={tokens.color.white} size={16} strokeWidth={1.9} />
        </View>
      </View>
    </Pressable>
  );
}

function homeErrorMessage(kind: ApiErrorKind): string {
  if (kind === "unauthorized") return "Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại để xem chuyến đi của bạn.";
  if (kind === "validation_error" || kind === "conflict") return "Thông tin trang chủ chưa hợp lệ, hãy tải lại.";
  return "Không thể tải chuyến đi và điểm đến. Hãy thử tải lại.";
}
