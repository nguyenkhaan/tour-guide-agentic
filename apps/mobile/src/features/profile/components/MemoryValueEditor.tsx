import { useState } from "react";
import { Text, TextInput, View, type TextInputProps } from "react-native";

import type { MemoryItem } from "../../../api/client/memoryApi";
import { ChoiceChip } from "../../../components/FormControls";
import { tokens } from "../../../theme/tokens";
import { styles } from "../screens/MemoryListScreen.styles";

type Value = MemoryItem["value"];
const paceLabels = { relaxed: "Thư thả", moderate: "Vừa phải", packed: "Dày lịch" };
const foodLabels = { like: "Thích", dislike: "Không thích" };
const severityLabels = { low: "Nhẹ", medium: "Vừa", high: "Nặng" };
const accessLabels = { yes: "Có", no: "Không", unknown: "Chưa xác định" };

export function formatMemoryDate(iso: string): string {
  const [year, month, day] = iso.slice(0, 10).split("-");
  return [day, month, year].join("/");
}

export function memoryTitle(value: Value): string {
  if ("preferred_pace" in value) return "Nhịp độ: " + paceLabels[value.preferred_pace];
  if ("cuisine_or_dish" in value) return foodLabels[value.preference] + " " + value.cuisine_or_dish;
  if ("label_vi" in value) return "Dị ứng: " + value.label_vi;
  if ("visited_date" in value) return "Đã ghé địa điểm · " + formatMemoryDate(value.visited_date);
  return value.note;
}

export function normalizeMemoryValue(value: Value): Value | null {
  if ("max_walking_km_per_day" in value && value.max_walking_km_per_day != null &&
    !(Number.isFinite(value.max_walking_km_per_day) && value.max_walking_km_per_day > 0)) return null;
  if ("preferred_pace" in value) return value;
  if ("cuisine_or_dish" in value) {
    const dish = value.cuisine_or_dish.trim();
    return dish ? { ...value, cuisine_or_dish: dish, note: value.note?.trim() || null } : null;
  }
  if ("label_vi" in value) {
    const item = value.item.trim();
    const label = value.label_vi.trim();
    return item && label ? { ...value, item, label_vi: label, note: value.note?.trim() || null } : null;
  }
  if ("visited_date" in value) {
    const date = value.visited_date.trim();
    const parsed = new Date(date + "T00:00:00Z");
    return /^\d{4}-\d{2}-\d{2}$/.test(date) && Number.isFinite(parsed.getTime()) &&
      parsed.toISOString().slice(0, 10) === date
      ? { ...value, visited_date: date, city_name: value.city_name?.trim() || null } : null;
  }
  const note = value.note.trim();
  return note ? { ...value, note } : null;
}

type Props = { kind: MemoryItem["kind"]; value: Value; disabled: boolean; onChange: (value: Value) => void };

export function MemoryValueEditor({ kind, value, disabled, onChange }: Props) {
  if ("preferred_pace" in value) {
    return <>
      <MemoryChoices label="Nhịp độ" labels={paceLabels} selected={value.preferred_pace} disabled={disabled}
        onSelect={(preferred_pace) => onChange({ ...value, preferred_pace })} />
      <WalkingLimit value={value.max_walking_km_per_day} disabled={disabled}
        onChange={(max_walking_km_per_day) => onChange({ ...value, max_walking_km_per_day })} />
    </>;
  }
  if ("cuisine_or_dish" in value) {
    return <>
      <MemoryChoices label="Sở thích ăn uống" labels={foodLabels} selected={value.preference} disabled={disabled}
        onSelect={(preference) => onChange({ ...value, preference })} />
      <Field label="Món ăn hoặc loại ẩm thực" value={value.cuisine_or_dish} disabled={disabled}
        onChange={(cuisine_or_dish) => onChange({ ...value, cuisine_or_dish })} />
      <Field label="Ghi chú (không bắt buộc)" value={value.note ?? ""} disabled={disabled}
        onChange={(note) => onChange({ ...value, note })} />
    </>;
  }
  if ("label_vi" in value) {
    return <>
      <Field label="Tác nhân dị ứng" value={value.item} disabled={disabled}
        onChange={(item) => onChange({ ...value, item })} />
      <Field label="Tên hiển thị" value={value.label_vi} disabled={disabled}
        onChange={(label_vi) => onChange({ ...value, label_vi })} />
      <MemoryChoices label="Mức độ dị ứng" labels={severityLabels} selected={value.severity} disabled={disabled}
        onSelect={(severity) => onChange({ ...value, severity: value.severity === severity ? null : severity })} />
      <Field label="Ghi chú (không bắt buộc)" value={value.note ?? ""} disabled={disabled}
        onChange={(note) => onChange({ ...value, note })} />
    </>;
  }
  if ("visited_date" in value) {
    return <>
      <Field label="Ngày đã ghé (YYYY-MM-DD)" value={value.visited_date} disabled={disabled} placeholder="Ví dụ: 2026-12-01"
        keyboardType="numbers-and-punctuation" maxLength={10} onChange={(visited_date) => onChange({ ...value, visited_date })}
        error={value.visited_date.trim().length === 10 && !normalizeMemoryValue(value)
          ? "Ngày chưa đúng. Hãy nhập theo dạng năm-tháng-ngày, ví dụ 2026-12-01." : undefined} />
      <Field label="Thành phố (không bắt buộc)" value={value.city_name ?? ""} disabled={disabled}
        onChange={(city_name) => onChange({ ...value, city_name })} />
    </>;
  }
  const stepFree = "requires_step_free_access" in value ? value.requires_step_free_access : null;
  const walkingLimit = "max_walking_km_per_day" in value ? value.max_walking_km_per_day : null;
  return <>
    <Field label="Nội dung ghi chú" value={value.note} disabled={disabled}
      onChange={(note) => onChange({ ...value, note })} />
    {kind === "mobility" ? <>
      <MemoryChoices label="Cần lối đi không bậc thang" labels={accessLabels} disabled={disabled}
        selected={stepFree == null ? "unknown" : stepFree ? "yes" : "no"}
        onSelect={(selected) => onChange({ ...value, requires_step_free_access: selected === "unknown" ? null : selected === "yes" })} />
      <WalkingLimit value={walkingLimit} disabled={disabled}
        onChange={(max_walking_km_per_day) => onChange({ ...value, max_walking_km_per_day })} />
    </> : null}
  </>;
}

