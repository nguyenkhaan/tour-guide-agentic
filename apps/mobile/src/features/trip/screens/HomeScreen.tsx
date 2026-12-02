import {
  ArrowRight,
  ArrowUpRight,
  CalendarCheck,
  CalendarDays,
  ChevronRight,
  FilePen,
  LayoutGrid,
  MapPin,
  Mic,
  Navigation,
  Sparkles,
  type LucideIcon
} from "lucide-react-native";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { TabActions } from "@react-navigation/native";
import { Pressable, ScrollView, Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { asApiClientError, type ApiClientError, type ApiErrorKind } from "../../../api/client/errors";
import type { DestinationSummary, TripResponse } from "../../../api/client/tourGuideApi";
import { ActionTile } from "../../../components/ActionTile";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { EmptyState, RetryState, ScreenLoader } from "../../../components/AsyncState";
import { BottomNavigator, type FooterTab } from "../../../components/BottomNavigator";
import { DemoBanner } from "../../../components/DemoBanner";
import { ChoiceChip } from "../../../components/FormControls";
import { MonoLabel } from "../../../components/MonoLabel";
import { SectionHeader } from "../../../components/SectionHeader";
import { VerifiedImage } from "../../../components/VerifiedImage";
import { useDestinationCovers, type DestinationCover } from "../../../components/trip/useDestinationCovers";
import { navigateFooterTab, startTripFlow } from "../../../navigation/footerNavigation";
import { openTripFromAnyTab } from "../../../navigation/tripRouting";
import type { RootStackParamList } from "../../../navigation/types";
import { featureIcons } from "../../../theme/icons";
import { tokens } from "../../../theme/tokens";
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
const formatDate = (date: string | null) => (date ? date.split("-").reverse().join("/") : "Chưa xác minh");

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

export function HomeScreen({ navigation }: Props) {
  const { api, identity } = useAuth();
  const { resetForDestination } = useTripDraft();
  const [destinations, setDestinations] = useState<DestinationSummary[]>([]);
  const [trips, setTrips] = useState<TripResponse[]>([]);
  const [state, setState] = useState<LoadState>("loading");
  const [attempt, setAttempt] = useState(0);
  const [destFilter, setDestFilter] = useState<DestinationFilter>("all");
  const request = useRef(0);

  const load = useCallback(async () => {
    const id = ++request.current;
    setState("loading");
    try {
      const [destinationResponse, tripResponse] = await Promise.all([api.getDestinations(), api.listTrips()]);
      if (request.current !== id) return;
      setDestinations(destinationResponse.items);
      const items = [...tripResponse.items];
      const seen = new Set<string>();
      let cursor = tripResponse.next_cursor ?? undefined;
      while (cursor) {
        if (seen.has(cursor)) throw new Error("Invalid trip pagination");
        seen.add(cursor);
        const page = await api.listTrips({ cursor });
        if (request.current !== id) return;
        items.push(...page.items);
        cursor = page.next_cursor ?? undefined;
      }
      setTrips(items);
      setState("ready");
    } catch (caught) {
      if (request.current !== id) return;
      const error = asApiClientError(caught);
      setState(isDemoFallback(error) ? "demo" : error.kind);
    }
  }, [api]);

  useEffect(() => {
    void load();
    const unsubscribe = navigation.addListener?.("focus", () => void load());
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

  const displayName = identity?.display_name?.trim() || "Khách du lịch";
  const initial = displayName.charAt(0).toLocaleUpperCase("vi");

  return (
    <AppScreen footer={<BottomNavigator activeTab="explore" onSelect={selectTab} />}>
      <View style={styles.container} testID="home-screen">
        <View style={styles.greetingRow}>
          <View accessibilityLabel={`Ảnh đại diện ${displayName}`} style={styles.avatar}>
            <Text style={styles.avatarText}>{initial}</Text>
          </View>
          <View style={styles.greetingCopy}>
            <Text numberOfLines={1} style={styles.greetingSubtitle}>
              Chào mừng trở lại
            </Text>
            <Text accessibilityRole="header" numberOfLines={1} style={styles.greetingTitle}>
              {displayName}
            </Text>
          </View>
        </View>

        <Text style={styles.displayHeadline}>
          Để <Text style={styles.displayHeadlineBold}>AI lên lịch</Text>
          {"\n"}cho chuyến đi hoàn hảo
        </Text>

        <View style={styles.hero} testID="home-hero">
          <View style={styles.heroPromptRow}>
            <View importantForAccessibility="no" style={styles.heroSpark}>
              <Sparkles color={tokens.color.ink} size={18} strokeWidth={2} />
            </View>
            <Text style={styles.heroPromptText}>Hỏi bất cứ điều gì về chuyến đi…</Text>
            <View importantForAccessibility="no" style={styles.heroMic}>
              <Mic color={tokens.color.white} size={17} strokeWidth={1.9} />
            </View>
          </View>
          <View style={styles.heroChipsRow}>
            <Pressable
              accessibilityRole="button"
              onPress={() => startTripFlow(navigation)}
              style={({ pressed }) => [styles.heroChipLime, pressed && styles.heroChipPressed]}
              testID="home-start-trip"
            >
              <CalendarDays color={tokens.color.ink} size={14} strokeWidth={2.1} />
              <Text style={styles.heroChipLimeText}>Bắt đầu lập kế hoạch</Text>
            </Pressable>
            <Pressable
              accessibilityRole="button"
              onPress={() => selectTab("sessions")}
              style={({ pressed }) => [styles.heroChipGhost, pressed && styles.heroChipPressed]}
              testID="home-quick-assistant"
            >
              <featureIcons.conversations color={tokens.color.white} size={14} strokeWidth={2} />
              <Text style={styles.heroChipGhostText}>Trò chuyện với trợ lý</Text>
            </Pressable>
          </View>
        </View>

        {state === "demo" ? <DemoBanner actionLabel="Thử kết nối lại" onAction={retry} /> : null}
        {state === "loading" ? <ScreenLoader label="Đang chuẩn bị trang chủ…" /> : null}

        {state === "ready" ? (
          <View style={styles.section}>
            <SectionHeader actionLabel="Xem tất cả" onAction={() => selectTab("plan")} title="Chuyến đi của tôi" />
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
                  Icon={featureIcons.itinerary}
                  message="Chọn một điểm đến bên dưới hoặc nhấn “Bắt đầu lập kế hoạch” để tạo lịch trình đầu tiên."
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
              actionLabel="Tải lại"
              message={homeErrorMessage(state)}
              onRetry={retry}
              title={state === "unauthorized" ? "Cần đăng nhập lại" : "Chưa tải được trang chủ"}
            />
          </View>
        ) : null}

        <View style={styles.section}>
          <SectionHeader Icon={LayoutGrid} title="Truy cập nhanh" />
          <View style={styles.tileGrid}>
            <ActionTile
              Icon={featureIcons.itinerary}
              caption="Lịch trình đã tạo"
              label="Kế hoạch"
              onPress={() => selectTab("plan")}
              testID="home-quick-plans"
              tone="green"
            />
            <ActionTile
              Icon={featureIcons.guide}
              caption="Tri thức địa điểm có nguồn"
              label="Cẩm nang"
              onPress={() => selectTab("guide")}
              testID="home-quick-guide"
              tone="sky"
            />
            <ActionTile
              Icon={featureIcons.memory}
              caption="Sở thích AI ghi nhớ"
              label="Sở thích"
              onPress={() => navigation.getParent()?.dispatch(TabActions.jumpTo("ProfileTab", { screen: "MemoryList", initial: false }))}
              testID="home-quick-preferences"
              tone="lime"
            />
            <ActionTile
              Icon={featureIcons.trace}
              caption="Các bước xử lý của AI"
              label="Minh bạch"
              onPress={() => navigation.getParent()?.dispatch(TabActions.jumpTo("ProfileTab", { screen: "TraceSummary", initial: false }))}
              testID="home-quick-trace"
              tone="clay"
            />
          </View>
        </View>

        {state === "ready" ? (
          <View style={styles.section}>
            <SectionHeader title="Điểm đến" />
            <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.filterRow}>
              <ChoiceChip label="Tất cả" onPress={() => setDestFilter("all")} selected={destFilter === "all"} />
              <ChoiceChip label="Cao nguyên" onPress={() => setDestFilter("highland")} selected={destFilter === "highland"} />
              <ChoiceChip label="Biển" onPress={() => setDestFilter("beach")} selected={destFilter === "beach"} />
            </ScrollView>
            {!filteredDestinations.length ? (
              <EmptyState Icon={featureIcons.place} message="Danh sách điểm đến chưa khả dụng." title="Chưa có điểm đến" />
            ) : (
              <View style={styles.posterList}>
                {filteredDestinations.map((destination) => (
                  <DestinationPosterCard
                    cover={covers[destination.destination_id]}
                    hint={destination.name_en && destination.name_en !== destination.name_vi ? destination.name_en : "Điểm đến được hỗ trợ"}
                    key={destination.destination_id}
                    name={destinationLabel(destination)}
                    onPress={() => startWithDestination(destination)}
                  />
                ))}
              </View>
            )}
          </View>
        ) : null}

        {state === "demo" ? (
          <View style={styles.section} testID="home-demo-destinations">
            <SectionHeader title="Điểm đến" />
            <View style={styles.posterList}>
              {HOME_DEMO_DESTINATIONS.map((destination) => (
                <DestinationPosterCard
                  category={destination.category}
                  hint={destination.hint}
                  key={destination.key}
                  name={destination.name}
                  onPress={() => startTripFlow(navigation)}
                />
              ))}
            </View>
          </View>
        ) : null}
      </View>
    </AppScreen>
  );
}

function StatusChip({ status }: { status: TripResponse["status"] }) {
  const meta = tripStatusMeta(status);
  const dotColor =
    meta.tone === "success" ? tokens.color.green : meta.tone === "info" ? tokens.color.sky : tokens.color.muted;
  return (
    <View style={styles.statusChip}>
      <View style={[styles.statusDot, { backgroundColor: dotColor }]} />
      <Text style={styles.statusText}>{meta.label}</Text>
    </View>
  );
}

type TripCardProps = { trip: TripResponse; destinationName: string; cover?: DestinationCover; onPress: () => void };

function PriorityTripCard({ trip, destinationName, cover, onPress }: TripCardProps) {
  const isDraft = trip.status === "draft";
  return (
    <View style={styles.tripCard} testID="home-priority-trip">
      <View style={styles.tripCoverWrap}>
        <VerifiedImage aspectRatio={2.05} category={cover?.category} fallbackLabel={destinationName} image={cover?.image} />
        <View style={styles.tripCoverTag}>
          <StatusChip status={trip.status} />
        </View>
      </View>
      <View style={styles.tripBody}>
        <View style={styles.tripHeaderRow}>
          <Text numberOfLines={2} style={styles.tripTitle}>
            {trip.title ?? `Chuyến đi ${destinationName}`}
          </Text>
          <MonoLabel>{`${formatDate(trip.start_date)}`}</MonoLabel>
        </View>
        <View style={styles.tripSubRow}>
          <MapPin color={tokens.color.green} size={14} />
          <MonoLabel color={tokens.color.ink2}>{destinationName}</MonoLabel>
          <MonoLabel>{`· ${formatDate(trip.end_date)}`}</MonoLabel>
        </View>
        <AppButton
          icon={isDraft ? FilePen : ArrowRight}
          label={isDraft ? "Tiếp tục lập kế hoạch" : "Mở lịch trình"}
          onPress={onPress}
          size="sm"
          testID="home-open-trip"
          variant="primary"
        />
      </View>
    </View>
  );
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
        <VerifiedImage aspectRatio={1} category={cover?.category} compact fallbackLabel={destinationName} image={cover?.image} />
      </View>
      <View style={styles.rowCopy}>
        <StatusChip status={trip.status} />
        <Text numberOfLines={1} style={styles.rowTitle}>
          {trip.title ?? `Chuyến đi ${destinationName}`}
        </Text>
        <MonoLabel>{`${formatDate(trip.start_date)} – ${formatDate(trip.end_date)}`}</MonoLabel>
      </View>
      <ChevronRight color={tokens.color.faint} size={18} />
    </Pressable>
  );
}

type DestinationPosterProps = { name: string; hint: string; cover?: DestinationCover; category?: string; onPress: () => void };

function DestinationPosterCard({ name, hint, cover, category, onPress }: DestinationPosterProps) {
  return (
    <Pressable
      accessibilityLabel={`Lập kế hoạch cho ${name}`}
      accessibilityRole="button"
      onPress={onPress}
      style={({ pressed }) => [styles.posterCard, pressed && styles.pressed]}
    >
      <View style={styles.posterImageWrap}>
        <VerifiedImage aspectRatio={1.55} category={cover?.category ?? category} fallbackLabel={name} image={cover?.image} />
      </View>
      <View style={styles.posterLabelCard}>
        <View style={styles.posterCopy}>
          <Text numberOfLines={1} style={styles.posterTitle}>
            {name}
          </Text>
          <Text numberOfLines={1} style={styles.posterSubtitle}>
            {hint}
          </Text>
        </View>
        <View importantForAccessibility="no" style={styles.posterArrow}>
          <ArrowUpRight color={tokens.color.white} size={16} strokeWidth={2.1} />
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
