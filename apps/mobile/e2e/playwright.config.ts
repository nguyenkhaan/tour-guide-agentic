import { defineConfig, devices } from "@playwright/test";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const port = process.env.EXPO_WEB_PORT ?? "8092";

function resolveCachedChromiumPath(): string | undefined {
  if (process.env.PW_CHROMIUM_EXECUTABLE) {
    return process.env.PW_CHROMIUM_EXECUTABLE;
  }
  const cacheDir = path.join(os.homedir(), ".cache", "ms-playwright");
  if (!fs.existsSync(cacheDir)) return undefined;
  const dirs = fs.readdirSync(cacheDir).filter((d) => d.startsWith("chromium_headless_shell-"));
  for (const dir of dirs) {
    const candidate = path.join(cacheDir, dir, "chrome-headless-shell-linux64", "chrome-headless-shell");
    if (fs.existsSync(candidate)) return candidate;
  }
  return undefined;
}

const executablePath = resolveCachedChromiumPath();

export default defineConfig({
  testDir: ".",
  testMatch: ["**/*.spec.ts"],
  timeout: 45_000,
  expect: {
    timeout: 10_000
  },
  fullyParallel: false,
  workers: 1,
  use: {
    baseURL: `http://localhost:${port}`,
    headless: true,
    launchOptions: executablePath ? { executablePath } : undefined
  },
  projects: [
    {
      name: "mobile",
      use: {
        ...devices["Pixel 7"],
        browserName: "chromium",
        viewport: { width: 390, height: 844 },
        hasTouch: true,
        isMobile: true,
        deviceScaleFactor: 2
      }
    },
    {
      name: "tablet",
      use: {
        browserName: "chromium",
        viewport: { width: 768, height: 1024 },
        hasTouch: true,
        isMobile: true,
        deviceScaleFactor: 2
      }
    }
  ]
});
