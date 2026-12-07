import type { Page } from "@playwright/test";

/** Real browser UI with controlled TTS events, no speakers or network voice service. */
export async function installNarrationSpeech(page: Page) {
  await page.addInitScript(() => {
    const target = window as unknown as Record<string, unknown>;
    target.narrationSpeechCalls = [];
    target.SpeechSynthesisUtterance = class { constructor(public text: string) {} };
    target.narrationAvailableVoices = [
        { voiceURI: "vi-fixture", name: "Giọng Việt kiểm thử", lang: "vi-VN", localService: true, default: true },
        { voiceURI: "en-fixture", name: "English test voice", lang: "en-US", localService: true, default: false }
      ];
    Object.defineProperty(window, "speechSynthesis", { configurable: true, value: {
      getVoices: () => target.narrationAvailableVoices,
      speak: (utterance: { text: string; lang: string; rate: number; voice?: { voiceURI: string }; onstart?: (event: unknown) => void; onboundary?: (event: unknown) => void }) => {
        (target.narrationSpeechCalls as unknown[]).push({ text: utterance.text, language: utterance.lang, rate: utterance.rate, voice: utterance.voice?.voiceURI });
        queueMicrotask(() => { utterance.onstart?.({}); utterance.onboundary?.({ charIndex: 5, charLength: 1 }); });
      },
      cancel: () => undefined
    } });
  });
}
