import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { useCallback, useEffect, useRef, useState } from "react";
import { Pressable, Text, TextInput, View } from "react-native";
import { fetchPoiCatalog } from "../../../api/client/poiCatalogCache";

import type { CreateMemory } from "../../../api/client/memoryApi";
import type { DestinationPoiSummary, DestinationSummary, TourGuideApi } from "../../../api/client/tourGuideApi";
import { AppButton } from "../../../components/AppButton";
import { ChoiceChip } from "../../../components/FormControls";
import { RetryState, ScreenLoader } from "../../../components/AsyncState";
import { materialIcon } from "../../../theme/icons";
import { tokens } from "../../../theme/tokens";
import { normalizeSearch } from "../../guide/guideCatalog";
import { styles } from "../screens/MemoryListScreen.styles";
import { ConfirmDialog } from "./ConfirmDialog";
import { MemoryChoices, MemoryValueEditor, normalizeMemoryValue } from "./MemoryValueEditor";

type Kind = CreateMemory["kind"];
const ConsentIcon = materialIcon("health-and-safety");
type Scope = CreateMemory["scope"];
type CatalogApi = Pick<TourGuideApi, "getDestinations" | "getDestinationPois">;
type Props = {
  catalogApi: CatalogApi;
  busy: boolean;
  error?: string;
  onSuggest: (statement: string) => void;
  onCancel: () => void;
  onSave: (body: CreateMemory, key: string) => void;
};

const kindLabels: Record<Kind, string> = {
  food_preference: "Ăn uống", pace: "Nhịp độ", general_note: "Ghi chú chung",
  dietary_allergy: "Dị ứng", mobility: "Hỗ trợ di chuyển", visited_poi: "Địa điểm đã ghé"
};
const initialValues: Record<Kind, CreateMemory["value"]> = {
  food_preference: { preference: "like", cuisine_or_dish: "" },
  pace: { preferred_pace: "moderate" },
  general_note: { note: "" },
  dietary_allergy: { item: "", label_vi: "" },
  mobility: { note: "" },
  visited_poi: { poi_id: "", visited_date: "" }
};
/** Kinds whose value has a free-text `note` field that can carry what the user already typed. */
const NOTE_KINDS: ReadonlySet<Kind> = new Set<Kind>(["food_preference", "dietary_allergy", "general_note", "mobility"]);

function noteOf(value: CreateMemory["value"] | null): string {
  return value && "note" in value ? value.note ?? "" : "";
}

/** Fresh value for `kind`, keeping `text` in its note field so switching kinds never drops the user's words. */
function valueFor(kind: Kind, text: string): CreateMemory["value"] {
  const base = { ...initialValues[kind] };
  return NOTE_KINDS.has(kind) && text ? { ...base, note: text } as CreateMemory["value"] : base;
}

const scopeLabels: Record<Scope, string> = { global: "Mọi chuyến đi", destination: "Theo điểm đến" };
const sensitivityLabels = { normal: "Thông thường", sensitive: "Nhạy cảm" };

