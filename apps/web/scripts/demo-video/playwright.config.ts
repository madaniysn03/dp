import { defineConfig } from "@playwright/test";

/** Enregistrement de la vidéo de démo (données fictives uniquement) : `npm run demo:video`. */
export default defineConfig({
  testDir: ".",
  testMatch: "record.spec.ts",
  timeout: 300_000,
  workers: 1,
  reporter: [["list"]],
  use: {
    baseURL: "http://localhost:3000",
    channel: "chrome",
    viewport: { width: 1280, height: 720 },
    deviceScaleFactor: 1,
    locale: "fr-FR",
    timezoneId: "Africa/Casablanca",
  },
});
