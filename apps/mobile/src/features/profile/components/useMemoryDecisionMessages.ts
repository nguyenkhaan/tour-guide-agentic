import { useCallback, useState } from "react";
import type { Message } from "../../../api/client/tourGuideApi";

export function useMemoryDecisionMessages() {
  const [messages, setMessages] = useState<Message[]>([]);
  const record = useCallback((sessionId: string) => (proposalId: string, content: string) => {
    const message: Message = {
      message_id: proposalId, agent_session_id: sessionId, role: "assistant",
      content, created_at: new Date().toISOString()
    };
    setMessages((current) => [...current.filter((item) => item.message_id !== proposalId), message]);
  }, []);
  return { messages, record };
}
