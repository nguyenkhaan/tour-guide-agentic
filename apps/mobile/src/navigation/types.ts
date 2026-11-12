import type { DestinationSummary } from "../features/trip/mockCatalog";

export type RootStackParamList = {
  CreateTrip: undefined;
  TripBasic: { destination: DestinationSummary };
};
