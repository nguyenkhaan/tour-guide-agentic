import type { TripDraft } from "./TripDraftContext";
import { ApiClientError } from "../../api/client/errors";
import type { CreateTripProfileRequest } from "../../api/client/tourGuideApi";

function isoDate(value: string): string | null {
  const match = /^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec(value.trim());
  if (!match) return null;
  const [, day, month, year] = match.map(Number);
  const date = new Date(Date.UTC(year, month - 1, day));
  if (date.getUTCFullYear() !== year || date.getUTCMonth() !== month - 1 || date.getUTCDate() !== day) return null;
  return date.toISOString().slice(0, 10);
}

export function selectedTripDates(draft: Pick<TripDraft, "startDate" | "endDate">): Pick<CreateTripProfileRequest, "start_date" | "end_date"> {
  if (!draft.startDate && !draft.endDate) return {};
  const start = isoDate(draft.startDate);
  const end = isoDate(draft.endDate);
  if (!start || !end) throw new ApiClientError("validation_error", "Ngày đi và ngày về cần đúng định dạng DD/MM/YYYY.");
  const days = (Date.parse(end) - Date.parse(start)) / 86_400_000 + 1;
  if (days < 1 || days > 5) throw new ApiClientError("validation_error", "Chuyến đi cần từ 1 đến 5 ngày.");
  return { start_date: start, end_date: end };
}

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
