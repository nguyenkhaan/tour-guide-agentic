import { createContext, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from "react";

import type { ItineraryResponse, TripProfileResponse, TripSuggestionsResponse } from "../../api/client/tourGuideApi";
import type { components } from "../../api/generated/schema";
import { asApiClientError, type ApiClientError } from "../../api/client/errors";
import { useAuth } from "../auth/AuthContext";
import { useMemorySuggestion } from "../profile/components/MemorySuggestionDialog";
import { describeTrip, selectedTripDates } from "./tripRequest";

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
  additionalAnswer: string;
  clarificationAnswers: Record<string, string>;
  tripSuggestions: TripSuggestionsResponse | null;
  selectedSuggestionIds: string[];
  /** Latest trip profile returned by the intake API. */
  trip: TripProfileResponse | null;
  /** Serialized create request that produced `trip`; unchanged input reuses the trip. */
  submittedRequest: string | null;
  /** Latest itinerary returned by the planner API. */
  itinerary: ItineraryResponse | null;
  /** Trip whose planner request is still running; blocks a second concurrent run. */
  planningTripId: string | null;
  planningMemorySelection: { tripId: string; excludedIds: string[] } | null;
};

type TripDraftContextValue = {
  result: TripProfileResponse | null;
  busy: boolean;
  dirty: boolean;
  error: ApiClientError | null;
  submitDraft(): Promise<boolean>;
  submitAnswer(): Promise<boolean>;
  retryRequest(): Promise<boolean>;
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
  additionalAnswer: "",
  clarificationAnswers: {},
  tripSuggestions: null,
  selectedSuggestionIds: [],
  trip: null,
  submittedRequest: null,
  itinerary: null,
  planningTripId: null,
  planningMemorySelection: null
};

const TripDraftContext = createContext<TripDraftContextValue | null>(null);

function resizeAges(ages: (number | null)[], children: number): (number | null)[] {
  return Array.from({ length: children }, (_, index) => ages[index] ?? null);
}

