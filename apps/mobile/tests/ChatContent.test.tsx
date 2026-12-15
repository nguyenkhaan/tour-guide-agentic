import { fireEvent, render, screen } from "@testing-library/react-native";
import { Linking } from "react-native";

import { ChatContent, reflowAnswer } from "../src/components/conversation/ChatContent";

it("renders headings, emphasis, lists and tables without raw Markdown markers", () => {
  render(<ChatContent content={"## Chuẩn bị\n**Giấy tờ**\n- Áo khoác\n| Món | Ghi chú |\n| --- | --- |\n| Sạc | Mang theo |"} />);
  expect(screen.getByRole("header")).toHaveTextContent("Chuẩn bị");
  expect(screen.getByText("Giấy tờ")).toBeTruthy();
  expect(screen.queryByText("**Giấy tờ**")).toBeNull();
  expect(screen.getByText("• Áo khoác")).toBeTruthy();
  expect(screen.getByLabelText("Bảng thông tin")).toBeTruthy();
});

it("opens only http links without embedded credentials", () => {
  const open = jest.spyOn(Linking, "openURL").mockResolvedValue(undefined);
  render(<ChatContent content={"[Nguồn](https://example.org/source) [Không an toàn](javascript:alert) [Ẩn](https://user:pass@example.org)"} />);
  fireEvent.press(screen.getByRole("link"));
  expect(open).toHaveBeenCalledWith("https://example.org/source");
  expect(screen.getAllByRole("link")).toHaveLength(1);
  open.mockRestore();
});

describe("reflowAnswer", () => {
  it("moves inline list items and headings onto their own lines", () => {
    expect(reflowAnswer("Nên mang: 1. Áo khoác 2. Ô dù. - Giày đi bộ ## Lưu ý Đi sớm."))
      .toBe("Nên mang:\n1. Áo khoác 2. Ô dù.\n- Giày đi bộ\n## Lưu ý Đi sớm.");
  });

  it("splits one very long paragraph at sentence ends without touching numbers or ranges", () => {
    const sentence = "Hồ Xuân Hương nằm ở trung tâm Đà Lạt, giá khoảng 50.000 - 100.000 đồng, mở 7:00 - 17:00.";
    const text = Array.from({ length: 6 }, () => sentence).join(" ");
    const lines = reflowAnswer(text).split("\n");
    expect(lines.length).toBeGreaterThan(1);
    expect(lines.join(" ")).toBe(text);
    expect(lines.every((line) => line.endsWith("."))).toBe(true);
  });

  it("leaves code blocks and short answers unchanged", () => {
    expect(reflowAnswer("Xin chào! Mình có thể giúp gì?")).toBe("Xin chào! Mình có thể giúp gì?");
    expect(reflowAnswer("```\na: 1. b\n```")).toBe("```\na: 1. b\n```");
  });
});
