import { existsSync } from "node:fs";
import { delimiter, dirname, join, resolve } from "node:path";

// Windows may resolve `bash` to the WSL launcher. Use Git Bash for this runner.
const windows = process.platform === "win32";
const git = Bun.which("git");
const bash = windows
  ? [
      git && resolve(dirname(git), "../bin/bash.exe"),
      join(process.env.ProgramFiles ?? "C:\\Program Files", "Git/bin/bash.exe"),
      join(process.env.LOCALAPPDATA ?? "", "Programs/Git/bin/bash.exe"),
    ].find((candidate): candidate is string => Boolean(candidate && existsSync(candidate)))
  : Bun.which("bash");

if (!bash) {
  console.error(windows ? "Git Bash is required for web E2E. Install Git for Windows, then retry." : "Bash is required for web E2E.");
  process.exit(1);
}

const args = process.argv.slice(2);
if (args[0] === "--") args.shift();
const child = Bun.spawn([bash, "scripts/run-e2e.sh", ...args], {
  cwd: resolve(import.meta.dir, ".."),
  env: { ...process.env, PATH: windows ? dirname(bash) + delimiter + (process.env.PATH ?? "") : process.env.PATH },
  stdout: "inherit",
  stderr: "inherit",
});
process.exit(await child.exited);
