/**
 * The end-to-end journeys of the window, which Playwright drives through Electron (D-1119).
 *
 * No journey retries: a red journey means a real failure or a flaky test, never a pass by luck.
 * Each journey starts PACHA in a data folder of its own, so the workers run side by side.
 */

import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: 'e2e',
  fullyParallel: true,
  forbidOnly: true,
  retries: 0,
  workers: Number(process.env['PACHA_E2E_WORKERS'] ?? '3'),
  outputDir: process.env['PACHA_E2E_OUTPUT'] ?? 'test-results',
  reporter: 'list',
  timeout: 30_000,
});
