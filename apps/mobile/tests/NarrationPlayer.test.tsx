import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react-native";
import { AppState, Modal, type AppStateStatus } from "react-native";
import { NavigationContext } from "@react-navigation/native";
import * as Speech from "expo-speech";
import { NarrationPlayer } from "../src/features/guide/components/NarrationPlayer";
import { narrationSpeechText, speechChunk } from "../src/features/guide/narrationSpeech";

jest.mock("expo-speech", () => ({ speak: jest.fn(), stop: jest.fn(), getAvailableVoicesAsync: jest.fn() }));
const answer = "Ga Đà Lạt hoàn thành năm 1938. [da-lat:doc:ga:vi §Lịch sử]\n\nKiến trúc có ba mái nhọn. [1]";
const originalAppState = AppState.currentState;
beforeEach(() => {
  AppState.currentState = "active";
  jest.clearAllMocks();
  jest.mocked(Speech.speak).mockImplementation((_text, options) => { options?.onStart?.(); });
  jest.mocked(Speech.stop).mockResolvedValue(undefined);
  jest.mocked(Speech.getAvailableVoicesAsync).mockResolvedValue([{ identifier: "vi-one", name: "Giọng Việt", language: "vi-VN", quality: "Default" as Speech.VoiceQuality }, { identifier: "en-one", name: "English voice", language: "en-US", quality: "Default" as Speech.VoiceQuality }]);
});
afterEach(() => { cleanup(); jest.restoreAllMocks(); AppState.currentState = originalAppState; });
const lastOptions = () => jest.mocked(Speech.speak).mock.calls.at(-1)![1]!;

it("shows playback status, progress and accessible controls together", async () => {
  render(<NarrationPlayer answer={answer} language="vi" />);
  expect(screen.queryByText(/Sẵn sàng đọc/)).toBeNull();
  expect(screen.getByLabelText("Nghe thuyết minh")).toBeTruthy();
  expect(screen.getByLabelText("Tiến độ đọc nội dung").props.accessibilityValue.now).toBe(0);
  expect(screen.getByLabelText("Nghe lại từ đầu")).toBeTruthy();
  expect(screen.getByText("Giọng đọc · Tốc độ")).toBeTruthy();
  await act(async () => { await Promise.resolve(); });
});

it("applies settings, closes the dialog and resumes without generating new content", async () => {
  const changed = jest.fn();
  render(<NarrationPlayer answer={answer} language="vi" onPreferencesChange={changed} />);
  fireEvent.press(screen.getByText("Giọng đọc · Tốc độ"));
  await screen.findByText("Giọng Việt");
  fireEvent.press(screen.getByLabelText("Tốc độ 1.5x"));
  fireEvent.press(screen.getByText("Giọng Việt"));
  expect(screen.getByText("Cấu hình: 1.5x · Giọng Việt · vi-VN")).toBeTruthy();
  fireEvent.press(screen.getByText("Áp dụng và nghe tiếp"));
  expect(screen.queryByText("Xong")).toBeNull();
  await waitFor(() => expect(lastOptions()).toEqual(expect.objectContaining({ rate: 1.5, voice: "vi-one" })));
  expect(changed).toHaveBeenLastCalledWith(1.5, "vi-one");
});

it("waits for engine start before reporting playback and ignores start after pause", async () => {
  jest.mocked(Speech.speak).mockImplementation(() => undefined);
  render(<NarrationPlayer answer={answer} language="vi" autoPlay />);
  await waitFor(() => expect(Speech.speak).toHaveBeenCalled());
  expect(screen.getByLabelText("Dừng chuẩn bị thuyết minh")).toBeTruthy();
  const old = lastOptions();
  fireEvent.press(screen.getByLabelText("Dừng chuẩn bị thuyết minh"));
  act(() => { old.onStart?.(); });
  expect(screen.getByLabelText("Nghe thuyết minh")).toBeTruthy();
  fireEvent.press(screen.getByLabelText("Nghe thuyết minh"));
  await waitFor(() => expect(Speech.speak).toHaveBeenCalledTimes(2));
  act(() => { lastOptions().onStart?.(); });
  expect(screen.getByLabelText("Tạm dừng thuyết minh")).toBeTruthy();
});

