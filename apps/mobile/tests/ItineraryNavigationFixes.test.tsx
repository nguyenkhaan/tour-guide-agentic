import { fireEvent, render, screen } from "@testing-library/react-native";

import { PoiDetailSheet } from "../src/features/trip/components/PoiDetailSheet";

it("offers a Cẩm nang link in the place sheet", () => {
  const onOpenGuide = jest.fn();
  const poi = { poi_id: "da-lat:poi:001", destination_id: "da-lat", name_vi: "Thác Datanla", name_en: "Datanla Waterfall", category: "sightseeing" } as never;
  render(<PoiDetailSheet onClose={jest.fn()} onOpenGuide={onOpenGuide} poi={poi} visible />);

  fireEvent.press(screen.getByTestId("poi-open-guide-btn"));
  expect(onOpenGuide).toHaveBeenCalledWith(poi);
});
