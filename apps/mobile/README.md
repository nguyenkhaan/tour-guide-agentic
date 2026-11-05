# Tour Guide mobile

Expo + React Native + TypeScript client for the Tour Guide FastAPI API.

## Local development

1. Copy `.env.example` to `.env` and set `EXPO_PUBLIC_API_BASE_URL` for the emulator/device.
2. Set a randomly generated `JWT_SECRET` of at least 32 bytes in `apps/backend/.env` before starting FastAPI.
3. From this directory, run `bun install`, then `bun run start`.

The app keeps bearer tokens in memory only. It never places a token or backend secret in `.env` or persistent storage.

## Contract and tests

```powershell
bun run api:generate
bun run api:check-generated
bun run test
bun run test:integration
```

The integration test starts FastAPI locally and calls the actual health and session endpoints.
