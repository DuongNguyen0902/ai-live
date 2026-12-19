import { defineConfig, devices } from "@playwright/test";
export default defineConfig({
  testDir: "./tests/e2e",
  fullyParallel: false,
  workers: 1,
  timeout: 60000,
  reporter: [["list"], ["json", { outputFile: "../logs/e2e-results.json" }]],
  use: {
    baseURL: process.env.STUDIO_URL || "http://localhost:3000",
    trace: "retain-on-failure",
    launchOptions: process.env.STUDIO_BROWSER_PATH
      ? {
          executablePath: process.env.STUDIO_BROWSER_PATH,
          args: ["--no-sandbox"],
        }
      : {},
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