it("does not play after being paused while loading voices", async () => {
  render(<NarrationPlayer answer={answer} language="vi" />);
  await act(async () => { await Promise.resolve(); });
  let resolve!: (voices: Speech.Voice[]) => void;
  jest.mocked(Speech.getAvailableVoicesAsync).mockImplementationOnce(() => new Promise((done) => { resolve = done; }));
  fireEvent.press(screen.getByLabelText("Nghe thuyết minh"));
  await waitFor(() => expect(resolve).toBeDefined());
  fireEvent.press(screen.getByLabelText("Dừng chuẩn bị thuyết minh"));
  await act(async () => { resolve([{ identifier: "vi-one", name: "Giọng Việt", language: "vi-VN", quality: "Default" as Speech.VoiceQuality }]); });
  expect(Speech.speak).not.toHaveBeenCalled();
});

it("shows voice loading failure inside settings and recovers on reload", async () => {
  jest.mocked(Speech.getAvailableVoicesAsync).mockRejectedValueOnce(new Error("unavailable"));
  render(<NarrationPlayer answer={answer} language="vi" />);
  await screen.findByRole("alert");
  fireEvent.press(screen.getByText("Giọng đọc · Tốc độ"));
  expect(screen.getByRole("alert").props.children).toContain("Chưa tải được danh sách");
  expect(screen.queryByText("Thiết bị chưa cung cấp giọng Tiếng Việt.")).toBeNull();
  expect(screen.getByRole("button", { name: "Áp dụng và nghe tiếp" }).props.accessibilityState.disabled).toBe(true);
  fireEvent.press(screen.getByText("Tải lại danh sách giọng"));
  await screen.findByText("Giọng Việt");
  expect(screen.queryByRole("alert")).toBeNull();
});

it("requires an explicit replacement when the selected voice disappears", async () => {
  render(<NarrationPlayer answer={answer} language="vi" initialVoice="vi-removed" />);
  fireEvent.press(screen.getByText("Giọng đọc · Tốc độ"));
  await screen.findByText("Giọng Việt");
  expect(screen.getByRole("alert").props.children).toContain("không còn khả dụng");
  fireEvent.press(screen.getByText("Tự chọn giọng đúng ngôn ngữ"));
  expect(screen.queryByRole("alert")).toBeNull();
  fireEvent.press(screen.getByText("Áp dụng và nghe tiếp"));
  await waitFor(() => expect(lastOptions().voice).toBe("vi-one"));
});

it("resumes the current chunk when the engine does not report word boundaries", async () => {
  const text = "Một đoạn thuyết minh dài. ".repeat(30).trim();
  render(<NarrationPlayer answer={text} language="vi" autoPlay />);
  await waitFor(() => expect(Speech.speak).toHaveBeenCalled());
  const first = lastOptions();
  const end = speechChunk(text, 0).end;
  act(() => { (first.onDone as () => void)(); });
  const progress = screen.getByLabelText("Tiến độ đọc nội dung").props.accessibilityValue.now;
  expect(progress).toBe(Math.floor(end / text.length * 100));
  act(() => { (first.onDone as () => void)(); first.onStart?.(); });
  expect(Speech.speak).toHaveBeenCalledTimes(2);
  fireEvent.press(screen.getByLabelText("Tạm dừng thuyết minh"));
  fireEvent.press(screen.getByLabelText("Nghe thuyết minh"));
  await waitFor(() => expect(Speech.speak).toHaveBeenCalledTimes(3));
  expect(jest.mocked(Speech.speak).mock.calls.at(-1)![0]).toBe(speechChunk(text, end).text);
});

it("cleans citation markers and URLs only in the spoken copy", () => {
  expect(narrationSpeechText(answer + " https://example.com/history")).toBe("Ga Đà Lạt hoàn thành năm 1938. \n\nKiến trúc có ba mái nhọn.");
  expect(answer).toContain("§Lịch sử");
});

