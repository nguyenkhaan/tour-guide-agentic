import { buildCreateTripRequest, childAgesComplete, toIsoDate, selectedTripDates } from "../src/features/trip/tripRequest";
import { emptyDraft, type TripDraft } from "../src/features/trip/TripDraftContext";
import { mockDestinationCatalog } from "../src/features/trip/mockCatalog";

const draft: TripDraft = {
  ...emptyDraft,
  destination: mockDestinationCatalog[0],
  startDate: "20/12/2026",
  endDate: "22/12/2026",
  adults: 2,
  children: 1,
  childAges: [6],
  transport: "motorbike",
  pace: "relaxed",
  interests: ["cafe", "nature"]
};

describe("buildCreateTripRequest", () => {
  it("builds structured input and labelled free text", () => {
    const request = buildCreateTripRequest({ ...draft, budgetDescription: "8 triệu", specialNotes: "", customInterests: ["chụp ảnh film"] });

    expect(request.destination_id).toBe("da-lat");
    expect(request.profile_input).toEqual({
      start_date: "2026-12-20",
      end_date: "2026-12-22",
      travelers: { adults: 2, children: [6] },
      interests: ["cafe", "nature"],
      pace: "relaxed",
      transport: "motorbike"
    });
    expect(request.request_text).toBe("Ngân sách: 8 triệu\nSở thích khác: chụp ảnh film");
  });

  it("omits request_text when every free field is empty", () => {
    expect(buildCreateTripRequest(draft).request_text).toBeUndefined();
  });

  it("never sends a guessed budget or default child age", () => {
    const request = buildCreateTripRequest({ ...draft, childAges: [null] });

    expect(request.profile_input?.travelers?.children).toEqual([]);
    expect(JSON.stringify(request)).not.toContain("budget_vnd");
  });

  it("keeps invalid dates null and validates child ages", () => {
    expect(toIsoDate("20/12/26")).toBeNull();
    expect(childAgesComplete([6, 17])).toBe(true);
    expect(childAgesComplete([null])).toBe(false);
    expect(childAgesComplete([18])).toBe(false);
  });
});

it.each([
  ["13/11/2026", "15/11/2026", "2026-11-13", "2026-11-15"],
  ["1/2/2028", "5/2/2028", "2028-02-01", "2028-02-05"],
  ["29/02/2028", "29/02/2028", "2028-02-29", "2028-02-29"]
])("converts calendar dates without a timezone shift: %s", (startDate, endDate, start, end) => {
  expect(selectedTripDates({ startDate, endDate })).toEqual({ start_date: start, end_date: end });
});
it.each([
  ["31/02/2026", "01/03/2026"], ["29/02/2026", "01/03/2026"],
  ["13/11/2026", "18/11/2026"], ["15/11/2026", "13/11/2026"], ["13/11/2026", ""]
])("rejects invalid dates before sending: %s", (startDate, endDate) => {
  expect(() => selectedTripDates({ startDate, endDate })).toThrow();
});
it("leaves missing dates to intake instead of inventing values", () => {
  expect(selectedTripDates({ startDate: "", endDate: "" })).toEqual({});
});
