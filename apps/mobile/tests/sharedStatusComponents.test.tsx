import { render, screen } from "@testing-library/react-native";

import { EmptyState } from "../src/components/EmptyState";
import { StatusRow } from "../src/components/StatusRow";
import { VerifiedImage } from "../src/components/VerifiedImage";

describe("shared compact status components", () => {
  it("renders one compact warning line with optional consequence", () => {
    render(<StatusRow label="Chưa xác minh" consequence="kiểm tra trước khi đến" testID="status" />);
    expect(screen.getByTestId("status")).toBeTruthy();
    expect(screen.getByText("Chưa xác minh · kiểm tra trước khi đến")).toBeTruthy();
  });

  it("keeps the image frame stable when image metadata is unavailable", () => {
    render(<VerifiedImage category="restaurant" fallbackLabel="Quán ăn" testID="image" />);
    expect(screen.getByTestId("image")).toBeTruthy();
    // Missing photo falls back to the category illustration of the same size.
    expect(screen.getByText("Ăn uống")).toBeTruthy();
  });

  it("offers a small retry action without changing empty-state copy", () => {
    const onRetry = jest.fn();
    render(<EmptyState title="Chưa có dữ liệu" message="Hãy thử lại sau." actionLabel="Thử lại" onRetry={onRetry} />);
    expect(screen.getByText("Chưa có dữ liệu")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Thử lại" })).toBeTruthy();
  });
});
