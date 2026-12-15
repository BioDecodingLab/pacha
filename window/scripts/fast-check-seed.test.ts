import fc from 'fast-check';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { FIXED_SEED, SEED_VARIABLE, seedFastCheck, seedOfRun } from './fast-check-seed.ts';

// A seed such as the nightly run takes from the clock: 4 December 2026 at 00:00 UTC.
const NIGHT_SEED = '1796342400';

/** Gives the integers that one property draws, 100 by fast-check's default. */
function drawnIntegers(): number[] {
  const drawn: number[] = [];
  fc.assert(
    fc.property(fc.integer(), (value) => {
      drawn.push(value);
    }),
  );
  return drawn;
}

describe('the setup file', () => {
  let before: fc.GlobalParameters;

  beforeEach(() => {
    before = fc.readConfigureGlobal();
  });

  afterEach(() => {
    vi.unstubAllEnvs();
    fc.configureGlobal(before);
  });

  it("gives this file's properties the seed of the run", () => {
    expect(fc.readConfigureGlobal().seed).toBe(seedOfRun(process.env));
  });

  it('takes the seed that the run names in its environment', async () => {
    // The pull-request checks leave the variable unset, where a setup file that ignored the
    // environment would still give the fixed seed. A named seed shows that the setup file reads
    // the run's variable.
    vi.stubEnv(SEED_VARIABLE, NIGHT_SEED);
    vi.resetModules();

    await import('../vitest.seed.ts');

    expect(fc.readConfigureGlobal().seed).toBe(Number(NIGHT_SEED));
  });
});

describe('seedFastCheck', () => {
  let before: fc.GlobalParameters;

  beforeEach(() => {
    before = fc.readConfigureGlobal();
  });

  afterEach(() => {
    fc.configureGlobal(before);
  });

  it('draws the same values twice under the fixed seed', () => {
    seedFastCheck({});

    const first = drawnIntegers();
    const second = drawnIntegers();

    expect(first).toHaveLength(100);
    expect(second).toEqual(first);
  });

  it('draws other values under the seed that the run names', () => {
    seedFastCheck({});
    const fixed = drawnIntegers();

    seedFastCheck({ [SEED_VARIABLE]: NIGHT_SEED });
    const night = drawnIntegers();

    expect(night).toHaveLength(100);
    expect(night).not.toEqual(fixed);
  });

  it("keeps fast-check's other settings, so no property runs fewer cases", () => {
    fc.configureGlobal({ numRuns: 250 });

    const seed = seedFastCheck({ [SEED_VARIABLE]: NIGHT_SEED });

    expect(seed).toBe(Number(NIGHT_SEED));
    expect(fc.readConfigureGlobal()).toEqual({ numRuns: 250, seed: Number(NIGHT_SEED) });
  });
});

describe('seedOfRun', () => {
  it('gives the fixed seed when the run names none', () => {
    expect(seedOfRun({})).toBe(FIXED_SEED);
  });

  it('gives the seed that the run names, for every whole number that a double keeps exact', () => {
    fc.assert(
      fc.property(fc.maxSafeInteger(), (seed) => {
        expect(seedOfRun({ [SEED_VARIABLE]: String(seed) })).toBe(seed);
      }),
    );
  });

  it.each(['', 'night', '1.5', '1e3', ' 42', '+42', '0x2A', '9007199254740993'])(
    'refuses «%s», which no run could replay as written',
    (named) => {
      expect(() => seedOfRun({ [SEED_VARIABLE]: named })).toThrow(
        `${SEED_VARIABLE} must hold a whole number`,
      );
    },
  );
});
