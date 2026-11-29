import type { FullConfig, FullResult, Reporter, Suite } from "@playwright/test/reporter";

export default class ReleaseReporter implements Reporter {
  private suite?: Suite;

  onBegin(_config: FullConfig, suite: Suite) {
    this.suite = suite;
  }

  async onEnd(result: FullResult): Promise<{ status: "failed" } | undefined> {
    const tests = this.suite?.allTests() ?? [];
    if (result.status !== "passed" || tests.length === 0 || tests.some((test) =>
      test.expectedStatus !== "passed" || test.outcome() !== "expected" ||
      test.results.length === 0 || test.results.some((attempt) => attempt.status !== "passed")
    )) {
      console.error("Release E2E requires executed passing tests with no skips or failed attempts.");
      return { status: "failed" };
    }
  }
}
