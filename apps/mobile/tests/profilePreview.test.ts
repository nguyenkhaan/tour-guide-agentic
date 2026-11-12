import { buildProfilePreview } from "../src/features/trip/profilePreview";
import type { TripDraft } from "../src/features/trip/TripDraftContext";
import { mockDestinationCatalog } from "../src/features/trip/mockCatalog";

const completeDraft: TripDraft = {
  destination: mockDestinationCatalog[0],
  startDate: "15/11/2026",
  endDate: "17/11/2026",
  adults: 2,
  children: 0,
  transport: "Xe ô tô / Taxi",
  budgetDescription: "8 triệu cho 2 người",
  pace: "moderate",
  interests: ["food", "nature"],
  customInterests: ["Chụp ảnh film"],
  specialNotes: "Ăn chay",
  suggestionSelections: ["Hồ Tuyền Lâm"],
  additionalAnswer: "Ưu tiên ít di chuyển"
};

describe("buildProfilePreview", () => {
  it("maps structured draft fields to the generated TripProfile shape", () => {
    expect(buildProfilePreview(completeDraft)).toMatchObject({
      destination_id: "da-lat",
      start_date: "2026-11-15",
      end_date: "2026-11-17",
      budget_vnd: { total: 8_000_000 },
      route: "plan",
      hard_constraints: expect.arrayContaining(["Ăn chay", "Hồ Tuyền Lâm"])
    });
  });

  it("keeps an unclear budget explicit and routes to clarification", () => {
    const profile = buildProfilePreview({ ...completeDraft, budgetDescription: "Ngân sách linh hoạt" });

    expect(profile.budget_vnd?.total).toBeNull();
    expect(profile.route).toBe("ask_user");
    expect(profile.missing_info).toEqual(["budget_vnd"]);
  });
});
