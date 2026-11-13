import { createContext, useContext, useMemo, useState, type ReactNode } from "react";

import type { ItineraryResponse, TripProfileResponse } from "../../api/client/tourGuideApi";
import type { components } from "../../api/generated/schema";

import type { ProfileTravelDefaults } from "./tripProfileDefaults";

type DestinationSummary = components["schemas"]["DestinationSummary"];
type Pace = "relaxed" | "moderate" | "packed" | null;
type Interest = NonNullable<components["schemas"]["TripProfile"]["interests"]>[number];
type TransportMode = NonNullable<components["schemas"]["TripProfile"]["transport"]>;

export type TripDraft = {
  destination: DestinationSummary | null;
  startDate: string;
  endDate: string;
  adults: number;
  children: number;
  /** One entry per child; null until the traveller enters the age (never defaulted). */
  childAges: (number | null)[];
  transport: TransportMode | null;
  budgetDescription: string;
  pace: Pace;
  interests: Interest[];
  customInterests: string[];
  specialNotes: string;
  /** Latest trip profile returned by the intake API. */
  trip: TripProfileResponse | null;
  /** Serialized create request that produced `trip`; unchanged input reuses the trip. */
  submittedRequest: string | null;
  /** Latest itinerary returned by the planner API. */
  itinerary: ItineraryResponse | null;
  /** Trip whose planner request is still running; blocks a second concurrent run. */
  planningTripId: string | null;
};

type TripDraftContextValue = {
  draft: TripDraft;
  resetForDestination: (destination: DestinationSummary) => void;
  applyProfileDefaults: (destination: DestinationSummary, defaults: ProfileTravelDefaults) => void;
  updateDraft: (update: Partial<Omit<TripDraft, "destination">>) => void;
};

export const emptyDraft: TripDraft = {
  destination: null,
  startDate: "",
  endDate: "",
  adults: 2,
  children: 0,
  childAges: [],
  transport: null,
  budgetDescription: "",
  pace: null,
  interests: [],
  customInterests: [],
  specialNotes: "",
  trip: null,
  submittedRequest: null,
  itinerary: null,
  planningTripId: null
};

const TripDraftContext = createContext<TripDraftContextValue | null>(null);

function resizeAges(ages: (number | null)[], children: number): (number | null)[] {
  return Array.from({ length: children }, (_, index) => ages[index] ?? null);
}

export function TripDraftProvider({ children, initialDraft }: { children: ReactNode; initialDraft?: TripDraft }) {
  const [draft, setDraft] = useState<TripDraft>(initialDraft ?? emptyDraft);
  const value = useMemo<TripDraftContextValue>(
    () => ({
      draft,
      resetForDestination: (destination) => setDraft({ ...emptyDraft, destination }),
      applyProfileDefaults: (destination, defaults) =>
        setDraft({
          ...emptyDraft,
          destination,
          budgetDescription: defaults.budgetDescription,
          pace: defaults.pace,
          interests: [...defaults.interests],
          customInterests: [...defaults.customInterests],
          transport: defaults.transport,
          adults: defaults.adults,
          children: defaults.children,
          childAges: resizeAges(defaults.childAges, defaults.children),
          specialNotes: defaults.specialNotes
        }),
      updateDraft: (update) =>
        setDraft((current) => {
          const next = { ...current, ...update };
          return { ...next, childAges: resizeAges(next.childAges, next.children) };
        })
    }),
    [draft]
  );
  return <TripDraftContext.Provider value={value}>{children}</TripDraftContext.Provider>;
}

export function useTripDraft(): TripDraftContextValue {
  const value = useContext(TripDraftContext);
  if (!value) throw new Error("useTripDraft must be used inside TripDraftProvider");
  return value;
}
