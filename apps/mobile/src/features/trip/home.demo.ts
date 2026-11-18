/**
 * Labeled demo content for the Home screen when the destination/trip API is unreachable.
 * Shown only together with <DemoBanner />, never sent to the backend, and contains no trips,
 * prices, coordinates or personal data. Tapping a demo destination opens the real catalog.
 */
export type HomeDemoDestination = {
  key: string;
  name: string;
  hint: string;
  category: "sightseeing";
};

export const HOME_DEMO_DESTINATIONS: ReadonlyArray<HomeDemoDestination> = [
  { key: "demo-da-lat", name: "Đà Lạt", hint: "Cao nguyên, hồ và rừng thông", category: "sightseeing" },
  { key: "demo-nha-trang", name: "Nha Trang", hint: "Biển, đảo và di tích Chăm", category: "sightseeing" }
];
