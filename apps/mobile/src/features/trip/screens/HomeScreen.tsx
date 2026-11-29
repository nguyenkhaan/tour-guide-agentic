import { ArrowRight, CalendarCheck, CalendarDays, ChevronRight, FilePen, LayoutGrid, MapPin, Navigation, type LucideIcon } from "lucide-react-native";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { TabActions } from "@react-navigation/native";
import { Pressable, Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { asApiClientError, type ApiClientError, type ApiErrorKind } from "../../../api/client/errors";
import type { DestinationSummary, TripResponse } from "../../../api/client/tourGuideApi";
import { ActionTile } from "../../../components/ActionTile";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { BottomNavigator, type FooterTab } from "../../../components/BottomNavigator";
import { DemoBanner } from "../../../components/DemoBanner";
import { EmptyState, RetryState, ScreenLoader } from "../../../components/AsyncState";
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

export function selectPriorityTrip(trips: TripResponse[], now = Date.now()): TripResponse | null {
  const newest = (items: TripResponse[]) => [...items].sort((a, b) => Date.parse(b.updated_at) - Date.parse(a.updated_at))[0] ?? null;
  const inProgress = newest(trips.filter((trip) => trip.status === "in_progress"));
  if (inProgress) return inProgress;
  const planned = [...trips.filter((trip) => trip.status === "planned")].sort((a, b) => {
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
const formatDate = (date: string | null) => date ? date.split("-").reverse().join("/") : "Chưa xác minh";

type TripStatusMeta = { label: string; Icon: LucideIcon; tone: "success" | "info" | "neutral" };
const tripStatusMeta = (status: TripResponse["status"]): TripStatusMeta =>
  status === "in_progress" ? { label: "Đang đi", Icon: Navigation, tone: "success" }
    : status === "planned" ? { label: "Sắp khởi hành", Icon: CalendarCheck, tone: "info" }
      : { label: "Bản nháp", Icon: FilePen, tone: "neutral" };

export function HomeScreen({ navigation }: Props) {
  const { api, identity } = useAuth();
  const { resetForDestination } = useTripDraft();
  const [destinations, setDestinations] = useState<DestinationSummary[]>([]);
  const [trips, setTrips] = useState<TripResponse[]>([]);
  const [state, setState] = useState<LoadState>("loading");
  const [attempt, setAttempt] = useState(0);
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
    () => trips.filter((trip) => trip.trip_id !== priorityTrip?.trip_id && ["in_progress", "planned", "draft"].includes(trip.status))
      .sort((a, b) => Date.parse(b.updated_at) - Date.parse(a.updated_at))
      .slice(0, 2),
    [priorityTrip, trips]
  );
  const coverIds = useMemo(
    () => [...destinations.slice(0, 4).map((item) => item.destination_id), ...[priorityTrip, ...otherTrips].map((trip) => trip?.destination_id ?? "")].filter(Boolean),
    [destinations, otherTrips, priorityTrip]
  );
  const covers = useDestinationCovers(state === "ready" ? api : null, coverIds);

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

  return <AppScreen footer={<BottomNavigator activeTab="explore" onSelect={selectTab} />}>
    <View style={styles.container} testID="home-screen">
      <View style={styles.greetingRow}>
        <View accessibilityLabel={`Ảnh đại diện ${displayName}`} style={styles.avatar}><Text style={styles.avatarText}>{initial}</Text></View>
        <View style={styles.greetingCopy}>
          <Text accessibilityRole="header" numberOfLines={1} style={styles.greetingTitle}>Xin chào, {displayName}!</Text>
          <Text numberOfLines={1} style={styles.greetingSubtitle}>Một hành trình mới đang chờ bạn.</Text>
        </View>
      </View>

      <View style={styles.hero} testID="home-hero">
        <View style={styles.heroHeading}>
          <View style={styles.heroIcon}><featureIcons.assistant color={tokens.color.primary} size={24} strokeWidth={1.8} /></View>
          <Text accessibilityRole="header" style={styles.heroTitle}>Trợ lý du lịch của bạn</Text>
        </View>
        <Text style={styles.heroSubtitle}>Hỏi về điểm đến, tìm hiểu địa phương hoặc lên lịch trình theo sở thích.</Text>
        <AppButton icon={featureIcons.conversations} label="Trò chuyện với trợ lý" onPress={() => selectTab("sessions")} style={styles.heroButton} testID="home-quick-assistant" variant="outline" />
        <AppButton icon={featureIcons.itinerary} label="Bắt đầu lập kế hoạch" onPress={() => startTripFlow(navigation)} testID="home-start-trip" variant="soft" />
      </View>

      {state === "demo" ? <DemoBanner actionLabel="Thử kết nối lại" onAction={retry} /> : null}

      {state === "loading" ? <ScreenLoader label="Đang chuẩn bị trang chủ…" /> : null}

      {state === "ready" ? <View style={styles.section}>
        <SectionHeader Icon={featureIcons.itinerary} actionLabel="Xem tất cả" onAction={() => selectTab("plan")} title="Chuyến đi của tôi" />
        {priorityTrip ? <PriorityTripCard cover={covers[priorityTrip.destination_id ?? ""]} destinationName={tripDestinationName(priorityTrip)} onPress={() => openTrip(priorityTrip.trip_id)} trip={priorityTrip} /> : (
          <View style={styles.emptyCard}>
            <EmptyState Icon={featureIcons.itinerary} message="Chọn một điểm đến bên dưới hoặc nhấn “Bắt đầu lập kế hoạch” để tạo lịch trình đầu tiên." title="Chưa có chuyến đi đang hoạt động" tone="primary" />
          </View>
        )}
        {otherTrips.map((trip) => <CompactTripRow cover={covers[trip.destination_id ?? ""]} destinationName={tripDestinationName(trip)} key={trip.trip_id} onPress={() => openTrip(trip.trip_id)} trip={trip} />)}
      </View> : null}

      {state !== "loading" && state !== "ready" && state !== "demo" ? (
        <View style={styles.emptyCard}>
          <RetryState actionLabel="Tải lại" message={homeErrorMessage(state)} onRetry={retry} title={state === "unauthorized" ? "Cần đăng nhập lại" : "Chưa tải được trang chủ"} />
        </View>
      ) : null}

      <View style={styles.section}>
        <SectionHeader Icon={LayoutGrid} title="Truy cập nhanh" />
        <View style={styles.tileGrid}>
          <ActionTile Icon={featureIcons.guide} caption="Tri thức địa điểm có nguồn" label="Cẩm nang" onPress={() => selectTab("guide")} testID="home-quick-guide" />
          <ActionTile Icon={featureIcons.itinerary} caption="Lịch trình đã tạo" label="Kế hoạch" onPress={() => selectTab("plan")} testID="home-quick-plans" tone="success" />
          <ActionTile Icon={featureIcons.memory} caption="Sở thích AI ghi nhớ" label="Sở thích" onPress={() => navigation.getParent()?.dispatch(TabActions.jumpTo("ProfileTab", { screen: "MemoryList", initial: false }))} testID="home-quick-preferences" tone="accent" />
        </View>
      </View>

      {state === "ready" ? <View style={styles.section}>
        <SectionHeader Icon={featureIcons.explore} title="Điểm đến" />
        {!destinations.length
          ? <EmptyState Icon={featureIcons.place} message="Danh sách điểm đến chưa khả dụng." title="Chưa có điểm đến" />
          : destinations.map((destination) => <DestinationRow cover={covers[destination.destination_id]} hint={destination.name_en && destination.name_en !== destination.name_vi ? destination.name_en : "Điểm đến được hỗ trợ"} key={destination.destination_id} name={destinationLabel(destination)} onPress={() => startWithDestination(destination)} />)}
      </View> : null}

      {state === "demo" ? <View style={styles.section} testID="home-demo-destinations">
        <SectionHeader Icon={featureIcons.explore} title="Điểm đến" />
        {HOME_DEMO_DESTINATIONS.map((destination) => <DestinationRow category={destination.category} hint={destination.hint} key={destination.key} name={destination.name} onPress={() => startTripFlow(navigation)} />)}
      </View> : null}
    </View>
  </AppScreen>;
}

function StatusChip({ status }: { status: TripResponse["status"] }) {
  const meta = tripStatusMeta(status);
  const color = meta.tone === "success" ? tokens.color.success : meta.tone === "info" ? tokens.color.info : tokens.color.textSecondary;
  return <View style={[styles.statusChip, meta.tone === "success" ? styles.statusSuccess : meta.tone === "info" ? styles.statusInfo : styles.statusNeutral]}>
    <meta.Icon color={color} size={14} strokeWidth={2.2} />
    <Text style={[styles.statusText, { color }]}>{meta.label}</Text>
  </View>;
}

type TripCardProps = { trip: TripResponse; destinationName: string; cover?: DestinationCover; onPress: () => void };

function PriorityTripCard({ trip, destinationName, cover, onPress }: TripCardProps) {
  const isDraft = trip.status === "draft";
  return <View style={styles.tripCard} testID="home-priority-trip">
    <VerifiedImage aspectRatio={1.9} category={cover?.category} fallbackLabel={destinationName} image={cover?.image} />
    <View style={styles.tripBody}>
      <StatusChip status={trip.status} />
      <Text numberOfLines={2} style={styles.tripTitle}>{trip.title ?? `Chuyến đi ${destinationName}`}</Text>
      <View style={styles.metaRow}><MapPin color={tokens.color.muted} size={15} /><Text numberOfLines={1} style={styles.metaText}>{destinationName}</Text></View>
      <View style={styles.metaRow}><CalendarDays color={tokens.color.muted} size={15} /><Text numberOfLines={1} style={styles.metaText}>{formatDate(trip.start_date)} – {formatDate(trip.end_date)}</Text></View>
      <AppButton icon={isDraft ? FilePen : ArrowRight} label={isDraft ? "Tiếp tục lập kế hoạch" : "Mở lịch trình"} onPress={onPress} testID="home-open-trip" variant="soft" />
    </View>
  </View>;
}

function CompactTripRow({ trip, destinationName, cover, onPress }: TripCardProps) {
  return <Pressable accessibilityLabel={`Mở ${trip.title ?? destinationName}`} accessibilityRole="button" onPress={onPress} style={({ pressed }) => [styles.rowCard, pressed && styles.pressed]} testID={`home-trip-${trip.trip_id}`}>
    <View style={styles.thumb}><VerifiedImage aspectRatio={1} category={cover?.category} compact fallbackLabel={destinationName} image={cover?.image} /></View>
    <View style={styles.rowCopy}>
      <StatusChip status={trip.status} />
      <Text numberOfLines={1} style={styles.rowTitle}>{trip.title ?? `Chuyến đi ${destinationName}`}</Text>
      <View style={styles.metaRow}><CalendarDays color={tokens.color.muted} size={14} /><Text numberOfLines={1} style={styles.metaText}>{formatDate(trip.start_date)} – {formatDate(trip.end_date)}</Text></View>
    </View>
    <ChevronRight color={tokens.color.muted} size={18} />
  </Pressable>;
}

type DestinationRowProps = { name: string; hint: string; cover?: DestinationCover; category?: string; onPress: () => void };

function DestinationRow({ name, hint, cover, category, onPress }: DestinationRowProps) {
  return <Pressable accessibilityLabel={`Lập kế hoạch cho ${name}`} accessibilityRole="button" onPress={onPress} style={({ pressed }) => [styles.rowCard, pressed && styles.pressed]}>
    <View style={styles.thumb}><VerifiedImage aspectRatio={1} category={cover?.category ?? category} compact fallbackLabel={name} image={cover?.image} /></View>
    <View style={styles.rowCopy}>
      <Text numberOfLines={1} style={styles.rowTitle}>{name}</Text>
      <View style={styles.metaRow}><MapPin color={tokens.color.primary} size={14} /><Text numberOfLines={2} style={styles.metaText}>{hint}</Text></View>
    </View>
    <ChevronRight color={tokens.color.muted} size={18} />
  </Pressable>;
}

function homeErrorMessage(kind: ApiErrorKind): string {
  if (kind === "unauthorized") return "Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại để xem chuyến đi của bạn.";
  if (kind === "validation_error" || kind === "conflict") return "Thông tin trang chủ chưa hợp lệ, hãy tải lại.";
  return "Không thể tải chuyến đi và điểm đến. Hãy thử tải lại.";
}
