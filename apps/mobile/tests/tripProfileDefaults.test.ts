import type { UpdateUserProfileRequest, UserProfile } from "../src/api/client/tourGuideApi";
import type { TripDraft } from "../src/features/trip/TripDraftContext";
import {
  buildProfilePreferencesPatch,
  prefillDraftFromUserProfile
} from "../src/features/trip/tripProfileDefaults";

function makeProfile(overrides: Partial<UserProfile> = {}): UserProfile {
  return {
    display_name: "Khách",
    default_budget_vnd: null,
    locale: "vi",
    preferences_json: {},
    created_at: "2026-11-13T00:00:00Z",
    updated_at: "2026-11-13T00:00:00Z",
    ...overrides
  };
}

describe("tripProfileDefaults", () => {
  it("returns safe empty travel defaults when profile preferences and budget are unset", () => {
    const defaults = prefillDraftFromUserProfile(makeProfile());

    expect(defaults.budgetDescription).toBe("");
    expect(defaults.pace).toBeNull();
    expect(defaults.transport).toBeNull();
    expect(defaults.interests).toEqual([]);
    expect(defaults.customInterests).toEqual([]);
    expect(defaults.adults).toBeGreaterThanOrEqual(1);
    expect(defaults.children).toBe(0);
    expect(defaults.childAges).toEqual([]);
    expect(defaults.specialNotes).toBe("");
  });

  it("extracts budget, pace, interests, transport, travelers, and notes from UserProfile", () => {
    const defaults = prefillDraftFromUserProfile(
      makeProfile({
        default_budget_vnd: 5_000_000,
        preferences_json: {
          pace: "relaxed",
          interests: ["cafe", "nature"],
          custom_interests: ["chụp ảnh film"],
          transport: "motorbike",
          travelers: {
            adults: 3,
            children: [6, 11]
          },
          notes: "Không đi trước 8h sáng"
        }
      })
    );

    expect(defaults.budgetDescription.replace(/\D/g, "")).toBe("5000000");
    expect(defaults.pace).toBe("relaxed");
    expect(defaults.interests).toEqual(["cafe", "nature"]);
    expect(defaults.customInterests).toEqual(["chụp ảnh film"]);
    expect(defaults.transport).toBe("motorbike");
    expect(defaults.adults).toBe(3);
    expect(defaults.children).toBe(2);
    expect(defaults.childAges).toEqual([6, 11]);
    expect(defaults.specialNotes).toBe("Không đi trước 8h sáng");
  });

  it("filters invalid enum values and never fabricates missing budget or child ages", () => {
    const defaults = prefillDraftFromUserProfile(
      makeProfile({
        default_budget_vnd: null,
        preferences_json: {
          pace: "ultra_fast_invalid",
          transport: "helicopter",
          interests: ["food", "not_a_real_interest", "beach"],
          travelers: {
            adults: 0,
            children: [null, -2, 19, 8]
          }
        }
      })
    );

    expect(defaults.budgetDescription).toBe("");
    expect(defaults.pace).toBeNull();
    expect(defaults.transport).toBeNull();
    expect(defaults.interests).toEqual(["food", "beach"]);
    expect(defaults.adults).toBeGreaterThanOrEqual(1);
    expect(defaults.children).toBe(defaults.childAges.length);
    for (const age of defaults.childAges) {
      if (age !== null) {
        expect(age).toBeGreaterThanOrEqual(0);
        expect(age).toBeLessThanOrEqual(17);
      }
    }
  });

  it("builds a non-destructive UpdateUserProfileRequest preserving existing preferences and omitting user_id", () => {
    const existingPreferences = { food: true, dietary: "vegetarian" };
    const draftSlice: Pick<
      TripDraft,
      | "budgetDescription"
      | "pace"
      | "interests"
      | "customInterests"
      | "transport"
      | "adults"
      | "childAges"
      | "specialNotes"
    > = {
      budgetDescription: "3.500.000",
      pace: "moderate",
      interests: ["food", "photography"],
      customInterests: ["cà phê sân vườn"],
      transport: "car",
      adults: 2,
      childAges: [7, null],
      specialNotes: "Ưu tiên quán yên tĩnh"
    };

    const patch: UpdateUserProfileRequest = buildProfilePreferencesPatch(
      draftSlice,
      existingPreferences
    );

    expect(patch.default_budget_vnd).toBe(3_500_000);
    expect(patch.preferences_json).toMatchObject({
      food: true,
      dietary: "vegetarian"
    });
    expect(JSON.stringify(patch)).not.toContain("user_id");
    expect(existingPreferences).toEqual({ food: true, dietary: "vegetarian" });
  });

  it("sets default_budget_vnd to null or undefined (never 0 or NaN) when budgetDescription is empty or non-numeric", () => {
    const emptyBudgetPatch = buildProfilePreferencesPatch({
      budgetDescription: "",
      pace: null,
      interests: [],
      customInterests: [],
      transport: null,
      adults: 2,
      childAges: [],
      specialNotes: ""
    });

    expect(emptyBudgetPatch.default_budget_vnd ?? null).toBeNull();

    const textOnlyPatch = buildProfilePreferencesPatch({
      budgetDescription: "chưa xác định",
      pace: null,
      interests: [],
      customInterests: [],
      transport: null,
      adults: 2,
      childAges: [],
      specialNotes: ""
    });

    expect(textOnlyPatch.default_budget_vnd ?? null).toBeNull();
  });

  it("satisfies round-trip invariance between buildProfilePreferencesPatch and prefillDraftFromUserProfile", () => {
    const originalDraft: Pick<
      TripDraft,
      | "budgetDescription"
      | "pace"
      | "interests"
      | "customInterests"
      | "transport"
      | "adults"
      | "childAges"
      | "specialNotes"
    > = {
      budgetDescription: "4200000",
      pace: "packed",
      interests: ["history", "craft", "cafe"],
      customInterests: ["kiến trúc cổ"],
      transport: "walking",
      adults: 4,
      childAges: [5, 12],
      specialNotes: "Tránh leo dốc cao"
    };

    const patch = buildProfilePreferencesPatch(originalDraft, { custom_flag: "keep" });
    const roundTripped = prefillDraftFromUserProfile(
      makeProfile({
        default_budget_vnd: patch.default_budget_vnd ?? null,
        preferences_json: patch.preferences_json ?? {}
      })
    );

    expect(roundTripped.budgetDescription.replace(/\D/g, "")).toBe("4200000");
    expect(roundTripped.pace).toBe(originalDraft.pace);
    expect(roundTripped.interests).toEqual(originalDraft.interests);
    expect(roundTripped.customInterests).toEqual(originalDraft.customInterests);
    expect(roundTripped.transport).toBe(originalDraft.transport);
    expect(roundTripped.adults).toBe(originalDraft.adults);
    expect(roundTripped.children).toBe(originalDraft.childAges.length);
    expect(roundTripped.childAges).toEqual(originalDraft.childAges);
    expect(roundTripped.specialNotes).toBe(originalDraft.specialNotes);
  });

  it("is deterministic and idempotent across repeated prefill calls", () => {
    const profile = makeProfile({
      default_budget_vnd: 2_500_000,
      preferences_json: {
        pace: "relaxed",
        interests: ["wellness"],
        transport: "bus",
        travelers: { adults: 1, children: [4] }
      }
    });

    expect(prefillDraftFromUserProfile(profile)).toEqual(prefillDraftFromUserProfile(profile));
  });
});
