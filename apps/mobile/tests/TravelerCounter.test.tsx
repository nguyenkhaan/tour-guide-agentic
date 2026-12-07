import React from "react";
import { fireEvent, render, screen } from "@testing-library/react-native";

import { TravelerCounter } from "../src/components/trip/TravelerCounter";

describe("TravelerCounter", () => {
  it("enforces its configured minimum and maximum values", () => {
    const onChange = jest.fn();
    const { rerender } = render(<TravelerCounter label="Người lớn" max={3} min={1} onChange={onChange} value={1} />);

    expect(screen.getByLabelText("Giảm Người lớn").props.accessibilityState.disabled).toBe(true);
    fireEvent.press(screen.getByLabelText("Tăng Người lớn"));
    expect(onChange).toHaveBeenCalledWith(2);

    rerender(<TravelerCounter label="Người lớn" max={3} min={1} onChange={onChange} value={3} />);
    expect(screen.getByLabelText("Tăng Người lớn").props.accessibilityState.disabled).toBe(true);
  });
});