it("splits long text within engine limits without dropping content", () => {
  const text = "Đà Lạt có cảnh đẹp. ".repeat(80);
  let offset = 0, combined = "";
  while (offset < text.length) {
    const part = speechChunk(text, offset);
    expect(part.text.length).toBeLessThanOrEqual(260);
    expect(part.end).toBeGreaterThan(offset);
    combined += part.text; offset = part.end;
  }
  expect(combined).toBe(text);
});

it("reads only the cleaned answer after generation and reports actual boundary progress", async () => {
  render(<NarrationPlayer answer={answer} language="vi" autoPlay />);
  await waitFor(() => expect(Speech.speak).toHaveBeenCalled());
  expect(jest.mocked(Speech.speak).mock.calls[0][0]).not.toMatch(/§|\[1\]|https/);
  expect(lastOptions().language).toBe("vi-VN");
  act(() => { (lastOptions().onBoundary as (event: { charIndex: number }) => void)({ charIndex: 10 }); });
  expect(screen.getByLabelText("Tiến độ đọc nội dung").props.accessibilityValue.now).toBeGreaterThan(0);
});

it("does not autoplay when mounted in the background", async () => {
  AppState.currentState = "background";
  render(<NarrationPlayer answer={answer} language="vi" autoPlay />);
  await act(async () => { await Promise.resolve(); });
  expect(Speech.speak).not.toHaveBeenCalled();
});

it("does not autoplay when mounted in a hidden browser tab", async () => {
  const originalDocument = Object.getOwnPropertyDescriptor(globalThis, "document");
  Object.defineProperty(globalThis, "document", {
    configurable: true,
    value: { hidden: true, addEventListener: jest.fn(), removeEventListener: jest.fn() },
  });
  try {
    render(<NarrationPlayer answer={answer} language="vi" autoPlay />);
    await act(async () => { await Promise.resolve(); });
    expect(Speech.speak).not.toHaveBeenCalled();
  } finally {
    cleanup();
    if (originalDocument) Object.defineProperty(globalThis, "document", originalDocument);
    else Reflect.deleteProperty(globalThis, "document");
  }
});

it("does not speak cached content until the user presses play", async () => {
  render(<NarrationPlayer answer="Verified answer." language="en" />);
  await screen.findByLabelText("Nghe thuyết minh");
  expect(Speech.speak).not.toHaveBeenCalled();
  fireEvent.press(screen.getByLabelText("Nghe thuyết minh"));
  await waitFor(() => expect(Speech.speak).toHaveBeenCalledWith("Verified answer.", expect.objectContaining({ language: "en-US" })));
});

it("pauses, ignores late callbacks, and resumes from the last spoken boundary", async () => {
  render(<NarrationPlayer answer={answer} language="vi" autoPlay />);
  await waitFor(() => expect(Speech.speak).toHaveBeenCalled());
  const old = lastOptions();
  act(() => { (old.onBoundary as (event: { charIndex: number }) => void)({ charIndex: 10 }); });
  fireEvent.press(screen.getByLabelText("Tạm dừng thuyết minh"));
  const calls = jest.mocked(Speech.speak).mock.calls.length;
  act(() => { (old.onDone as () => void)(); });
  expect(Speech.speak).toHaveBeenCalledTimes(calls);
  fireEvent.press(screen.getByLabelText("Nghe thuyết minh"));
  await waitFor(() => expect(Speech.speak).toHaveBeenCalledTimes(calls + 1));
  expect(jest.mocked(Speech.speak).mock.calls.at(-1)![0]).toBe(narrationSpeechText(answer).slice(10));
});

