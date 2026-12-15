import { fireEvent, render, screen, within } from "@testing-library/react-native";
import { Linking } from "react-native";

import type { CompanionStep, Message } from "../src/api/client/tourGuideApi";
import { CompanionComposer } from "../src/features/trip_companion/components/CompanionComposer";
import { CompanionMessage } from "../src/features/trip_companion/components/CompanionMessage";
import { ThinkingSteps } from "../src/features/trip_companion/components/ThinkingSteps";
import { stageCopy } from "../src/features/trip_companion/stageCopy";

jest.mock("react-native/Libraries/Utilities/useWindowDimensions", () => ({
  __esModule: true,
  default: jest.fn(() => ({ width: 390, height: 844, scale: 2, fontScale: 1 }))
}));
// eslint-disable-next-line @typescript-eslint/no-require-imports
const useWindowDimensions = require("react-native/Libraries/Utilities/useWindowDimensions").default as jest.Mock;

const stages: CompanionStep["stage"][] = ["queued", "compacting", "reading_trip", "checking_weather", "writing"];
const steps: CompanionStep[] = stages.map((stage, index) => ({
  stage,
  label: null,
  started_at: `2026-11-27T00:00:0${index}Z`
}));

function message(overrides: Partial<Message>): Message {
  return {
    message_id: "m1",
    agent_session_id: "s1",
    role: "assistant",
    content: "Tiếp theo là Ga Đà Lạt.",
    citations_json: [],
    metadata_json: {},
    created_at: "2026-11-27T00:00:00Z",
    ...overrides
  } as Message;
}

afterEach(() => useWindowDimensions.mockReturnValue({ width: 390, height: 844, scale: 2, fontScale: 1 }));

describe("ThinkingSteps", () => {
  it("never shows more than 3 steps", () => {
    render(<ThinkingSteps steps={steps} running language="vi" />);

    expect(screen.getAllByTestId("thinking-step")).toHaveLength(3);
    expect(screen.getByText("Đang soạn câu trả lời…")).toBeTruthy();
    expect(screen.queryByText("Đang nén ngữ cảnh…")).toBeNull();
  });

  it("shows 2 steps under 360px", () => {
    useWindowDimensions.mockReturnValue({ width: 340, height: 700, scale: 2, fontScale: 1 });

    render(<ThinkingSteps steps={steps} running language="vi" />);

    expect(screen.getAllByTestId("thinking-step")).toHaveLength(2);
  });

  it("uses small badge text that still meets WCAG AA contrast", () => {
    render(<ThinkingSteps steps={steps.slice(0, 2)} running language="vi" />);

    const lines = screen.getAllByTestId("thinking-step");
    const textStyle = (index: number) => Object.assign({}, ...[within(lines[index]).getByText(/…$/).props.style].flat(3));
    expect(textStyle(0).fontSize).toBe(11.5);
    // Badge text: verified-green on verified-wash for finished steps, roam-blue-deep on roam-blue-wash for the current one
    // (both above 4.5:1); no opacity fade.
    expect(textStyle(0).color).toBe("#15803D");
    expect(textStyle(1).color).toBe("#1D4ED8");
    lines.forEach((line) => expect(Object.assign({}, ...[line.props.style].flat(3)).opacity).toBeUndefined());
  });

  it("announces only the current step", () => {
    render(<ThinkingSteps steps={steps} running language="vi" />);

    expect(screen.getByTestId("thinking-steps").props.accessibilityLabel).toBe("Đang soạn câu trả lời…");
  });

  it("collapsed summary shows seconds and expands", () => {
    render(<ThinkingSteps steps={steps} running={false} durationMs={4200} language="vi" />);

    fireEvent.press(screen.getByRole("button", { name: "Đã suy nghĩ 4 giây" }));

    expect(screen.getAllByTestId("thinking-step")).toHaveLength(5);
  });

  it("shows reconnecting copy while offline", () => {
    render(<ThinkingSteps steps={steps} running reconnecting language="vi" />);

    expect(screen.getByText("Mất kết nối, đang thử lại…")).toBeTruthy();
  });
});

describe("stageCopy", () => {
  it("stage copy matches table", () => {
    expect(stages.map((stage) => stageCopy(stage, null, "vi"))).toEqual([
      "Đang bắt đầu…",
      "Đang nén ngữ cảnh…",
      "Đang xem lịch trình…",
      "Đang xem thời tiết…",
      "Đang soạn câu trả lời…"
    ]);
    expect(stageCopy("checking_route", null, "vi")).toBe("Đang tính đường đi…");
    expect(stageCopy("searching_places", null, "vi")).toBe("Đang tìm địa điểm phù hợp…");
    expect(stageCopy("looking_up_place", "Ga Đà Lạt", "vi")).toBe("Đang tra cứu Ga Đà Lạt…");
    expect(stageCopy("looking_up_place", "Da Lat Station", "en")).toBe("Looking up Da Lat Station…");
    expect(stageCopy("compacting", null, "en")).toBe("Compacting context…");
    expect(stageCopy("looking_up_place", null, "vi")).toBe("Đang tra cứu địa điểm…");
  });
});

