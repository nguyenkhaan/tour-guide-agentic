import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { CalendarCheck } from "lucide-react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import type { BookingApi, BookingApproval, BookingHold, BookingRecord, BookingSearch } from "../../api/client/bookingApi";
import { asApiClientError } from "../../api/client/errors";
import { ActionDock } from "../../components/ActionDock";
import { AppButton } from "../../components/AppButton";
import { AppScreen } from "../../components/AppScreen";
import { Badge } from "../../components/Badge";
import { RetryState } from "../../components/AsyncState";
import { ScreenHeader } from "../../components/ScreenHeader";
import { StatusRow } from "../../components/StatusRow";
import type { RootStackParamList } from "../../navigation/types";
import { materialIcon } from "../../theme/icons";
import { tokens } from "../../theme/tokens";
import { useUiLanguage, type UiLanguage } from "../../config/uiLanguage";
import { useAuth } from "../auth/AuthContext";
import { ConfirmDialog } from "../profile/components/ConfirmDialog";
import { SkeletonBlock, SkeletonGroup, SkeletonRowCard } from "../../components/Skeleton";

type Props = NativeStackScreenProps<RootStackParamList, "Booking">;
type Action = { action: "confirm"; quote: BookingHold } | { action: "cancel"; quote: BookingRecord };
type Pending = { selection: Action; key: string; approval?: BookingApproval };

const BookmarkAddedIcon = materialIcon("bookmark-added");
const HelpIcon = materialIcon("help");

const money = (value: number | null | undefined, en = false) =>
  value == null
    ? (en ? "Unverified" : "Chưa xác minh")
    : value.toLocaleString(en ? "en-US" : "vi-VN") + (en ? " VND" : " VNĐ");
const operationKey = () => "booking-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2);

export function BookingScreen({ navigation, route }: Props) {
  const { bookingApi, identity } = useAuth();
  const { language } = useUiLanguage();
  const en = language === "en";
  const header = (
    <ScreenHeader
      backLabel={en ? "Back to itinerary" : "Quay lại lịch trình"}
      onBack={() => navigation.goBack()}
      subtitle={en ? "Trip itinerary" : "Lịch trình chuyến đi"}
      title={en ? "Mock booking" : "Đặt chỗ giả lập"}
      variant="centered"
    />
  );
  return identity ? (
    <BookingFlow
      key={identity.email + ":" + route.params.tripId}
      api={bookingApi}
      header={header}
      onBack={() => navigation.goBack()}
      tripId={route.params.tripId}
    />
  ) : (
    <AppScreen>
      {header}
      <StatusRow label={en ? "Sign in to view mock bookings" : "Đăng nhập để xem đặt chỗ"} variant="muted" />
    </AppScreen>
  );
}