function WalkingLimit({ value, disabled, onChange }: {
  value: number | null | undefined; disabled: boolean; onChange: (value: number | null) => void;
}) {
  const [text, setText] = useState(value?.toString().replace(".", ",") ?? "");
  const label = "Đi bộ tối đa mỗi ngày (km)";
  const parsed = parseKm(text);
  // Say why Save is disabled instead of silently rejecting "0" or "3,5,1".
  const invalid = text.trim() !== "" && !(parsed !== null && parsed > 0);
  return <View style={styles.field}>
    <Text style={styles.fieldLabel}>{label}</Text>
    <TextInput accessibilityLabel={label} editable={!disabled} keyboardType="decimal-pad"
      maxLength={8} placeholder="Ví dụ: 3 hoặc 2,5 (để trống nếu không giới hạn)" placeholderTextColor={tokens.color.slateMuted}
      style={[styles.input, invalid && styles.inputInvalid]} value={text} onChangeText={(input) => {
        // Keep digits and one decimal separator; letters such as "km" cannot sneak in from a paste.
        const cleaned = input.replace(/[^0-9.,]/g, "");
        setText(cleaned);
        const next = parseKm(cleaned);
        onChange(cleaned.trim() === "" ? null : next ?? NaN);
      }} />
    {invalid ? <Text accessibilityRole="alert" style={styles.fieldError}>Nhập số km lớn hơn 0, ví dụ 3 hoặc 2,5.</Text> : null}
  </View>;
}

/** "2,5" / "2.5" → 2.5; null when the text is not a single decimal number. */
function parseKm(text: string): number | null {
  const decimal = text.trim().replace(",", ".");
  return /^\d+(\.\d+)?$/.test(decimal) ? Number(decimal) : null;
}

export function MemoryChoices<T extends string>({ label, labels, selected, disabled, onSelect }: {
  label: string;
  labels: Record<T, string>;
  selected: T | null | undefined;
  disabled: boolean;
  onSelect: (value: T) => void;
}) {
  return <View style={styles.field}>
    <Text style={styles.fieldLabel}>{label}</Text>
    <View style={styles.chips}>
      {(Object.keys(labels) as T[]).map((key) => <ChoiceChip key={key} label={labels[key]}
        disabled={disabled} selected={selected === key} onPress={() => onSelect(key)} />)}
    </View>
  </View>;
}

function Field({ label, value, disabled, onChange, maxLength = 2000, placeholder, keyboardType, error }: {
  label: string;
  value: string;
  disabled: boolean;
  onChange: (value: string) => void;
  /** Matches the backend MemoryText limit (2000) unless the field is shorter by nature (dates). */
  maxLength?: number;
  placeholder?: string;
  keyboardType?: TextInputProps["keyboardType"];
  error?: string;
}) {
  return <View style={styles.field}>
    <Text style={styles.fieldLabel}>{label}</Text>
    <TextInput accessibilityLabel={label} editable={!disabled} keyboardType={keyboardType} maxLength={maxLength} placeholder={placeholder}
      placeholderTextColor={tokens.color.slateMuted} onChangeText={onChange} style={[styles.input, error && styles.inputInvalid]} value={value} />
    {error ? <Text accessibilityRole="alert" style={styles.fieldError}>{error}</Text> : null}
  </View>;
}
