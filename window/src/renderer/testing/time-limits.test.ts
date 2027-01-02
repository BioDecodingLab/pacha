/**
 * Tests of the time limits that a component test and a story have when they name none of their own.
 *
 * Without these tests, only a loaded machine would show that a limit was lost. On a quiet machine
 * nearly every other component test passes with the defaults of vitest and Testing Library. The
 * node's loaded checks would then cut correct tests again (rule 10 of docs/testing.md, D-1119).
 * `scripts/story-limit.test.ts` checks the limit of a whole story.
 */

import { configure, getConfig } from '@testing-library/react';
import { getConfig as getStoryConfig } from 'storybook/test';
import { expect, it } from 'vitest';

it('gives the whole of a component test 20 s', ({ task }) => {
  expect(task.timeout).toBe(20_000);
});

it('gives each wait of a component test 10 s', () => {
  expect(getConfig().asyncUtilTimeout).toBe(10_000);
});

it('gives each wait of a story 10 s', async () => {
  // Storybook shares the settings of Testing Library, which vitest.setup.ts has changed here. No
  // story runs that file, so the test first puts back Testing Library's default.
  configure({ asyncUtilTimeout: 1000 });

  await import('../../../.storybook/preview.tsx');

  expect(getStoryConfig().asyncUtilTimeout).toBe(10_000);
});
