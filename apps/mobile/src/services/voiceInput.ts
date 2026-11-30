import { requireOptionalNativeModule } from "expo";
import type { ExpoSpeechRecognitionModule } from "expo-speech-recognition";
import type { VoiceCallbacks, VoiceSession } from "./voiceInput.types";

const pendingCaptures = new WeakMap<typeof ExpoSpeechRecognitionModule, Promise<void>>();

/** OS speech recognition only; no audio file, backend request or model call. */
export function createVoiceSession(callbacks: VoiceCallbacks): VoiceSession {
  const module = requireOptionalNativeModule<typeof ExpoSpeechRecognitionModule>("ExpoSpeechRecognition");
  if (!module) throw new Error("native-build-required");
  if (!module.isRecognitionAvailable()) throw new Error("unavailable");
  let disposed = false;
  let ending = false;
  let releaseCapture: (() => void) | undefined;
  const release = () => {
    if (!releaseCapture) return;
    pendingCaptures.delete(module);
    releaseCapture();
    releaseCapture = undefined;
  };
  const unsubscribe = () => subscriptions.forEach((subscription) => subscription.remove());
  const subscriptions = [
    module.addListener("result", (event) => {
      if (!disposed && releaseCapture && !ending) callbacks.onText(event.results[0]?.transcript ?? "");
    }),
    module.addListener("end", () => {
      if (!releaseCapture) return;
      release();
      if (disposed) unsubscribe();
      else callbacks.onEnd();
    }),
    module.addListener("error", (event) => {
      if (disposed || !releaseCapture || ending) return;
      ending = true;
      callbacks.onError(event.error);
    })
  ];
  return {
    async start(language) {
      const permission = await module.requestPermissionsAsync();
      if (disposed) return;
      if (!permission.granted) throw new Error("not-allowed");
      // The native module emits untagged events, so let the previous capture reach end first.
      let pending = pendingCaptures.get(module);
      while (pending && !disposed && !releaseCapture) {
        await pending;
        pending = pendingCaptures.get(module);
      }
      if (disposed || releaseCapture) return;
      ending = false;
      pendingCaptures.set(module, new Promise<void>((resolve) => { releaseCapture = resolve; }));
      try {
        module.start({ lang: language, interimResults: true, continuous: false, maxAlternatives: 1, recordingOptions: { persist: false } });
      } catch (error) {
        release();
        throw error;
      }
    },
    stop() { if (!disposed && releaseCapture && !ending) module.stop(); },
    dispose() {
      if (disposed) return;
      disposed = true;
      if (!releaseCapture) unsubscribe();
      else if (!ending) module.abort();
    }
  };
}
