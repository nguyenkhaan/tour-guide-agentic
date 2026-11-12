import React from "react";
import { fireEvent, render, screen } from "@testing-library/react-native";

import { SuggestionOptionCard } from "../src/components/trip/SuggestionOptionCard";

describe("SuggestionOptionCard", () => {
  it("renders a descriptive radio option and reports its selection", () => {
    const onPress = jest.fn();
    render(<SuggestionOptionCard description="Săn mây, view thoáng" onPress={onPress} selected title="Đồi chè Cầu Đất" />);

    expect(screen.getByText("Săn mây, view thoáng")).toBeTruthy();
    fireEvent.press(screen.getByRole("radio", { name: /đồi chè cầu đất/i }));
    expect(onPress).toHaveBeenCalledTimes(1);
  });
});
