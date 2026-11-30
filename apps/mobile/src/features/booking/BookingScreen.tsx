import { useEffect, useRef, useState } from "react";
import { StyleSheet, Text, View } from "react-native";
import { CalendarCheck } from "lucide-react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import type { BookingApi, BookingApproval, BookingHold, BookingRecord, BookingSearch } from "../../api/client/bookingApi";
import { asApiClientError } from "../../api/client/errors";
import { AppButton } from "../../components/AppButton";
import { AppScreen } from "../../components/AppScreen";
import { RetryState, ScreenLoader } from "../../components/AsyncState";
import { ScreenHeader } from "../../components/ScreenHeader";
import { StatusRow } from "../../components/StatusRow";
import type { RootStackParamList } from "../../navigation/types";
import { tokens } from "../../theme/tokens";
import { useAuth } from "../auth/AuthContext";
import { ConfirmDialog } from "../profile/components/ConfirmDialog";

type Props = NativeStackScreenProps<RootStackParamList, "Booking">;
type Action = { action: "confirm"; quote: BookingHold } | { action: "cancel"; quote: BookingRecord };
type Pending = { selection: Action; key: string; approval?: BookingApproval };
const money = (value: number | null | undefined) => value == null ? "Chưa xác minh" : value.toLocaleString("vi-VN") + " VNĐ";
const operationKey = () => "booking-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2);

export function BookingScreen({ navigation, route }: Props) {
  const { bookingApi, identity } = useAuth();
  return <AppScreen>
    <ScreenHeader title="Đặt chỗ giả lập" backLabel="Quay lại lịch trình" onBack={() => navigation.goBack()} />
    {identity ? <BookingFlow key={identity.email + ":" + route.params.tripId} api={bookingApi} tripId={route.params.tripId} />
      : <StatusRow label="Đăng nhập để xem đặt chỗ" variant="muted" />}
  </AppScreen>;
}

