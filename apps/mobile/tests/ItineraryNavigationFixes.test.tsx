import { fireEvent, render, screen } from "@testing-library/react-native";

import { PoiDetailSheet } from "../src/features/trip/components/PoiDetailSheet";
import { lookupCatalogPoi, mockPoiCatalog } from "../src/features/trip/data/poiCatalog";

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
