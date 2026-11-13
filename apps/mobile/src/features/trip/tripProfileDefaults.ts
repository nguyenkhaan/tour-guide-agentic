import type { UpdateUserProfileRequest, UserProfile } from "../../api/client/tourGuideApi";
import type { components } from "../../api/generated/schema";
import type { TripDraft } from "./TripDraftContext";
import { MAX_CHILD_AGE, type TransportMode } from "./tripRequest";

type Pace = TripDraft["pace"];
type Interest = NonNullable<components["schemas"]["TripProfile"]["interests"]>[number];

export interface ProfileTravelDefaults {
  budgetDescription: string;
  pace: Pace;
  interests: Interest[];
  customInterests: string[];
  transport: TransportMode | null;
  adults: number;
  children: number;
  childAges: (number | null)[];
  specialNotes: string;
}

const VALID_PACES = new Set<NonNullable<Pace>>(["relaxed", "moderate", "packed"]);
const VALID_TRANSPORTS = new Set<TransportMode>(["motorbike", "car", "bus", "walking"]);
const VALID_INTERESTS = new Set<Interest>([
  "history",
  "food",
  "nature",
  "craft",
  "nightlife",
  "beach",
  "photography",
  "cafe",
  "wellness",
  "family"
]);

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function parsePace(value: unknown): Pace {
  if (typeof value === "string" && VALID_PACES.has(value as NonNullable<Pace>)) {
    return value as NonNullable<Pace>;
  }
  return null;
}

function parseTransport(value: unknown): TransportMode | null {
  if (typeof value === "string" && VALID_TRANSPORTS.has(value as TransportMode)) {
    return value as TransportMode;
  }
  return null;
}

function parseInterests(value: unknown): Interest[] {
  if (!Array.isArray(value)) return [];
  const seen = new Set<Interest>();
  const result: Interest[] = [];
  for (const item of value) {
    if (typeof item === "string" && VALID_INTERESTS.has(item as Interest)) {
      const typed = item as Interest;
      if (!seen.has(typed)) {
        seen.add(typed);
        result.push(typed);
      }
    }
  }
  return result;
}

function parseCustomInterests(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  const seen = new Set<string>();
  const result: string[] = [];
  for (const item of value) {
    if (typeof item === "string") {
      const trimmed = item.trim();
      if (trimmed && !seen.has(trimmed)) {
        seen.add(trimmed);
        result.push(trimmed);
      }
    }
  }
  return result;
}

function sanitizeChildAges(value: unknown): (number | null)[] {
  if (!Array.isArray(value)) return [];
  const result: (number | null)[] = [];
  for (const age of value) {
    if (age === null) {
      result.push(null);
    } else if (typeof age === "number" && Number.isInteger(age) && age >= 0 && age <= MAX_CHILD_AGE) {
      result.push(age);
    }
  }
  return result;
}

function parseTravelers(value: unknown): { adults: number; childAges: (number | null)[] } {
  if (!isRecord(value)) {
    return { adults: 2, childAges: [] };
  }
  const rawAdults = value.adults;
  const adults =
    typeof rawAdults === "number" && Number.isInteger(rawAdults)
      ? Math.max(1, Math.min(6, rawAdults))
      : 2;
  const childAges = sanitizeChildAges(value.children);
  return { adults, childAges };
}

function parseBudgetDigits(budgetDescription: string): number | null {
  const digits = budgetDescription.replace(/\D/g, "");
  if (!digits) return null;
  const parsed = Number(digits);
  if (!Number.isSafeInteger(parsed) || parsed <= 0) return null;
  return parsed;
}

/**
 * Extracts validated travel defaults from a UserProfile for pre-populating trip creation.
 */
export function prefillDraftFromUserProfile(profile: UserProfile): ProfileTravelDefaults {
  const prefs = isRecord(profile.preferences_json) ? profile.preferences_json : {};
  const budgetDescription =
    typeof profile.default_budget_vnd === "number" &&
    Number.isSafeInteger(profile.default_budget_vnd) &&
    profile.default_budget_vnd > 0
      ? String(profile.default_budget_vnd)
      : "";
  const travelers = parseTravelers(prefs.travelers);
  const specialNotes = typeof prefs.notes === "string" ? prefs.notes : "";

  return {
    budgetDescription,
    pace: parsePace(prefs.pace),
    interests: parseInterests(prefs.interests),
    customInterests: parseCustomInterests(prefs.custom_interests),
    transport: parseTransport(prefs.transport),
    adults: travelers.adults,
    children: travelers.childAges.length,
    childAges: travelers.childAges,
    specialNotes
  };
}

/**
 * Builds a non-destructive UpdateUserProfileRequest merging travel defaults without user_id.
 */
export function buildProfilePreferencesPatch(
  draft: Pick<
    TripDraft,
    | "budgetDescription"
    | "pace"
    | "interests"
    | "customInterests"
    | "transport"
    | "adults"
    | "childAges"
    | "specialNotes"
  >,
  existingPreferences?: Record<string, unknown>
): UpdateUserProfileRequest {
  const base = isRecord(existingPreferences) ? { ...existingPreferences } : {};
  const validChildAges = sanitizeChildAges(draft.childAges);
  const nextPreferences: Record<string, unknown> = {
    ...base,
    pace: draft.pace,
    interests: [...draft.interests],
    custom_interests: [...draft.customInterests],
    transport: draft.transport,
    travelers: {
      adults: Math.max(1, draft.adults),
      children: validChildAges
    },
    notes: draft.specialNotes
  };

  return {
    default_budget_vnd: parseBudgetDigits(draft.budgetDescription),
    preferences_json: nextPreferences
  };
}
