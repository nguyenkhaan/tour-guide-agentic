import { useEffect, useRef, useState } from "react";
import { ApiClientError, asApiClientError } from "../../api/client/errors";
import { useAuth } from "../auth/AuthContext";
import { useTripDraft } from "./TripDraftContext";

export function useTripSuggestions({ enabled = true }: { enabled?: boolean } = {}) {
  const { tripApi } = useAuth();
  const { draft, updateDraft, dirty } = useTripDraft();
  const current = useRef({ draft, updateDraft });
  current.current = { draft, updateDraft };
  const [attempt, setAttempt] = useState(0);
  const dispatchedAttempt = useRef(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<ApiClientError | null>(null);
  const tripId = draft.trip?.trip_id;
  const version = draft.trip?.version;
  const ready = draft.trip?.profile.route === "plan" && !dirty;
  const cached = draft.tripSuggestions;
  const response = ready && cached && cached.trip_id === tripId && cached.profile_version === version ? cached : null;

  useEffect(() => {
    setError(null);
    if (!enabled || !tripId || version === undefined || !ready) { setLoading(false); return; }
    const cache = current.current.draft.tripSuggestions;
    if (attempt === dispatchedAttempt.current && cache?.trip_id === tripId && cache.profile_version === version) { setLoading(false); return; }
    const controller = new AbortController();
    let active = true;
    setLoading(true);
    // StrictMode replays setup/cleanup before this microtask. Do not dispatch
    // a request for an effect that has already been disposed.
    Promise.resolve().then(() => {
      if (!active) return;
      dispatchedAttempt.current = attempt;
      const createSuggestions = tripApi.createTripSuggestions;
      if (!createSuggestions) throw new ApiClientError("unavailable", "Dịch vụ gợi ý chưa khả dụng.");
      return createSuggestions(tripId, version, controller.signal);
    }).then((result) => {
      if (!active || !result) return;
      const latest = current.current.draft.trip;
      if (latest?.trip_id !== tripId || latest.version !== version) return;
      if (result.trip_id !== tripId || result.profile_version !== version) throw new Error("Mismatched suggestion response");
      current.current.updateDraft({ tripSuggestions: result });
    }).catch((caught: unknown) => {
      if (active) setError(asApiClientError(caught));
    }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; controller.abort(); };
  }, [tripApi, tripId, version, ready, attempt, enabled]);

  return { response, loading, error, retry: () => setAttempt((value) => value + 1) };
}
