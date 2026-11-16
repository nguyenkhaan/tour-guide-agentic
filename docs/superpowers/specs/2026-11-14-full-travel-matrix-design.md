# Full Travel Matrix Design

## Intent

Make the travel-matrix builder use the current destination POI catalog as its
source of route endpoints. The legacy `data/ps1.2.5-seed.yaml` demo selection
must not limit production matrix generation.

## Scope

- Include every POI currently loaded by `DestinationRegistry` for the selected
  destination.
- Generate walking and driving permutations for every distinct POI pair.
- Preserve the existing seven-day validation, atomic replacement, and
  fail-closed behavior.
- Keep the CLI destination-scoped; the operator runs it once per destination.

## Non-goals

- Do not change route-provider credentials, rate limiting, matrix schema, or
  checked-in matrix metadata.
- Do not run live OpenRouteService calls as part of the code change.

## Approach

Replace the seed-file lookup with `read_pois(DestinationRegistry, destination_id)`
and derive ordered POI IDs from the validated current catalog. Keep a small
helper so the catalog-to-request boundary is directly testable; tests can use a
two-POI fixture for the refresh algorithm without making 1,740 network calls.

## Acceptance

- Both enabled destinations expose 30 current POI IDs to the builder.
- A two-POI test still produces both modes and both directions.
- Existing matrix refresh tests retain atomic preservation on total failure.