export function CreateMemoryForm({ catalogApi, busy, error, onCancel, onSave, onSuggest }: Props) {
  const [statement, setStatement] = useState("");
  // The typed form is the main path and opens ready to fill (food is the most common kind).
  const [kind, setKind] = useState<Kind | null>("food_preference");
  const [value, setValue] = useState<CreateMemory["value"] | null>(() => valueFor("food_preference", ""));
  const [describing, setDescribing] = useState(false);
  const [scope, setScope] = useState<Scope>("global");
  const [destination, setDestination] = useState<DestinationSummary | null>(null);
  const [sensitivity, setSensitivity] = useState<CreateMemory["sensitivity"]>("normal");
  const [pendingConsent, setPendingConsent] = useState<CreateMemory | null>(null);
  const attempt = useRef<{ payload: string; key: string } | null>(null);
  const needsDestination = kind === "visited_poi" || scope === "destination";
  const mustBeSensitive = kind === "dietary_allergy" || kind === "mobility";
  const isSensitive = mustBeSensitive || sensitivity === "sensitive";
  const normalized = value && normalizeMemoryValue(value);
  const visitedPoiIsValid = kind !== "visited_poi" || (normalized && "poi_id" in normalized &&
    destination && normalized.poi_id.startsWith(destination.destination_id + ":poi:") &&
    normalized.visited_date <= new Date().toISOString().slice(0, 10));
  const ready = kind && normalized && (!needsDestination || destination) && visitedPoiIsValid;

  const changeKind = (next: Kind) => {
    if (next === kind) return;
    // Carry the note already typed for the previous kind, else the free-text description from the first step.
    const carried = noteOf(value).trim() ? noteOf(value) : statement.trim();
    setKind(next);
    setValue(valueFor(next, carried));
    setSensitivity("normal");
  };

  const send = (body: CreateMemory) => {
    const payload = JSON.stringify(body);
    if (attempt.current?.payload !== payload) {
      const id = globalThis.crypto?.randomUUID?.() ?? Date.now().toString(36) + "-" + Math.random().toString(36).slice(2);
      attempt.current = { payload, key: "memory-create-" + id };
    }
    onSave(body, attempt.current.key);
  };

  const submit = () => {
    if (busy || !ready || !kind || !normalized) return;
    const body: CreateMemory = {
      kind, value: normalized, scope: needsDestination ? "destination" : "global",
      destination_id: needsDestination ? destination?.destination_id : null,
      sensitivity: isSensitive ? "sensitive" : "normal",
      source: "Người dùng tự thêm trong Hồ sơ.",
      consent_to_sensitive_storage: false
    };
    if (isSensitive) setPendingConsent(body);
    else send(body);
  };

  return <View style={styles.card} testID="memory-create-form">
    <View style={styles.createHeader}>
      <Pressable accessibilityLabel="Hủy thêm sở thích" accessibilityRole="button"
        accessibilityState={{ disabled: busy }} disabled={busy} onPress={onCancel}
        style={({ pressed }) => [styles.createClose, pressed && styles.createClosePressed, busy && styles.createCloseDisabled]}>
        <MaterialIcons color={tokens.color.inkSoft} name="close" size={20} />
      </Pressable>
      <Text accessibilityRole="header" style={styles.createTitle}>Thêm sở thích</Text>
    </View>
    <MemoryChoices label="Loại sở thích" labels={kindLabels} selected={kind} disabled={busy} onSelect={changeKind} />
    {kind === "visited_poi" ? <Text style={styles.hint}>Địa điểm đã ghé chỉ áp dụng cho điểm đến đã chọn.</Text>
      : kind ? <MemoryChoices label="Phạm vi" labels={scopeLabels} selected={scope} disabled={busy}
        onSelect={(next) => { setScope(next); if (next === "global") setDestination(null); }} /> : null}
    {kind && needsDestination ? <DestinationPicker api={catalogApi} selected={destination} disabled={busy}
      onSelect={(next) => {
        if (next.destination_id === destination?.destination_id) return;
        setDestination(next);
        if (value && "poi_id" in value) setValue({ ...value, poi_id: "", city_name: null });
      }} /> : null}
    {kind === "visited_poi" && destination && value && "poi_id" in value ?
      <PoiPicker key={destination.destination_id} api={catalogApi} destinationId={destination.destination_id}
        selectedId={value.poi_id} disabled={busy} onSelect={(poi) => setValue({ ...value, poi_id: poi.poi_id })} /> : null}
    {kind && value ? <MemoryValueEditor key={kind} kind={kind} value={value} disabled={busy} onChange={setValue} /> : null}
    {mustBeSensitive ? <Text style={styles.hint}>Mục này chứa thông tin nhạy cảm. Bạn sẽ được hỏi trước khi lưu.</Text>
      : kind ? <MemoryChoices label="Độ nhạy cảm" labels={sensitivityLabels} selected={sensitivity}
        disabled={busy} onSelect={setSensitivity} /> : null}
    {kind === "visited_poi" && normalized && "visited_date" in normalized &&
      normalized.visited_date > new Date().toISOString().slice(0, 10) ?
      <Text accessibilityRole="alert" style={styles.errorText}>Ngày đã ghé không thể ở tương lai.</Text> : null}
    {error ? <Text accessibilityRole="alert" style={styles.errorText}>{error}</Text> : null}
    {/* Secondary path: describe in words and let the server classify it into a proposal (UC-07). */}
    <View style={styles.describe}>
      <Pressable accessibilityRole="button" accessibilityState={{ expanded: describing, disabled: busy }} disabled={busy}
        onPress={() => setDescribing((open) => !open)} style={styles.describeToggle}>
        <MaterialIcons color={tokens.color.roamBlue} name="auto-awesome" size={18} />
        <Text style={styles.describeToggleText}>Hoặc mô tả bằng lời để trợ lý gợi ý</Text>
        <MaterialIcons color={tokens.color.roamBlue} name={describing ? "expand-less" : "expand-more"} size={20} />
      </Pressable>
      {describing ? <>
        <TextInput accessibilityLabel="Sở thích mới" placeholder="Ví dụ: Gia đình mình thích ăn chay buổi sáng" placeholderTextColor={tokens.color.slateMuted}
          style={styles.input} editable={!busy} value={statement} onChangeText={setStatement} multiline />
        <AppButton label="Xem đề xuất" size="sm" variant="soft" disabled={busy || !statement.trim()} onPress={() => onSuggest(statement.trim())} />
      </> : null}
    </View>
    <View style={styles.createFooter}>
      <AppButton label="Lưu sở thích" disabled={!ready} loading={busy} onPress={submit} />
    </View>
    <ConfirmDialog Icon={ConsentIcon} title="Lưu thông tin nhạy cảm?" tone="warning"
      message="Nếu bạn đồng ý, sở thích này được lưu trong 30 ngày kể từ lần xác nhận."
      cancelLabel="Không lưu" confirmLabel="Đồng ý lưu" testID="memory-create-consent"
      visible={pendingConsent !== null} onCancel={() => setPendingConsent(null)}
      onConfirm={() => {
        if (!pendingConsent || busy) return;
        setPendingConsent(null);
        send({ ...pendingConsent, consent_to_sensitive_storage: true });
      }} />
  </View>;
}