export function TripDraftProvider({ children, initialDraft }: { children: ReactNode; initialDraft?: TripDraft }) {
  const { api, invalidateTripOnlyMemory } = useAuth();
  const { offer: offerMemorySuggestion, reset: resetMemorySuggestion, dialog: memorySuggestionDialog } = useMemorySuggestion();
  const [draft, setDraft] = useState<TripDraft>(initialDraft ?? emptyDraft);
  const result = draft.trip;
  const [busy, setBusy] = useState(false);
  const [dirty, setDirty] = useState(!initialDraft?.trip);
  const revision = useRef(0);
  const generation = useRef(0);
  const [error, setError] = useState<ApiClientError | null>(null);
  const sessionId = useRef<string | null>(null);
  const locked = useRef(false);
  const lastAction = useRef<"draft" | "answer">("draft");
  const submit = useCallback(async (action: "draft" | "answer"): Promise<boolean> => {
    if (locked.current || error?.kind === "conflict") return false;
    locked.current = true;
    lastAction.current = action;
    setBusy(true);
    setError(null);
    const submittedRevision = revision.current;
    const submittedGeneration = generation.current;
    try {
      const dates = action === "draft" ? selectedTripDates(draft) : {};
      if (!sessionId.current) {
        const session = await api.createAgentSession({ destination_id: draft.destination?.destination_id, title: "Hồ sơ chuyến đi" });
        if (submittedGeneration !== generation.current) return false;
        sessionId.current = session.agent_session_id;
      }
      const requestText = action === "answer" ? draft.additionalAnswer.trim() : describeTrip(draft);
      const clarification_answers = action === "answer"
        ? Object.entries(draft.clarificationAnswers)
            .filter(([, value]) => value.trim().length > 0)
            .map(([question_id, value]) => ({ question_id, value }))
        : [];
      const selected_poi_ids = draft.selectedSuggestionIds.length ? draft.selectedSuggestionIds : undefined;
      if (!requestText) return false;
      const response = result
        ? await api.updateTrip(result.trip_id, {
            destination_id: result.destination_id ?? null,
            expected_version: result.version,
            agent_session_id: sessionId.current,
            request_text: requestText || undefined,
            clarification_answers,
            selected_poi_ids,
            ...dates
          })
        : await api.createTrip({ destination_id: draft.destination?.destination_id, language: "vi", agent_session_id: sessionId.current, request_text: requestText, selected_poi_ids, ...dates });
      if (submittedGeneration !== generation.current) return false;
      const { memory_suggestion, ...trip } = response;
      if (result && JSON.stringify(result.profile) !== JSON.stringify(trip.profile)) invalidateTripOnlyMemory(result.trip_id);
      setDraft((current) => ({ ...current, trip, itinerary: null }));
      offerMemorySuggestion(memory_suggestion);
      if (submittedRevision === revision.current) setDirty(false);
      if (action === "answer") setDraft((current) => current.additionalAnswer === draft.additionalAnswer ? { ...current, additionalAnswer: "", clarificationAnswers: {} } : current);
      return true;
    } catch (caught) {
      if (submittedGeneration === generation.current) setError(asApiClientError(caught));
      return false;
    } finally {
      locked.current = false;
      setBusy(false);
    }
  }, [api, draft, error?.kind, invalidateTripOnlyMemory, offerMemorySuggestion, result]);

  const submitDraft = useCallback(() => submit("draft"), [submit]);
  const submitAnswer = useCallback(() => submit("answer"), [submit]);
  const retryRequest = useCallback(() => submit(lastAction.current), [submit]);

  const resetForDestination = useCallback((destination: DestinationSummary) => {
    generation.current += 1;
    revision.current += 1;
    resetMemorySuggestion();
    setDirty(true);
    setDraft({ ...emptyDraft, destination });
    setError(null);
    sessionId.current = null;
  }, [resetMemorySuggestion]);

  const applyProfileDefaults = useCallback((destination: DestinationSummary, defaults: ProfileTravelDefaults) => {
    resetMemorySuggestion();
    generation.current += 1;
    revision.current += 1;
    setDirty(true);
    setError(null);
    sessionId.current = null;
    setDraft({
      ...emptyDraft,
      destination,
      ...defaults,
      interests: [...defaults.interests],
      customInterests: [...defaults.customInterests],
      childAges: resizeAges(defaults.childAges, defaults.children)
    });
  }, [resetMemorySuggestion]);

  const updateDraft = useCallback((update: Partial<Omit<TripDraft, "destination">>) => {
    if (Object.keys(update).some((key) => !["additionalAnswer", "clarificationAnswers", "tripSuggestions", "selectedSuggestionIds", "trip", "submittedRequest", "itinerary", "planningTripId", "planningMemorySelection"].includes(key))) {
      revision.current += 1;
      setDirty(true);
    }
    if (update.trip) setDirty(false);
    setDraft((current) => {
      const next = { ...current, ...update };
      return { ...next, childAges: resizeAges(next.childAges, next.children) };
    });
  }, []);

  const value = useMemo<TripDraftContextValue>(() => ({
    draft,
    result,
    busy,
    dirty,
    error,
    submitDraft,
    submitAnswer,
    retryRequest,
    resetForDestination,
    applyProfileDefaults,
    updateDraft
  }), [
    draft,
    result,
    busy,
    dirty,
    error,
    submitDraft,
    submitAnswer,
    retryRequest,
    resetForDestination,
    applyProfileDefaults,
    updateDraft
  ]);
  return <TripDraftContext.Provider value={value}>{children}{memorySuggestionDialog}</TripDraftContext.Provider>;
}

export function useTripDraft(): TripDraftContextValue {
  const value = useContext(TripDraftContext);
  if (!value) throw new Error("useTripDraft must be used inside TripDraftProvider");
  return value;
}
