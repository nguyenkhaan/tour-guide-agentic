import type { VoiceCallbacks, VoiceSession } from "./voiceInput.types";

type Recognition = {
  lang: string; interimResults: boolean; continuous: boolean; maxAlternatives: number;
  onresult: ((event: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void; stop: () => void; abort: () => void;
};

export function createVoiceSession(callbacks: VoiceCallbacks): VoiceSession {
  const browser = globalThis as typeof globalThis & {
    SpeechRecognition?: new () => Recognition;
    webkitSpeechRecognition?: new () => Recognition;
  };
  const Constructor = browser.SpeechRecognition ?? browser.webkitSpeechRecognition;
  if (!Constructor) throw new Error("unsupported");
  const recognition = new Constructor();
  recognition.interimResults = true;
  recognition.continuous = false;
  recognition.maxAlternatives = 1;
  // Web results are cumulative. Rebuild the utterance instead of appending each partial.
  recognition.onresult = (event) => callbacks.onText(Array.from(event.results, (result) => result[0]?.transcript ?? "").join(" "));
  recognition.onerror = (event) => callbacks.onError(event.error);
  recognition.onend = callbacks.onEnd;
  return {
    async start(language) { recognition.lang = language; recognition.start(); },
    stop() { recognition.stop(); },
    dispose() {
      recognition.onresult = null; recognition.onerror = null; recognition.onend = null;
      recognition.abort();
    }
  };
}
