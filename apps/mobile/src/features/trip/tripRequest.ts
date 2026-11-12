import type { CreateTripProfileRequest } from "../../api/client/tourGuideApi";
import type { components } from "../../api/generated/schema";
import type { TripDraft } from "./TripDraftContext";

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
  const [day, month, year] = value.split("/");
  if (!day || !month || !year || year.length !== 4) return null;
  return `${year}-${month.padStart(2, "0")}-${day.padStart(2, "0")}`;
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
