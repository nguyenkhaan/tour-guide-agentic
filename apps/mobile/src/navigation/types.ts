import type { ItineraryScenarioId } from "../features/trip/models/itineraryContracts";

export type RootStackParamList = {
  CreateTrip: undefined;
  PlansList:
    | {
        openCreate?: boolean;
        preselectedDestinationId?: string;
      }
    | undefined;
  TripBasic: undefined;
  TripPreferences: undefined;
  TripSuggestions: undefined;
  TripProfileSummary: undefined;
  PlanGenerating: undefined;
  ItineraryResult:
    | {
        tripId?: string;
        scenario?: ItineraryScenarioId;
        initialTab?: "timeline" | "map";
      }
    | undefined;
  ItineraryEdit: {
    tripId: string;
    slotId?: string;
    dayNumber?: number;
    initialMode?: "note" | "replace_poi" | "reschedule" | "add_slot" | "remove_slot" | "replan";
    openPoiPicker?: boolean;
  };
  Profile: undefined;
  AgentSessions: undefined;
  AgentSessionDetail: { agentSessionId: string; title: string };
};