function useCatalog<T>(load: () => Promise<T[]>) {
  const [state, setState] = useState<T[] | "loading" | "error">("loading");
  const [retryCount, setRetryCount] = useState(0);
  useEffect(() => {
    let active = true;
    void load().then(
      (items) => { if (active) setState(items); },
      () => { if (active) setState("error"); }
    );
    return () => { active = false; };
  }, [load, retryCount]);
  return { state, retry: () => { setState("loading"); setRetryCount((count) => count + 1); } };
}

function DestinationPicker({ api, selected, disabled, onSelect }: {
  api: CatalogApi; selected: DestinationSummary | null; disabled: boolean; onSelect: (item: DestinationSummary) => void;
}) {
  const load = useCallback(async () => (await api.getDestinations()).items, [api]);
  const { state, retry } = useCatalog(load);
  if (state === "loading") return <ScreenLoader label="Đang tải điểm đến…" />;
  if (state === "error") return <RetryState title="Không tải được điểm đến" message="Hãy thử lại." onRetry={retry} />;
  if (!state.length) return <Text style={styles.meta}>Chưa có điểm đến khả dụng.</Text>;
  return <MemoryChoices label="Điểm đến" labels={Object.fromEntries(state.map((item) => [item.destination_id, item.name_vi]))}
    selected={selected?.destination_id} disabled={disabled} onSelect={(id) => {
      const match = state.find((item) => item.destination_id === id);
      if (match) onSelect(match);
    }} />;
}

function PoiPicker({ api, destinationId, selectedId, disabled, onSelect }: {
  api: CatalogApi; destinationId: string; selectedId: string; disabled: boolean; onSelect: (item: DestinationPoiSummary) => void;
}) {
  const [query, setQuery] = useState("");
  const [limit, setLimit] = useState(8);
  const load = useCallback(async () => {
    const response = await fetchPoiCatalog(api, destinationId);
    if (response.destination_id !== destinationId) throw new Error("Unexpected POI catalog destination");
    return response.items.filter((item) => item.destination_id === destinationId && item.poi_id.startsWith(destinationId + ":poi:"));
  }, [api, destinationId]);
  const { state, retry } = useCatalog(load);
  if (state === "loading") return <ScreenLoader label="Đang tải địa điểm…" />;
  if (state === "error") return <RetryState title="Không tải được địa điểm" message="Hãy thử lại." onRetry={retry} />;
  const term = normalizeSearch(query.trim());
  const matches = state.filter((item) => normalizeSearch(item.name_vi + " " + item.name_en).includes(term));
  const selected = state.find((item) => item.poi_id === selectedId);
  return <View style={styles.field}>
    <Text style={styles.fieldLabel}>{selected ? "Đã chọn: " + selected.name_vi : "Chọn địa điểm đã ghé"}</Text>
    <TextInput style={styles.input} accessibilityLabel="Tìm địa điểm" placeholder="Tìm địa điểm" placeholderTextColor={tokens.color.slateMuted}
      value={query} editable={!disabled} onChangeText={(text) => { setQuery(text); setLimit(8); }} />
    <View style={styles.chips}>
      {matches.slice(0, limit).map((item) => <ChoiceChip key={item.poi_id} label={item.name_vi}
        selected={item.poi_id === selectedId} disabled={disabled} onPress={() => onSelect(item)} />)}
    </View>
    {!matches.length ? <Text style={styles.meta}>Không tìm thấy địa điểm phù hợp.</Text> : null}
    {matches.length > limit ? <AppButton label="Xem thêm địa điểm" size="sm" variant="outline" disabled={disabled}
      onPress={() => setLimit((count) => count + 8)} /> : null}
  </View>;
}
