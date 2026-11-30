import { CalendarClock, Footprints, Globe, HeartPulse, Leaf, MapPin, Pencil, Plus, ShieldAlert, Trash2, type LucideIcon } from "lucide-react-native";
import { useEffect, useRef, useState } from "react";
import { Pressable, Text, TextInput, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { asApiClientError } from "../../../api/client/errors";
import { listAllMemory, type MemoryItem, type MemoryProposal } from "../../../api/client/memoryApi";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { EmptyState, RetryState, ScreenLoader } from "../../../components/AsyncState";
import { IconBadge } from "../../../components/IconBadge";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { SectionHeader } from "../../../components/SectionHeader";
import { StatusRow } from "../../../components/StatusRow";
import type { RootStackParamList } from "../../../navigation/types";
import { tokens } from "../../../theme/tokens";
import { useAuth } from "../../auth/AuthContext";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { styles } from "./MemoryListScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "MemoryList">;
const kindIcons: Record<MemoryItem["kind"], LucideIcon> = { dietary_allergy: HeartPulse, food_preference: Leaf, pace: Footprints, mobility: HeartPulse, visited_poi: MapPin, general_note: Globe };
const paceLabels = { relaxed: "Thong thả", moderate: "Vừa phải", packed: "Dày lịch" };
const foodLabels = { like: "Thích", dislike: "Không thích" };

function formatDate(iso: string): string {
  const [y, m, d] = iso.slice(0, 10).split("-");
  return d && m && y ? d + "/" + m + "/" + y : iso;
}

function memoryText(item: MemoryItem | MemoryProposal): string {
  const v = item.value;
  if ("label_vi" in v) return "Dị ứng: " + v.label_vi + (v.note ? " · " + v.note : "");
  if ("cuisine_or_dish" in v) return foodLabels[v.preference] + " " + v.cuisine_or_dish + (v.note ? " · " + v.note : "");
  if ("preferred_pace" in v) return paceLabels[v.preferred_pace] + (v.max_walking_km_per_day != null ? " · tối đa " + v.max_walking_km_per_day + " km/ngày" : "");
  if ("visited_date" in v) return "Đã ghé " + (v.city_name ?? "địa điểm") + " · " + formatDate(v.visited_date);
  return v.note;
}

function editField(item: MemoryItem) {
  const v = item.value;
  if ("preferred_pace" in v) return { label: "Nhịp độ du lịch", text: v.preferred_pace, choices: paceLabels };
  if ("cuisine_or_dish" in v) return { label: "Sở thích ẩm thực", text: v.preference, choices: foodLabels };
  if ("visited_date" in v) return { label: "Ngày đã ghé (YYYY-MM-DD)", text: v.visited_date };
  return { label: "Ghi chú sở thích", text: v.note ?? "" };
}

function editedValue(item: MemoryItem, text: string): MemoryItem["value"] | null {
  const v = item.value;
  if ("preferred_pace" in v) return text === "relaxed" || text === "moderate" || text === "packed" ? { ...v, preferred_pace: text } : null;
  if ("cuisine_or_dish" in v) return text === "like" || text === "dislike" ? { ...v, preference: text } : null;
  if ("visited_date" in v) return /^\d{4}-\d{2}-\d{2}$/.test(text) ? { ...v, visited_date: text } : null;
  if ("label_vi" in v) return { ...v, note: text || null };
  return text ? { ...v, note: text } : null;
}

function errorCopy(caught: unknown) {
  const error = asApiClientError(caught);
  if (error.status === 404) return "Đề xuất đã hết hạn hoặc không còn khả dụng. Hãy yêu cầu đề xuất mới.";
  if (error.kind === "conflict") return "Sở thích đã thay đổi hoặc có mâu thuẫn. Tải lại danh sách và kiểm tra trước khi lưu.";
  if (error.kind === "validation_error") return "Thông tin chưa hợp lệ. Hãy kiểm tra lại nội dung.";
  return "Chưa thực hiện được thao tác. Hãy kiểm tra kết nối và thử lại.";
}

export function MemoryListScreen({ navigation, route }: Props) {
  const { api, memoryApi } = useAuth();
  const [items, setItems] = useState<MemoryItem[]>([]);
  const [destinationNames, setDestinationNames] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [loadFailed, setLoadFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const working = useRef(false);
  const [openId, setOpenId] = useState<string | null>(null);
  const [editing, setEditing] = useState<MemoryItem | null>(null);
  const [editText, setEditText] = useState("");
  const editKey = useRef("");
  const [pendingDelete, setPendingDelete] = useState<MemoryItem | null>(null);
  const [consentEdit, setConsentEdit] = useState(false);
  const [adding, setAdding] = useState(false);
  const [statement, setStatement] = useState("");
  const [proposals, setProposals] = useState<MemoryProposal[]>([]);
  const [confirmProposal, setConfirmProposal] = useState<{ item: MemoryProposal; replace?: MemoryItem } | null>(null);
  const proposalIds = route.params?.proposalIds;

  useEffect(() => {
    let active = true;
    setProposals([]); setConfirmProposal(null); setError("");
    if (proposalIds?.length) {
      void Promise.allSettled([...new Set(proposalIds)].map((id) => memoryApi.getMemoryProposal(id))).then((results) => {
        if (!active) return;
        setProposals(results.flatMap((result) => result.status === "fulfilled" ? [result.value] : []));
        const failed = results.find((result) => result.status === "rejected");
        if (failed?.status === "rejected") setError(errorCopy(failed.reason));
      });
    }
    return () => { active = false; };
  }, [memoryApi, proposalIds]);

  useEffect(() => {
    let active = true;
    setLoading(true); setLoadFailed(false);
    void listAllMemory(memoryApi).then((result) => { if (active) setItems(result); })
      .catch(() => { if (active) setLoadFailed(true); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [memoryApi, attempt]);

  useEffect(() => {
    let active = true;
    void api.getDestinations().then((result) => {
      if (active) setDestinationNames(Object.fromEntries(result.items.map((item) => [item.destination_id, item.name_vi])));
    }).catch(() => {});
    return () => { active = false; };
  }, [api]);

  const scopeText = (item: MemoryItem | MemoryProposal) => item.scope === "global" ? "Mọi chuyến đi" : destinationNames[item.destination_id ?? ""] ?? "Điểm đến đã chọn";
  const saveItem = (item: MemoryItem) => setItems((current) => [item, ...current.filter((entry) => entry.memory_id !== item.memory_id)]);
  const run = async (action: () => Promise<void>) => {
    if (working.current) return;
    working.current = true; setBusy(true); setError("");
    try { await action(); }
    catch (caught) { setError(errorCopy(caught)); }
    finally { working.current = false; setBusy(false); }
  };

  const suggest = () => void run(async () => {
    const result = await memoryApi.proposeMemory({ statement: statement.trim(), scope: "global" });
    if (result.status !== "proposed" || !result.proposals.length) { setError("Chưa nhận diện được sở thích. Hãy nói rõ điều bạn muốn ghi nhớ."); return; }
    setProposals(result.proposals);
    setStatement(""); setAdding(false);
  });

  const confirm = () => {
    const choice = confirmProposal;
    if (!choice) return;
    setConfirmProposal(null);
    void run(async () => {
      const item = await memoryApi.confirmMemoryProposal(choice.item.proposal_id, { consent_to_sensitive_storage: choice.item.requires_sensitive_consent, ...(choice.replace ? { replace_memory_id: choice.replace.memory_id, expected_updated_at: choice.replace.updated_at } : {}) });
      if (choice.replace) setItems((current) => current.filter((entry) => entry.memory_id !== choice.replace?.memory_id));
      saveItem(item);
      setProposals((current) => current.filter((entry) => entry.proposal_id !== choice.item.proposal_id));
    });
  };

  const saveEdit = (consent: boolean) => {
    if (!editing) return;
    const item = editing;
    const value = editedValue(item, editText.trim());
    if (!value) { setError("Hãy nhập nội dung hợp lệ."); return; }
    void run(async () => {
      const updated = await memoryApi.updateMemory(item.memory_id, { kind: item.kind, scope: item.scope, destination_id: item.destination_id, sensitivity: item.sensitivity, source: "Tôi xác nhận sở thích này.", value, expected_updated_at: item.updated_at, consent_to_sensitive_storage: consent }, editKey.current);
      saveItem(updated); setEditing(null);
    });
  };

  const remove = () => {
    const item = pendingDelete;
    if (!item) return;
    setPendingDelete(null);
    void run(async () => {
      await memoryApi.deleteMemory(item.memory_id);
      setItems((current) => current.filter((entry) => entry.memory_id !== item.memory_id));
    });
  };

  const beginEdit = (item: MemoryItem) => {
    setEditing(item); setEditText(editField(item).text);
    editKey.current = "memory-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2);
  };
  const changeEdit = (value: string) => {
    setEditText(value);
    editKey.current = "memory-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2);
  };

  const renderItem = (item: MemoryItem) => {
    const open = openId === item.memory_id;
    const sensitive = item.sensitivity === "sensitive";
    const field = editField(item);
    return <View key={item.memory_id} style={styles.card} testID={"memory-" + item.memory_id}>
      <Pressable accessibilityRole="button" accessibilityState={{ expanded: open }} onPress={() => setOpenId(open ? null : item.memory_id)} style={styles.cardMain}>
        <IconBadge Icon={kindIcons[item.kind]} size="sm" tone={sensitive ? "warning" : "accent"} />
        <View style={styles.cardCopy}><Text style={styles.cardTitle}>{memoryText(item)}</Text><Text style={styles.meta}>{scopeText(item)} · {sensitive ? "Nhạy cảm" : "Thông thường"}</Text></View>
      </Pressable>
      {open ? <View style={styles.detail}>
        <Text style={styles.detailValue}>Nguồn: {item.source}</Text>
        <Text style={styles.detailValue}>Hết hạn: {formatDate(item.expires_at)}</Text>
        {editing?.memory_id === item.memory_id ? <View style={styles.cardCopy}>
          <Text style={styles.meta}>{field.label}</Text>
          {field.choices ? <View style={styles.actions}>{Object.entries(field.choices).map(([value, label]) => <AppButton key={value} label={label} fullWidth={false} disabled={busy} variant={editText === value ? "primary" : "outline"} onPress={() => changeEdit(value)} />)}</View> : <TextInput accessibilityLabel={field.label} style={styles.input} value={editText} editable={!busy} onChangeText={changeEdit} />}
          <View style={styles.actions}><AppButton label="Lưu" fullWidth={false} loading={busy} onPress={() => sensitive ? setConsentEdit(true) : saveEdit(false)} /><AppButton label="Hủy" fullWidth={false} variant="outline" disabled={busy} onPress={() => setEditing(null)} /></View>
        </View> : <View style={styles.actions}><AppButton icon={Pencil} label="Sửa" fullWidth={false} variant="soft" disabled={busy} onPress={() => beginEdit(item)} /><AppButton icon={Trash2} label="Xóa" fullWidth={false} variant="outline" disabled={busy} onPress={() => setPendingDelete(item)} /></View>}
      </View> : null}
    </View>;
  };

  return <AppScreen>
    <ScreenHeader onBack={() => navigation.goBack()} title="Sở thích đã ghi nhớ" subtitle="Cá nhân hóa chuyến đi tiếp theo" />
    <View style={styles.container} testID="memory-list-screen">
      {error ? <StatusRow label={error} variant="danger" /> : null}
      {loading ? <ScreenLoader label="Đang tải sở thích…" /> : loadFailed ? <RetryState title="Chưa tải được sở thích" message="Kết nối lại để xem dữ liệu đã lưu." onRetry={() => setAttempt((value) => value + 1)} /> : <>
        <StatusRow label="Trợ lý chỉ ghi nhớ sau khi bạn xác nhận." variant="info" />
        {proposals.map((item) => <View key={item.proposal_id} style={styles.suggestion} testID="memory-suggestion">
          <Text style={styles.suggestionTitle}>Xác nhận sở thích</Text>
          <Text style={styles.cardTitle}>{memoryText(item)}</Text>
          <Text style={styles.meta}>{scopeText(item)} · {item.retention_days} ngày{item.requires_sensitive_consent ? " · Nhạy cảm" : ""}</Text>
          <Text style={styles.meta}>Nguồn: {item.source}</Text>
          {item.available_actions?.includes("save") ? item.conflicting_memories.length ? <><Text style={styles.meta}>Chọn mục bạn muốn thay thế:</Text>{item.conflicting_memories.map((old) => <AppButton key={old.memory_id} label={"Thay thế: " + memoryText(old)} variant="outline" disabled={busy} onPress={() => setConfirmProposal({ item, replace: old })} />)}</> : <AppButton label={item.requires_sensitive_consent ? "Xem đồng ý lưu" : "Lưu sở thích"} disabled={busy} onPress={() => setConfirmProposal({ item })} /> : <Text style={styles.meta}>Đề xuất này không hỗ trợ lưu lâu dài.</Text>}
          {item.available_actions?.includes("trip_only") && item.trip_id && item.trip_version != null ? <AppButton label="Chỉ dùng cho chuyến đi này" variant="soft" disabled={busy} onPress={() => void run(async () => { await memoryApi.applyMemoryToTrip(item.proposal_id, { expected_version: item.trip_version! }); setProposals((current) => current.filter((entry) => entry.proposal_id !== item.proposal_id)); })} /> : null}
          {item.available_actions?.includes("discard") ? <AppButton label="Không lưu" variant="outline" disabled={busy} onPress={() => void run(async () => { await memoryApi.declineMemoryProposal(item.proposal_id); setProposals((current) => current.filter((entry) => entry.proposal_id !== item.proposal_id)); })} /> : null}
        </View>)}
        {!items.length ? <EmptyState title="Chưa ghi nhớ sở thích nào" message="Thêm điều bạn muốn trợ lý nhớ cho chuyến đi sau." /> : null}
        {items.some((item) => item.scope === "global") ? <><SectionHeader Icon={Globe} title="Mọi chuyến đi" />{items.filter((item) => item.scope === "global").map(renderItem)}</> : null}
        {items.some((item) => item.scope === "destination") ? <><SectionHeader Icon={MapPin} title="Theo điểm đến" />{items.filter((item) => item.scope === "destination").map(renderItem)}</> : null}
        {adding ? <View style={styles.card}><Text style={styles.cardTitle}>Bạn muốn trợ lý ghi nhớ gì?</Text><TextInput accessibilityLabel="Sở thích mới" placeholder="Ví dụ: Tôi thích đi thong thả" style={styles.input} value={statement} editable={!busy} onChangeText={setStatement} multiline /><AppButton label="Xem đề xuất" loading={busy} disabled={!statement.trim()} onPress={suggest} /><AppButton label="Hủy" variant="outline" disabled={busy} onPress={() => { setAdding(false); setStatement(""); }} /></View> : <AppButton label="Thêm sở thích" icon={Plus} variant="soft" disabled={busy || proposals.length > 0} onPress={() => setAdding(true)} />}
      </>}
      <View style={styles.actions}><CalendarClock color={tokens.color.muted} size={16} /><Text style={styles.meta}>Thông thường 90 ngày · Nhạy cảm 30 ngày</Text></View>
    </View>
    <ConfirmDialog Icon={Trash2} cancelLabel="Hủy" confirmLabel="Xóa" confirmVariant="danger" message="Sở thích này sẽ không còn được dùng cho chuyến đi mới." onCancel={() => setPendingDelete(null)} onConfirm={remove} title="Xóa sở thích?" tone="danger" visible={Boolean(pendingDelete)} />
    <ConfirmDialog Icon={ShieldAlert} cancelLabel="Không lưu" confirmLabel="Đồng ý lưu" message="Thông tin nhạy cảm chỉ được lưu khi bạn đồng ý và tự xóa sau 30 ngày." onCancel={() => setConsentEdit(false)} onConfirm={() => { setConsentEdit(false); saveEdit(true); }} title="Lưu thông tin nhạy cảm?" tone="warning" visible={consentEdit} />
    <ConfirmDialog Icon={confirmProposal?.item.requires_sensitive_consent ? ShieldAlert : Globe} cancelLabel="Hủy" confirmLabel={confirmProposal?.item.requires_sensitive_consent ? "Đồng ý lưu" : "Xác nhận lưu"} message={(confirmProposal ? memoryText(confirmProposal.item) + ". " + (confirmProposal.replace ? "Thay thế mục: " + memoryText(confirmProposal.replace) + ". " : "") + "Lưu cho " + scopeText(confirmProposal.item).toLowerCase() + " trong " + confirmProposal.item.retention_days + " ngày." : "")} onCancel={() => setConfirmProposal(null)} onConfirm={confirm} title={confirmProposal?.item.requires_sensitive_consent ? "Lưu thông tin nhạy cảm?" : "Lưu sở thích?"} tone={confirmProposal?.item.requires_sensitive_consent ? "warning" : "primary"} visible={Boolean(confirmProposal)} />
  </AppScreen>;
}
