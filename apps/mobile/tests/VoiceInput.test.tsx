import { useState } from "react";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react-native";
import { AppState, Text, TextInput, type AppStateStatus } from "react-native";
import { NavigationContext } from "@react-navigation/native";
import { createVoiceSession } from "../src/services/voiceInput";
import type { VoiceCallbacks } from "../src/services/voiceInput.types";
import { useVoiceInput } from "../src/components/useVoiceInput";
import { VoiceInputButton } from "../src/components/VoiceInputButton";
import { CompanionComposer } from "../src/features/trip_companion/components/CompanionComposer";
import { NarrationConversation } from "../src/features/guide/screens/NarrationChatScreen";
import { AuthProvider } from "../src/features/auth/AuthContext";

jest.mock("../src/services/voiceInput", () => ({ createVoiceSession: jest.fn() }));
let callbacks: VoiceCallbacks;
const start = jest.fn<Promise<void>, [string]>();
const stop = jest.fn();
const dispose = jest.fn();
beforeEach(() => {
  jest.clearAllMocks();
  jest.spyOn(AppState, "addEventListener").mockReturnValue({ remove: jest.fn() });
  start.mockResolvedValue(undefined);
  jest.mocked(createVoiceSession).mockImplementation((handlers) => { callbacks = handlers; return { start, stop, dispose }; });
});
afterEach(() => { cleanup(); jest.restoreAllMocks(); });

function Harness({ disabled = false, maxLength = 500 }: { disabled?: boolean; maxLength?: number }) {
  const [value, setValue] = useState("Đà Lạt");
  const voice = useVoiceInput({ value, onChange: setValue, maxLength, disabled, language: "en-US" });
  return <><TextInput accessibilityLabel="draft" value={value} onChangeText={setValue} /><VoiceInputButton active={voice.active} disabled={disabled} onPress={() => void voice.toggle()} />{voice.error ? <Text>{voice.error}</Text> : null}</>;
}

it("only starts on a tap and replaces partials while preserving the existing draft", async () => {
  render(<Harness />);
  expect(createVoiceSession).not.toHaveBeenCalled();
  fireEvent.press(screen.getByLabelText("Nhập bằng giọng nói"));
  await waitFor(() => expect(start).toHaveBeenCalledWith("en-US"));
  act(() => callbacks.onText("có"));
  expect(screen.getByLabelText("draft").props.value).toBe("Đà Lạt có");
  act(() => callbacks.onText("có gì đẹp"));
  expect(screen.getByLabelText("draft").props.value).toBe("Đà Lạt có gì đẹp");
  fireEvent.press(screen.getByLabelText("Dừng nhập giọng nói"));
  expect(stop).toHaveBeenCalledTimes(1);
  act(() => callbacks.onText("có gì đẹp?"));
  act(() => callbacks.onEnd());
  expect(screen.getByLabelText("draft").props.value).toBe("Đà Lạt có gì đẹp?");
  expect(dispose).toHaveBeenCalledTimes(1);
});

it("retains the draft after permission denial and dismisses the error on edit", async () => {
  start.mockRejectedValueOnce(new Error("not-allowed"));
  render(<Harness />);
  fireEvent.press(screen.getByLabelText("Nhập bằng giọng nói"));
  expect(await screen.findByText(/Chưa được phép dùng micro/)).toBeTruthy();
  expect(screen.getByLabelText("draft").props.value).toBe("Đà Lạt");
  fireEvent.changeText(screen.getByLabelText("draft"), "Nha Trang");
  expect(screen.queryByText(/Chưa được phép dùng micro/)).toBeNull();
  fireEvent.changeText(screen.getByLabelText("draft"), "Đà Lạt");
  expect(screen.queryByText(/Chưa được phép dùng micro/)).toBeNull();
});

it("keeps the character-limit error until an edit and ignores late results", async () => {
  render(<Harness maxLength={10} />);
  fireEvent.press(screen.getByLabelText("Nhập bằng giọng nói"));
  await waitFor(() => expect(start).toHaveBeenCalled());
  act(() => callbacks.onText("có gì đẹp"));
  expect(screen.getByLabelText("draft").props.value).toHaveLength(10);
  expect(dispose).toHaveBeenCalledTimes(1);
  expect(screen.getByText("Đã đạt giới hạn 10 ký tự.")).toBeTruthy();
  act(() => callbacks.onText("late"));
  expect(screen.getByLabelText("draft").props.value).toHaveLength(10);
  fireEvent.changeText(screen.getByLabelText("draft"), "Đà Lạt");
  expect(screen.queryByText("Đã đạt giới hạn 10 ký tự.")).toBeNull();
});

it("cancels pending permission on unmount and does not update the next screen", async () => {
  let grant!: () => void;
  start.mockImplementationOnce(() => new Promise<void>((resolve) => { grant = resolve; }));
  const view = render(<Harness />);
  fireEvent.press(screen.getByLabelText("Nhập bằng giọng nói"));
  view.unmount();
  await act(async () => grant());
  expect(dispose).toHaveBeenCalledTimes(1);
});