it("loads real matching voices and applies chosen rate/voice without changing the text", async () => {
  render(<NarrationPlayer answer="Lịch sử đã kiểm chứng." language="vi" />);
  fireEvent.press(screen.getByText("Giọng đọc · Tốc độ"));
  await screen.findByText("Giọng Việt");
  expect(screen.queryByText("English voice")).toBeNull();
  fireEvent.press(screen.getByLabelText("Tốc độ 1.25x"));
  fireEvent.press(screen.getByText("Giọng Việt"));
  fireEvent.press(screen.getByText("Xong"));
  expect(screen.queryByLabelText("Tốc độ 1.25x")).toBeNull();
  expect(screen.getByText("1.25x")).toBeTruthy();
  fireEvent.press(screen.getByLabelText("Nghe thuyết minh"));
  await waitFor(() => expect(Speech.speak).toHaveBeenCalledWith("Lịch sử đã kiểm chứng.", expect.objectContaining({ rate: 1.25, voice: "vi-one" })));
});

it("closes settings using the backdrop or Android back without losing selections", async () => {
  const view = render(<NarrationPlayer answer={answer} language="vi" />);
  fireEvent.press(screen.getByText("Giọng đọc · Tốc độ"));
  await screen.findByText("Giọng Việt");
  fireEvent.press(screen.getByLabelText("Tốc độ 1.5x"));
  fireEvent.press(screen.getByLabelText("Đóng cấu hình giọng đọc"));
  expect(screen.queryByText("Xong")).toBeNull();
  fireEvent.press(screen.getByText("Giọng đọc · Tốc độ"));
  expect(screen.getByLabelText("Tốc độ 1.5x").props.accessibilityState.selected).toBe(true);
  fireEvent(view.UNSAFE_getByType(Modal), "requestClose");
  expect(screen.queryByText("Xong")).toBeNull();
  fireEvent.press(screen.getByLabelText("Nghe thuyết minh"));
  await waitFor(() => expect(lastOptions().rate).toBe(1.5));
});

it("updates the selected voice immediately and resumes with the new settings", async () => {
  jest.mocked(Speech.getAvailableVoicesAsync).mockResolvedValue([
    { identifier: "vi-one", name: "Giọng Việt", language: "vi-VN", quality: "Default" as Speech.VoiceQuality },
    { identifier: "vi-two", name: "Giọng Việt khác", language: "vi-VN", quality: "Default" as Speech.VoiceQuality }
  ]);
  render(<NarrationPlayer answer={answer} language="vi" autoPlay />);
  await waitFor(() => expect(Speech.speak).toHaveBeenCalled());
  act(() => { (lastOptions().onBoundary as (event: { charIndex: number }) => void)({ charIndex: 10 }); });
  fireEvent.press(screen.getByText("Giọng đọc · Tốc độ"));
  fireEvent.press(screen.getByText("Giọng Việt khác"));
  fireEvent.press(screen.getByLabelText("Tốc độ 0.75x"));
  fireEvent.press(screen.getByText("Xong"));
  expect(screen.getByText("0.75x")).toBeTruthy();
  expect(Speech.speak).toHaveBeenCalledTimes(1);
  fireEvent.press(screen.getByLabelText("Nghe thuyết minh"));
  await waitFor(() => expect(Speech.speak).toHaveBeenLastCalledWith(narrationSpeechText(answer).slice(10), expect.objectContaining({ rate: 0.75, voice: "vi-two" })));
});

it("replays from the beginning and finishes all chunks", async () => {
  const text = "Một đoạn thuyết minh. ".repeat(25).trim();
  render(<NarrationPlayer answer={text} language="vi" autoPlay />);
  await waitFor(() => expect(Speech.speak).toHaveBeenCalled());
  while (!screen.queryByText("Đã đọc xong")) {
    act(() => { (lastOptions().onDone as () => void)(); });
  }
  expect(jest.mocked(Speech.speak).mock.calls.map(([part]) => part).join("")).toBe(text);
  fireEvent.press(screen.getByLabelText("Nghe lại từ đầu"));
  await waitFor(() => expect(jest.mocked(Speech.speak).mock.calls.at(-1)![0]).toBe(speechChunk(text, 0).text));
});

it("reports playback failure without hiding the narration", async () => {
  render(<NarrationPlayer answer={answer} language="vi" autoPlay />);
  await waitFor(() => expect(Speech.speak).toHaveBeenCalled());
  act(() => { (lastOptions().onError as (error: Error) => void)(new Error("unavailable")); });
  expect(screen.getByRole("alert")).toBeTruthy();
  expect(screen.getByLabelText("Nghe thuyết minh")).toBeTruthy();
});

