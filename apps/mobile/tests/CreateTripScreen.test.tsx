import React from "react";
import { fireEvent, render, screen } from "@testing-library/react-native";

import { CreateTripScreen } from "../src/features/trip/screens/CreateTripScreen";
import { mockDestinationCatalog } from "../src/features/trip/mockCatalog";

describe("CreateTripScreen", () => {
  it("requires a catalog selection before continuing and passes the selected generated destination", () => {
    const onContinue = jest.fn();
    render(<CreateTripScreen catalog={mockDestinationCatalog} onContinue={onContinue} />);

    expect(screen.getByText("Bạn muốn đi đâu?")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Tiếp tục" }).props.accessibilityState.disabled).toBe(true);

    fireEvent.press(screen.getByRole("radio", { name: /đà lạt/i }));
    fireEvent.press(screen.getByRole("button", { name: "Tiếp tục" }));

    expect(onContinue).toHaveBeenCalledWith(mockDestinationCatalog[0]);
  });

  it("filters the local catalog without discarding the selected screen state", () => {
    render(<CreateTripScreen catalog={mockDestinationCatalog} />);

    fireEvent.changeText(screen.getByLabelText("Điểm đến"), "Nha");

    expect(screen.getByText("Nha Trang")).toBeTruthy();
    expect(screen.queryByText("Đà Lạt")).toBeNull();
  });
});
