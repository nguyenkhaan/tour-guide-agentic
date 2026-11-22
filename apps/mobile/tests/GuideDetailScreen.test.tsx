import { within, cleanup, fireEvent, render, screen } from "@testing-library/react-native";

import type { GuideEntryDetail } from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { GuideDetailScreen } from "../src/features/guide/screens/GuideDetailScreen";

afterEach(cleanup);

const entry: GuideEntryDetail = {
  available_languages: ["vi", "en"],
  destination_id: "da-lat",
  doc_id: "datanla-guide",
  images: [],
  kind: "poi",
  language: "vi",
  poi_id: "datanla",
  poi: {
    access_status: null,
    access_status_source_id: null,
    avg_visit_minutes: 90,
    category: "Thiên nhiên",
    check_in_time: null,
    check_out_time: null,
    destination_id: "da-lat",
    images: [],
    last_entry_time: null,
    lat: 11.9,
    license: null,
    lon: 108.4,
    mass_schedule: null,
    name_en: "Datanla Waterfall",
    name_vi: "Thác Datanla",
    opening_hours: null,
    opening_hours_scope: null,
    opening_hours_status: "unverified",
    operating_rule_note: null,
    poi_id: "datanla",
    price_range_vnd: null,
    price_status: "unverified",
    star_rating_status: "unverified",
    primary_image: null,
    reception_hours: null,
    source_url: null,
    source_urls: [],
    tags: ["thiên nhiên"],
    ticket_price_note: null,
    ticket_prices: [],
    verified_at: "2026-11-17T00:00:00Z"
  },
  sections: [{ heading: "Điểm nổi bật", content: "Thác nằm giữa rừng thông và có đường đi bộ." }],
  sources: [{ license: null, license_url: null, retrieved_at: "2026-11-17", source_id: "source-1", url: "https://example.com" }],
  title: "Thác Datanla"
};

it("opens the shared assistant with POI and a quick introduction draft", async () => {
  const getGuideEntry = jest.fn().mockResolvedValue(entry);
  const narrate = jest.fn();
  const navigate = jest.fn();
  render(
    <AuthProvider api={{ getGuideEntry, narrate } as never}>
      <GuideDetailScreen navigation={{ navigate, goBack: jest.fn(), getParent: jest.fn() } as never} route={{ key: "detail", name: "GuideDetail", params: { destinationId: "da-lat", docId: "datanla-guide", language: "vi" } } as never} />
    </AuthProvider>
  );

  expect(await screen.findByTestId("poi-detail-content")).toBeTruthy();
  expect(within(screen.getByTestId("poi-fact-hours")).getByText("Chưa xác minh")).toBeTruthy();
  expect(screen.queryByText("Nội dung chi tiết chưa khả dụng.")).toBeNull();
  fireEvent.press(screen.getByTestId("guide-narrate-button"));
  expect(navigate).toHaveBeenCalledWith("NarrationChat", expect.objectContaining({ destinationId: "da-lat", poiId: "datanla", initialQuestion: "Giới thiệu Thác Datanla" }));
  expect(narrate).not.toHaveBeenCalled();
});

it("resolves a POI id route (opened from an itinerary slot) to its guide document", async () => {
  const listGuideEntries = jest.fn().mockResolvedValue({ destination_id: "da-lat", next_cursor: null, items: [{ ...entry, doc_id: "da-lat:doc:datanla", poi_id: "da-lat:poi:001", excerpt: "", source: { source_id: "s", url: "https://example.com" }, primary_image: null, tags: [], category: "sightseeing" }] });
  const getGuideEntry = jest.fn().mockResolvedValue(entry);
  render(
    <AuthProvider api={{ getGuideEntry, listGuideEntries, narrate: jest.fn() } as never}>
      <GuideDetailScreen navigation={{ navigate: jest.fn(), goBack: jest.fn(), getParent: jest.fn() } as never} route={{ key: "detail", name: "GuideDetail", params: { destinationId: "da-lat", docId: "da-lat:poi:001" } } as never} />
    </AuthProvider>
  );

  expect(await screen.findByTestId("poi-detail-content")).toBeTruthy();
  expect(getGuideEntry).toHaveBeenCalledWith("da-lat", "da-lat:doc:datanla", "vi");
});
