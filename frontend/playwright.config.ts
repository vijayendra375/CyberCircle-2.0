import { defineConfig, devices } from "@playwright/test";

const baseURL = process.env.E2E_BASE_URL ?? "http://localhost:3000";
const apiURL = process.env.E2E_API_URL ?? "http://127.0.0.1:8000/api/v1";
const backendCommand = process.platform === "win32"
  ? ".venv\\Scripts\\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
  : ".venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000";
const useProductionServer = process.env.E2E_USE_PRODUCTION_SERVER === "true";
const frontendCommand = useProductionServer
  ? (process.platform === "win32" ? "cmd /c npm run start" : "npm run start")
  : (process.platform === "win32" ? "cmd /c npm run dev" : "npm run dev");

export default defineConfig({
  testDir: "./e2e",
  timeout: 45_000,
  expect: { timeout: 10_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    // The app disables smooth scrolling under prefers-reduced-motion, which
    // also keeps actionability checks deterministic while Playwright scrolls.
    reducedMotion: "reduce",
  },
  projects: [
    // Signs in once and saves e2e/.auth/student.json so the suite stays well
    // below the backend auth rate limit (10 login POSTs/minute).
    { name: "setup", testMatch: /auth\.setup\.ts$/ },
    // Phase 5 lifecycle tests need a moderator session too (approval flow).
    { name: "setup-moderator", testMatch: /auth\.setup\.moderator\.ts$/ },
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"], storageState: "e2e/.auth/student.json" },
      dependencies: ["setup", "setup-moderator"],
    },
    {
      name: "mobile-chromium",
      use: { ...devices["Pixel 7"], storageState: "e2e/.auth/student.json" },
      dependencies: ["setup", "setup-moderator"],
    },
  ],
  webServer: [
    {
      command: backendCommand,
      cwd: "../backend",
      url: `${apiURL}/health`,
      reuseExistingServer: true,
      timeout: 60_000,
    },
    {
      command: frontendCommand,
      cwd: ".",
      // Demo mode is opt-in in production builds (H3); the e2e suite runs
      // against the seeded demo database and needs the demo sign-in helper.
      env: { ...process.env, NEXT_PUBLIC_DEMO_MODE: "true" },
      url: `${baseURL}/login`,
      reuseExistingServer: true,
      timeout: 120_000,
    },
  ],
});
