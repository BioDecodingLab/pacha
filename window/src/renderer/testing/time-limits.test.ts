/**
 * Tests of the two time limits that a component test has when it names none of its own.
 *
 * Without these tests, only a loaded machine would show that `vitest.config.ts` lost its limit of
 * 20 s. On a quiet machine every other component test still passes, because the only test that
 * needs more than 5 s there names 20 s in its own file. The node's loaded checks would cut correct
 * tests again (rule 10 of docs/testing.md, D-1119).
 */

import { getConfig } from '@testing-library/react';
import { expect, it } from 'vitest';

it('gives the whole of a component test 20 s', ({ task }) => {
  expect(task.timeout).toBe(20_000);
});

it('gives each wait of a component test 1 s', () => {
  expect(getConfig().asyncUtilTimeout).toBe(1000);
});
