import React from "react";
import { fireEvent, render, screen } from "@testing-library/react-native";

import { CalendarView } from "../src/components/trip/CalendarView";

describe("CalendarView", () => {
  it("lets the user select a date and returns the DD/MM/YYYY value", () => {
    const onSelect = jest.fn();
    const today = new Date();
    const formattedToday = `${String(today.getDate()).padStart(2, "0")}/${String(today.getMonth() + 1).padStart(2, "0")}/${today.getFullYear()}`;
    render(<CalendarView label="ngày khởi hành" onSelect={onSelect} value="" />);

    fireEvent.press(screen.getByLabelText("Mở lịch ngày khởi hành"));
    expect(screen.getByLabelText("Chọn ngày khởi hành")).toBeTruthy();
    fireEvent.press(screen.getByLabelText(formattedToday));

    expect(onSelect).toHaveBeenCalledWith(formattedToday);
  });

  it("jumps directly to a typed month and year", () => {
    render(<CalendarView label="ngày khởi hành" onSelect={jest.fn()} value="" />);

    fireEvent.press(screen.getByLabelText("Mở lịch ngày khởi hành"));
    fireEvent.changeText(screen.getByLabelText("Nhập tháng"), "2");
    fireEvent.changeText(screen.getByLabelText("Nhập năm"), "2028");
    fireEvent.press(screen.getByLabelText("Xem lịch theo tháng năm"));

    expect(screen.getByLabelText("01/02/2028")).toBeTruthy();
  });

  it("closes when the user presses the backdrop", () => {
    render(<CalendarView label="ngày khởi hành" onSelect={jest.fn()} value="" />);

    fireEvent.press(screen.getByLabelText("Mở lịch ngày khởi hành"));
    fireEvent.press(screen.getByLabelText("Đóng lịch khi bấm bên ngoài"));

    expect(screen.queryByLabelText("Chọn ngày khởi hành")).toBeNull();
  });
});
