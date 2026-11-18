import { useCallback, useEffect, useRef, useState, type Dispatch, type SetStateAction } from "react";

import type { Message } from "../../api/client/tourGuideApi";
import { DEMO_REPLY_DELAY_MS, demoReplyFor, localDemoMessage } from "./conversation.demo";

/**
 * Local-only composer for demo mode: appends the user's message, then a canned reply
 * after a short delay. Nothing is sent to the backend.
 */
export function useDemoChat(sessionId: string, setMessages: Dispatch<SetStateAction<Message[]>>) {
  const [replying, setReplying] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const cancel = useCallback(() => {
    if (timer.current) clearTimeout(timer.current);
    timer.current = null;
    setReplying(false);
  }, []);

  useEffect(() => () => { if (timer.current) clearTimeout(timer.current); }, []);

  const sendDemo = useCallback((content: string) => {
    setMessages((current) => [...current, localDemoMessage(sessionId, "user", content)]);
    setReplying(true);
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => {
      timer.current = null;
      setMessages((current) => [...current, localDemoMessage(sessionId, "assistant", demoReplyFor(content))]);
      setReplying(false);
    }, DEMO_REPLY_DELAY_MS);
  }, [sessionId, setMessages]);

  return { replying, sendDemo, cancel };
}
