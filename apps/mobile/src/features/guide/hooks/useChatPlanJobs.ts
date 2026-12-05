import { useCallback, useEffect, useRef, useState } from "react";
import { AppState } from "react-native";

import { asApiClientError } from "../../../api/client/errors";
import type { ChatPlanJob, TourGuideApi } from "../../../api/client/tourGuideApi";

type JobApi = Partial<Pick<TourGuideApi, "cancelChatPlanJob" | "getChatPlanJob" | "listSessionChatPlanJobs">>;

export function useChatPlanJobs(api: JobApi, sessionId: string | undefined, focused: boolean) {
  const [foreground, setForeground] = useState(() => AppState.currentState !== "background" && AppState.currentState !== "inactive");
  const [jobs, setJobs] = useState<ChatPlanJob[]>([]);
  const [interruptedSession, setInterruptedSession] = useState<string>();
  const [cancellingId, setCancellingId] = useState<string>();
  const [cancelErrorId, setCancelErrorId] = useState<string>();
  const cancellation = useRef<string | undefined>(undefined);
  const currentSession = useRef(sessionId);
  currentSession.current = sessionId;
  useEffect(() => () => { currentSession.current = undefined; }, []);

  useEffect(() => {
    const subscription = AppState.addEventListener("change", (state) => setForeground(state === "active"));
    return () => subscription.remove();
  }, []);

  const track = useCallback((job: ChatPlanJob) => {
    setJobs((previous) => {
      const known = previous.find((item) => item.job_id === job.job_id);
      if (known && ((known.status !== "running" && job.status === "running") || known.updated_at > job.updated_at)) return previous;
      return [job, ...previous.filter((item) => item.job_id !== job.job_id)];
    });
  }, []);
  const interrupt = useCallback((id: string, ownerSession: string) => {
    setJobs((previous) => previous.filter((item) => item.job_id !== id));
    setInterruptedSession(ownerSession);
  }, []);

  useEffect(() => {
    if (!sessionId || !focused || !foreground || !api.listSessionChatPlanJobs) return;
    let current = true;
    void api.listSessionChatPlanJobs(sessionId).then((result) => {
      if (current) result.items?.forEach(track);
    }).catch(() => undefined);
    return () => { current = false; };
  }, [api, focused, foreground, sessionId, track]);

  const active = jobs.find((item) => item.agent_session_id === sessionId && item.status === "running");
  const activeId = active?.job_id;
  useEffect(() => {
    if (!sessionId || !activeId || !focused || !foreground || !api.getChatPlanJob) return;
    let current = true;
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      if (!api.getChatPlanJob || !activeId || !sessionId) return;
      let delay = 650;
      try {
        const result = await api.getChatPlanJob(activeId);
        if (!current) return;
        track(result);
        if (result.status !== "running") return;
      } catch (error) {
        if (!current) return;
        const status = asApiClientError(error).status;
        if (status === 404) { interrupt(activeId, sessionId); return; }
        if (status === 401) return;
        delay = 2000;
      }
      timer = setTimeout(() => void poll(), delay);
    }
    timer = setTimeout(() => void poll(), 650);
    return () => { current = false; clearTimeout(timer); };
  }, [activeId, api, focused, foreground, interrupt, sessionId, track]);

  const cancel = useCallback(async () => {
    if (!sessionId || !activeId || !api.cancelChatPlanJob || cancellation.current) return;
    cancellation.current = activeId;
    setCancellingId(activeId);
    setCancelErrorId(undefined);
    try {
      const result = await api.cancelChatPlanJob(activeId);
      if (currentSession.current === sessionId) track(result);
    } catch (error) {
      if (currentSession.current !== sessionId) return;
      if (asApiClientError(error).status === 404) interrupt(activeId, sessionId);
      else setCancelErrorId(activeId);
    } finally {
      cancellation.current = undefined;
      if (currentSession.current === sessionId) setCancellingId(undefined);
    }
  }, [activeId, api, interrupt, sessionId, track]);

  return {
    active, jobs, track, cancel,
    interrupted: Boolean(sessionId && interruptedSession === sessionId),
    dismissInterruption: () => setInterruptedSession(undefined),
    cancelling: Boolean(activeId && activeId === cancellingId),
    cancelFailed: Boolean(activeId && activeId === cancelErrorId),
  };
}
