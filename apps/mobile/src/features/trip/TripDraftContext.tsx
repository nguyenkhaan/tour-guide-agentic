import { createContext, useContext, useMemo, useState, type ReactNode } from "react";

import type { components } from "../../api/generated/schema";

type DestinationSummary = components["schemas"]["DestinationSummary"];
type Pace = "relaxed" | "moderate" | "packed" | null;
type Interest = NonNullable<components["schemas"]["TripProfile"]["interests"]>[number];

export type TripDraft = {
  destination: DestinationSummary | null;
  startDate: string;
  endDate: string;
  adults: number;
  children: number;
  transport: string | null;
  budgetDescription: string;
  pace: Pace;
  interests: Interest[];
  customInterests: string[];
  specialNotes: string;
  suggestionSelections: string[];
  additionalAnswer: string;
};

type TripDraftContextValue = {
  draft: TripDraft;
  resetForDestination: (destination: DestinationSummary) => void;
  updateDraft: (update: Partial<Omit<TripDraft, "destination">>) => void;
};

const emptyDraft: TripDraft = {
  destination: null,
  startDate: "",
  endDate: "",
  adults: 2,
  children: 0,
  transport: null,
  budgetDescription: "",
  pace: null,
  interests: [],
  customInterests: [],
  specialNotes: "",
  suggestionSelections: [],
  additionalAnswer: ""
};

const TripDraftContext = createContext<TripDraftContextValue | null>(null);

export function TripDraftProvider({ children }: { children: ReactNode }) {
  const [draft, setDraft] = useState<TripDraft>(emptyDraft);
  const value = useMemo<TripDraftContextValue>(
    () => ({
      draft,
      resetForDestination: (destination) => setDraft({ ...emptyDraft, destination }),
      updateDraft: (update) => setDraft((current) => ({ ...current, ...update }))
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