function BookingFlow({ api, tripId }: { api: BookingApi; tripId: string }) {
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
        if (!cancelled) setError("Chưa tải được đặt chỗ. Hãy thử lại.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => { cancelled = true; active.current = false; };
  }, [api, tripId, reload]);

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
        setError("Chưa giữ được chỗ. Bạn có thể thử lại; chưa có xác nhận đặt chỗ.");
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
          if (active.current) setError("Giá hoặc trạng thái đã đổi. Hãy xem lại và xác nhận lần nữa.");
        } catch {
          if (active.current) { setHold(null); setError("Phiên giữ chỗ không còn khả dụng. Hãy tải lại trước khi chọn chỗ."); setCatalog(null); }
        }
      } else {
        setRetry(true);
        setError("Chưa xác minh được kết quả. Thử lại sẽ dùng cùng yêu cầu để tránh ghi nhận hai lần.");
      }
    } finally {
      locked.current = false;
      if (active.current) setBusy(false);
    }
  };

  return <View style={styles.content} testID="booking-screen">
    <StatusRow label="Chỉ giả lập, không thanh toán thật" variant="muted" />
    {catalog ? <>
      <Text style={styles.title}>{catalog.destination_id}</Text>
      <Text style={styles.body}>Tổng chi dự kiến: {money(catalog.total_planned_cost_vnd)}</Text>
      <Text style={styles.body}>Ngân sách còn lại: {money(catalog.budget_remaining_vnd)}</Text>
    </> : null}
    {loading ? <ScreenLoader /> : null}
    {error ? <View accessibilityRole="alert"><Text style={styles.error}>{error}</Text></View> : null}
    {retry ? <AppButton label="Thử lại giao dịch" disabled={busy} onPress={() => void execute()} /> : null}
    {!loading && !catalog && !retry ? <RetryState title="Đặt chỗ chưa khả dụng" message="Tải lại để kiểm tra trạng thái hiện tại." onRetry={() => setReload((value) => value + 1)} /> : null}
    {!loading && catalog?.items.length === 0 ? <StatusRow label="Không có chỗ giả lập khả dụng" variant="muted" /> : null}
    {records.map((record) => <View key={record.booking_id} style={styles.card} testID="booking-record">
      <Text style={styles.title}>{{ held: "Đang giữ chỗ giả lập", confirmed: "Đã xác nhận giả lập", cancelled: "Đã hủy giả lập" }[record.status]}</Text>
      <Text style={styles.body}>Giá đặt chỗ: {money(record.price_vnd)}</Text>
      {record.status === "confirmed" ? <AppButton label="Hủy đặt chỗ giả lập" variant="outline" disabled={busy || retry} onPress={() => setSelection({ action: "cancel", quote: record })} /> : null}
    </View>)}
    {!loading && catalog && !hold && !records.some((record) => record.status === "confirmed") ? catalog.items.map((item) => <View key={item.option_id} style={styles.card}>
      <Text style={styles.title}>{item.name}</Text><Text style={styles.price}>{money(item.price_vnd)}</Text>
      <Text style={styles.body}>{item.cancellation_policy}</Text>
      <AppButton label="Giữ chỗ giả lập" disabled={busy || retry} onPress={() => void createHold(item.option_id)} />
    </View>) : null}
    {hold ? <View style={styles.card} testID="booking-hold">
      <Text style={styles.title}>Chỗ đang giữ</Text><Text style={styles.price}>{money(hold.price_vnd)}</Text>
      <Text style={styles.body}>{hold.cancellation_policy}</Text>
      <Text style={styles.body}>Tổng chi sau đặt chỗ: {money(hold.total_planned_cost_vnd)}</Text>
      <Text style={styles.body}>Ngân sách còn lại: {money(hold.budget_remaining_vnd)}</Text>
      <Text style={styles.body}>Giữ đến {new Date(hold.expires_at).toLocaleTimeString("vi-VN")}</Text>
      {hold.over_budget ? <StatusRow label="Tổng chi vượt ngân sách" /> : null}
      {hold.price_changed !== "none" ? <StatusRow label="Giá đã thay đổi; cần xác nhận lại" /> : null}
      <AppButton label="Xem và xác nhận đặt chỗ" disabled={busy || retry} onPress={() => setSelection({ action: "confirm", quote: hold })} />
    </View> : null}
    <ConfirmDialog visible={selection !== null} Icon={CalendarCheck} title={selection?.action === "cancel" ? "Xác nhận hủy giả lập" : "Xác nhận đặt chỗ giả lập"}
      message={selection ? `Giá: ${money(selection.quote.price_vnd)}. Tổng chi hiện hiển thị: ${money(selection.quote.total_planned_cost_vnd)}. ${"cancellation_policy" in selection.quote ? selection.quote.cancellation_policy : "Hủy đặt chỗ đã xác nhận."}` : ""}
      confirmLabel={selection?.action === "cancel" ? "Đồng ý hủy giả lập" : "Đồng ý giá và đặt chỗ"} cancelLabel="Quay lại"
      onConfirm={() => { if (selection) void execute(selection); }} onCancel={() => setSelection(null)} />
  </View>;
}

const styles = StyleSheet.create({
  content: { gap: tokens.spacing.md, paddingBottom: tokens.spacing.xl },
  card: { gap: tokens.spacing.sm, padding: tokens.spacing.md, borderWidth: 1, borderColor: tokens.color.borderSubtle, borderRadius: tokens.radius.lg, backgroundColor: tokens.color.surface },
  title: { color: tokens.color.text, fontSize: tokens.type.body, fontWeight: "700" },
  body: { color: tokens.color.textSecondary, fontSize: tokens.type.supporting },
  price: { color: tokens.color.primary, fontSize: tokens.type.body, fontWeight: "700" },
  error: { color: tokens.color.danger, fontSize: tokens.type.supporting }
});