describe("CompanionComposer", () => {
  const base = { onChangeText: jest.fn(), onSend: jest.fn(), onStop: jest.fn() };

  it("send button disabled when empty", () => {
    render(<CompanionComposer {...base} value="  " phase="idle" />);

    expect(screen.getByTestId("companion-send").props.accessibilityState.disabled).toBe(true);
  });

  it("becomes stop while running and calls onStop", () => {
    const onStop = jest.fn();
    render(<CompanionComposer {...base} onStop={onStop} value="Câu tiếp" phase="running" />);

    fireEvent.press(screen.getByRole("button", { name: "Dừng trả lời" }));

    expect(onStop).toHaveBeenCalled();
    expect(screen.queryByTestId("companion-send")).toBeNull();
    expect(screen.getByLabelText("Hỏi trợ lý về chuyến đi").props.editable).not.toBe(false);
  });

  it("stopping shows spinner and is disabled", () => {
    render(<CompanionComposer {...base} value="" phase="stopping" />);

    const button = screen.getByRole("button", { name: "Đang dừng" });
    expect(button.props.accessibilityState.disabled).toBe(true);
  });

  it("is a 44px round button", () => {
    render(<CompanionComposer {...base} value="hi" phase="idle" />);

    const style = Object.assign({}, ...[screen.getByTestId("companion-send").props.style].flat(3));
    expect([style.width, style.height]).toEqual([44, 44]);
  });

  it("counter appears only near the limit", () => {
    const { rerender } = render(<CompanionComposer {...base} value={"a".repeat(900)} phase="idle" />);
    expect(screen.queryByText("900/1000")).toBeNull();

    rerender(<CompanionComposer {...base} value={"a".repeat(901)} phase="idle" />);
    expect(screen.getByText("901/1000")).toBeTruthy();
  });
});

describe("CompanionMessage", () => {
  const handlers = { onAction: jest.fn(), onResend: jest.fn() };

  it("cancelled user message offers resend", () => {
    const onResend = jest.fn();
    const user = message({ role: "user", content: "Đi đâu?", metadata_json: { run_status: "cancelled" } });
    render(<CompanionMessage {...handlers} onResend={onResend} message={user} language="vi" />);

    fireEvent.press(screen.getByRole("button", { name: "Gửi lại" }));

    expect(screen.getByText("Đã dừng")).toBeTruthy();
    expect(onResend).toHaveBeenCalledWith(user);
  });

  it("actions call onAction with payload", () => {
    const onAction = jest.fn();
    const answer = message({
      metadata_json: {
        steps,
        duration_ms: 3000,
        actions: [{ type: "open_itinerary_day", day_number: 2 }, { type: "open_place_qa", poi_id: "da-lat:poi:002" }]
      }
    });
    render(<CompanionMessage {...handlers} onAction={onAction} message={answer} language="vi" />);

    fireEvent.press(screen.getByRole("button", { name: "Mở ngày 2" }));
    expect(screen.queryByRole("button", { name: "Hỏi về địa điểm này" })).toBeNull();

    expect(onAction.mock.calls.map((call) => call[0])).toEqual([
      { type: "open_itinerary_day", day_number: 2 }
    ]);
    expect(screen.getByRole("button", { name: "Đã suy nghĩ 3 giây" })).toBeTruthy();
  });

  it("labels saved-itinerary sources and opens the source sheet", () => {
    const answer = message({
      citations_json: [
        { evidence_id: "trip:itinerary", source_type: "trip_context", section: "Lịch trình đã lưu", quote: "Ngày 2", source_url: null }
      ]
    });
    render(<CompanionMessage {...handlers} message={answer} language="vi" />);

    fireEvent.press(screen.getByRole("button", { name: "Xem nguồn 1: Lịch trình đã lưu" }));

    expect(screen.getByText("Ngày 2")).toBeTruthy();
  });
});

it("renders checked knowledge citations and the retrieval stage", () => {
  expect(stageCopy("retrieving_knowledge", "Ga Đà Lạt", "vi")).toBe("Đang tra cứu nguồn cho Ga Đà Lạt…");
  const answer = message({ citations_json: [{ evidence_id: "knowledge:chunk-1", source_type: "knowledge",
    section: "Lịch sử địa điểm", quote: "Nội dung đã được kiểm chứng.", source_url: "https://example.test/history" }] });
  render(<CompanionMessage message={answer} language="vi" onAction={jest.fn()} onResend={jest.fn()} />);
  fireEvent.press(screen.getByRole("button", { name: "Xem nguồn 1: Lịch sử địa điểm" }));
  expect(screen.getByText("Nội dung đã được kiểm chứng.")).toBeTruthy();
  expect(screen.getByLabelText("Mở nguồn 1: Lịch sử địa điểm")).toBeEnabled();
});

it("does not expose an executable link from stored citation metadata", () => {
  const answer = message({ citations_json: [{ evidence_id: "knowledge:chunk-2", source_type: "knowledge",
    section: "Nguồn", quote: "Chỉ là văn bản.", source_url: "javascript:alert(1)" }] });
  render(<CompanionMessage message={answer} language="vi" onAction={jest.fn()} onResend={jest.fn()} />);
  const open = jest.spyOn(Linking, "openURL").mockResolvedValue(undefined);
  fireEvent.press(screen.getByRole("button", { name: "Xem nguồn 1: Nguồn" }));
  expect(screen.getByLabelText("Mở nguồn 1: Nguồn")).toBeDisabled();
  fireEvent.press(screen.getByLabelText("Mở nguồn 1: Nguồn"));
  expect(open).not.toHaveBeenCalled();
  open.mockRestore();
});