it("stops on navigation blur, background and unmount", async () => {
  let blur!: () => void;
  let background!: (state: AppStateStatus) => void;
  jest.spyOn(AppState, "addEventListener").mockImplementation((_event, callback) => { background = callback; return { remove: jest.fn() }; });
  const navigation = { addListener: jest.fn((_event, callback) => { blur = callback; return jest.fn(); }) };
  const view = render(<NavigationContext.Provider value={navigation as never}><NarrationPlayer answer={answer} language="vi" autoPlay /></NavigationContext.Provider>);
  await waitFor(() => expect(Speech.speak).toHaveBeenCalled());
  const before = jest.mocked(Speech.stop).mock.calls.length;
  act(() => blur()); act(() => background("background")); view.unmount();
  await waitFor(() => expect(jest.mocked(Speech.stop).mock.calls.length).toBeGreaterThanOrEqual(before + 3));
});


it("never falls back to an English voice for Vietnamese text", async () => {
  jest.mocked(Speech.getAvailableVoicesAsync).mockResolvedValue([{ identifier: "en-only", name: "English only", language: "en-US", quality: "Default" as Speech.VoiceQuality }]);
  render(<NarrationPlayer answer={answer} language="vi" autoPlay />);
  await screen.findByRole("alert");
  expect(Speech.speak).not.toHaveBeenCalled();
  expect(screen.getByText("Thiết bị chưa cung cấp giọng Tiếng Việt.")).toBeTruthy();
});

it("chooses an explicit Vietnamese voice even when English is the first system voice", async () => {
  jest.mocked(Speech.getAvailableVoicesAsync).mockResolvedValue([
    { identifier: "en-default", name: "English", language: "en-US", quality: "Default" as Speech.VoiceQuality },
    { identifier: "vi-right", name: "Tiếng Việt", language: "vi_VN", quality: "Default" as Speech.VoiceQuality }
  ]);
  render(<NarrationPlayer answer={answer} language="vi" autoPlay />);
  await waitFor(() => expect(Speech.speak).toHaveBeenCalled());
  expect(lastOptions()).toEqual(expect.objectContaining({ voice: "vi-right", language: "vi-VN" }));
});

it("refreshes late voices and plays only when a matching voice exists", async () => {
  jest.mocked(Speech.getAvailableVoicesAsync).mockResolvedValue([]);
  render(<NarrationPlayer answer={answer} language="vi" autoPlay />);
  await screen.findByRole("alert");
  expect(Speech.speak).not.toHaveBeenCalled();
  jest.mocked(Speech.getAvailableVoicesAsync).mockResolvedValue([{ identifier: "vi-late", name: "Giọng Việt mới", language: "vi-VN", quality: "Default" as Speech.VoiceQuality }]);
  fireEvent.press(screen.getByText("Tải lại danh sách giọng"));
  await screen.findByText("Giọng Việt mới");
  fireEvent.press(screen.getByText("Xong"));
  fireEvent.press(screen.getByLabelText("Nghe thuyết minh"));
  await waitFor(() => expect(Speech.speak).toHaveBeenCalled());
  expect(lastOptions().voice).toBe("vi-late");
});

it("ignores the old answer callbacks after content changes", async () => {
  const view = render(<NarrationPlayer answer="Bản cũ." language="vi" autoPlay />);
  await waitFor(() => expect(Speech.speak).toHaveBeenCalledWith("Bản cũ.", expect.anything()));
  const old = lastOptions();
  view.rerender(<NarrationPlayer answer="Bản mới hoàn toàn." language="vi" autoPlay />);
  await waitFor(() => expect(Speech.speak).toHaveBeenLastCalledWith("Bản mới hoàn toàn.", expect.anything()));
  const count = jest.mocked(Speech.speak).mock.calls.length;
  act(() => { (old.onDone as () => void)(); });
  expect(Speech.speak).toHaveBeenCalledTimes(count);
});
