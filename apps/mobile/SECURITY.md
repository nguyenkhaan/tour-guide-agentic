# Mobile dependency security record

Last reviewed: 2026-10-30.

`bun audit` was run after upgrading and aligning the application with Expo SDK 58. The audit still reports the following upstream, development-only findings:

- `zod@3.25.76`, pulled by `expo > @expo/cli`, has a high-severity resource-exhaustion advisory. Expo SDK 58 currently constrains the CLI to Zod 3; forcing Zod 4 would violate Expo's supported dependency graph. Expo CLI is used only to develop and bundle the app and is not shipped in the React Native application.
- `deepmerge@4.3.1`, pulled by Expo/Jest configuration tooling, has a low-severity prototype-pollution advisory. The current compatible Expo/Jest ranges do not provide a patched version.

Do not add an override for either package without verifying Expo compatibility. Re-run `bun audit`, `bunx expo-doctor`, component tests, and a device build when Expo publishes a compatible update; review this record by 2026-11-30 at the latest.

`bun pm untrusted` reports `@parcel/watcher` and `unrs-resolver` lifecycle scripts as blocked. They remain untrusted because Expo diagnostics and tests do not require their scripts to run.
