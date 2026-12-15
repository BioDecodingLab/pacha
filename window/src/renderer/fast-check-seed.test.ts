/**
 * Checks that the properties of the project `components` draw from the run's seed.
 *
 * Most of the window's properties run in this project, under jsdom, so `vitest.seed.ts` must
 * run before its test files as it does before those of the project `node`. Otherwise each run
 * draws a fresh seed, and a rare seed can fail a pull request that did not cause the fault
 * (D-1119).
 */

import fc from 'fast-check';
import { describe, expect, it } from 'vitest';

import { SEED_VARIABLE, seedOfRun } from '../../scripts/fast-check-seed.ts';

describe('the setup file of the project components', () => {
  it("gives this project's properties the seed of the run", () => {
    // The page's code has no type for `process`, so the test reads the run's variable from
    // `import.meta.env`, which Vitest fills with the same variables.
    const named: unknown = import.meta.env[SEED_VARIABLE];
    const environment = typeof named === 'string' ? { [SEED_VARIABLE]: named } : {};

    expect(fc.readConfigureGlobal().seed).toBe(seedOfRun(environment));
  });
});
