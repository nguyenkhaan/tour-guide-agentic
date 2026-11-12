import { createContext, useContext, useRef, useState, type ReactNode } from "react";

import type { components } from "../../api/generated/schema";
import { asApiClientError, type ApiClientError } from "../../api/client/errors";
import type { TripProfileResponse } from "../../api/client/tourGuideApi";
import { useAuth } from "../auth/AuthContext";
import { describeTrip, selectedTripDates } from "./tripRequest";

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
  result: TripProfileResponse | null;
  busy: boolean;
  dirty: boolean;
  error: ApiClientError | null;
  submitDraft(): Promise<boolean>;
  submitAnswer(): Promise<boolean>;
  retryRequest(): Promise<boolean>;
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
  const { api } = useAuth();
  const [draft, setDraft] = useState<TripDraft>(emptyDraft);
  const [result, setResult] = useState<TripProfileResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [dirty, setDirty] = useState(true);
  const revision = useRef(0);
  const generation = useRef(0);
  const [error, setError] = useState<ApiClientError | null>(null);
  const sessionId = useRef<string | null>(null);
  const locked = useRef(false);
  const lastAction = useRef<"draft" | "answer">("draft");
  const submit = async (action: "draft" | "answer"): Promise<boolean> => {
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
      if (!requestText) return false;
      const response = result
        ? await api.updateTrip(result.trip_id, { destination_id: result.destination_id ?? null, expected_version: result.version, agent_session_id: sessionId.current, request_text: requestText, ...dates })
        : await api.createTrip({ destination_id: draft.destination?.destination_id, language: "vi", agent_session_id: sessionId.current, request_text: requestText, ...dates });
      if (submittedGeneration !== generation.current) return false;
      setResult(response);
      if (submittedRevision === revision.current) setDirty(false);
      if (action === "answer") setDraft((current) => current.additionalAnswer === draft.additionalAnswer ? { ...current, additionalAnswer: "" } : current);
      return true;
    } catch (caught) {
      if (submittedGeneration === generation.current) setError(asApiClientError(caught));
      return false;
    } finally {
      locked.current = false;
      setBusy(false);
    }
  };
  const value: TripDraftContextValue = {
      draft,
      result, busy, dirty, error,
      submitDraft: () => submit("draft"),
      submitAnswer: () => submit("answer"),
      retryRequest: () => submit(lastAction.current),
      resetForDestination: (destination) => { generation.current += 1; revision.current += 1; setDirty(true); setDraft({ ...emptyDraft, destination }); setResult(null); setError(null); sessionId.current = null; },
      updateDraft: (update) => {
        if (Object.keys(update).some((key) => key !== "additionalAnswer")) { revision.current += 1; setDirty(true); }
        setDraft((current) => ({ ...current, ...update }));
      }
  };
  return <TripDraftContext.Provider value={value}>{children}</TripDraftContext.Provider>;
}

export function useTripDraft(): TripDraftContextValue {
  const value = useContext(TripDraftContext);
  if (!value) throw new Error("useTripDraft must be used inside TripDraftProvider");
  return value;
}
