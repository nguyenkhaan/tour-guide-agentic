import { ArrowRight, CalendarDays, Compass } from "lucide-react-native";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Pressable, Text, View, useWindowDimensions } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import { CommonActions } from "@react-navigation/native";

import { asApiClientError, type ApiErrorKind } from "../../api/client/errors";
import type { DestinationSummary, TripResponse } from "../../api/client/tourGuideApi";
import { AppButton } from "../../components/AppButton";
import { AppScreen } from "../../components/AppScreen";
import { BottomNavigator, type FooterTab } from "../../components/BottomNavigator";
import { EmptyState, RetryState, ScreenLoader } from "../../components/AsyncState";
import { navigateFooterTab, startTripFlow } from "../../navigation/footerNavigation";
import type { RootStackParamList } from "../../navigation/types";
import { tokens } from "../../theme/tokens";
import { useAuth } from "../auth/AuthContext";
import { styles } from "./HomeScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "Home">;
type LoadState = "loading" | "ready" | ApiErrorKind;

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

const destinationLabel = (destination: DestinationSummary) => destination.name_vi || destination.name_en || destination.destination_id;
const formatDate = (date: string | null) => date ? date.split("-").reverse().join("/") : "Ngày chưa xác minh";

export function HomeScreen({ navigation }: Props) {
  const { api } = useAuth();
  const { width: viewportWidth } = useWindowDimensions();
  const [destinations, setDestinations] = useState<DestinationSummary[]>([]);
  const [trips, setTrips] = useState<TripResponse[]>([]);
  const [state, setState] = useState<LoadState>("loading");
  const [attempt, setAttempt] = useState(0);
  const load = useCallback(async () => {
    setState("loading");
    try {
      const [destinationResponse, tripResponse] = await Promise.all([api.getDestinations(), api.listTrips()]);
      setDestinations(destinationResponse.items);
      setTrips(tripResponse.items);
      setState("ready");
    } catch (error) {
      setState(asApiClientError(error).kind);
    }
  }, [api]);
  useEffect(() => { void load(); }, [attempt, load]);

  const priorityTrip = useMemo(() => selectPriorityTrip(trips), [trips]);
  const selectTab = (tab: FooterTab) => navigateFooterTab(navigation, tab, "explore");
  const openTrip = (tripId: string) => navigation.getParent()?.dispatch(CommonActions.navigate({ name: "PlanTab", params: { screen: "ItineraryResult", params: { tripId } } }));
  const openPlans = () => navigateFooterTab(navigation, "plan", "explore");

  return <AppScreen footer={<BottomNavigator activeTab="explore" onSelect={selectTab} />}>
    <View style={styles.container} testID="home-screen">
      <View style={styles.hero}><Text style={styles.heroEyebrow}>Tourguide agent</Text><Text style={styles.heroTitle}>Đi đâu cũng có kế hoạch.</Text><Text style={styles.heroSubtitle}>Khám phá điểm đến đã kiểm duyệt, rồi để AI ghép thành hành trình vừa sức bạn.</Text><AppButton fullWidth={false} label="Tạo chuyến đi mới" onPress={() => startTripFlow(navigation)} variant="soft" /></View>
      {state === "loading" ? <ScreenLoader label="Đang chuẩn bị trang chủ…" /> : null}
      {state !== "loading" && state !== "ready" ? <RetryState actionLabel="Tải lại" message={homeErrorMessage(state)} onRetry={() => setAttempt((value) => value + 1)} title="Trang chủ tạm thời chưa khả dụng" /> : null}
      {state === "ready" ? <>
        <View style={[styles.sectionHeader, viewportWidth < 390 && styles.sectionHeaderNarrow]}>
          <Text style={styles.sectionTitle}>{priorityTrip ? "Tiếp tục hành trình" : "Bắt đầu khám phá"}</Text>
          <Pressable accessibilityRole="button" onPress={openPlans} style={viewportWidth < 390 && styles.sectionLinkNarrow}>
            <Text style={styles.link}>Tất cả kế hoạch</Text>
          </Pressable>
        </View>
        {priorityTrip ? <PriorityTripCard onPress={() => openTrip(priorityTrip.trip_id)} trip={priorityTrip} /> : <EmptyState message="Tạo một lịch trình đầu tiên cho Đà Lạt hoặc Nha Trang." title="Chưa có kế hoạch đang hoạt động" />}
        <View style={[styles.sectionHeader, viewportWidth < 390 && styles.sectionHeaderNarrow]}>
          <Text style={styles.sectionTitle}>Chọn điểm đến</Text>
          <Text style={[styles.link, viewportWidth < 390 && styles.sectionLinkNarrow]}>Đà Lạt · Nha Trang</Text>
        </View>
        {!destinations.length ? <Text style={styles.unavailable}>Danh sách điểm đến chưa khả dụng.</Text> : <View style={styles.destinationGrid}>{destinations.slice(0, 2).map((destination) => <Pressable accessibilityRole="button" key={destination.destination_id} onPress={() => startTripFlow(navigation, destination.destination_id)} style={styles.destinationCard}><View style={styles.destinationBadge}><Compass color={tokens.color.primary} size={18} /></View><Text style={styles.destinationName}>{destinationLabel(destination)}</Text><Text style={styles.destinationHint}>Xây lịch trình theo nhịp của bạn</Text></Pressable>)}</View>}
      </> : null}
    </View>
  </AppScreen>;
}

function PriorityTripCard({ onPress, trip }: { onPress: () => void; trip: TripResponse }) {
  const destination = trip.destination_id === "nha-trang" ? "Nha Trang" : trip.destination_id === "da-lat" ? "Đà Lạt" : trip.requested_destination ?? "Điểm đến";
  const status = trip.status === "in_progress" ? "Đang đi" : trip.status === "planned" ? "Đã lên lịch" : "Bản nháp";
  return <View style={styles.tripCard} testID="home-priority-trip"><View style={styles.tripTop}><View style={styles.tripIcon}><CalendarDays color={tokens.color.primary} size={21} /></View><View style={styles.tripCopy}><Text style={styles.tripDestination}>{status} · {destination}</Text><Text numberOfLines={1} style={styles.tripTitle}>{trip.title ?? `Chuyến đi ${destination}`}</Text><Text style={styles.tripMeta}>{formatDate(trip.start_date)} – {formatDate(trip.end_date)}</Text></View></View><Pressable accessibilityRole="button" onPress={onPress} style={styles.tripAction}><Text style={styles.tripActionText}>{trip.status === "draft" ? "Tiếp tục tạo" : "Mở lịch trình"}</Text><ArrowRight color={tokens.color.primary} size={16} /></Pressable></View>;
}

function homeErrorMessage(kind: ApiErrorKind): string {
  if (kind === "unauthorized") return "Phiên đăng nhập đã hết hạn.";
  if (kind === "validation_error" || kind === "conflict") return "Thông tin trang chủ chưa hợp lệ, hãy tải lại.";
  return "Không thể tải kế hoạch và điểm đến. Dữ liệu chưa được thay thế bằng nội dung giả.";
}
