import { useCallback, useEffect, useRef, useState } from "react";
import { AppState, type AppStateStatus } from "react-native";

import { asApiClientError, type ApiErrorKind } from "../../api/client/errors";
import type { CompanionRun, CompanionRunRequest, TourGuideApi } from "../../api/client/tourGuideApi";

export type CompanionPhase = "idle" | "running" | "stopping" | "reconnecting";
export type CompanionRunError = ApiErrorKind | "interrupted";

const POLL_MS = 600;
const BACKOFF_MS = [1000, 2000, 4000] as const;
const DEADLINE_MS = 180_000;
const TRANSIENT: ReadonlySet<ApiErrorKind> = new Set(["unavailable", "server", "unexpected"]);

type CompanionApi = Partial<Pick<TourGuideApi, "startCompanionRun" | "getCompanionRun" | "cancelCompanionRun">>;

function newTurnId(): string {
  const random = Math.random().toString(36).slice(2).padEnd(10, "0").slice(0, 10);
  return `ct-${Date.now().toString(36)}-${random}`;
}

/**
 * Polls one companion run. Leaving the screen stops polling but never cancels the run;
 * the screen resumes it from `GET /companion` (D-27).
 */
export function useCompanionRun(options: {
  api: CompanionApi;
  tripId: string;
  focused: boolean;
  onSettled: (run: CompanionRun) => void;
  onError: (kind: CompanionRunError) => void;
}) {
  const { api, tripId, focused } = options;
  const [run, setRun] = useState<CompanionRun | null>(null);
  const [phase, setPhase] = useState<CompanionPhase>("idle");
  const active = useRef<CompanionRun | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const backoff = useRef(0);
  const deadline = useRef(0);
  const stopping = useRef(false);
  const appActive = useRef(AppState.currentState !== "background");
  const focusedRef = useRef(focused);
  const mounted = useRef(true);
  const pendingTurn = useRef<{ content: string; language: CompanionRunRequest["language"]; id: string } | null>(null);
  const starting = useRef(false);
  const tickRef = useRef<() => Promise<void>>(async () => undefined);
  const callbacks = useRef(options);
  callbacks.current = options;

  const clear = () => {
    if (timer.current) clearTimeout(timer.current);
    timer.current = null;
  };

  const finish = useCallback((settled: CompanionRun) => {
    clear();
    active.current = null;
    stopping.current = false;
    backoff.current = 0;
    if (!mounted.current) return;
    setRun(settled);
    setPhase("idle");
    callbacks.current.onSettled(settled);
  }, []);

  const fail = useCallback((kind: CompanionRunError) => {
    clear();
    active.current = null;
    stopping.current = false;
    if (!mounted.current) return;
    setPhase("idle");
    callbacks.current.onError(kind);
  }, []);

  const schedule = useCallback((delay: number) => {
    clear();
    if (!active.current || !focusedRef.current || !appActive.current || !mounted.current) return;
    timer.current = setTimeout(() => void tickRef.current(), delay);
  }, []);

  const tick = useCallback(async () => {
    const current = active.current;
    if (!current || !api.getCompanionRun) return;
    if (Date.now() > deadline.current) {
      fail("interrupted");
      return;
    }
    try {
      const next = await api.getCompanionRun(tripId, current.run_id);
      if (!mounted.current || active.current?.run_id !== current.run_id) return;
      backoff.current = 0;
      active.current = next;
      setRun(next);
      if (next.status !== "running") {
        finish(next);
        return;
      }
      setPhase(stopping.current ? "stopping" : "running");
      schedule(POLL_MS);
    } catch (error) {
      // A late failure of an older run must not stop polling of the current one.
      if (!mounted.current || active.current?.run_id !== current.run_id) return;
      const failure = asApiClientError(error);
      if (failure.status === 404) {
        fail("interrupted");
      } else if (TRANSIENT.has(failure.kind)) {
        setPhase("reconnecting");
        const delay = BACKOFF_MS[Math.min(backoff.current, BACKOFF_MS.length - 1)];
        backoff.current += 1;
        schedule(delay);
      } else {
        fail(failure.kind);
      }
    }
  }, [api, fail, finish, schedule, tripId]);
  tickRef.current = tick;

  const resume = useCallback((existing: CompanionRun) => {
    active.current = existing;
    deadline.current = Date.now() + DEADLINE_MS;
    backoff.current = 0;
    setRun(existing);
    if (existing.status !== "running") {
      finish(existing);
      return;
    }
    setPhase("running");
    schedule(POLL_MS);
  }, [finish, schedule]);

  const start = useCallback(async (content: string, language: CompanionRunRequest["language"]) => {
    // One POST at a time: a double tap must not create a second turn.
    if (!api.startCompanionRun || active.current || starting.current) return;
    starting.current = true;
    const reuse = pendingTurn.current;
    const turn = reuse && reuse.content === content && reuse.language === language
      ? reuse
      : { content, language, id: newTurnId() };
    pendingTurn.current = turn;
    try {
      const started = await api.startCompanionRun(tripId, { content, language, client_turn_id: turn.id });
      pendingTurn.current = null;
      if (mounted.current) resume(started);
    } catch (error) {
      const kind = asApiClientError(error).kind;
      // Only a transient failure may be retried with the same turn id.
      if (!TRANSIENT.has(kind)) pendingTurn.current = null;
      if (mounted.current) callbacks.current.onError(kind);
    } finally {
      starting.current = false;
    }
  }, [api, resume, tripId]);

  const cancel = useCallback(async () => {
    const current = active.current;
    if (!current || !api.cancelCompanionRun) return;
    stopping.current = true;
    setPhase("stopping");
    clear();
    // The run may settle through polling (and a new turn start) before Stop answers.
    const stillCurrent = () => mounted.current && active.current?.run_id === current.run_id;
    try {
      const result = await api.cancelCompanionRun(tripId, current.run_id);
      if (!stillCurrent()) return;
      if (result.status === "running") {
        stopping.current = false;
        setPhase("running");
        schedule(POLL_MS);
        return;
      }
      finish(result);
    } catch (error) {
      if (!stillCurrent()) return;
      stopping.current = false;
      setPhase("running");
      schedule(POLL_MS);
      callbacks.current.onError(asApiClientError(error).kind);
    }
  }, [api, finish, schedule, tripId]);

  useEffect(() => {
    focusedRef.current = focused;
    if (focused && active.current) schedule(0);
    if (!focused) clear();
  }, [focused, schedule]);

  useEffect(() => {
    mounted.current = true;
    const subscription = AppState.addEventListener("change", (state: AppStateStatus) => {
      appActive.current = state === "active";
      if (state === "active") schedule(0);
      else clear();
    });
    return () => {
      mounted.current = false;
      clear();
      subscription.remove();
    };
  }, [schedule]);

  return { run, phase, start, resume, cancel };
}
