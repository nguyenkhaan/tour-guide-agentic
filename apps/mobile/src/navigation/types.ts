import type { ReplanItineraryRequest } from "../api/client/tourGuideApi";
import type { ItineraryScenarioId } from "../features/trip/models/itineraryContracts";

export type RootStackParamList = {
  Home: undefined;
  CreateTrip: undefined;
  GuideList: undefined;
  NarrationReader: { destinationId: string; poiId: string; title: string; language?: "vi" | "en"; tripId?: string };
  GuideDetail: {
    destinationId: string;
    docId: string;
    language?: "vi" | "en";
  };
  NarrationChat: { destinationId?: string; poiId?: string; language?: "vi" | "en"; agentSessionId?: string; title?: string; tripId?: string; initialQuestion?: string; chatIntent?: "auto" | "knowledge"; legacyGeneralChat?: boolean } | undefined;
  AssistantChat: { agentSessionId?: string; title?: string; initialQuestion?: string } | undefined;
  TripAssistant: { tripId: string; destinationId: string; agentSessionId?: string; poiId?: string };
  TripCompanion: { tripId: string; destinationId: string };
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
  PlanGenerating:
    | {
        mode?: "create" | "replan";
        tripId?: string;
        replanRequest?: Omit<ReplanItineraryRequest, "session_constraint_ids">;
      }
    | undefined;
  ItineraryResult:
    | {
        tripId?: string;
        scenario?: ItineraryScenarioId;
        initialTab?: "timeline" | "map";
        returnToChat?: boolean;
      }
    | undefined;
  ItineraryEdit: {
    tripId: string;
    slotId?: string;
    dayNumber?: number;
    initialMode?: "slot" | "note" | "replace_poi" | "reschedule" | "add_slot" | "remove_slot" | "replan";
    openPoiPicker?: boolean;
    /** Prefilled replan request (quick-optimize chips on the stop editor). */
    instruction?: string;
  };
  Profile: undefined;
  PrivacyCenter: undefined;
  MemoryList: { proposalIds: string[] } | undefined;
  TraceSummary: { tripId?: string; destinationId?: string; runId?: string } | undefined;
  IncidentReport: { tripId?: string; destinationId?: string } | undefined;
  Booking: { tripId: string };
  AgentSessions: undefined;
  AgentSessionDetail: { agentSessionId: string; title: string };
};
