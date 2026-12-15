import { useEffect, useState } from "react";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { asApiClientError, type ApiErrorKind } from "../../../api/client/errors";
import type { AgentSession } from "../../../api/client/tourGuideApi";
import { AppScreen } from "../../../components/AppScreen";
import { RetryState, ScreenLoader } from "../../../components/AsyncState";
import { ScreenHeader } from "../../../components/ScreenHeader";
import type { RootStackParamList } from "../../../navigation/types";
import { useAuth } from "../../auth/AuthContext";
import { AssistantChatScreen } from "../../assistant_chat/screens/AssistantChatScreen";
import { NarrationConversation } from "../../guide/screens/NarrationChatScreen";
import { TripCompanionScreen } from "../../trip_companion/screens/TripCompanionScreen";

type LoadState = "loading" | "ready" | ApiErrorKind;

/** Dispatches a reopened session strictly by server-returned `kind` and `legacy_general_chat`, never by title. */
export function AgentSessionDetailScreen({
  route,
  navigation
}: NativeStackScreenProps<RootStackParamList, "AgentSessionDetail">) {
  const { api, logout } = useAuth();
  const { agentSessionId, title } = route.params;
  const [session, setSession] = useState<AgentSession | null>(null);
  const [loadState, setLoadState] = useState<LoadState>("loading");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let alive = true;
    setLoadState("loading");
    void (async () => {
      try {
        const fetched = await api.getAgentSession(agentSessionId);
        if (!alive) return;
        setSession(fetched);
        setLoadState("ready");
      } catch (error) {
        if (alive) setLoadState(asApiClientError(error).kind);
      }
    })();
    return () => {
      alive = false;
    };
  }, [agentSessionId, api, attempt]);

  if (loadState !== "ready" || !session) {
    return (
      <AppScreen>
        <ScreenHeader onBack={() => navigation.goBack()} title={title || "Hội thoại"} />
        {loadState === "loading" ? (
          <ScreenLoader label="Đang mở hội thoại…" />
        ) : (
          <RetryState
            actionLabel={loadState === "unauthorized" ? "Đăng nhập lại" : "Thử lại"}
            message={
              loadState === "unauthorized"
                ? "Phiên đăng nhập đã hết hạn."
                : "Không tải được hội thoại lúc này."
            }
            onRetry={
              loadState === "unauthorized"
                ? () => void logout()
                : () => setAttempt((value) => value + 1)
            }
            title="Không thể mở hội thoại"
          />
        )}
      </AppScreen>
    );
  }

  if (session.kind === "assistant_chat") {
    return (
      <AssistantChatScreen
        navigation={navigation as never}
        route={{
          key: route.key,
          name: "AssistantChat",
          params: { agentSessionId: session.agent_session_id, title: session.title ?? title }
        }}
      />
    );
  }

  if (session.kind === "trip_companion" && session.trip_id && session.destination_id) {
    return (
      <TripCompanionScreen
        navigation={navigation as never}
        route={{
          key: route.key,
          name: "TripCompanion",
          params: { tripId: session.trip_id, destinationId: session.destination_id }
        }}
      />
    );
  }

  return (
    <NarrationConversation
      key={route.key}
      onBack={() => navigation.goBack()}
      onHistory={() => navigation.navigate("AgentSessions")}
      onNew={(destinationId, initialQuestion) =>
        navigation.push("NarrationChat", { destinationId, initialQuestion, chatIntent: "knowledge" })
      }
      onOpenAssistant={() => navigation.push("AssistantChat")}
      onOpenPlan={(tripId) => navigation.navigate("ItineraryResult", { tripId, returnToChat: true })}
      options={{
        agentSessionId: session.agent_session_id,
        chatIntent: "knowledge",
        legacyGeneralChat: Boolean(session.legacy_general_chat),
        ...(session.destination_id ? { destinationId: session.destination_id } : {}),
        ...(session.trip_id ? { tripId: session.trip_id } : {}),
        title: session.title ?? title
      }}
    />
  );
}
