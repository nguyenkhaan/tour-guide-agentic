# Plan: UC-07 memory eval

1. [x] Add ten synthetic fixtures and independently authored gold expectations for reuse, deletion, conflicts, ownership, expiry, consent, unconfirmed proposals, destination scope, and coordinate scanning.
2. [x] Implement the adapter against the real memory API/service and planner policy, with isolated in-memory storage, scripted offline planning, and configured live planning.
3. [x] Add adapter/harness tests and register them in backend CI.
4. [x] Register the suite, run offline, save the result JSON, and update readiness with the measured result and scanner coverage limits.

The offline run is recorded at `evals/results/2026-12-02-uc07-memory-offline.json`: 9/10 cases passed. The coordinate metric remains `null` because persistent PostgreSQL, trace, and external log sources are not accessible to this run.
