import { useCallback, useEffect, useRef, useState } from "react";
import { AppState, type AppStateStatus } from "react-native";

import { asApiClientError, type ApiErrorKind } from "../../api/client/errors";
import type {
  AssistantRunRequest,
  AssistantRunResponse,
  TourGuideApi
} from "../../api/client/tourGuideApi";
import type { CompanionPhase } from "../trip_companion/useCompanionRun";

export type AssistantChatPhase = CompanionPhase;
export type AssistantChatRunError = ApiErrorKind | "interrupted";

const POLL_MS = 600;
const BACKOFF_MS = [1000, 2000, 4000] as const;
const DEADLINE_MS = 180_000;
const TRANSIENT: ReadonlySet<ApiErrorKind> = new Set(["unavailable", "server", "unexpected"]);

type AssistantChatApi = Partial<
  Pick<TourGuideApi, "startAssistantChatRun" | "getAssistantChatRun" | "cancelAssistantChatRun">
>;

function newTurnId(): string {
  const random = Math.random().toString(36).slice(2).padEnd(10, "0").slice(0, 10);
  return `ac-${Date.now().toString(36)}-${random}`;
}

/**
 * Polls one general travel assistant run (D-29).
 * Never auto-replays POST when a run is lost (404 / worker restart) or cancelled.
 */
export function useAssistantChatRun(options: {
  api: AssistantChatApi;
  focused: boolean;
  onSettled: (run: AssistantRunResponse) => void;
  onError: (kind: AssistantChatRunError) => void;
}) {
  const { api, focused } = options;
  const [run, setRun] = useState<AssistantRunResponse | null>(null);
  const [phase, setPhase] = useState<AssistantChatPhase>("idle");
  const active = useRef<{ sessionId: string; run: AssistantRunResponse } | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const backoff = useRef(0);
  const deadline = useRef(0);
  const stopping = useRef(false);
  const appActive = useRef(AppState.currentState !== "background");
  const focusedRef = useRef(focused);
  const mounted = useRef(true);
  const pendingTurn = useRef<{
    sessionId: string;
    content: string;
    language: AssistantRunRequest["language"];
    id: string;
  } | null>(null);
  const starting = useRef(false);
  const tickRef = useRef<() => Promise<void>>(async () => undefined);
  const callbacks = useRef(options);
  callbacks.current = options;

  const clear = () => {
    if (timer.current) clearTimeout(timer.current);
    timer.current = null;
  };

  const finish = useCallback((settled: AssistantRunResponse) => {
    clear();
    active.current = null;
    stopping.current = false;
    backoff.current = 0;
    if (!mounted.current) return;
    setRun(settled);
    setPhase("idle");
    callbacks.current.onSettled(settled);
  }, []);

  const fail = useCallback((kind: AssistantChatRunError) => {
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
    if (!current || !api.getAssistantChatRun) return;
    if (Date.now() > deadline.current) {
      fail("interrupted");
      return;
    }
    try {
      const next = await api.getAssistantChatRun(current.sessionId, current.run.run_id);
      if (!mounted.current || active.current?.run.run_id !== current.run.run_id) return;
      backoff.current = 0;
      active.current = { sessionId: current.sessionId, run: next };
      setRun(next);
      if (next.status !== "running") {
        finish(next);
        return;
      }
      setPhase(stopping.current ? "stopping" : "running");
      schedule(POLL_MS);
    } catch (error) {
      if (!mounted.current || active.current?.run.run_id !== current.run.run_id) return;
      const failure = asApiClientError(error);
      if (failure.status === 404) {
        // Worker restart or expired run: report interruption and NEVER auto-replay POST.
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
  }, [api, fail, finish, schedule]);
  tickRef.current = tick;

  const resume = useCallback((sessionId: string, existing: AssistantRunResponse) => {
    active.current = { sessionId, run: existing };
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

  const start = useCallback(
    async (sessionId: string, content: string, language: AssistantRunRequest["language"]) => {
      if (!api.startAssistantChatRun || active.current || starting.current) return;
      starting.current = true;
      const reuse = pendingTurn.current;
      const turn =
        reuse &&
        reuse.sessionId === sessionId &&
        reuse.content === content &&
        reuse.language === language
          ? reuse
          : { sessionId, content, language, id: newTurnId() };
      pendingTurn.current = turn;
      try {
        const started = await api.startAssistantChatRun(sessionId, {
          content,
          language,
          client_turn_id: turn.id
        });
        pendingTurn.current = null;
        if (mounted.current) resume(sessionId, started);
      } catch (error) {
        const kind = asApiClientError(error).kind;
        if (!TRANSIENT.has(kind)) pendingTurn.current = null;
        if (mounted.current) callbacks.current.onError(kind);
      } finally {
        starting.current = false;
      }
    },
    [api, resume]
  );

  const cancel = useCallback(async () => {
    const current = active.current;
    if (!current || !api.cancelAssistantChatRun || stopping.current) return;
    stopping.current = true;
    setPhase("stopping");
    try {
      const settled = await api.cancelAssistantChatRun(current.sessionId, current.run.run_id);
      if (!mounted.current || active.current?.run.run_id !== current.run.run_id) return;
      if (settled.status !== "running") {
        finish(settled);
      } else {
        schedule(POLL_MS);
      }
    } catch (error) {
      if (!mounted.current || active.current?.run.run_id !== current.run.run_id) return;
      const failure = asApiClientError(error);
      if (failure.status === 404) {
        fail("interrupted");
      } else if (failure.kind === "unauthorized") {
        fail("unauthorized");
      } else {
        stopping.current = false;
        setPhase("running");
        schedule(POLL_MS);
      }
    }
  }, [api, fail, finish, schedule]);

  useEffect(() => {
    focusedRef.current = focused;
    if (focused && active.current && appActive.current) {
      schedule(0);
    } else if (!focused) {
      clear();
    }
  }, [focused, schedule]);

  useEffect(() => {
    mounted.current = true;
    const onAppState = (next: AppStateStatus) => {
      appActive.current = next !== "background";
      if (appActive.current && active.current && focusedRef.current) {
        schedule(0);
      } else if (!appActive.current) {
        clear();
      }
    };
    const sub = AppState.addEventListener("change", onAppState);
    return () => {
      mounted.current = false;
      clear();
      sub.remove();
    };
  }, [schedule]);

  return { phase, run, start, resume, cancel };
}
