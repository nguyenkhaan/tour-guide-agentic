import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import { openTripFromAnyTab } from "../../../navigation/tripRouting";
import type { RootStackParamList } from "../../../navigation/types";
import { NarrationConversation } from "../../guide/screens/NarrationChatScreen";

export function AgentSessionDetailScreen({ route, navigation }: NativeStackScreenProps<RootStackParamList, "AgentSessionDetail">) {
  return <NarrationConversation key={route.key} options={{ agentSessionId: route.params.agentSessionId }} onBack={() => navigation.goBack()} onHistory={() => navigation.navigate("AgentSessions")}
    onNew={(destinationId, initialQuestion) => navigation.push("NarrationChat", { destinationId, initialQuestion })}
    onOpenTrip={(tripId) => openTripFromAnyTab(navigation, tripId)} />;
}
