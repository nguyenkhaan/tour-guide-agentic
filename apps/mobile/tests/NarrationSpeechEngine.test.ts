import { getAvailableVoicesAsync, speak, stop } from "../src/features/guide/narrationSpeechEngine.web";

const root = globalThis as typeof globalThis & { window: Window & typeof globalThis };
const originalWindow = root.window;
const originalConstructor = globalThis.SpeechSynthesisUtterance;
let voices: SpeechSynthesisVoice[];
let changed: Set<() => void>;
let engine: { getVoices: jest.Mock; speak: jest.Mock; cancel: jest.Mock; addEventListener: jest.Mock; removeEventListener: jest.Mock };
let previousEngine: SpeechSynthesis | undefined;
const vietnamese = { voiceURI: "vi-one", name: "Giọng Việt", lang: "vi-VN" } as SpeechSynthesisVoice;
const english = { voiceURI: "en-one", name: "English", lang: "en-US" } as SpeechSynthesisVoice;

beforeEach(() => {
  if (!root.window) Object.defineProperty(root, "window", { configurable: true, value: root });
  previousEngine = window.speechSynthesis;
  voices = [english, vietnamese]; changed = new Set();
  engine = {
    getVoices: jest.fn(() => voices), speak: jest.fn(), cancel: jest.fn(),
    addEventListener: jest.fn((_event, callback) => changed.add(callback)),
    removeEventListener: jest.fn((_event, callback) => changed.delete(callback))
  };
  Object.defineProperty(window, "speechSynthesis", { configurable: true, value: engine });
  Object.defineProperty(globalThis, "SpeechSynthesisUtterance", { configurable: true, value: class { constructor(public text: string) {} } });
});
afterEach(async () => {
  await stop(); jest.useRealTimers();
  Object.defineProperty(window, "speechSynthesis", { configurable: true, value: previousEngine });
  Object.defineProperty(globalThis, "SpeechSynthesisUtterance", { configurable: true, value: originalConstructor });
  Object.defineProperty(root, "window", { configurable: true, value: originalWindow });
});

it("sets the actual matching voice object and reads the exact supplied text", () => {
  speak("Hòn Chồng có cảnh quan đá và biển.", { language: "vi-VN", voice: "vi-one", rate: 1 });
  const utterance = engine.speak.mock.calls[0][0];
  expect(utterance.voice).toBe(vietnamese);
  expect(utterance.lang).toBe("vi-VN");
  expect(utterance.text).toBe("Hòn Chồng có cảnh quan đá và biển.");
});

it("refuses a missing voice identifier rather than falling back to the first English voice", () => {
  voices = [english];
  expect(() => speak("Nội dung Việt.", { language: "vi-VN", voice: "vi-removed" })).toThrow("matching-voice-unavailable");
  expect(engine.speak).not.toHaveBeenCalled();
});

it("refuses an explicitly selected voice in the wrong language", () => {
  expect(() => speak("Nội dung Việt.", { language: "vi-VN", voice: "en-one" })).toThrow();
  expect(engine.speak).not.toHaveBeenCalled();
});

it("waits for late Vietnamese voices without accepting an initial English-only list", async () => {
  voices = [english];
  const pending = getAvailableVoicesAsync("vi");
  expect(changed.size).toBe(1);
  voices.push(vietnamese); [...changed].forEach((callback) => callback());
  expect(await pending).toEqual(expect.arrayContaining([expect.objectContaining({ identifier: "vi-one" })]));
  expect(changed.size).toBe(0);
});

it("bounds the wait when no matching voice exists", async () => {
  jest.useFakeTimers(); voices = [english];
  const pending = getAvailableVoicesAsync("vi");
  jest.advanceTimersByTime(2000);
  expect(await pending).toEqual([expect.objectContaining({ identifier: "en-one" })]);
  expect(changed.size).toBe(0);
  expect(engine.speak).not.toHaveBeenCalled();
});

it("detaches callbacks and cancels the old utterance on stop", async () => {
  speak("Nội dung Việt.", { language: "vi-VN", voice: "vi-one", onDone: jest.fn() });
  const utterance = engine.speak.mock.calls[0][0];
  await stop();
  expect(utterance.onend).toBeNull(); expect(utterance.onboundary).toBeNull();
  expect(engine.cancel).toHaveBeenCalledTimes(1);
});
