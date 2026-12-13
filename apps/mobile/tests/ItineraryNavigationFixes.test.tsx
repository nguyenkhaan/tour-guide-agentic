import { fireEvent, render, screen } from "@testing-library/react-native";

import { PoiDetailSheet } from "../src/features/trip/components/PoiDetailSheet";
import { UiLanguageContext } from "../src/config/uiLanguage";
import { lookupCatalogPoi, mockPoiCatalog } from "../src/features/trip/data/poiCatalog";
import { formatPoiHighlightNote, formatPoiLicense } from "../src/features/trip/models/itineraryContracts";

it("offers a Cẩm nang link in the place sheet", () => {
  const onOpenGuide = jest.fn();
  const poi = { poi_id: "da-lat:poi:001", destination_id: "da-lat", name_vi: "Thác Datanla", name_en: "Datanla Waterfall", category: "sightseeing" } as never;
  render(<PoiDetailSheet onClose={jest.fn()} onOpenGuide={onOpenGuide} poi={poi} visible />);

  fireEvent.press(screen.getByTestId("poi-open-guide-btn"));
  expect(onOpenGuide).toHaveBeenCalledWith(poi);
});

it("shows reviewed hotel hours as reception hours in the local catalog fallback", () => {
  const hotels = Object.values(mockPoiCatalog).filter((poi) => poi.category === "accommodation");
  expect(hotels).toHaveLength(30);
  for (const hotel of hotels) {
    expect(hotel.opening_hours).toBe("24/7");
    expect(hotel.reception_hours).toBe("24/7");
    expect(hotel.opening_hours_status).toBe("verified");
  }
  const hotel = lookupCatalogPoi("da-lat", "da-lat:poi:027");
  render(<PoiDetailSheet onClose={jest.fn()} poi={hotel} visible />);
  expect(screen.getByText("Giờ lễ tân")).toBeTruthy();
  expect(screen.getAllByText("24/7").length).toBeGreaterThanOrEqual(1);
});

it("shows the place sheet's fixed labels in English when the UI language is English", () => {
  const poi = {
    poi_id: "da-lat:poi:001", destination_id: "da-lat", name_vi: "Thác Datanla", name_en: "Datanla Waterfall",
    category: "sightseeing", source_url: "https://example.org/datanla", highlight_note: "Thác nước giữa rừng thông."
  } as never;
  render(
    <UiLanguageContext.Provider value={{ language: "en", setLanguage: jest.fn() }}>
      <PoiDetailSheet onClose={jest.fn()} onNarrate={jest.fn()} poi={poi} visible />
    </UiLanguageContext.Provider>
  );

  expect(screen.getByText("Narration")).toBeTruthy();
  expect(screen.getByText("Sourced")).toBeTruthy();
  expect(screen.getByText("AI-suggested highlights")).toBeTruthy();
  expect(screen.queryByText("Thuyết minh")).toBeNull();
  expect(screen.queryByText("Có nguồn")).toBeNull();
  expect(screen.queryByText("Điểm nổi bật theo gợi ý AI")).toBeNull();
});

it("translates catalog-template highlight and license notes in English, keeping hand-written notes", () => {
  expect(formatPoiHighlightNote("Điểm nổi bật theo gợi ý AI: đặc trưng nature, lake.", "en")).toBe("Features: nature, lake.");
  expect(formatPoiHighlightNote("Điểm nổi bật theo gợi ý AI: đặc trưng nature, lake.", "vi")).toBe("Đặc trưng: nature, lake.");
  expect(formatPoiHighlightNote("Nhà ga xe lửa cổ kính nhất Đông Dương.", "en")).toBe("Nhà ga xe lửa cổ kính nhất Đông Dương.");
  expect(formatPoiLicense("Không xác nhận giấy phép mở; chỉ dùng để đối chiếu dữ kiện công khai.", "en"))
    .toBe("No open license confirmed; used only to cross-check public facts.");
  expect(formatPoiLicense("CC BY-SA 4.0", "en")).toBe("CC BY-SA 4.0");
  expect(formatPoiLicense(null, "en")).toBeNull();
});
