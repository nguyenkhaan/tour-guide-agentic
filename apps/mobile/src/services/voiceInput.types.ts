export type VoiceCallbacks = {
  onText: (text: string) => void;
  onEnd: () => void;
  onError: (code: string) => void;
};

export type VoiceSession = {
  start: (language: string) => Promise<void>;
  stop: () => void;
  dispose: () => void;
};
