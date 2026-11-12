import type { ItineraryScenarioId } from "../features/trip/models/itineraryContracts";

export type RootStackParamList = {
  CreateTrip: undefined;
  TripBasic: undefined;
  TripPreferences: undefined;
  TripSuggestions: undefined;
  TripProfileSummary: undefined;
  PlanGenerating: undefined;
  ItineraryResult:
    | {
        scenario?: ItineraryScenarioId;
        initialTab?: "timeline" | "map";
      }
    | undefined;
  Profile: undefined;
  AgentSessions: undefined;
  AgentSessionDetail: { agentSessionId: string; title: string };
};
