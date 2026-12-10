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

  it("disables days before minDate and the month navigation into the past", () => {
    const onSelect = jest.fn();
    render(<CalendarView label="ngày khởi hành" minDate={new Date(2030, 4, 15)} onSelect={onSelect} value="" />);

    fireEvent.press(screen.getByLabelText("Mở lịch ngày khởi hành"));
    // Opens on the minimum month rather than the current one.
    expect(screen.getByLabelText("15/05/2030")).toBeTruthy();
    expect(screen.getByLabelText("Tháng trước").props.accessibilityState.disabled).toBe(true);

    expect(screen.getByLabelText("14/05/2030").props.accessibilityState.disabled).toBe(true);
    expect(screen.getByLabelText("16/05/2030").props.accessibilityState.disabled).toBe(false);

    fireEvent.press(screen.getByLabelText("15/05/2030"));
    expect(onSelect).toHaveBeenCalledWith("15/05/2030");
  });

  it("refuses to jump to a month before minDate", () => {
    render(<CalendarView label="ngày khởi hành" minDate={new Date(2030, 4, 15)} onSelect={jest.fn()} value="" />);

    fireEvent.press(screen.getByLabelText("Mở lịch ngày khởi hành"));
    fireEvent.changeText(screen.getByLabelText("Nhập tháng"), "4");
    fireEvent.changeText(screen.getByLabelText("Nhập năm"), "2030");
    fireEvent.press(screen.getByLabelText("Xem lịch theo tháng năm"));

    expect(screen.getByText("Không thể chọn tháng đã qua.")).toBeTruthy();
    expect(screen.queryByLabelText("01/04/2030")).toBeNull();
  });
});
