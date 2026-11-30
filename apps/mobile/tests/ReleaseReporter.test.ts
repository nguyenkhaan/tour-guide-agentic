import type { FullResult, Suite } from "@playwright/test/reporter";

import ReleaseReporter from "../scripts/release-reporter";

function finish(statuses: string[], status = "passed") {
  const reporter = new ReleaseReporter();
  reporter.onBegin({} as never, {
    allTests: () => statuses.map((result) => ({
      expectedStatus: "passed",
      outcome: () => result === "passed" ? "expected" : result,
      results: [{ status: result }],
    })),
  } as unknown as Suite);
  return reporter.onEnd({ status } as FullResult);
}

it("accepts executed passing tests", async () => {
  await expect(finish(["passed", "passed"])).resolves.toBeUndefined();
});

it.each(["skipped", "failed", "timedOut", "interrupted", "flaky"])("blocks %s mandatory tests", async (status) => {
  await expect(finish(["passed", status])).resolves.toEqual({ status: "failed" });
});

it("blocks an empty selection and global errors", async () => {
  await expect(finish([])).resolves.toEqual({ status: "failed" });
  await expect(finish(["passed"], "failed")).resolves.toEqual({ status: "failed" });
});
