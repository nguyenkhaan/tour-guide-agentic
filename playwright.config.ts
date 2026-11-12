import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  testMatch: /.*\.spec\.ts/,
  timeout: 30000,
  webServer: {
    command: "bun e2e/server.ts",
    port: 4173,
    reuseExistingServer: !process.env.CI
  },
  use: {
    baseURL: "http://localhost:4173",
    headless: true
  }
});
