import { render, screen } from "@testing-library/react-native";
import { StyleSheet } from "react-native";

import { StopStrip } from "../src/components/trip/StopStrip";

it("keeps all four stop codes on one line without collapsing the last stop", () => {
  render(<StopStrip previewStops={[
    { slot_id: "first", poi_name: "Ho Xuan Huong" },
    { slot_id: "second", poi_name: "Ga Da Lat" },
    { slot_id: "third", poi_name: "Thung Lung Tinh Yeu" },
    { slot_id: "fourth", poi_name: "Dinh III Bao Dai" }
  ]} />);

  const strip = screen.getByLabelText(/Ho Xuan Huong, Ga Da Lat, Thung Lung Tinh Yeu, Dinh III Bao Dai$/);
  expect(strip.children).toHaveLength(4);
  for (const code of ["HXH", "GDL", "TLT", "DIB"]) {
    expect(screen.getByText(code).props.numberOfLines).toBe(1);
  }

  const lastStop = strip.children.at(-1);
  if (!lastStop || typeof lastStop === "string") throw new Error("Missing last stop column");
  const lastStyle = StyleSheet.flatten(lastStop.props.style);
  expect(lastStyle).toMatchObject({ flexBasis: "auto", flexGrow: 0, flexShrink: 0 });
  expect(lastStyle).not.toHaveProperty("flex");
});
