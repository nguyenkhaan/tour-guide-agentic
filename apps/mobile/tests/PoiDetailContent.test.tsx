import { within, render, screen } from "@testing-library/react-native";

import type { GuideEntryDetail } from "../src/api/client/tourGuideApi";
import { PoiDetailContent } from "../src/features/trip/components/PoiDetailContent";

it("keeps missing facts compact instead of rendering a large warning panel", () => {
  const entry = {
    available_languages: ["vi"], destination_id: "nha-trang", doc_id: "poi", kind: "poi", language: "vi", poi_id: "poi", sections: [], sources: [], title: "Bãi biển Nha Trang", poi: {
      destination_id: "nha-trang", poi_id: "poi", name_vi: "Bãi biển Nha Trang", name_en: "Nha Trang Beach", category: "Biển", images: [], lat: 12, lon: 109, opening_hours_status: "unverified", price_status: "unverified", star_rating_status: "unverified", source_urls: [], ticket_prices: [], verified_at: "2026-11-17T00:00:00Z"
    }
  } as GuideEntryDetail;
  render(<PoiDetailContent entry={entry} language="vi" />);
  expect(within(screen.getByTestId("poi-fact-hours")).getByText("chưa xác minh")).toBeTruthy();
  expect(within(screen.getByTestId("poi-fact-price")).getByText("chưa xác minh")).toBeTruthy();
  expect(screen.queryByText("Có 5 lưu ý về lịch trình")).toBeNull();
});
