import { requireOptionalNativeModule } from "expo";
import type { ExpoSpeechRecognitionModule } from "expo-speech-recognition";
import type { VoiceCallbacks, VoiceSession } from "./voiceInput.types";

/** OS speech recognition only; no audio file, backend request or model call. */
export function createVoiceSession(callbacks: VoiceCallbacks): VoiceSession {
  const module = requireOptionalNativeModule<typeof ExpoSpeechRecognitionModule>("ExpoSpeechRecognition");
  if (!module) throw new Error("native-build-required");
  if (!module.isRecognitionAvailable()) throw new Error("unavailable");
  let disposed = false;
  let started = false;
  const subscriptions = [
    module.addListener("result", (event) => { if (!disposed) callbacks.onText(event.results[0]?.transcript ?? ""); }),
    module.addListener("end", () => { if (!disposed) callbacks.onEnd(); }),
    module.addListener("error", (event) => { if (!disposed) callbacks.onError(event.error); })
  ];
  return {
    async start(language) {
      const permission = await module.requestPermissionsAsync();
      if (disposed) return;
      if (!permission.granted) throw new Error("not-allowed");
      started = true;
      module.start({ lang: language, interimResults: true, continuous: false, maxAlternatives: 1, recordingOptions: { persist: false } });
    },
    stop() { if (started && !disposed) module.stop(); },
    dispose() {
      disposed = true;
      subscriptions.forEach((subscription) => subscription.remove());
      if (started) module.abort();
    }
  };
}