function BookingFlow({ api, tripId, onBack, header }: { api: BookingApi; tripId: string; onBack: () => void; header: ReactNode }) {
  const { language } = useUiLanguage();
  const en = language === "en";
  const [catalog, setCatalog] = useState<BookingSearch | null>(null);
  const [records, setRecords] = useState<BookingRecord[]>([]);
  const [hold, setHold] = useState<BookingHold | null>(null);
  const [selectedOptionId, setSelectedOptionId] = useState<string | null>(null);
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
  const holdNameById = useRef<Record<string, string>>({});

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
        if (!cancelled) {
          setCatalog(search);
          setSelectedOptionId((prev) =>
            prev && search.items.some((item) => item.option_id === prev)
              ? prev
              : (search.items[0]?.option_id ?? null)
          );
        }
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
      if (active.current) {
        const optionName = catalog?.items.find((item) => item.option_id === optionId)?.name;
        if (optionName) holdNameById.current[quote.hold_id] = optionName;
        setHold(quote);
        holdRequest.current = null;
      }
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

  const releaseHold = async () => {
    if (!hold || locked.current) return;
    locked.current = true;
    setBusy(true);
    setError(null);
    try {
      await api.releaseHold(tripId, { hold_id: hold.hold_id });
      if (active.current) {
        pending.current = null;
        setRetry(false);
        setHold(null);
      }
    } catch (failure) {
      if (!active.current) return;
      if (asApiClientError(failure).status === 404) {
        pending.current = null;
        setRetry(false);
        setHold(null);
      } else {
        setError(
          en
            ? "Could not release the hold on the server. Please try again."
            : "Chưa hủy được giữ chỗ trên máy chủ. Hãy thử lại."
        );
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
  const confirmedRecord = records.find((record) => record.status === "confirmed") ?? null;
  const activeOptionId = selectedOptionId ?? catalog?.items[0]?.option_id ?? null;

  const optionNameForRecord = (record: BookingRecord): string => {
    // BookingRecord carries no option name; only a hold made in this session is known for sure.
    return holdNameById.current[record.hold_id] ?? (en ? "Mock accommodation" : "Chỗ nghỉ giả lập");
  };

  const showOptions = !loading && !!catalog && catalog.items.length > 0 && !hold && !confirmedRecord;
  // BK-01/BK-02 use `.dock.white`; BK-03 uses the plain `.dock` (05-on-trip.html).
  const dock = hold ? (
    <ActionDock variant="white">
      <AppButton
        disabled={busy || retry}
        label={en ? "Approve price & book" : "Đồng ý giá và đặt chỗ"}
        onPress={() => setSelection({ action: "confirm", quote: hold })}
      />
      <Pressable accessibilityRole="button" disabled={busy} onPress={() => void releaseHold()} style={styles.dangerTextBtn}>
        <Text style={styles.dangerTextBtnLabel}>{en ? "Release hold" : "Hủy giữ chỗ"}</Text>
      </Pressable>
    </ActionDock>
  ) : confirmedRecord ? (
    <ActionDock>
      <AppButton label={en ? "Back to itinerary" : "Quay lại lịch trình"} onPress={onBack} variant="outline" />
      <Pressable
        accessibilityRole="button"
        disabled={busy || retry}
        onPress={() => setSelection({ action: "cancel", quote: confirmedRecord })}
        style={styles.dangerTextBtn}
      >
        <Text style={styles.dangerTextBtnLabel}>{en ? "Cancel mock booking" : "Hủy đặt chỗ giả lập"}</Text>
      </Pressable>
    </ActionDock>
  ) : showOptions ? (
    <ActionDock variant="white">
      <AppButton
        disabled={!activeOptionId || busy || retry}
        icon={BookmarkAddedIcon}
        label={en ? "Hold mock booking" : "Giữ chỗ giả lập"}
        onPress={() => { if (activeOptionId) void createHold(activeOptionId); }}
        variant="primary"
      />
    </ActionDock>
  ) : undefined;

  return (
    <AppScreen footer={dock}>
      {header}
      <View style={styles.content} testID="booking-screen">
        {/* BK-01 & BK-02 top simulation pill (BK-03 renders "Không có giao dịch thật" inside hero) */}
        {!confirmedRecord ? (
          <View style={styles.simPill}>
            <MaterialIcons color={tokens.color.cautionAmber} name="science" size={16} />
            <Text style={styles.simPillText}>
              {en ? "Simulation only — no real payment" : "Chỉ giả lập, không thanh toán thật"}
            </Text>
          </View>
        ) : null}

        {/* BK-01 2-col stat-strip */}
        {catalog && !hold && !confirmedRecord ? (
          <View style={styles.statStrip}>
            <View style={styles.statCol}>
              <Text style={styles.statVal}>{money(catalog.total_planned_cost_vnd, en)}</Text>
              <Text style={styles.statOver}>{en ? "ESTIMATED TOTAL" : "TỔNG CHI DỰ KIẾN"}</Text>
            </View>
            <View style={styles.statDivider} />
            <View style={styles.statCol}>
              <Text style={[styles.statVal, styles.statValOk]}>{money(catalog.budget_remaining_vnd, en)}</Text>
              <Text style={styles.statOver}>{en ? "REMAINING BUDGET" : "NGÂN SÁCH CÒN LẠI"}</Text>
            </View>
          </View>
        ) : null}

        {loading ? <SkeletonGroup label={en ? "Loading mock booking options…" : "Đang tải lựa chọn đặt chỗ…"}>
        <SkeletonBlock height={64} radius={24} />
        <SkeletonBlock height={20} width="40%" />
        <SkeletonRowCard tile={84} />
        <SkeletonRowCard tile={84} />
      </SkeletonGroup> : null}
        {error ? (
          <View accessibilityRole="alert" style={[styles.banner, styles.bannerAlert]}>
            <MaterialIcons color={tokens.color.alertRed} name="error" size={20} />
            <Text style={[styles.bannerText, styles.alertInk]}>{error}</Text>
          </View>
        ) : null}
        {retry ? <AppButton disabled={busy} label={en ? "Retry request" : "Thử lại giao dịch"} onPress={() => void execute()} /> : null}
        {!loading && !catalog && !retry ? (
          <RetryState
            message={en ? "Reload to check the current status." : "Tải lại để kiểm tra trạng thái hiện tại."}
            onRetry={() => setReload((value) => value + 1)}
            title={en ? "Booking unavailable" : "Đặt chỗ chưa khả dụng"}
          />
        ) : null}
        {!loading && catalog?.items.length === 0 ? (
          <StatusRow label={en ? "No mock options available" : "Không có chỗ giả lập khả dụng"} variant="muted" />
        ) : null}

        {/* BK-03 Confirmed hero + price card */}
        {confirmedRecord ? (
          <>
            <View style={styles.confirmedHero}>
              <View style={styles.confirmedIconTile}>
                <MaterialIcons color={tokens.color.verifiedGreen} name="check-circle" size={32} />
              </View>
              <Text style={styles.confirmedTitle}>{en ? "Mock booking confirmed" : "Đã xác nhận giả lập"}</Text>
              <Text style={styles.confirmedSub}>{optionNameForRecord(confirmedRecord)}</Text>
              <View style={styles.simPill}>
                <MaterialIcons color={tokens.color.cautionAmber} name="science" size={16} />
                <Text style={styles.simPillText}>
                  {en ? "No real transaction" : "Không có giao dịch thật"}
                </Text>
              </View>
            </View>

            <View style={styles.card}>
              <View style={styles.moneyRow}>
                <Text style={styles.moneyKey}>{en ? "Booking price" : "Giá đặt chỗ"}</Text>
                <Text style={styles.moneyVal}>{money(confirmedRecord.price_vnd, en)}</Text>
              </View>
              <View style={styles.divider} />
              <View style={styles.moneyRow}>
                <Text style={styles.moneyKey}>{en ? "Remaining budget" : "Ngân sách còn lại"}</Text>
                <Text style={[styles.moneyVal, styles.statValOk]}>
                  {money(confirmedRecord.budget_remaining_vnd ?? catalog?.budget_remaining_vnd, en)}
                </Text>
              </View>
            </View>
          </>
        ) : null}

        {/* BK-03 Grouped Booking History (`.group` + `.gi`) */}
        {records.length > 0 ? (
          <View style={styles.recordsSection}>
            <Text style={styles.secTitle}>{en ? "Booking history" : "Lịch sử đặt chỗ"}</Text>
            <View style={styles.historyGroup}>
              {records.map((record, idx) => {
                const isConfirmed = record.status === "confirmed";
                const isCancelled = record.status === "cancelled";
                const subLabel = isConfirmed
                  ? (en ? `Confirmed · ${money(record.price_vnd, true)}` : `Xác nhận · ${money(record.price_vnd)}`)
                  : isCancelled
                    ? (en ? "Mock booking cancelled" : "Đã hủy giả lập")
                    : (en ? "Mock hold active" : "Đang giữ chỗ giả lập");
                return (
                  <View
                    key={record.booking_id}
                    style={[styles.historyRow, idx > 0 && styles.historyRowBorder]}
                    testID="booking-record"
                  >
                    <View style={[styles.recordIconTile, isConfirmed ? styles.recordIconOk : styles.recordIconMist]}>
                      <MaterialIcons
                        color={isConfirmed ? tokens.color.verifiedGreen : tokens.color.slateMuted}
                        name="hotel"
                        size={18}
                      />
                    </View>
                    <View style={styles.optionCopy}>
                      <Text numberOfLines={1} style={styles.cardTitle}>{optionNameForRecord(record)}</Text>
                      <Text style={styles.recordMeta}>{subLabel}</Text>
                    </View>
                    <Badge
                      label={isConfirmed ? (en ? "Confirmed" : "Đã xác nhận") : isCancelled ? (en ? "Cancelled" : "Đã hủy") : (en ? "Held" : "Đang giữ")}
                      tone={isConfirmed ? "green" : "neutral"}
                    />
                  </View>
                );
              })}
            </View>
          </View>
        ) : null}

        {/* BK-01 Selectable options + single primary CTA */}
        {showOptions && catalog ? (
          <>
            <Text style={styles.secTitle}>{en ? "Available options" : "Chỗ có thể giữ"}</Text>
            {catalog.items.map((item) => {
              const isSelected = activeOptionId === item.option_id;
              return (
                <Pressable
                  accessibilityRole="radio"
                  accessibilityState={{ selected: isSelected }}
                  key={item.option_id}
                  onPress={() => setSelectedOptionId(item.option_id)}
                  style={[styles.hotelCard, isSelected && styles.hotelCardSelected]}
                  testID={`booking-option-${item.option_id}`}
                >
                  <View style={styles.hotelRow}>
                    <View style={styles.hotelPhoto}>
                      <MaterialIcons color={tokens.color.roamBlue} name="hotel" size={32} />
                    </View>
                    <View style={styles.optionCopy}>
                      <Text numberOfLines={2} style={styles.cardTitle}>{item.name}</Text>
                      {destination ? <Text style={styles.optionSub}>{destination}</Text> : null}
                      {item.price_vnd != null ? (
                        <Text style={styles.hotelPrice}>{money(item.price_vnd, en)}</Text>
                      ) : (
                        <Badge Icon={HelpIcon} label={en ? "Unverified price" : "Giá chưa xác minh"} tone="clay" />
                      )}
                      <View style={styles.policyPill}>
                        <Text numberOfLines={2} style={styles.policyText}>{item.cancellation_policy}</Text>
                      </View>
                    </View>
                  </View>
                </Pressable>
              );
            })}
            <View style={[styles.banner, styles.bannerMist]}>
              <MaterialIcons color={tokens.color.slateMuted} name="info" size={18} />
              <Text style={styles.bannerText}>
                {en ? "No real transaction or reservation is made." : "Không có giao dịch hay đặt chỗ thật nào được thực hiện."}
              </Text>
            </View>
          </>
        ) : null}

        {/* BK-02 Active hold & price approval */}
        {hold ? (
          <>
            <View style={styles.sec}>
              <Text style={styles.secTitle}>{en ? "Current hold" : "Chỗ đang giữ"}</Text>
              <Countdown expiresAt={hold.expires_at} language={language} />
            </View>

            <View style={styles.card} testID="booking-hold">
              <View style={styles.hotelRow}>
                <View style={styles.holdThumb}>
                  <MaterialIcons color={tokens.color.roamBlue} name="hotel" size={26} />
                </View>
                <View style={styles.optionCopy}>
                  <Text style={styles.cardTitle}>{holdOption?.name ?? (en ? "Current hold" : "Chỗ đang giữ")}</Text>
                  <Text style={styles.optionSub}>
                    {`${en ? "Held until" : "Giữ đến"} ${new Date(hold.expires_at).toLocaleTimeString(en ? "en-US" : "vi-VN", { hour: "2-digit", minute: "2-digit" })}`}
                  </Text>
                </View>
              </View>
            </View>

            <View style={styles.card}>
              <View style={styles.moneyRow}>
                <Text style={styles.moneyKey}>{en ? "Hold price" : "Giá giữ chỗ"}</Text>
                <Text style={styles.moneyVal}>{money(hold.price_vnd, en)}</Text>
              </View>
              <View style={styles.moneyRow}>
                <Text style={styles.moneyKey}>{en ? "Cancellation policy" : "Chính sách hủy"}</Text>
                <View style={styles.policyPill}>
                  <Text style={styles.policyText}>{hold.cancellation_policy}</Text>
                </View>
              </View>
              <View style={styles.moneyRow}>
                <Text style={styles.moneyKey}>{en ? "Remaining budget" : "Ngân sách còn lại"}</Text>
                <Text style={styles.moneyVal}>{money(hold.budget_remaining_vnd, en)}</Text>
              </View>
              <View style={styles.divider} />
              <Text style={styles.statOver}>{en ? "TOTAL AFTER BOOKING" : "TỔNG CHI SAU ĐẶT CHỖ"}</Text>
              <View style={styles.totalRow}>
                <Text style={styles.totalPrice}>{money(hold.total_planned_cost_vnd, en)}</Text>
                <Badge
                  label={hold.over_budget ? (en ? "Over budget" : "Vượt ngân sách") : (en ? "Within budget" : "Trong ngân sách")}
                  tone={hold.over_budget ? "red" : "green"}
                />
              </View>
            </View>

            {hold.over_budget ? <StatusRow label={en ? "Total cost exceeds budget" : "Tổng chi vượt ngân sách"} variant="danger" /> : null}
            {hold.price_changed !== "none" ? (
              <View style={[styles.banner, styles.bannerWarn]}>
                <MaterialIcons color={tokens.color.cautionAmber} name="sync-problem" size={20} />
                <View style={styles.bannerCopy}>
                  <Text style={styles.bannerTitleWarn}>
                    {en ? "Price has changed; re-confirmation required" : "Giá đã thay đổi; cần xác nhận lại"}
                  </Text>
                  <Text style={[styles.bannerText, styles.inkSoft]}>
                    {en ? `New price ${money(hold.price_vnd, true)}. Review it before approving.` : `Giá mới ${money(hold.price_vnd)}. Hãy xem lại trước khi đồng ý.`}
                  </Text>
                </View>
              </View>
            ) : null}

            <View style={[styles.banner, styles.bannerInfo]}>
              <MaterialIcons color={tokens.color.roamBlue} name="verified-user" size={20} />
              <Text style={[styles.bannerText, styles.infoInk]}>
                {en ? "You are approving the exact displayed price. Approval is single-use." : "Bạn xác nhận đúng giá đang hiển thị. Phê duyệt chỉ dùng một lần."}
              </Text>
            </View>
          </>
        ) : null}

        <ConfirmDialog
          cancelLabel={en ? "Go back" : "Quay lại"}
          confirmLabel={selection?.action === "cancel" ? (en ? "Approve mock cancellation" : "Đồng ý hủy giả lập") : (en ? "Approve mock price" : "Xác nhận giá giả lập")}
          Icon={CalendarCheck}
          message={selection ? (en
            ? `Price: ${money(selection.quote.price_vnd, true)}. Displayed total cost: ${money(selection.quote.total_planned_cost_vnd, true)}. ${"cancellation_policy" in selection.quote ? selection.quote.cancellation_policy : "Cancel the confirmed booking."}`
            : `Giá: ${money(selection.quote.price_vnd)}. Tổng chi hiện hiển thị: ${money(selection.quote.total_planned_cost_vnd)}. ${"cancellation_policy" in selection.quote ? selection.quote.cancellation_policy : "Hủy đặt chỗ đã xác nhận."}`) : ""}
          onCancel={() => setSelection(null)}
          onConfirm={() => { if (selection) void execute(selection); }}
          title={selection?.action === "cancel" ? (en ? "Confirm mock cancellation" : "Xác nhận hủy giả lập") : (en ? "Confirm mock booking" : "Xác nhận đặt chỗ giả lập")}
          visible={selection !== null}
        />
      </View>
    </AppScreen>
  );
}

/** Live `mm:ss` hold countdown in amber wash pill matching `.count` in 05-on-trip.html. */
function Countdown({ expiresAt, language }: { expiresAt: string; language: UiLanguage }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  const left = Math.max(0, Math.floor((Date.parse(expiresAt) - now) / 1000));
  const label = Number.isNaN(left) ? "--:--" : `${String(Math.floor(left / 60)).padStart(2, "0")}:${String(left % 60).padStart(2, "0")}`;
  return (
    <View accessibilityLabel={language === "en" ? `${label} remaining on hold` : `Còn ${label} giữ chỗ`} style={styles.countdown}>
      <Text style={styles.countdownText}>{language === "en" ? label : `Còn ${label}`}</Text>
    </View>
  );
}

function destinationName(id: string, language: UiLanguage): string {
  return id === "da-lat" ? "Đà Lạt" : id === "nha-trang" ? "Nha Trang" : (language === "en" ? "Destination" : "Điểm đến");
}

const styles = StyleSheet.create({
  content: { gap: 14, paddingBottom: tokens.spacing.xl },
  simPill: {
    alignItems: "center",
    alignSelf: "center",
    backgroundColor: tokens.color.cautionWash,
    borderRadius: tokens.radius.pill,
    flexDirection: "row",
    gap: 6,
    paddingHorizontal: 14,
    paddingVertical: 6
  },
  simPillText: {
    color: tokens.color.cautionAmber,
    fontFamily: tokens.font.bold,
    fontSize: 12.5
  },
  statStrip: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.xl,
    flexDirection: "row",
    paddingVertical: 14,
    ...tokens.shadow.card
  },
  statCol: {
    alignItems: "center",
    flex: 1,
    gap: 4,
    paddingHorizontal: 10
  },
  statDivider: {
    backgroundColor: tokens.color.mist,
    height: 36,
    width: 1
  },
  statVal: {
    color: tokens.color.ink,
    fontFamily: tokens.font.bold,
    fontSize: 15
  },
  statValOk: {
    color: tokens.color.verifiedGreen
  },
  statOver: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.bold,
    fontSize: 10.5,
    letterSpacing: 0.7
  },
  banner: {
    alignItems: "flex-start",
    borderRadius: tokens.radius.lg,
    flexDirection: "row",
    gap: 10,
    paddingHorizontal: 14,
    paddingVertical: 12
  },
  bannerInfo: { backgroundColor: tokens.color.roamBlueWash },
  bannerWarn: { backgroundColor: tokens.color.cautionWash },
  bannerAlert: { backgroundColor: tokens.color.alertWash },
  bannerMist: { backgroundColor: tokens.color.mist },
  bannerText: {
    color: tokens.color.slate,
    flex: 1,
    fontFamily: tokens.font.medium,
    fontSize: 13,
    lineHeight: 19
  },
  infoInk: { color: tokens.color.roamBlueDeep },
  inkSoft: { color: tokens.color.inkSoft },
  bannerCopy: { flex: 1, gap: 2 },
  bannerTitleWarn: { color: tokens.color.cautionAmber, fontFamily: tokens.font.bold, fontSize: 13.5 },
  alertInk: { color: tokens.color.alertRed },
  sec: {
    alignItems: "center",
    flexDirection: "row",
    justifyContent: "space-between",
    marginTop: 4
  },
  secTitle: {
    color: tokens.color.ink,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.title,
    letterSpacing: -0.3
  },
  countdown: {
    backgroundColor: tokens.color.cautionWash,
    borderRadius: tokens.radius.pill,
    paddingHorizontal: 12,
    paddingVertical: 5
  },
  countdownText: {
    color: tokens.color.cautionAmber,
    fontFamily: tokens.font.monoMedium,
    fontSize: 13
  },
  hotelCard: {
    backgroundColor: tokens.color.card,
    borderColor: "transparent",
    borderRadius: tokens.radius.xl,
    borderWidth: 2,
    padding: 12,
    ...tokens.shadow.card
  },
  hotelCardSelected: {
    borderColor: tokens.color.roamBlue
  },
  hotelRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: 12
  },
  // Icon tile instead of a photo: MockBookingOption has no image (plan §2.2 BK-01..03).
  hotelPhoto: {
    alignItems: "center",
    backgroundColor: tokens.color.roamBlueWash,
    borderRadius: tokens.radius.md,
    height: 84,
    justifyContent: "center",
    width: 84
  },
  holdThumb: {
    alignItems: "center",
    backgroundColor: tokens.color.roamBlueWash,
    borderRadius: tokens.radius.md,
    height: 64,
    justifyContent: "center",
    width: 64
  },
  optionCopy: {
    flex: 1,
    gap: 4,
    minWidth: 0
  },
  cardTitle: {
    color: tokens.color.inkSoft,
    fontFamily: tokens.font.bold,
    fontSize: 14.5
  },
  optionSub: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.medium,
    fontSize: 12.5
  },
  hotelPrice: {
    color: tokens.color.ink,
    fontFamily: tokens.font.bold,
    fontSize: 15
  },
  policyPill: {
    alignSelf: "flex-start",
    backgroundColor: tokens.color.mist,
    borderRadius: tokens.radius.pill,
    paddingHorizontal: 10,
    paddingVertical: 3
  },
  policyText: {
    color: tokens.color.slate,
    fontFamily: tokens.font.semibold,
    fontSize: 11.5
  },
  card: {
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.xl,
    gap: 10,
    padding: 18,
    ...tokens.shadow.card
  },
  moneyRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: 12,
    justifyContent: "space-between",
    paddingVertical: 4
  },
  moneyKey: {
    color: tokens.color.slate,
    fontFamily: tokens.font.regular,
    fontSize: 14
  },
  moneyVal: {
    color: tokens.color.inkSoft,
    fontFamily: tokens.font.bold,
    fontSize: 14
  },
  divider: {
    backgroundColor: tokens.color.mist,
    height: 1,
    marginVertical: 4
  },
  totalRow: {
    alignItems: "center",
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
    justifyContent: "space-between"
  },
  totalPrice: {
    color: tokens.color.roamBlue,
    fontFamily: tokens.font.bold,
    fontSize: 22,
    letterSpacing: -0.6
  },
  dangerTextBtn: {
    alignItems: "center",
    justifyContent: "center",
    minHeight: 44
  },
  dangerTextBtnLabel: {
    color: tokens.color.alertRed,
    fontFamily: tokens.font.bold,
    fontSize: 14
  },
  confirmedHero: {
    alignItems: "center",
    gap: 8,
    paddingVertical: 8
  },
  confirmedIconTile: {
    alignItems: "center",
    backgroundColor: tokens.color.verifiedWash,
    borderRadius: tokens.radius.lg,
    height: 56,
    justifyContent: "center",
    width: 56
  },
  confirmedTitle: {
    color: tokens.color.ink,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.headline
  },
  confirmedSub: {
    color: tokens.color.slate,
    fontFamily: tokens.font.medium,
    fontSize: 14
  },
  recordsSection: { gap: 10 },
  historyGroup: {
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.xl,
    overflow: "hidden",
    ...tokens.shadow.card
  },
  historyRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: 12,
    paddingHorizontal: 16,
    paddingVertical: 14
  },
  historyRowBorder: {
    borderTopColor: tokens.color.mist,
    borderTopWidth: 1
  },
  recordIconTile: {
    alignItems: "center",
    borderRadius: 12,
    height: 36,
    justifyContent: "center",
    width: 36
  },
  recordIconOk: { backgroundColor: tokens.color.verifiedWash },
  recordIconMist: { backgroundColor: tokens.color.mist },
  recordMeta: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.medium,
    fontSize: 12.5
  }
});
