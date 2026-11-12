import type { components } from "../../api/generated/schema";
import type { TripDraft } from "./TripDraftContext";

export type GeneratedTripProfile = components["schemas"]["TripProfile"];

export function buildProfilePreview(draft: TripDraft): GeneratedTripProfile {
  const budgetTotal = parseBudgetVnd(draft.budgetDescription);
  const hardConstraints = [draft.transport ? `Phương tiện ưu tiên: ${draft.transport}` : null, draft.specialNotes || null, ...draft.customInterests, ...draft.suggestionSelections, draft.additionalAnswer || null].filter((item): item is string => Boolean(item));
  const canPlan = Boolean(draft.destination && draft.startDate && draft.endDate && budgetTotal !== null);
  return {
    destination_id: draft.destination?.destination_id ?? null,
    requested_destination: draft.destination?.name_vi ?? null,
    start_date: toIsoDate(draft.startDate),
    end_date: toIsoDate(draft.endDate),
    travelers: { adults: draft.adults, children: Array.from({ length: draft.children }, () => 0) },
    budget_vnd: { total: budgetTotal, includes: ["stay", "food", "tickets", "transport"] },
    interests: draft.interests,
    pace: draft.pace,
    language: "vi",
    hard_constraints: hardConstraints,
    missing_info: canPlan ? [] : ["budget_vnd"],
    route: canPlan ? "plan" : "ask_user"
  };
}

function toIsoDate(value: string): string | null {
  const [day, month, year] = value.split("/");
  return day && month && year ? `${year}-${month.padStart(2, "0")}-${day.padStart(2, "0")}` : null;
}

function parseBudgetVnd(value: string): number | null {
  const normalized = value.toLocaleLowerCase("vi").replaceAll(".", "").replaceAll(",", ".");
  const match = normalized.match(/(\d+(?:\.\d+)?)\s*(triệu|tr|million|m)?/);
  if (!match) return null;
  const amount = Number(match[1]);
  if (!Number.isFinite(amount)) return null;
  return match[2] ? Math.round(amount * 1_000_000) : Math.round(amount);
}
