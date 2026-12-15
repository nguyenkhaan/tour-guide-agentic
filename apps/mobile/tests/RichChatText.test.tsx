import { fireEvent, render, screen } from "@testing-library/react-native";

import type { Message } from "../src/api/client/tourGuideApi";
import { RichChatText } from "../src/features/conversation/components/RichChatText";

const citation = {
  chunk_id: "chunk-1", doc_id: "station-history", section: "Lịch sử nhà ga",
  quote: "Ga hoàn thành năm 1938.", source_url: "https://example.com/station", source_type: "knowledge"
};
const message: Message = {
  message_id: "message-1", agent_session_id: "session-1", role: "assistant",
  content: "## Ga Đà Lạt\n**Hoàn thành năm 1938** [station-history §Lịch sử nhà ga]\n\n- Tuyến tham quan\n- Trại Mát",
  citations_json: [citation], created_at: "2026-12-16T00:00:00Z"
};

it("renders Markdown structure and blue numbered citations that open the cited source", () => {
  render(<RichChatText message={message} />);
  expect(screen.getByText("Ga Đà Lạt")).toBeTruthy();
  expect(screen.getByText("Hoàn thành năm 1938")).toBeTruthy();
  expect(screen.getByText("Tuyến tham quan")).toBeTruthy();
  expect(screen.getByText("Trại Mát")).toBeTruthy();
  expect(screen.queryByText("**Hoàn thành năm 1938**")).toBeNull();
  fireEvent.press(screen.getByTestId("inline-citation-1"));
  expect(screen.getByText("Ga hoàn thành năm 1938.")).toBeTruthy();
  fireEvent.press(screen.getByRole("button", { name: "Đóng nguồn" }));
  fireEvent.press(screen.getByRole("button", { name: "Xem nguồn 1: Lịch sử nhà ga" }));
  expect(screen.getByText("Ga hoàn thành năm 1938.")).toBeTruthy();
});

it("keeps malformed source markers as text and does not create a false source", () => {
  render(<RichChatText message={{ ...message, content: "Giữ nguyên [9] và **nội dung**.", citations_json: [] }} />);
  expect(screen.getByText(/Giữ nguyên \[9\] và nội dung\./)).toBeTruthy();
  expect(screen.queryByRole("button", { name: /Xem nguồn/ })).toBeNull();
});

it("opens a citation excerpt even when the source has no external URL", () => {
  render(<RichChatText message={{ ...message, citations_json: [{ ...citation, source_url: null }] }} />);
  fireEvent.press(screen.getByRole("button", { name: "Xem nguồn 1: Lịch sử nhà ga" }));
  expect(screen.getByText("Ga hoàn thành năm 1938.")).toBeTruthy();
  expect(screen.getByRole("link", { name: "Mở nguồn 1: Lịch sử nhà ga" }).props.accessibilityState.disabled).toBe(true);
});
