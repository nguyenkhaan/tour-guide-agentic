import { act, renderHook } from "@testing-library/react-native";
import { AppState, type AppStateStatus } from "react-native";

import { ApiClientError } from "../src/api/client/errors";
import type { CompanionRun } from "../src/api/client/tourGuideApi";
import { useCompanionRun } from "../src/features/trip_companion/useCompanionRun";

const userMessage = {
  message_id: "m1",
  agent_session_id: "s1",
  role: "user" as const,
  content: "Tiếp theo đi đâu?",
  created_at: "2026-11-27T00:00:00Z"
};

function run(status: CompanionRun["status"] = "running", id = "r1"): CompanionRun {
  return {
    run_id: id,
    trip_id: "t1",
    destination_id: "da-lat",
    agent_session_id: "s1",
    status,
    steps: [{ stage: "queued", label: null, started_at: "2026-11-27T00:00:00Z" }],
    user_message: userMessage
  } as CompanionRun;
}

const network = () => new ApiClientError("unavailable", "offline");

function setup(overrides: Partial<Record<"startCompanionRun" | "getCompanionRun" | "cancelCompanionRun", jest.Mock>> = {}) {
  const api = {
    startCompanionRun: jest.fn().mockResolvedValue(run()),
    getCompanionRun: jest.fn().mockResolvedValue(run("completed")),
    cancelCompanionRun: jest.fn().mockResolvedValue(run("cancelled")),
    ...overrides
  };
  const onSettled = jest.fn();
  const onError = jest.fn();
  const hook = renderHook(
    ({ focused }: { focused: boolean }) => useCompanionRun({ api, tripId: "t1", focused, onSettled, onError }),
    { initialProps: { focused: true } }
  );
  return { api, onSettled, onError, hook };
}

async function advance(ms: number) {
  await act(async () => {
    jest.advanceTimersByTime(ms);
  });
}

beforeEach(() => jest.useFakeTimers());
afterEach(() => {
  jest.useRealTimers();
  jest.restoreAllMocks();
});

it("polls every 600ms until completed", async () => {
  const { api, onSettled, hook } = setup({
    getCompanionRun: jest.fn().mockResolvedValueOnce(run()).mockResolvedValueOnce(run("completed"))
  });

  await act(async () => hook.result.current.start("Tiếp theo đi đâu?", "auto"));
  expect(hook.result.current.phase).toBe("running");
  await advance(599);
  expect(api.getCompanionRun).not.toHaveBeenCalled();
  await advance(1);
  expect(api.getCompanionRun).toHaveBeenCalledTimes(1);
  await advance(600);

  expect(api.getCompanionRun).toHaveBeenCalledTimes(2);
  expect(onSettled).toHaveBeenCalledWith(expect.objectContaining({ status: "completed" }));
  expect(hook.result.current.phase).toBe("idle");
});

it("backs off 1s/2s/4s on network errors then recovers", async () => {
  const getCompanionRun = jest
    .fn()
    .mockRejectedValueOnce(network())
    .mockRejectedValueOnce(network())
    .mockRejectedValueOnce(network())
    .mockResolvedValueOnce(run("completed"));
  const { hook, onSettled } = setup({ getCompanionRun });

  await act(async () => hook.result.current.start("x", "vi"));
  await advance(600);
  expect(hook.result.current.phase).toBe("reconnecting");
  await advance(999);
  expect(getCompanionRun).toHaveBeenCalledTimes(1);
  await advance(1);
  expect(getCompanionRun).toHaveBeenCalledTimes(2);
  await advance(2000);
  expect(getCompanionRun).toHaveBeenCalledTimes(3);
  await advance(4000);

  expect(getCompanionRun).toHaveBeenCalledTimes(4);
  expect(onSettled).toHaveBeenCalledWith(expect.objectContaining({ status: "completed" }));
});

it("404 reports interrupted", async () => {
  const { hook, onError } = setup({
    getCompanionRun: jest.fn().mockRejectedValue(new ApiClientError("server", "gone", 404))
  });

  await act(async () => hook.result.current.start("x", "vi"));
  await advance(600);

  expect(onError).toHaveBeenCalledWith("interrupted");
  expect(hook.result.current.phase).toBe("idle");
});

it("unmount stops polling without cancelling", async () => {
  const { api, hook } = setup({ getCompanionRun: jest.fn().mockResolvedValue(run()) });

  await act(async () => hook.result.current.start("x", "vi"));
  hook.unmount();
  await advance(5000);

  expect(api.getCompanionRun).not.toHaveBeenCalled();
  expect(api.cancelCompanionRun).not.toHaveBeenCalled();
});

it("pauses in background and polls immediately on foreground", async () => {
  let listener: ((state: AppStateStatus) => void) | undefined;
  jest.spyOn(AppState, "addEventListener").mockImplementation((_, handler) => {
    listener = handler as (state: AppStateStatus) => void;
    return { remove: jest.fn() } as never;
  });
  const { api, hook } = setup({ getCompanionRun: jest.fn().mockResolvedValue(run()) });

  await act(async () => hook.result.current.start("x", "vi"));
  await act(async () => listener?.("background"));
  await advance(5000);
  expect(api.getCompanionRun).not.toHaveBeenCalled();
  await act(async () => listener?.("active"));
  await advance(0);

  expect(api.getCompanionRun).toHaveBeenCalledTimes(1);
});

