/**
 * Chooses the seed from which fast-check draws the window's property tests.
 *
 * A pull request's checks must give one verdict, and that verdict must depend on the change
 * alone (D-1119). Every property there draws from one fixed seed, as Hypothesis's profile «pr»
 * fixes the core's examples. The nightly run names a new seed in `PACHA_FAST_CHECK_SEED`, so
 * each night draws other values and a failure prints the seed that replays it. The planner
 * chose these seeds under D-1114, and may reopen the choice.
 */

import fc from 'fast-check';

/** The environment variable that names a run's seed, as in `PACHA_FAST_CHECK_SEED=1796342400`. */
export const SEED_VARIABLE = 'PACHA_FAST_CHECK_SEED';

/**
 * The seed of every run that names none, the pull-request checks among them.
 *
 * Any fixed whole number serves. A new value changes what every property draws, so the value
 * stays as it is.
 */
export const FIXED_SEED = 1119;

const WHOLE_NUMBER = /^-?\d+$/u;

/**
 * Reads the seed of this run from its environment.
 *
 * @param environment - The run's environment variables, such as `process.env`.
 * @returns The seed that `PACHA_FAST_CHECK_SEED` names, or the fixed seed when it names none.
 * @throws Error when the variable holds anything but a whole number that JavaScript keeps exact.
 */
export function seedOfRun(environment: Readonly<Record<string, string | undefined>>): number {
  const named = environment[SEED_VARIABLE];
  if (named === undefined) {
    return FIXED_SEED;
  }
  const seed = Number(named);
  // Number() would read «1e3», « 42» or «0x2A» as numbers. The night's log shows the seed as
  // the run named it, and that text must replay the run, so only plain digits pass, up to the
  // largest integer that a double keeps exact (D-1119).
  if (!WHOLE_NUMBER.test(named) || !Number.isSafeInteger(seed)) {
    throw new Error(
      `${SEED_VARIABLE} must hold a whole number, such as 1796342400; it holds «${named}».`,
    );
  }
  return seed;
}

/**
 * Makes every later property draw from the run's seed, and keeps fast-check's other settings.
 *
 * Only the seed changes, so no property runs fewer cases than before.
 *
 * @param environment - The run's environment variables, such as `process.env`.
 * @returns The seed that fast-check now uses.
 * @throws Error when `PACHA_FAST_CHECK_SEED` holds anything but a whole number.
 */
export function seedFastCheck(environment: Readonly<Record<string, string | undefined>>): number {
  const seed = seedOfRun(environment);
  fc.configureGlobal({ ...fc.readConfigureGlobal(), seed });
  return seed;
}
