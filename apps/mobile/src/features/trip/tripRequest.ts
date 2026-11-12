import type { TripDraft } from "./TripDraftContext";

// Preserve free-form amounts and custom preferences for backend extraction.
// Children's ages are not collected by this UI: never invent ages to satisfy the schema.
export function describeTrip(draft: TripDraft): string {
  return [
    `Điểm đến: ${draft.destination?.name_vi ?? "chưa chọn"}.`,
    `Ngày đi (DD/MM/YYYY): ${draft.startDate}; ngày về (DD/MM/YYYY): ${draft.endDate}.`,
    `Người đi: ${draft.adults} người lớn, ${draft.children} trẻ em${draft.children ? "; chưa cung cấp tuổi trẻ em" : ""}.`,
    `Ngân sách: ${draft.budgetDescription.trim() || "chưa cung cấp"}.`,
    `Nhịp độ: ${draft.pace ?? "chưa cung cấp"}.`,
    `Sở thích: ${[...draft.interests, ...draft.customInterests].join(", ") || "chưa cung cấp"}.`,
    draft.transport ? `Phương tiện ưu tiên: ${draft.transport}.` : "",
    draft.specialNotes.trim()
  ].filter(Boolean).join("\n");
}
