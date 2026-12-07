import { defineConfig, devices } from "@playwright/test";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const port = process.env.EXPO_WEB_PORT ?? "8092";

function resolveCachedChromiumPath(): string | undefined {
  if (process.env.PW_CHROMIUM_EXECUTABLE) {
    return process.env.PW_CHROMIUM_EXECUTABLE;
  }
  const cacheDir = process.platform === "win32"
    ? path.join(process.env.LOCALAPPDATA ?? path.join(os.homedir(), "AppData", "Local"), "ms-playwright")
    : path.join(os.homedir(), ".cache", "ms-playwright");
  if (fs.existsSync(cacheDir)) {
    const dirs = fs.readdirSync(cacheDir).filter((d) => d.startsWith("chromium_headless_shell-"));
    for (const dir of dirs) {
      const candidate = process.platform === "win32"
        ? path.join(cacheDir, dir, "chrome-headless-shell-win64", "chrome-headless-shell.exe")
        : path.join(cacheDir, dir, "chrome-headless-shell-linux64", "chrome-headless-shell");
      if (fs.existsSync(candidate)) return candidate;
    }
  }
  if (process.platform === "win32") {
    for (const root of [process.env.ProgramFiles, process.env["ProgramFiles(x86)"], process.env.LOCALAPPDATA]) {
      if (!root) continue;
      const chrome = path.join(root, "Google/Chrome/Application/chrome.exe");
      if (fs.existsSync(chrome)) return chrome;
    }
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
