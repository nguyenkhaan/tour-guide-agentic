import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { useIsFocused } from "@react-navigation/native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import { useCallback, useEffect, useRef, useState } from "react";
import { Pressable, ScrollView, Text, View } from "react-native";

import { asApiClientError } from "../../../api/client/errors";
import type { CreateMemory, createMemoryApi, MemoryItem, UpdateMemory } from "../../../api/client/memoryApi";
import type { TourGuideApi } from "../../../api/client/tourGuideApi";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { EmptyState, RetryState } from "../../../components/AsyncState";
import { BottomNavigator } from "../../../components/BottomNavigator";
import { ChoiceChip } from "../../../components/FormControls";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { navigateFooterTab } from "../../../navigation/footerNavigation";
import type { RootStackParamList } from "../../../navigation/types";
import { materialIcon, type MaterialIconName } from "../../../theme/icons";
import { tokens } from "../../../theme/tokens";
import { useAuth } from "../../auth/AuthContext";
import { destinationLabel } from "../../guide/guideCatalog";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { useMemorySuggestion } from "../components/MemorySuggestionDialog";
import { CreateMemoryForm } from "../components/CreateMemoryForm";
import { formatMemoryDate, memoryTitle, MemoryValueEditor, normalizeMemoryValue } from "../components/MemoryValueEditor";
import { styles } from "./MemoryListScreen.styles";
import { SkeletonList } from "../../../components/Skeleton";

type Props = NativeStackScreenProps<RootStackParamList, "MemoryList">;
const EditIcon = materialIcon("edit");
const DeleteIcon = materialIcon("delete-outline");
const ConsentIcon = materialIcon("health-and-safety");
type MemoryApi = ReturnType<typeof createMemoryApi>;
type Edit = { item: MemoryItem; value: MemoryItem["value"]; key: string };
type Notice = { message: string; error?: boolean };
const kindLabels: Record<MemoryItem["kind"], string> = {
  dietary_allergy: "Sức khỏe", food_preference: "Ăn uống", pace: "Nhịp độ",
  mobility: "Di chuyển", visited_poi: "Địa điểm", general_note: "Ghi chú"
};
type MemoryGroup = "all" | "food" | "move" | "health";
const groupLabels: Record<MemoryGroup, string> = { all: "Tất cả", food: "Ăn uống", move: "Di chuyển", health: "Sức khỏe" };
const memoryGroups: Record<Exclude<MemoryGroup, "all">, ReadonlyArray<MemoryItem["kind"]>> = {
  food: ["food_preference"], move: ["mobility", "pace"], health: ["dietary_allergy"]
};

function writeKey(): string {
  return "memory-edit-" + (globalThis.crypto?.randomUUID?.() ??
    Date.now().toString(36) + "-" + Math.random().toString(36).slice(2));
}

function memoryError(error: unknown): string {
  const apiError = asApiClientError(error);
  if (apiError.kind === "unauthorized") return "Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại.";
  if (apiError.status === 403) return "Bạn không có quyền truy cập dữ liệu này.";
  if (apiError.kind === "validation_error") return "Nội dung không hợp lệ. Hãy kiểm tra lại thông tin đã nhập.";
  if (apiError.kind === "unavailable") return "Không thể kết nối máy chủ. Hãy thử lại.";
  return "Không thể hoàn tất thao tác. Hãy thử lại.";
}

export function MemoryListScreen({ navigation, route }: Props) {
  const { identity, memoryApi, api } = useAuth();
  const focused = useIsFocused();
  return <AppScreen footer={<BottomNavigator activeTab="profile" onSelect={(tab) => navigateFooterTab(navigation, tab, "profile")} />}>
    {focused && identity
      ? <MemoryList key={identity.email} api={memoryApi} catalogApi={api} onBack={() => navigation.goBack()} proposalIds={route.params?.proposalIds} />
      : <ScreenHeader onBack={() => navigation.goBack()} title="Sở thích đã ghi nhớ" variant="centered" />}
  </AppScreen>;
}

