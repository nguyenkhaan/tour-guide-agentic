import { selectedTripDates } from "../src/features/trip/tripRequest";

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
