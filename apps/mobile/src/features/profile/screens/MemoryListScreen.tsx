import { Bot, CalendarClock, Footprints, Globe, HeartPulse, Leaf, MapPin, MessageSquareQuote, Pencil, Plus, ShieldAlert, Sparkles, Trash2, UserRound, Wallet, type LucideIcon } from "lucide-react-native";
import { useState } from "react";
import { Pressable, Switch, Text, TextInput, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { DemoBanner } from "../../../components/DemoBanner";
import { EmptyState } from "../../../components/AsyncState";
import { IconBadge } from "../../../components/IconBadge";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { SectionHeader } from "../../../components/SectionHeader";
import type { RootStackParamList } from "../../../navigation/types";
import { tokens } from "../../../theme/tokens";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { demoMemoryItems, demoMemorySuggestion, MEMORY_RETENTION_DAYS, type DemoMemoryItem, type DemoMemoryKind } from "../memory.demo";
import { styles } from "./MemoryListScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "MemoryList">;

const kindIcons: Record<DemoMemoryKind, LucideIcon> = { diet: Leaf, pace: Footprints, health: HeartPulse, place: MapPin, budget: Wallet, other: Sparkles };

function formatDate(iso: string): string {
  const [y, m, d] = iso.split("-");
  return d && m && y ? `${d}/${m}/${y}` : iso;
}

function addDays(days: number): string {
  const date = new Date(Date.now() + days * 86_400_000);
  return date.toISOString().slice(0, 10);
}

export function MemoryListScreen({ navigation }: Props) {
  const [items, setItems] = useState<DemoMemoryItem[]>(demoMemoryItems);
  const [openId, setOpenId] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editText, setEditText] = useState("");
  const [pendingDelete, setPendingDelete] = useState<DemoMemoryItem | null>(null);
  const [undo, setUndo] = useState<DemoMemoryItem | null>(null);
  const [adding, setAdding] = useState(false);
  const [newText, setNewText] = useState("");
  const [newSensitive, setNewSensitive] = useState(false);
  const [consentOpen, setConsentOpen] = useState(false);
  const [suggestion, setSuggestion] = useState<typeof demoMemorySuggestion | null>(demoMemorySuggestion);

  const global = items.filter((item) => item.scope.kind === "all");
  const byDestination = items.filter((item) => item.scope.kind === "destination");

  const saveNew = (sensitive: boolean) => {
    const text = newText.trim();
    if (!text) return;
    setItems((current) => [{ id: `mem-${Date.now()}`, kind: sensitive ? "health" : "other", text, scope: { kind: "all" }, source: "user", sensitive, expiresOn: addDays(sensitive ? MEMORY_RETENTION_DAYS.sensitive : MEMORY_RETENTION_DAYS.normal) }, ...current]);
    setNewText(""); setNewSensitive(false); setAdding(false);
  };

  const confirmDelete = () => {
    if (!pendingDelete) return;
    setItems((current) => current.filter((item) => item.id !== pendingDelete.id));
    setUndo(pendingDelete);
    setPendingDelete(null);
  };

  const renderItem = (item: DemoMemoryItem) => {
    const Icon = kindIcons[item.kind];
    const open = openId === item.id;
    const editing = editingId === item.id;
    return <View key={item.id} style={styles.card} testID={`memory-${item.id}`}>
      <Pressable accessibilityRole="button" accessibilityState={{ expanded: open }} onPress={() => setOpenId(open ? null : item.id)} style={styles.cardMain}>
        <IconBadge Icon={Icon} size="sm" tone={item.sensitive ? "warning" : "accent"} />
        <View style={styles.cardCopy}>
          <Text style={styles.cardTitle}>{item.text}</Text>
          <View style={styles.metaRow}>
            {item.sensitive ? <View style={styles.sensitive}><ShieldAlert color={tokens.color.warningText} size={12} /><Text style={styles.sensitiveText}>Nhạy cảm</Text></View> : null}
            {item.source === "conversation" ? <Bot color={tokens.color.muted} size={13} /> : <UserRound color={tokens.color.muted} size={13} />}
            <Text style={styles.meta}>{item.source === "conversation" ? "Từ hội thoại" : "Bạn thêm"}</Text>
          </View>
        </View>
      </Pressable>
      {open ? <View style={styles.detail}>
        <DetailRow Icon={item.scope.kind === "all" ? Globe : MapPin} label="Phạm vi" value={item.scope.kind === "all" ? "Mọi chuyến đi" : `Chỉ ${item.scope.destinationName}`} />
        <DetailRow Icon={item.source === "conversation" ? MessageSquareQuote : UserRound} label="Nguồn" value={item.source === "conversation" ? "Bạn đã nói trong hội thoại và xác nhận lưu" : "Bạn tự thêm"} />
        <DetailRow Icon={ShieldAlert} label="Độ nhạy cảm" value={item.sensitive ? "Nhạy cảm · đã đồng ý lưu" : "Thông thường"} />
        <DetailRow Icon={CalendarClock} label="Hết hạn" value={formatDate(item.expiresOn)} />
        {editing ? <View style={styles.editRow}>
          <TextInput accessibilityLabel="Nội dung sở thích" onChangeText={setEditText} style={styles.input} value={editText} />
          <AppButton fullWidth={false} label="Lưu" onPress={() => { setItems((current) => current.map((x) => x.id === item.id ? { ...x, text: editText.trim() || x.text } : x)); setEditingId(null); }} />
        </View> : <View style={styles.actions}>
          <AppButton fullWidth={false} icon={Pencil} label="Sửa" onPress={() => { setEditingId(item.id); setEditText(item.text); }} variant="soft" />
          <AppButton fullWidth={false} icon={Trash2} label="Xóa" onPress={() => setPendingDelete(item)} variant="outline" />
        </View>}
      </View> : null}
    </View>;
  };

  return <AppScreen>
    <ScreenHeader onBack={() => navigation.goBack()} subtitle="Trợ lý dùng để cá nhân hoá chuyến sau" title="Sở thích đã ghi nhớ" />
    <View style={styles.container} testID="memory-list-screen">
      <DemoBanner />
      {suggestion ? <View style={styles.suggestion} testID="memory-suggestion">
        <View style={styles.cardHead}><MessageSquareQuote color={tokens.color.primary} size={18} /><Text style={styles.suggestionTitle}>Lưu sở thích từ hội thoại?</Text></View>
        <Text style={styles.quote}>“{suggestion.quote}”</Text>
        <Text style={styles.suggestionText}>{suggestion.text}</Text>
        <View style={styles.actions}>
          <AppButton fullWidth={false} label="Lưu" onPress={() => { setItems((current) => [{ id: suggestion.id, kind: suggestion.kind, text: suggestion.text, scope: { kind: "all" }, source: "conversation", sensitive: false, expiresOn: addDays(MEMORY_RETENTION_DAYS.normal) }, ...current]); setSuggestion(null); }} />
          <AppButton fullWidth={false} label="Không lưu" onPress={() => setSuggestion(null)} variant="outline" />
        </View>
      </View> : null}

      {undo ? <View style={styles.undo}><Text style={styles.undoText}>Đã xóa “{undo.text}”</Text><Pressable accessibilityRole="button" hitSlop={10} onPress={() => { setItems((current) => [undo, ...current]); setUndo(null); }}><Text style={styles.undoAction}>Hoàn tác</Text></Pressable></View> : null}

      {!items.length ? <EmptyState message="Khi bạn đồng ý lưu một sở thích, nó sẽ xuất hiện ở đây." title="Chưa ghi nhớ sở thích nào" /> : null}
      {global.length ? <><SectionHeader Icon={Globe} title="Áp dụng mọi chuyến đi" />{global.map(renderItem)}</> : null}
      {byDestination.length ? <><SectionHeader Icon={MapPin} title="Theo điểm đến" />{byDestination.map(renderItem)}</> : null}

      {adding ? <View style={styles.card}>
        <TextInput accessibilityLabel="Sở thích mới" onChangeText={setNewText} placeholder="Ví dụ: thích quán cà phê yên tĩnh" placeholderTextColor={tokens.color.muted} style={styles.input} value={newText} />
        <View style={styles.switchRow}><HeartPulse color={tokens.color.warningText} size={16} /><Text style={styles.switchLabel}>Thông tin sức khoẻ / nhạy cảm</Text><Switch accessibilityLabel="Đánh dấu nhạy cảm" onValueChange={setNewSensitive} value={newSensitive} /></View>
        <AppButton disabled={!newText.trim()} label="Lưu sở thích" onPress={() => newSensitive ? setConsentOpen(true) : saveNew(false)} />
      </View> : <AppButton icon={Plus} label="Thêm sở thích" onPress={() => setAdding(true)} variant="soft" />}
    </View>

    <ConfirmDialog Icon={Trash2} cancelLabel="Hủy" confirmLabel="Xóa" confirmVariant="danger" message="Sở thích này sẽ không còn được dùng cho chuyến đi mới." onCancel={() => setPendingDelete(null)} onConfirm={confirmDelete} title="Xóa sở thích?" tone="danger" visible={Boolean(pendingDelete)} />
    <ConfirmDialog Icon={ShieldAlert} cancelLabel="Chỉ dùng cho chuyến này" confirmLabel="Đồng ý lưu" message={`Thông tin nhạy cảm chỉ được lưu khi bạn đồng ý và tự xóa sau ${MEMORY_RETENTION_DAYS.sensitive} ngày.`} onCancel={() => { setConsentOpen(false); setAdding(false); setNewText(""); setNewSensitive(false); }} onConfirm={() => { setConsentOpen(false); saveNew(true); }} testID="memory-consent" title="Lưu thông tin nhạy cảm?" tone="warning" visible={consentOpen} />
  </AppScreen>;
}

function DetailRow({ Icon, label, value }: { Icon: LucideIcon; label: string; value: string }) {
  return <View style={styles.detailRow}><Icon color={tokens.color.muted} size={15} /><Text style={styles.detailLabel}>{label}</Text><Text style={styles.detailValue}>{value}</Text></View>;
}
