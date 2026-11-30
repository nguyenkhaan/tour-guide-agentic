import { useCallback, useContext, useEffect, useRef, useState } from "react";
import { AppState } from "react-native";
import { NavigationContext } from "@react-navigation/native";
import { createVoiceSession } from "../services/voiceInput";
import type { VoiceSession } from "../services/voiceInput.types";

function errorCopy(code: string): string {
  if (code === "not-allowed" || code === "service-not-allowed") return "Chưa được phép dùng micro hoặc nhận giọng nói. Hãy kiểm tra quyền trong cài đặt.";
  if (code === "native-build-required") return "Nhập giọng nói cần bản cài ứng dụng có hỗ trợ micro; Expo Go chưa hỗ trợ. Bạn vẫn có thể nhập bằng bàn phím.";
  if (code === "unsupported" || code === "unavailable") return "Thiết bị hoặc trình duyệt này chưa hỗ trợ nhận giọng nói. Bạn vẫn có thể nhập bằng bàn phím.";
  if (code === "no-speech") return "Chưa nghe rõ lời nói. Bấm micro để thử lại.";
  if (code === "network") return "Nhận giọng nói bị gián đoạn kết nối. Nội dung đã nhập vẫn được giữ.";
  if (code === "language-not-supported") return "Thiết bị chưa hỗ trợ ngôn ngữ nhận giọng nói này.";
  return "Chưa nhận được giọng nói. Bạn có thể thử lại hoặc nhập bằng bàn phím.";
}

export function useVoiceInput({ value, onChange, maxLength, disabled = false, language = "vi-VN" }: {
  value: string; onChange: (text: string) => void; maxLength: number; disabled?: boolean; language?: string;
}) {
  const navigation = useContext(NavigationContext);
  const [active, setActive] = useState(false);
  const [voiceError, setVoiceError] = useState<{ draft: string; message: string } | null>(null);
  const session = useRef<VoiceSession | null>(null);
  const latest = useRef({ value, onChange, maxLength });
  latest.current = { value, onChange, maxLength };
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const requesting = useRef(false);

  const cancel = useCallback(() => {
    const current = session.current;
    session.current = null;
    requesting.current = false;
    if (timer.current) clearTimeout(timer.current);
    timer.current = null;
    current?.dispose();
  }, []);
  const finish = useCallback(() => { cancel(); setActive(false); }, [cancel]);
  useEffect(() => {
    // iOS permission sheets temporarily mark the app inactive; don't cancel consent.
    const app = AppState.addEventListener("change", (state) => { if (state === "background") finish(); });
    const blur = navigation?.addListener("blur", finish);
    const visibility = () => { if (typeof document !== "undefined" && document.hidden) finish(); };
    if (typeof document !== "undefined") document.addEventListener("visibilitychange", visibility);
    return () => {
      cancel(); app.remove(); blur?.();
      if (typeof document !== "undefined") document.removeEventListener("visibilitychange", visibility);
    };
  }, [cancel, finish, navigation]);
  useEffect(() => { if (disabled) finish(); }, [disabled, finish]);
  useEffect(() => {
    setVoiceError((current) => current?.draft === value ? current : null);
  }, [value]);

  const showError = (message: string, draft = latest.current.value) => setVoiceError({ message, draft });

  const toggle = async () => {
    if (session.current) {
      if (requesting.current) finish();
      else {
        try { session.current.stop(); } catch { finish(); }
      }
      return;
    }
    if (disabled) return;
    setVoiceError(null);
    const prefix = latest.current.value;
    if (prefix.length >= maxLength) { showError(`Ô nhập đã đạt giới hạn ${maxLength} ký tự.`); return; }
    let current: VoiceSession | null = null;
    try {
      current = createVoiceSession({
        onText(text) {
          if (session.current !== current) return;
          const combined = `${prefix}${prefix && !/\s$/.test(prefix) && text ? " " : ""}${text}`;
          const limit = latest.current.maxLength;
          const draft = combined.slice(0, limit);
          latest.current.onChange(draft);
          if (combined.length >= limit) { showError(`Đã đạt giới hạn ${limit} ký tự.`, draft); finish(); }
        },
        onEnd() { if (session.current === current) finish(); },
        onError(code) { if (session.current === current) { if (code !== "aborted") showError(errorCopy(code)); finish(); } }
      });
      session.current = current;
      requesting.current = true;
      setActive(true);
      timer.current = setTimeout(finish, 60_000);
      await current.start(language);
      if (session.current === current) requesting.current = false;
    } catch (caught) {
      if (current && session.current !== current) return;
      showError(errorCopy(caught instanceof Error ? caught.message : "unknown"));
      finish();
    }
  };
  return { active, error: voiceError?.draft === value ? voiceError.message : null, toggle };
}
