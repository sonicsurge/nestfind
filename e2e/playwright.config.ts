import { defineConfig, devices } from "@playwright/test";

// The tests use the Docker demo: start it with "docker compose up --build".
export default defineConfig({
  testDir: "./tests",
  timeout: 45_000,
  expect: { timeout: 10_000 },
  fullyParallel: true,
  // Sign-in is limited to 20 attempts a minute, so roles sign in once, in setup.
  workers: 3,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: process.env.NESTFIND_URL ?? "http://localhost:3000",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    launchOptions: { executablePath: process.env.CHROMIUM_PATH },
  },
  projects: [
    { name: "sign in", testMatch: /sign-in\.setup\.ts/ },
    {
      name: "desktop",
      use: { ...devices["Desktop Chrome"] },
      dependencies: ["sign in"],
    },
    {
      name: "phone",
      use: { ...devices["Pixel 7"] },
      testMatch: /visitor\.spec\.ts/,
    },
  ],
});
