import { useEffect, useRef, useState } from "react";
import { StyleSheet, Text, View } from "react-native";
import { BedDouble, CalendarCheck, Clock, Info, Shield, TriangleAlert } from "lucide-react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import type { BookingApi, BookingApproval, BookingHold, BookingRecord, BookingSearch } from "../../api/client/bookingApi";
import { asApiClientError } from "../../api/client/errors";
import { AppButton } from "../../components/AppButton";
import { AppScreen } from "../../components/AppScreen";
import { Badge } from "../../components/Badge";
import { MonoLabel } from "../../components/MonoLabel";
import { SectionHeader } from "../../components/SectionHeader";
import { RetryState, ScreenLoader } from "../../components/AsyncState";
import { ScreenHeader } from "../../components/ScreenHeader";
import { StatusRow } from "../../components/StatusRow";
import type { RootStackParamList } from "../../navigation/types";
import { tokens } from "../../theme/tokens";
import { useUiLanguage, type UiLanguage } from "../../config/uiLanguage";
import { useAuth } from "../auth/AuthContext";
import { ConfirmDialog } from "../profile/components/ConfirmDialog";

type Props = NativeStackScreenProps<RootStackParamList, "Booking">;
type Action = { action: "confirm"; quote: BookingHold } | { action: "cancel"; quote: BookingRecord };
type Pending = { selection: Action; key: string; approval?: BookingApproval };
const money = (value: number | null | undefined, en = false) =>
  value == null
    ? (en ? "Unverified" : "Chưa xác minh")
    : value.toLocaleString(en ? "en-US" : "vi-VN") + (en ? " VND" : " VNĐ");
const operationKey = () => "booking-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2);

export function BookingScreen({ navigation, route }: Props) {
  const { bookingApi, identity } = useAuth();
  const { language } = useUiLanguage();
  const en = language === "en";
  return <AppScreen>
    <ScreenHeader backLabel={en ? "Back to itinerary" : "Quay lại lịch trình"} onBack={() => navigation.goBack()} subtitle={en ? "Trip itinerary" : "Lịch trình chuyến đi"} title={en ? "Mock booking" : "Đặt chỗ giả lập"} />
    {identity ? <BookingFlow key={identity.email + ":" + route.params.tripId} api={bookingApi} tripId={route.params.tripId} />
      : <StatusRow label={en ? "Sign in to view mock bookings" : "Đăng nhập để xem đặt chỗ"} variant="muted" />}
  </AppScreen>;
}