function MemoryList({ api, catalogApi, proposalIds, onBack }: { api: MemoryApi; catalogApi: TourGuideApi; proposalIds?: string[]; onBack: () => void }) {
  const { offer, dialog } = useMemorySuggestion();
  const [items, setItems] = useState<MemoryItem[]>([]);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [busy, setBusy] = useState(true);
  const [listError, setListError] = useState<string | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [openId, setOpenId] = useState<string | null>(null);
  const [edit, setEdit] = useState<Edit | null>(null);
  const [creating, setCreating] = useState(false);
  const [pendingDelete, setPendingDelete] = useState<MemoryItem | null>(null);
  const [consentOpen, setConsentOpen] = useState(false);
  const [group, setGroup] = useState<MemoryGroup>("all");
  const session = useRef<AbortController | null>(null);
  const pending = useRef(false);

  const clearList = useCallback(() => {
    setLoaded(false);
    setItems([]);
    setNextCursor(null);
    setOpenId(null);
    setEdit(null);
    setCreating(false);
    setConsentOpen(false);
    setPendingDelete(null);
  }, []);

  const readPage = useCallback(async (cursor: string | null, signal: AbortSignal) => {
    setListError(null);
    try {
      const page = await api.listMemory(cursor ? { cursor } : {}, signal);
      if (signal.aborted) return;
      setItems((current) => cursor
        ? [...current, ...page.items.filter((item) => !current.some((saved) => saved.memory_id === item.memory_id))]
        : page.items);
      setNextCursor(page.has_more ? page.next_cursor ?? null : null);
      setLoaded(true);
    } catch (error) {
      if (signal.aborted) return;
      const status = asApiClientError(error).status;
      if (!cursor || status === 401 || status === 403) clearList();
      setListError(memoryError(error));
    }
  }, [api, clearList]);

  const run = useCallback(async (action: (signal: AbortSignal) => Promise<void>) => {
    const signal = session.current?.signal;
    if (!signal || signal.aborted || pending.current) return;
    pending.current = true;
    setBusy(true);
    try {
      await action(signal);
    } finally {
      if (!signal.aborted) {
        pending.current = false;
        setBusy(false);
      }
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    session.current = controller;
    pending.current = false;
    void run((signal) => readPage(null, signal));
    return () => controller.abort();
  }, [readPage, run]);

  const refreshAfterProposal = useCallback(() => {
    void run((signal) => readPage(null, signal));
  }, [run, readPage]);

  useEffect(() => {
    if (!proposalIds?.length) return;
    let active = true;
    void Promise.allSettled([...new Set(proposalIds)].map((id) => api.getMemoryProposal(id))).then((results) => {
      if (!active) return;
      const proposals = results.flatMap((result) => result.status === "fulfilled" ? [result.value] : []);
      if (results.some((result) => result.status === "rejected")) {
        setNotice({ error: true, message: "Một số đề xuất không còn khả dụng hoặc chưa tải được." });
      }
      if (proposals.length) offer({ status: "proposed", proposals, message: "" }, refreshAfterProposal);
    });
    return () => { active = false; };
  }, [api, offer, proposalIds, refreshAfterProposal]);

  const suggest = (statement: string) => void run(async (signal) => {
    try {
      const result = await api.proposeMemory({ statement, scope: "global" });
      if (signal.aborted) return;
      setCreating(false);
      offer(result, refreshAfterProposal);
    } catch (error) {
      if (!signal.aborted) setNotice({ message: memoryError(error), error: true });
    }
  });

  const mutate = async (action: (signal: AbortSignal) => Promise<void>, create = false) => {
    await run(async (signal) => {
      setNotice(null);
      try {
        await action(signal);
      } catch (error) {
        if (signal.aborted) return;
        const apiError = asApiClientError(error);
        if (apiError.status === 401 || apiError.status === 403) {
          clearList();
          setListError(memoryError(error));
        } else if (apiError.kind === "conflict" || apiError.status === 404) {
          clearList();
          setNotice({ error: true, message: apiError.kind === "conflict"
            ? create
              ? "Sở thích mới mâu thuẫn với mục đã lưu. Hãy xem danh sách mới nhất và chọn Sửa nếu muốn cập nhật."
              : "Không thể lưu do xung đột. Hãy kiểm tra danh sách mới nhất rồi sửa lại nếu cần."
            : "Sở thích đã hết hạn hoặc không còn khả dụng." });
          await readPage(null, signal);
        } else {
          setNotice({ error: true, message: memoryError(error) });
        }
      }
    });
  };

  const addItem = (body: CreateMemory, key: string) => {
    void mutate(async (signal) => {
      const saved = await api.createMemory(body, key, signal);
      if (signal.aborted) return;
      setItems((current) => current.some((item) => item.memory_id === saved.memory_id)
        ? current.map((item) => item.memory_id === saved.memory_id ? saved : item)
        : [saved, ...current]);
      setCreating(false);
      setOpenId(saved.memory_id);
      setNotice({ message: "Đã lưu sở thích." });
    }, true);
  };

  const save = (consent: boolean) => {
    if (!edit || (edit.item.sensitivity === "sensitive" && !consent)) return;
    const value = normalizeMemoryValue(edit.value);
    if (!value) {
      setNotice({ error: true, message: "Hãy kiểm tra nội dung và ngày đã nhập." });
      return;
    }
    const { memory_id, kind, scope, destination_id, sensitivity, updated_at } = edit.item;
    const body: UpdateMemory = {
      kind, scope, destination_id, sensitivity, value, expected_updated_at: updated_at,
      source: "Người dùng chỉnh sửa trong Hồ sơ.",
      consent_to_sensitive_storage: consent
    };
    void mutate(async (signal) => {
      const updated = await api.updateMemory(memory_id, body, edit.key, signal);
      if (signal.aborted) return;
      setItems((current) => current.map((item) => item.memory_id === memory_id ? updated : item));
      setEdit(null);
      setNotice({ message: "Đã lưu thay đổi." });
    });
  };

  const deleteItem = () => {
    if (!pendingDelete) return;
    const id = pendingDelete.memory_id;
    setPendingDelete(null);
    void mutate(async (signal) => {
      await api.deleteMemory(id, signal);
      if (signal.aborted) return;
      setItems((current) => current.filter((item) => item.memory_id !== id));
      setOpenId(null);
      setNotice({ message: "Đã xóa sở thích." });
    });
  };

  const renderItem = (item: MemoryItem) => {
    const open = openId === item.memory_id;
    const editing = edit?.item.memory_id === item.memory_id ? edit : null;
    const sensitive = item.sensitivity === "sensitive";
    const expiry = formatMemoryDate(item.expires_at);
    const scope = item.scope === "global" ? "Mọi chuyến đi" : destinationLabel(item.destination_id ?? "");
    const label = kindLabels[item.kind];
    return <View key={item.memory_id} style={[styles.card, sensitive && styles.cardSensitive]} testID={"memory-" + item.memory_id}>
      <Pressable accessibilityLabel={memoryTitle(item.value)} accessibilityRole="button" accessibilityState={{ expanded: open, disabled: busy || creating }}
        disabled={busy || creating} onPress={() => { setOpenId(open ? null : item.memory_id); setEdit(null); }}>
        <View style={styles.cardHead}>
          <View style={styles.overlineRow}>
            {sensitive ? <MaterialIcons color={tokens.color.alertRed} name="lock" size={13} /> : null}
            <Text style={[styles.overline, sensitive && styles.overlineSensitive]}>{sensitive ? `${label} · nhạy cảm` : label}</Text>
          </View>
          <MaterialIcons color={tokens.color.slateMuted} name={open ? "expand-less" : "more-horiz"} size={22} />
        </View>
        <Text style={styles.cardTitle}>{memoryTitle(item.value)}</Text>
        <Text style={[styles.cardMeta, sensitive && styles.cardMetaSensitive]}>{sensitive ? `${scope} · nhạy cảm · đã đồng ý lưu · hết hạn ${expiry}` : `${scope} · hết hạn ${expiry}`}</Text>
      </Pressable>
      {open ? <View style={styles.detail}>
        <DetailRow icon={item.destination_id ? "location-on" : "public"} label="Phạm vi" value={scope} />
        <DetailRow icon="person-outline" label="Nguồn" value={item.source} />
        <DetailRow icon="shield" label="Độ nhạy cảm" value={sensitive ? "Nhạy cảm · đã đồng ý lưu" : "Thông thường"} />
        <DetailRow icon="event" label="Hết hạn" value={expiry} />
        {editing ? <>
          <MemoryValueEditor kind={item.kind} value={editing.value} disabled={busy}
            onChange={(value) => setEdit({ ...editing, value, key: writeKey() })} />
          <View style={styles.actions}>
            <AppButton fullWidth={false} variant="outline" label="Hủy sửa" disabled={busy} onPress={() => setEdit(null)} />
            <AppButton fullWidth={false} label="Lưu thay đổi" loading={busy}
              disabled={!normalizeMemoryValue(editing.value) || JSON.stringify(editing.value) === JSON.stringify(item.value)}
              onPress={() => sensitive ? setConsentOpen(true) : save(false)} />
          </View>
        </> : <View style={styles.actions}>
          <AppButton fullWidth={false} icon={EditIcon} label="Sửa" disabled={busy || creating} variant="soft"
            onPress={() => { setNotice(null); setEdit({ item, value: item.value, key: writeKey() }); }} />
          <AppButton fullWidth={false} icon={DeleteIcon} label="Xóa" disabled={busy || creating} variant="dangerOutline"
            onPress={() => setPendingDelete(item)} />
        </View>}
      </View> : null}
    </View>;
  };

  const visible = items.filter((item) => group === "all" || memoryGroups[group].includes(item.kind));
  const canAdd = loaded && !busy && !edit && !creating;

  return <View testID="memory-list-screen">
    <ScreenHeader
      onBack={onBack}
      right={<Pressable accessibilityLabel="Thêm sở thích" accessibilityRole="button" accessibilityState={{ disabled: !canAdd }} disabled={!canAdd} hitSlop={4} onPress={() => { setNotice(null); setOpenId(null); setCreating(true); }} style={styles.addHit}><View style={[styles.addButton, !canAdd && styles.addButtonDisabled]}><MaterialIcons color={tokens.color.white} name="add" size={22} /></View></Pressable>}
      subtitle={loaded ? `${items.length}${nextCursor ? "+" : ""} MỤC` : undefined}
      title="Sở thích đã ghi nhớ"
      variant="centered"
    />
    <View style={styles.alert}><MaterialIcons color={tokens.color.roamBlueDeep} name="auto-awesome" size={20} /><Text style={styles.alertText}>Khi bạn đồng ý lưu, sở thích xuất hiện ở đây. Thường lưu 90 ngày, nhạy cảm 30 ngày.</Text></View>
    <ScrollView contentContainerStyle={styles.chipRow} horizontal showsHorizontalScrollIndicator={false} style={styles.chipScroll}>
      {(Object.keys(groupLabels) as MemoryGroup[]).map((id) => <ChoiceChip key={id} label={groupLabels[id]} onPress={() => setGroup(id)} selected={group === id} />)}
    </ScrollView>
    <View style={styles.container}>
    {notice && !creating ? <Text accessibilityRole={notice.error ? "alert" : undefined}
      style={notice.error ? styles.errorText : styles.meta}>{notice.message}</Text> : null}
    {!loaded && busy ? <SkeletonList count={3} label="Đang tải sở thích…" variant="text" /> : null}
    {listError ? <RetryState title="Không tải được sở thích" message={listError}
      onRetry={busy ? undefined : () => void run((signal) => readPage(loaded ? nextCursor : null, signal))} /> : null}
    {creating ? <CreateMemoryForm catalogApi={catalogApi} busy={busy} onSave={addItem} onSuggest={suggest} error={notice?.message}
      onCancel={() => { setCreating(false); setNotice(null); }} /> : null}
    {loaded && !items.length && !creating ? <EmptyState message="Khi bạn đồng ý lưu một sở thích, mục đó sẽ xuất hiện ở đây."
      title="Chưa ghi nhớ sở thích nào" /> : null}
    {loaded && items.length && !visible.length && !creating ? <Text style={styles.meta}>Chưa có sở thích trong nhóm này.</Text> : null}
    {visible.map(renderItem)}
    {nextCursor && !listError && !creating ? <AppButton label="Xem thêm" variant="outline" disabled={busy}
      onPress={() => void run((signal) => readPage(nextCursor, signal))} /> : null}

    {dialog}
    <ConfirmDialog Icon={DeleteIcon} cancelLabel="Hủy" confirmLabel="Xóa" confirmVariant="danger"
      message="Sở thích này sẽ không còn được dùng cho chuyến đi mới." onCancel={() => setPendingDelete(null)}
      onConfirm={deleteItem} testID="memory-delete-confirm" title="Xóa sở thích?" tone="danger" visible={Boolean(pendingDelete)} />
    <ConfirmDialog Icon={ConsentIcon} cancelLabel="Không lưu" confirmLabel="Đồng ý lưu"
      message="Nếu bạn đồng ý, nội dung đã sửa được lưu trong 30 ngày kể từ lần xác nhận này."
      onCancel={() => setConsentOpen(false)} onConfirm={() => { setConsentOpen(false); save(true); }}
      testID="memory-consent" title="Lưu thay đổi cho thông tin nhạy cảm?" tone="warning" visible={consentOpen} />
    </View>
  </View>;
}
function DetailRow({ icon, label, value }: { icon: MaterialIconName; label: string; value: string }) {
  return <View style={styles.detailRow}>
    <MaterialIcons color={tokens.color.slateMuted} name={icon} size={16} />
    <Text style={styles.detailLabel}>{label}</Text>
    <Text style={styles.detailValue}>{value}</Text>
  </View>;
}
