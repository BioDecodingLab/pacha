/**
 * The two time limits of the window's component tests and stories (rule 10 of docs/testing.md).
 *
 * `vitest.config.ts` reads the limit of a whole test, and `vitest.setup.ts` and
 * `.storybook/preview.tsx` read the limit of a wait, so a new test names neither.
 */

/**
 * The time that the whole of one component test or story may take, in milliseconds.
 *
 * The node's parallel checks run a test from two to more than ten times slower than alone, so
 * vitest's default of 5 s cut correct tests that take under 1 s alone (D-1119).
 */
export const COMPONENT_TEST_LIMIT_MS = 20_000;

/**
 * The time that one `findBy…` or `waitFor` of Testing Library may take, in milliseconds.
 *
 * Testing Library's default of 1 s ran out on the loaded node although the screen was right. A wait
 * ends as soon as its condition holds, so the longer limit costs a correct test nothing. A wait for
 * something that must not show is the exception: it runs to its end in every run, so it names a short
 * limit itself. The limit is half of the whole test's, so a wait that fails ends before vitest cuts
 * the test, and the report names what did not show (D-1114, D-1119).
 */
export const COMPONENT_WAIT_LIMIT_MS = 10_000;