it("stop race resolves completed", async () => {
  const { hook, onSettled } = setup({
    getCompanionRun: jest.fn().mockResolvedValue(run()),
    cancelCompanionRun: jest.fn().mockResolvedValue(run("completed"))
  });

  await act(async () => hook.result.current.start("x", "vi"));
  await act(async () => hook.result.current.cancel());

  expect(onSettled).toHaveBeenCalledWith(expect.objectContaining({ status: "completed" }));
  expect(hook.result.current.phase).toBe("idle");
});

it("shows stopping while the cancel request is in flight", async () => {
  let resolveCancel: (value: CompanionRun) => void = () => undefined;
  const { hook } = setup({
    getCompanionRun: jest.fn().mockResolvedValue(run()),
    cancelCompanionRun: jest.fn(() => new Promise<CompanionRun>((resolve) => { resolveCancel = resolve; }))
  });

  await act(async () => hook.result.current.start("x", "vi"));
  let pending: Promise<void> = Promise.resolve();
  act(() => { pending = hook.result.current.cancel(); });
  expect(hook.result.current.phase).toBe("stopping");
  await act(async () => { resolveCancel(run("cancelled")); await pending; });

  expect(hook.result.current.phase).toBe("idle");
});

it("retry after network error reuses client_turn_id", async () => {
  const startCompanionRun = jest.fn().mockRejectedValueOnce(network()).mockResolvedValueOnce(run());
  const { hook, onError } = setup({ startCompanionRun });

  await act(async () => hook.result.current.start("Câu hỏi", "vi"));
  expect(onError).toHaveBeenCalledWith("unavailable");
  await act(async () => hook.result.current.start("Câu hỏi", "vi"));

  const [first, second] = startCompanionRun.mock.calls.map((call) => call[1].client_turn_id);
  expect(second).toBe(first);
  expect(first).toMatch(/^ct-[a-z0-9]+-[a-z0-9]{10}$/);
});

it("resume continues polling an existing run without posting", async () => {
  const { api, hook, onSettled } = setup();

  act(() => hook.result.current.resume(run()));
  await advance(600);

  expect(api.startCompanionRun).not.toHaveBeenCalled();
  expect(onSettled).toHaveBeenCalledWith(expect.objectContaining({ status: "completed" }));
});

it("ignores a second start while the first POST is in flight", async () => {
  let resolveStart: (value: CompanionRun) => void = () => undefined;
  const startCompanionRun = jest.fn(() => new Promise<CompanionRun>((resolve) => { resolveStart = resolve; }));
  const { hook } = setup({ startCompanionRun, getCompanionRun: jest.fn().mockResolvedValue(run()) });

  let first: Promise<void> = Promise.resolve();
  act(() => { first = hook.result.current.start("x", "vi"); });
  await act(async () => { await hook.result.current.start("x", "vi"); });
  await act(async () => { resolveStart(run()); await first; });

  expect(startCompanionRun).toHaveBeenCalledTimes(1);
  expect(hook.result.current.phase).toBe("running");
});

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (error: unknown) => void;
  const promise = new Promise<T>((res, rej) => { resolve = res; reject = rej; });
  return { promise, resolve, reject };
}

it("a late poll failure of an old run does not stop the new run", async () => {
  const stale = deferred<CompanionRun>();
  const getCompanionRun = jest.fn()
    .mockImplementationOnce(() => stale.promise)
    .mockResolvedValue(run("running", "r2"));
  const { api, onError, hook } = setup({
    getCompanionRun,
    startCompanionRun: jest.fn().mockResolvedValueOnce(run()).mockResolvedValueOnce(run("running", "r2")),
    cancelCompanionRun: jest.fn().mockResolvedValue(run("cancelled"))
  });

  await act(async () => hook.result.current.start("Câu 1", "auto"));
  await advance(600); // r1 poll is now in flight
  await act(async () => hook.result.current.cancel());
  await act(async () => hook.result.current.start("Câu 2", "auto"));
  await act(async () => stale.reject(new ApiClientError("server", "gone", 404)));

  expect(onError).not.toHaveBeenCalled();
  expect(hook.result.current.phase).toBe("running");
  await advance(600);
  expect(api.getCompanionRun).toHaveBeenLastCalledWith("t1", "r2");
});

it("a late Stop answer for a settled run does not end the next run", async () => {
  const poll = deferred<CompanionRun>();
  const stop = deferred<CompanionRun>();
  const { onSettled, hook } = setup({
    getCompanionRun: jest.fn().mockImplementationOnce(() => poll.promise).mockResolvedValue(run("running", "r2")),
    startCompanionRun: jest.fn().mockResolvedValueOnce(run()).mockResolvedValueOnce(run("running", "r2")),
    cancelCompanionRun: jest.fn().mockImplementation(() => stop.promise)
  });

  await act(async () => hook.result.current.start("Câu 1", "auto"));
  await advance(600); // r1 poll in flight
  let stopping!: Promise<void>;
  act(() => { stopping = hook.result.current.cancel(); });
  await act(async () => poll.resolve(run("completed")));
  await act(async () => hook.result.current.start("Câu 2", "auto"));
  await act(async () => { stop.resolve(run("cancelled")); await stopping; });

  expect(onSettled).toHaveBeenCalledTimes(1);
  expect(hook.result.current.run?.run_id).toBe("r2");
  expect(hook.result.current.phase).toBe("running");
});