it("disposes on navigation blur and on app background", async () => {
  let blur!: () => void;
  let background!: (state: AppStateStatus) => void;
  jest.spyOn(AppState, "addEventListener").mockImplementation((_event, callback) => { background = callback; return { remove: jest.fn() }; });
  const navigation = { addListener: jest.fn((_event, callback) => { blur = callback; return jest.fn(); }) };
  render(<NavigationContext.Provider value={navigation as never}><Harness /></NavigationContext.Provider>);
  fireEvent.press(screen.getByLabelText("Nhập bằng giọng nói"));
  await waitFor(() => expect(start).toHaveBeenCalledTimes(1));
  act(() => blur());
  expect(dispose).toHaveBeenCalledTimes(1);
  fireEvent.press(screen.getByLabelText("Nhập bằng giọng nói"));
  await waitFor(() => expect(start).toHaveBeenCalledTimes(2));
  act(() => background("background"));
  expect(dispose).toHaveBeenCalledTimes(2);

});

it("disables recording when the composer becomes unavailable", async () => {
  const view = render(<Harness />);
  fireEvent.press(screen.getByLabelText("Nhập bằng giọng nói"));
  await waitFor(() => expect(start).toHaveBeenCalled());
  view.rerender(<Harness disabled />);
  expect(dispose).toHaveBeenCalledTimes(1);
});

it("puts speech in the companion input without sending; sends only after user confirmation", async () => {
  const send = jest.fn();
  function Composer() { const [draft, change] = useState(""); return <CompanionComposer value={draft} onChangeText={change} onSend={() => send(draft)} onStop={jest.fn()} phase="idle" />; }
  render(<Composer />);
  fireEvent.press(screen.getByLabelText("Nhập bằng giọng nói"));
  await waitFor(() => expect(start).toHaveBeenCalledWith("vi-VN"));
  act(() => callbacks.onText("Tiếp theo tôi đi đâu?"));
  expect(screen.getByTestId("companion-input").props.value).toBe("Tiếp theo tôi đi đâu?");
  expect(screen.getByTestId("companion-send").props.accessibilityState.disabled).toBe(true);
  expect(send).not.toHaveBeenCalled();
  act(() => callbacks.onEnd());
  fireEvent.press(screen.getByTestId("companion-send"));
  expect(send).toHaveBeenCalledWith("Tiếp theo tôi đi đâu?");
});

it("dismisses the companion voice error when sending an existing draft", async () => {
  start.mockRejectedValueOnce(new Error("unsupported"));
  const send = jest.fn();
  function Composer() {
    const [draft, setDraft] = useState("Tiếp theo tôi đi đâu?");
    return <CompanionComposer value={draft} onChangeText={setDraft} onSend={() => { send(draft); setDraft(""); }} onStop={jest.fn()} phase="idle" />;
  }
  render(<Composer />);
  fireEvent.press(screen.getByLabelText("Nhập bằng giọng nói"));
  expect(await screen.findByText(/chưa hỗ trợ nhận giọng nói/)).toBeTruthy();
  fireEvent.press(screen.getByTestId("companion-send"));
  expect(send).toHaveBeenCalledWith("Tiếp theo tôi đi đâu?");
  expect(screen.getByTestId("companion-input").props.value).toBe("");
  expect(screen.queryByText(/chưa hỗ trợ nhận giọng nói/)).toBeNull();
});

it("puts speech in the narration draft without creating a session or calling RAG", async () => {
  const api = {
    getDestinations: jest.fn().mockResolvedValue({ items: [{ destination_id: "da-lat", name_vi: "Đà Lạt" }] }),
    getDestinationPois: jest.fn().mockResolvedValue({ items: [] }),
    createAgentSession: jest.fn(), startNarrationRun: jest.fn()
  };
  render(<AuthProvider api={api as never}><NarrationConversation options={{ destinationId: "da-lat" }} /></AuthProvider>);
  await screen.findByText("Bạn muốn khám phá điều gì?");
  fireEvent.press(screen.getByLabelText("Nhập bằng giọng nói"));
  await waitFor(() => expect(start).toHaveBeenCalledWith("vi-VN"));
  act(() => callbacks.onText("Ga Đà Lạt hoàn thành năm nào?"));
  expect(screen.getByLabelText("Câu hỏi về địa điểm").props.value).toBe("Ga Đà Lạt hoàn thành năm nào?");
  expect(screen.getByTestId("narration-send").props.accessibilityState.disabled).toBe(true);
  act(() => callbacks.onEnd());
  expect(screen.getByTestId("narration-send").props.accessibilityState.disabled).toBe(false);
  expect(api.createAgentSession).not.toHaveBeenCalled();
  expect(api.startNarrationRun).not.toHaveBeenCalled();
});
