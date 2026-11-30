import { requireOptionalNativeModule } from "expo";
import { createVoiceSession } from "../src/services/voiceInput";
import { createVoiceSession as createWebSession } from "../src/services/voiceInput.web";

jest.mock("expo", () => ({ requireOptionalNativeModule: jest.fn() }));
afterEach(() => { jest.clearAllMocks(); delete (globalThis as Record<string, unknown>).SpeechRecognition; });
const callbacks = () => ({ onText: jest.fn(), onEnd: jest.fn(), onError: jest.fn() });

it("does not start a native recognizer after permission resolves for a disposed session", async () => {
  let grant!: (value: { granted: boolean }) => void;
  const module = { isRecognitionAvailable: () => true, addListener: jest.fn(() => ({ remove: jest.fn() })), requestPermissionsAsync: () => new Promise((resolve) => { grant = resolve; }), start: jest.fn(), abort: jest.fn() };
  jest.mocked(requireOptionalNativeModule).mockReturnValue(module);
  const session = createVoiceSession(callbacks());
  const permission = session.start("vi-VN");
  session.dispose(); grant({ granted: true }); await permission;
  expect(module.start).not.toHaveBeenCalled();
});

it("requests native permission only on start, streams partials and never persists audio", async () => {
  const handlers: Record<string, (event: unknown) => void> = {};
  const module = { isRecognitionAvailable: () => true, addListener: jest.fn((name, callback) => { handlers[name] = callback; return { remove: jest.fn() }; }), requestPermissionsAsync: jest.fn().mockResolvedValue({ granted: true }), start: jest.fn(), stop: jest.fn(), abort: jest.fn() };
  jest.mocked(requireOptionalNativeModule).mockReturnValue(module);
  const events = callbacks(); const session = createVoiceSession(events);
  expect(module.requestPermissionsAsync).not.toHaveBeenCalled();
  await session.start("en-US");
  expect(module.start).toHaveBeenCalledWith(expect.objectContaining({ lang: "en-US", interimResults: true, recordingOptions: { persist: false } }));
  handlers.result({ results: [{ transcript: "Da Lat" }] });
  expect(events.onText).toHaveBeenCalledWith("Da Lat");
  session.stop(); expect(module.stop).toHaveBeenCalledTimes(1);
  session.dispose(); expect(module.abort).toHaveBeenCalledTimes(1);
});

it.each([true, false])("allows a replacement capture after the disposed session ends (aborted error: %s)", async (hasAbortError) => {
  const listeners = new Map<string, Set<(event: unknown) => void>>();
  const emit = (name: string, event?: unknown) => listeners.get(name)?.forEach((handler) => handler(event));
  const module = {
    isRecognitionAvailable: () => true,
    requestPermissionsAsync: jest.fn().mockResolvedValue({ granted: true }),
    addListener: (name: string, handler: (event: unknown) => void) => {
      const handlers = listeners.get(name) ?? new Set<(event: unknown) => void>();
      listeners.set(name, handlers);
      handlers.add(handler);
      return { remove: () => handlers.delete(handler) };
    },
    start: jest.fn(),
    abort: jest.fn(),
  };
  jest.mocked(requireOptionalNativeModule).mockReturnValue(module);
  const firstEvents = callbacks();
  const first = createVoiceSession(firstEvents);
  await first.start("vi-VN");
  first.dispose();

  const replacementEvents = callbacks();
  const replacement = createVoiceSession(replacementEvents);
  const starting = replacement.start("en-US");
  await Promise.resolve();
  expect(module.start).toHaveBeenCalledTimes(1);
  if (hasAbortError) emit("error", { error: "aborted" });
  emit("result", { results: [{ transcript: "obsolete" }] });
  emit("end");
  await starting;
  expect(module.start).toHaveBeenCalledTimes(2);
  expect(firstEvents.onError).not.toHaveBeenCalled();
  expect(firstEvents.onEnd).not.toHaveBeenCalled();
  expect(replacementEvents.onError).not.toHaveBeenCalled();
  expect(replacementEvents.onEnd).not.toHaveBeenCalled();
  expect(replacementEvents.onText).not.toHaveBeenCalled();

  emit("result", { results: [{ transcript: "Da Lat" }] });
  expect(replacementEvents.onText).toHaveBeenCalledWith("Da Lat");
  emit("error", { error: "no-speech" });
  expect(replacementEvents.onError).toHaveBeenCalledWith("no-speech");
  replacement.dispose();
  emit("end");
  expect(module.abort).toHaveBeenCalledTimes(1);
  expect([...listeners.values()].every((handlers) => handlers.size === 0)).toBe(true);
});

it("reports a missing native module without crashing screen initialization", () => {
  jest.mocked(requireOptionalNativeModule).mockReturnValue(null);
  expect(() => createVoiceSession(callbacks())).toThrow("native-build-required");
});

it("rebuilds cumulative browser results and detaches handlers before abort", async () => {
  const recognition = { lang: "", interimResults: false, continuous: false, maxAlternatives: 0, start: jest.fn(), stop: jest.fn(), abort: jest.fn(), onresult: null as null | ((event: unknown) => void), onerror: null, onend: null };
  (globalThis as Record<string, unknown>).SpeechRecognition = function () { return recognition; };
  const events = callbacks(); const session = createWebSession(events);
  await session.start("vi-VN");
  expect(recognition.interimResults).toBe(true);
  recognition.onresult!({ results: [[{ transcript: "Ga" }], [{ transcript: "Đà Lạt" }]] });
  expect(events.onText).toHaveBeenCalledWith("Ga Đà Lạt");
  session.dispose(); expect(recognition.onresult).toBeNull(); expect(recognition.abort).toHaveBeenCalledTimes(1);
});
