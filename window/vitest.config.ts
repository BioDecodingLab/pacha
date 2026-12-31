/**
 * The window's unit, component and story tests, in three projects (D-1119).
 *
 * The main process, the shared code and the scripts run under Node. The React components run
 * under jsdom with Testing Library. Every Storybook story runs in headless Chromium, where the
 * accessibility add-on fails a story on any axe violation.
 */

import { storybookTest } from '@storybook/addon-vitest/vitest-plugin';
import react from '@vitejs/plugin-react';
import { playwright } from '@vitest/browser-playwright';
import { defineConfig } from 'vitest/config';

import { textTwins } from './scripts/text-twins.ts';

// The whole of one component test may take 20 s, because the node's parallel checks run a test
// from two to more than ten times slower than alone. vitest's default of 5 s therefore cut correct
// tests that take under 1 s alone. The limit of a wait stays Testing Library's 1 s, unless the
// wait names another, so an answer that never shows fails as early as before (rule 10 of
// docs/testing.md, D-1119).
const COMPONENT_TEST_LIMIT_MS = 20_000;

export default defineConfig({
  plugins: [textTwins(), react()],
  test: {
    // Each test file runs in a worker of its own, and the strategy gives the window's suites
    // four workers on the node (D-1119). vitest reads VITEST_MAX_WORKERS itself, and a value
    // there replaces this number in every project below. A node with idle cores can therefore
    // run more workers without a variable of PACHA's (D-1114).
    maxWorkers: 4,
    coverage: {
      provider: 'v8',
      include: ['src/**/*.{ts,tsx}', 'scripts/**/*.ts'],
      exclude: [
        // Stories and tests describe the code; they are not the code that ships.
        '**/*.stories.tsx',
        '**/*.test.{ts,tsx}',
        // Generated from the local API's OpenAPI document; it holds types only.
        'src/shared/api/schema.ts',
        // These five entries run only inside Electron or as a command, where the smoke
        // journey, the token check and the check of the texts in scripts/check.sh run them.
        'src/main/index.ts',
        'src/preload/index.ts',
        'src/renderer/main.tsx',
        'scripts/generate-tokens.ts',
        'scripts/check-texts.ts',
        // Declarations hold no statement to run.
        '**/*.d.ts',
      ],
      // The window's floor is 80% of lines and of branches (D-1119).
      thresholds: { lines: 80, branches: 80 },
      reportsDirectory: process.env['PACHA_COVERAGE_DIR'] ?? 'coverage',
    },
    projects: [
      {
        extends: true,
        test: {
          name: 'node',
          environment: 'node',
          include: ['src/main/**/*.test.ts', 'src/shared/**/*.test.ts', 'scripts/**/*.test.ts'],
          // Every property draws from the run's seed, fixed unless the run names one (D-1119).
          setupFiles: ['vitest.seed.ts'],
        },
      },
      {
        extends: true,
        test: {
          name: 'components',
          environment: 'jsdom',
          include: ['src/renderer/**/*.test.{ts,tsx}'],
          setupFiles: ['vitest.seed.ts', 'vitest.setup.ts'],
          testTimeout: COMPONENT_TEST_LIMIT_MS,
        },
      },
      {
        extends: true,
        plugins: [storybookTest({ configDir: '.storybook' })],
        test: {
          name: 'storybook',
          browser: {
            enabled: true,
            headless: true,
            provider: playwright(),
            instances: [{ browser: 'chromium' }],
          },
        },
      },
    ],
  },
});
