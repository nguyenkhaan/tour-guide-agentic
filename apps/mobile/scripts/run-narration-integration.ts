// Explicit opt-in: ordinary web E2E remains usable without shared PostgreSQL secrets.
const args = process.argv.slice(2);
if (args[0] === "--") args.shift();
const child = Bun.spawn(["bun", "run", "test:e2e", "--", "e2e/narration-http.spec.ts", ...args], {
  env: { ...process.env, NARRATION_E2E_HTTP: "1" }, stdout: "inherit", stderr: "inherit"
});
process.exit(await child.exited);
