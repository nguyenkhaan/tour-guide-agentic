import type { SpeechOptions, Voice } from "expo-speech";

let current: SpeechSynthesisUtterance | null = null;
const matches = (actual: string, language: string) => actual.toLowerCase().replace(/_/g, "-").split("-")[0] === language;

/** Voice lists can arrive asynchronously; never infer availability from the lang hint. */
export async function getAvailableVoicesAsync(language?: string): Promise<Voice[]> {
  if (typeof window === "undefined" || !window.speechSynthesis) return [];
  const engine = window.speechSynthesis;
  const read = () => engine.getVoices().map((voice) => ({
    identifier: voice.voiceURI, name: voice.name, language: voice.lang,
    quality: "Default" as Voice["quality"]
  }));
  const ready = () => { const items = read(); return language ? items.some((item) => matches(item.language, language)) : items.length > 0; };
  if (ready()) return read();
  return new Promise((resolve) => {
    let ended = false;
    const finish = () => {
      if (ended) return;
      ended = true; clearTimeout(timer); engine.removeEventListener?.("voiceschanged", changed);
      resolve(read());
    };
    const changed = () => { if (ready()) finish(); };
    const timer = setTimeout(finish, 2000);
    engine.addEventListener?.("voiceschanged", changed);
    changed();
  });
}

export function speak(text: string, options: SpeechOptions): void {
  const engine = window.speechSynthesis;
  const voice = engine.getVoices().find((item) => item.voiceURI === options.voice);
  const language = options.language?.toLowerCase().split("-")[0];
  // expo-speech's web adapter falls back to voices[0] for missing identifiers.
  // Resolve the actual object here instead, and refuse any cross-language fallback.
  if (!voice || !language || !matches(voice.lang, language)) throw new Error("matching-voice-unavailable");
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.voice = voice;
  utterance.lang = voice.lang;
  utterance.rate = options.rate ?? 1;
  utterance.onstart = () => { options.onStart?.(); };
  utterance.onboundary = (event) => { (options.onBoundary as ((event: SpeechSynthesisEvent) => void) | undefined)?.(event); };
  utterance.onend = () => { if (current === utterance) current = null; options.onDone?.(); };
  utterance.onerror = (event) => { if (current === utterance) current = null; options.onError?.(new Error(event.error)); };
  current = utterance;
  engine.speak(utterance);
}

export async function stop(): Promise<void> {
  if (current) {
    current.onstart = null; current.onboundary = null; current.onend = null; current.onerror = null;
    current = null;
  }
  if (typeof window !== "undefined") window.speechSynthesis?.cancel();
}
