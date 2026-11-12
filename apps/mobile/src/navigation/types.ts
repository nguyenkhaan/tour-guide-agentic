import type { ItineraryScenarioId } from "../features/trip/models/itineraryContracts";

export type RootStackParamList = {
  CreateTrip: undefined;
  TripBasic: undefined;
  TripPreferences: undefined;
  TripSuggestions: undefined;
  TripProfileSummary: undefined;
  PlanGenerating: undefined;
  Itinerary:
    | {
        scenario?: ItineraryScenarioId;
        initialTab?: "timeline" | "map";
      }
    | undefined;
};
