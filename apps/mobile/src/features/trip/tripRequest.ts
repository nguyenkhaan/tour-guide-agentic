import type { CreateTripProfileRequest } from "../../api/client/tourGuideApi";
import type { components } from "../../api/generated/schema";
import type { TripDraft } from "./TripDraftContext";
import { ApiClientError } from "../../api/client/errors";

export type TransportMode = NonNullable<components["schemas"]["TripProfile"]["transport"]>;

export const TRANSPORT_OPTIONS: { label: string; value: TransportMode }[] = [
  { label: "Xe máy", value: "motorbike" },
  { label: "Xe ô tô / Taxi", value: "car" },
  { label: "Xe khách", value: "bus" },
  { label: "Đi bộ", value: "walking" }
];

export const MAX_CHILD_AGE = 17;

/** DD/MM/YYYY → YYYY-MM-DD; anything else stays null so the server asks again. */
export function toIsoDate(value: string): string | null {
  const match = /^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec(value.trim());
  if (!match) return null;
  const [, day, month, year] = match.map(Number);
  const date = new Date(Date.UTC(year, month - 1, day));
  if (date.getUTCFullYear() !== year || date.getUTCMonth() !== month - 1 || date.getUTCDate() !== day) return null;
  return date.toISOString().slice(0, 10);
}

export function selectedTripDates(draft: Pick<TripDraft, "startDate" | "endDate">): Pick<CreateTripProfileRequest, "start_date" | "end_date"> {
  if (!draft.startDate && !draft.endDate) return {};
  const start = toIsoDate(draft.startDate);
  const end = toIsoDate(draft.endDate);
  if (!start || !end) throw new ApiClientError("validation_error", "Ngày đi và ngày về cần đúng định dạng DD/MM/YYYY.");
  const days = (Date.parse(end) - Date.parse(start)) / 86_400_000 + 1;
  if (days < 1 || days > 5) throw new ApiClientError("validation_error", "Chuyến đi cần từ 1 đến 5 ngày.");
  return { start_date: start, end_date: end };
}

export function describeTrip(draft: TripDraft): string {
  return [
    `Điểm đến: ${draft.destination?.name_vi ?? "chưa chọn"}.`,
    `Ngày đi (DD/MM/YYYY): ${draft.startDate}; ngày về (DD/MM/YYYY): ${draft.endDate}.`,
    `Người đi: ${draft.adults} người lớn, ${draft.children} trẻ em${draft.children && !childAgesComplete(draft.childAges) ? "; chưa cung cấp tuổi trẻ em" : ""}.`,
    `Ngân sách: ${draft.budgetDescription.trim() || "chưa cung cấp"}.`,
    `Nhịp độ: ${draft.pace ?? "chưa cung cấp"}.`,
    `Sở thích: ${[...draft.interests, ...draft.customInterests].join(", ") || "chưa cung cấp"}.`,
    draft.transport ? `Phương tiện ưu tiên: ${draft.transport}.` : "",
    draft.specialNotes.trim()
  ].filter(Boolean).join("\n");
}

export function childAgesComplete(childAges: (number | null)[]): boolean {
  return childAges.every((age) => age !== null && Number.isInteger(age) && age >= 0 && age <= MAX_CHILD_AGE);
}

/** Wizard fields go in profile_input; free-text fields go to the intake agent as labelled lines. */
export function buildCreateTripRequest(draft: TripDraft): CreateTripProfileRequest {
  const freeText = [
    draft.budgetDescription.trim() ? `Ngân sách: ${draft.budgetDescription.trim()}` : null,
    draft.customInterests.length ? `Sở thích khác: ${draft.customInterests.join(", ")}` : null,
    draft.specialNotes.trim() ? `Ghi chú: ${draft.specialNotes.trim()}` : null
  ].filter((line): line is string => line !== null);
  const request: CreateTripProfileRequest = {
    destination_id: draft.destination?.destination_id ?? null,
    language: "vi",
    profile_input: {
      start_date: toIsoDate(draft.startDate),
      end_date: toIsoDate(draft.endDate),
      travelers: { adults: draft.adults, children: draft.childAges.filter((age): age is number => age !== null) },
      interests: draft.interests,
      pace: draft.pace,
      transport: draft.transport
    }
  };
  if (freeText.length) request.request_text = freeText.join("\n");
  return request;
}
