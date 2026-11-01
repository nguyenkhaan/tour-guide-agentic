# Generated OpenAPI client types

`schema.ts` is generated from `apps/mobile/openapi.json`; never edit it by hand.

```powershell
bun run api:generate
bun run api:check-generated
```

CI regenerates the file and fails when the committed artifact diverges from FastAPI's OpenAPI contract. Keep handwritten HTTP configuration and endpoint wrappers in `src/api/client/`.