function BookingFlow({ api, tripId }: { api: BookingApi; tripId: string }) {
  const { language } = useUiLanguage();
  const en = language === "en";
  const [catalog, setCatalog] = useState<BookingSearch | null>(null);
  const [records, setRecords] = useState<BookingRecord[]>([]);
  const [hold, setHold] = useState<BookingHold | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reload, setReload] = useState(0);
  const [selection, setSelection] = useState<Action | null>(null);
  const [retry, setRetry] = useState(false);
  const active = useRef(false);
  const locked = useRef(false);
  const pending = useRef<Pending | null>(null);
  const holdRequest = useRef<{ option_id: string; idempotency_key: string } | null>(null);

  useEffect(() => {
    active.current = true;
    let cancelled = false;
    setLoading(true);
    setError(null);
    void (async () => {
      try {
        const history = await api.history(tripId);
        if (cancelled) return;
        setRecords(history.items);
        const search = await api.search(tripId);
        if (!cancelled) setCatalog(search);
      } catch {
        if (!cancelled) setError(en ? "Could not load bookings. Please try again." : "Chưa tải được đặt chỗ. Hãy thử lại.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => { cancelled = true; active.current = false; };
  }, [api, en, tripId, reload]);

  const createHold = async (optionId: string) => {
    if (locked.current) return;
    locked.current = true;
    setBusy(true);
    setError(null);
    if (holdRequest.current?.option_id !== optionId) holdRequest.current = { option_id: optionId, idempotency_key: operationKey() };
    try {
      const quote = await api.hold(tripId, holdRequest.current);
      if (active.current) { setHold(quote); holdRequest.current = null; }
    } catch (failure) {
      if (active.current) {
        if (asApiClientError(failure).kind === "conflict") holdRequest.current = null;
        setError(en ? "Could not place a hold. You can try again; no booking was confirmed." : "Chưa giữ được chỗ. Bạn có thể thử lại; chưa có xác nhận đặt chỗ.");
      }
    } finally {
      locked.current = false;
      if (active.current) setBusy(false);
    }
  };

  const execute = async (chosen?: Action) => {
    if (locked.current) return;
    if (chosen) pending.current = { selection: chosen, key: operationKey() };
    const operation = pending.current;
    if (!operation) return;
    locked.current = true;
    setBusy(true);
    setError(null);
    setSelection(null);
    const { selection: choice, key } = operation;
    try {
      if (!operation.approval) {
        operation.approval = await api.approve(tripId, {
          action: choice.action,
          ...(choice.action === "confirm" ? { hold_id: choice.quote.hold_id } : { booking_id: choice.quote.booking_id }),
          displayed_price_vnd: choice.quote.price_vnd,
          displayed_total_planned_cost_vnd: choice.quote.total_planned_cost_vnd,
          idempotency_key: key + "-approval"
        });
      }
      if (!active.current) return;
      const result = choice.action === "confirm"
        ? await api.confirm(tripId, { hold_id: choice.quote.hold_id, approval_id: operation.approval.approval_id, idempotency_key: key })
        : await api.cancel(tripId, { booking_id: choice.quote.booking_id, approval_id: operation.approval.approval_id, idempotency_key: key });
      if (!active.current) return;
      pending.current = null;
      setRetry(false);
      setHold(null);
      setRecords((items) => [...items.filter((item) => item.booking_id !== result.booking_id), result]);
      setCatalog((current) => current && { ...current, budget_remaining_vnd: result.budget_remaining_vnd, total_planned_cost_vnd: result.total_planned_cost_vnd });
    } catch (failure) {
      if (!active.current) return;
      if (asApiClientError(failure).kind === "conflict") {
        pending.current = null;
        setRetry(false);
        try {
          if (choice.action === "confirm") setHold(await api.refreshHold(tripId, { hold_id: choice.quote.hold_id }));
          else setRecords((await api.history(tripId)).items);
          if (active.current) setError(en ? "Price or status has changed. Please review and confirm again." : "Giá hoặc trạng thái đã đổi. Hãy xem lại và xác nhận lần nữa.");
        } catch {
          if (active.current) { setHold(null); setError(en ? "This hold is no longer available. Reload before selecting an option." : "Phiên giữ chỗ không còn khả dụng. Hãy tải lại trước khi chọn chỗ."); setCatalog(null); }
        }
      } else {
        setRetry(true);
        setError(en ? "Could not verify the result. Retrying will reuse the same request to avoid duplicates." : "Chưa xác minh được kết quả. Thử lại sẽ dùng cùng yêu cầu để tránh ghi nhận hai lần.");
      }
    } finally {
      locked.current = false;
      if (active.current) setBusy(false);
    }
  };

  const holdOption = hold ? catalog?.items.find((item) => item.option_id === hold.option_id) ?? null : null;
  const destination = catalog ? destinationName(catalog.destination_id, language) : null;

  return <View style={styles.content} testID="booking-screen">
    {/* 18-dat-cho-gia-lap */}
    <View style={[styles.alert, styles.alertLime]}>
      <Info color={tokens.color.limeInk} size={22} strokeWidth={1.9} />
      <View style={styles.alertCopy}>
        <Text style={[styles.alertTitle, styles.limeInk]}>{en ? "Simulation only — no real payment" : "Chỉ giả lập, không thanh toán thật"}</Text>
        <Text style={[styles.alertText, styles.limeInk]}>{en ? "No real transaction or reservation is made." : "Không có giao dịch hay đặt chỗ thật nào được thực hiện."}</Text>
      </View>
    </View>
    {catalog ? <View style={styles.summary}>
      <View style={styles.kvRow}><Text style={styles.kvKey}>{en ? "Estimated total cost" : "Tổng chi dự kiến"}</Text><Text style={styles.kvValue}>{money(catalog.total_planned_cost_vnd, en)}</Text></View>
      <View style={[styles.kvRow, styles.kvLast]}><Text style={styles.kvKey}>{en ? "Remaining budget" : "Ngân sách còn lại"}</Text><Text style={styles.kvValue}>{money(catalog.budget_remaining_vnd, en)}</Text></View>
    </View> : null}
    {loading ? <ScreenLoader /> : null}
    {error ? <View accessibilityRole="alert" style={[styles.alert, styles.alertRed]}><TriangleAlert color={tokens.color.redDark} size={22} strokeWidth={1.9} /><Text style={[styles.alertText, styles.redInk]}>{error}</Text></View> : null}
    {retry ? <AppButton label={en ? "Retry request" : "Thử lại giao dịch"} disabled={busy} onPress={() => void execute()} /> : null}
    {!loading && !catalog && !retry ? <RetryState title={en ? "Booking unavailable" : "Đặt chỗ chưa khả dụng"} message={en ? "Reload to check the current status." : "Tải lại để kiểm tra trạng thái hiện tại."} onRetry={() => setReload((value) => value + 1)} /> : null}
    {!loading && catalog?.items.length === 0 ? <StatusRow label={en ? "No mock options available" : "Không có chỗ giả lập khả dụng"} variant="muted" /> : null}

    {records.map((record) => <View key={record.booking_id} style={styles.card} testID="booking-record">
      <View style={styles.cardHead}>
        <Text style={styles.cardTitle}>{(en
          ? { held: "Mock hold active", confirmed: "Mock booking confirmed", cancelled: "Mock booking cancelled" }
          : { held: "Đang giữ chỗ giả lập", confirmed: "Đã xác nhận giả lập", cancelled: "Đã hủy giả lập" })[record.status]}</Text>
        <Badge label={record.status === "confirmed" ? (en ? "Mock" : "Giả lập") : record.status === "cancelled" ? (en ? "Cancelled" : "Đã hủy") : (en ? "Held" : "Đang giữ")} tone={record.status === "confirmed" ? "green" : "neutral"} />
      </View>
      <View style={styles.kvBox}><View style={[styles.kvRow, styles.kvLast]}><Text style={styles.kvKey}>{en ? "Booking price" : "Giá đặt chỗ"}</Text><Text style={styles.price}>{money(record.price_vnd, en)}</Text></View></View>
      {record.status === "confirmed" ? <AppButton label={en ? "Cancel mock booking" : "Hủy đặt chỗ giả lập"} variant="outline" disabled={busy || retry} onPress={() => setSelection({ action: "cancel", quote: record })} /> : null}
    </View>)}

    {!loading && catalog && !hold && !records.some((record) => record.status === "confirmed") ? <>
      <SectionHeader title={en ? "Available options" : "Chỗ có thể giữ"} />
      {catalog.items.map((item) => <View key={item.option_id} style={styles.card}>
        <View style={styles.optionRow}>
          <View style={styles.thumb}><BedDouble color={tokens.color.white} size={26} strokeWidth={1.9} /></View>
          <View style={styles.optionCopy}><Text style={styles.cardTitle}>{item.name}</Text>{destination ? <MonoLabel style={styles.optionMeta}>{destination}</MonoLabel> : null}</View>
        </View>
        <View style={styles.kvBox}>
          <View style={styles.kvRow}><Text style={styles.kvKey}>{en ? "Price" : "Giá"}</Text><Text style={styles.price}>{money(item.price_vnd, en)}</Text></View>
          <View style={[styles.kvRow, styles.kvLast]}><Text style={styles.kvKey}>{en ? "Cancellation policy" : "Chính sách hủy"}</Text><Text style={styles.kvValue}>{item.cancellation_policy}</Text></View>
        </View>
        <AppButton label={en ? "Hold mock booking" : "Giữ chỗ giả lập"} disabled={busy || retry} onPress={() => void createHold(item.option_id)} variant="outline" />
      </View>)}
    </> : null}

    {hold ? <>
      <View style={styles.sec}>
        <Text style={styles.secTitle}>{en ? "Current hold" : "Chỗ đang giữ"}</Text>
        <Countdown expiresAt={hold.expires_at} language={language} />
      </View>
      <View style={[styles.card, styles.holdCard]} testID="booking-hold">
        <View style={styles.optionRow}>
          <View style={styles.thumb}><BedDouble color={tokens.color.white} size={26} strokeWidth={1.9} /></View>
          <View style={styles.optionCopy}><Text style={styles.cardTitle}>{holdOption?.name ?? (en ? "Current hold" : "Chỗ đang giữ")}</Text><MonoLabel style={styles.optionMeta}>{`${en ? "Held until" : "Giữ đến"} ${new Date(hold.expires_at).toLocaleTimeString(en ? "en-US" : "vi-VN", { hour: "2-digit", minute: "2-digit" })}`}</MonoLabel></View>
        </View>
        <View style={styles.kvBox}>
          <View style={styles.kvRow}><Text style={styles.kvKey}>{en ? "Hold price" : "Giá giữ chỗ"}</Text><Text style={styles.price}>{money(hold.price_vnd, en)}</Text></View>
          <View style={styles.kvRow}><Text style={styles.kvKey}>{en ? "Cancellation policy" : "Chính sách hủy"}</Text><Text style={styles.kvValue}>{hold.cancellation_policy}</Text></View>
          <View style={styles.kvRow}><Text style={styles.kvKey}>{en ? "Total after booking" : "Tổng chi sau đặt chỗ"}</Text><Text style={styles.kvValue}>{money(hold.total_planned_cost_vnd, en)}</Text></View>
          <View style={[styles.kvRow, styles.kvLast]}><Text style={styles.kvKey}>{en ? "Remaining budget" : "Ngân sách còn lại"}</Text><Text style={styles.kvValue}>{money(hold.budget_remaining_vnd, en)}</Text></View>
        </View>
      </View>
      {hold.over_budget ? <StatusRow label={en ? "Total cost exceeds budget" : "Tổng chi vượt ngân sách"} /> : null}
      {hold.price_changed !== "none" ? <StatusRow label={en ? "Price has changed; re-confirmation required" : "Giá đã thay đổi; cần xác nhận lại"} /> : null}
      <View style={[styles.alert, styles.alertSky]}>
        <Shield color={tokens.color.skyDark} size={22} strokeWidth={1.9} />
        <Text style={[styles.alertText, styles.skyInk]}>{en ? "You are approving the exact displayed price. Approval is single-use." : "Bạn xác nhận đúng giá đang hiển thị. Phê duyệt chỉ dùng một lần."}</Text>
      </View>
      <AppButton label={en ? "Approve price & book" : "Đồng ý giá và đặt chỗ"} disabled={busy || retry} onPress={() => setSelection({ action: "confirm", quote: hold })} style={styles.primaryAction} />
      <AppButton label={en ? "Release hold" : "Hủy giữ chỗ"} disabled={busy} onPress={() => setHold(null)} variant="outline" />
    </> : null}
    <ConfirmDialog visible={selection !== null} Icon={CalendarCheck} title={selection?.action === "cancel" ? (en ? "Confirm mock cancellation" : "Xác nhận hủy giả lập") : (en ? "Confirm mock booking" : "Xác nhận đặt chỗ giả lập")}
      message={selection ? (en
        ? `Price: ${money(selection.quote.price_vnd, true)}. Displayed total cost: ${money(selection.quote.total_planned_cost_vnd, true)}. ${"cancellation_policy" in selection.quote ? selection.quote.cancellation_policy : "Cancel the confirmed booking."}`
        : `Giá: ${money(selection.quote.price_vnd)}. Tổng chi hiện hiển thị: ${money(selection.quote.total_planned_cost_vnd)}. ${"cancellation_policy" in selection.quote ? selection.quote.cancellation_policy : "Hủy đặt chỗ đã xác nhận."}`) : ""}
      confirmLabel={selection?.action === "cancel" ? (en ? "Approve mock cancellation" : "Đồng ý hủy giả lập") : (en ? "Approve mock price" : "Xác nhận giá giả lập")} cancelLabel={en ? "Go back" : "Quay lại"}
      onConfirm={() => { if (selection) void execute(selection); }} onCancel={() => setSelection(null)} />
  </View>;
}

/** Live `mm:ss` hold countdown in a clay badge; `00:00` once the hold expired. */
function Countdown({ expiresAt, language }: { expiresAt: string; language: UiLanguage }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  const left = Math.max(0, Math.floor((Date.parse(expiresAt) - now) / 1000));
  const label = Number.isNaN(left) ? "--:--" : `${String(Math.floor(left / 60)).padStart(2, "0")}:${String(left % 60).padStart(2, "0")}`;
  return <View accessibilityLabel={language === "en" ? `${label} remaining on hold` : `Còn ${label} giữ chỗ`} style={styles.countdown}><Clock color={tokens.color.clay} size={13} strokeWidth={2} /><Text style={styles.countdownText}>{label}</Text></View>;
}

function destinationName(id: string, language: UiLanguage): string {
  return id === "da-lat" ? "Đà Lạt" : id === "nha-trang" ? "Nha Trang" : (language === "en" ? "Destination" : "Điểm đến");
}

const styles = StyleSheet.create({
  content: { gap: 14, paddingBottom: tokens.spacing.xl },
  alert: { borderRadius: tokens.radius.alert, flexDirection: "row", gap: 12, paddingHorizontal: 16, paddingVertical: 14 },
  alertLime: { backgroundColor: tokens.color.limeSoft },
  alertSky: { backgroundColor: tokens.color.skySoft },
  alertRed: { backgroundColor: tokens.color.redSoft },
  alertCopy: { flex: 1 },
  alertTitle: { fontFamily: tokens.font.bold, fontSize: 14, marginBottom: 2 },
  alertText: { flex: 1, fontFamily: tokens.font.regular, fontSize: 13, lineHeight: 18.9 },
  limeInk: { color: tokens.color.limeInk },
  skyInk: { color: tokens.color.skyDark },
  redInk: { color: tokens.color.redDark },
  summary: { backgroundColor: tokens.color.card, borderRadius: tokens.radius.xl, paddingHorizontal: 18, paddingVertical: 4, ...tokens.shadow.card },
  sec: { alignItems: "center", flexDirection: "row", justifyContent: "space-between", marginTop: 16 },
  secTitle: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: tokens.type.section, letterSpacing: -0.3 },
  countdown: { alignItems: "center", backgroundColor: tokens.color.claySoft, borderRadius: tokens.radius.pill, flexDirection: "row", gap: 5, paddingHorizontal: 10, paddingVertical: 5 },
  countdownText: { color: tokens.color.clay, fontFamily: tokens.font.monoSemibold, fontSize: 11.5 },
  card: { backgroundColor: tokens.color.card, borderRadius: tokens.radius.xl, gap: 10, padding: 18, ...tokens.shadow.card },
  holdCard: { padding: 10 },
  cardHead: { alignItems: "center", flexDirection: "row", gap: 10, justifyContent: "space-between" },
  cardTitle: { color: tokens.color.ink, flexShrink: 1, fontFamily: tokens.font.bold, fontSize: 16 },
  optionRow: { alignItems: "center", flexDirection: "row", gap: 14 },
  thumb: { alignItems: "center", backgroundColor: "#B8A88E", borderRadius: 18, height: 84, justifyContent: "center", width: 84 },
  optionCopy: { flex: 1, minWidth: 0 },
  optionMeta: { marginTop: 4 },
  kvBox: { paddingHorizontal: 8, paddingTop: 4 },
  kvRow: { borderBottomColor: tokens.color.line, borderBottomWidth: 1, flexDirection: "row", gap: 12, justifyContent: "space-between", paddingVertical: 13 },
  kvLast: { borderBottomWidth: 0 },
  kvKey: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: 14 },
  kvValue: { color: tokens.color.ink, flexShrink: 1, fontFamily: tokens.font.semibold, fontSize: 14, textAlign: "right" },
  price: { color: tokens.color.ink, fontFamily: tokens.font.monoSemibold, fontSize: 20 },
  primaryAction: { marginTop: 6 }
});
