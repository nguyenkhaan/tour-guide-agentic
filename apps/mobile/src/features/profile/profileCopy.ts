export const LOCALE_OPTIONS = [
  { value: "vi", label: "Tiếng Việt" },
  { value: "en", label: "English" }
] as const;

export function localeLabel(locale: string | null | undefined): string {
  return LOCALE_OPTIONS.find((option) => option.value === locale)?.label ?? "Chưa chọn ngôn ngữ";
}

const groupLabels: Record<string, string> = {
  food: "Ẩm thực",
  diet: "Chế độ ăn",
  pace: "Nhịp độ",
  budget: "Ngân sách",
  interests: "Mối quan tâm",
  accommodation: "Lưu trú",
  transport: "Di chuyển",
  activities: "Hoạt động"
};

/** Known preference keys get Vietnamese labels; user-created group names are shown as typed. */
export function preferenceGroupLabel(key: string): string {
  return groupLabels[key] ?? key;
}

/** Human chip text for a stored preference value (never raw JSON). */
export function preferenceValueLabel(value: unknown): string {
  if (typeof value === "string") return value.trim() || "Chưa đặt";
  if (typeof value === "boolean") return value ? "Có" : "Không";
  if (typeof value === "number") return value.toLocaleString("vi-VN");
  if (value === null || value === undefined) return "Chưa đặt";
  if (Array.isArray(value)) return value.map(preferenceValueLabel).join(", ") || "Chưa đặt";
  if (typeof value === "object") {
    const parts = Object.entries(value as Record<string, unknown>).map(([key, item]) => `${preferenceGroupLabel(key)}: ${preferenceValueLabel(item)}`);
    return parts.join(" · ") || "Chưa đặt";
  }
  return "Chưa đặt";
}
