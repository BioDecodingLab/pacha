/**
 * Test of the time that `vitest.config.ts` gives the whole of a story.
 *
 * A story cannot read its own limit, so the test reads the configuration. Without the limit, a
 * story would get vitest's 15 s, which shows only on a loaded machine (rule 10 of docs/testing.md,
 * D-1119).
 */

import { expect, it, vi } from 'vitest';

import config from '../vitest.config.ts';

// The plugin reads every story when the configuration makes it, and this test needs none.
vi.mock('@storybook/addon-vitest/vitest-plugin', () => ({ storybookTest: () => [] }));

it('gives the whole of a story 20 s', () => {
  const stories = config.test?.projects?.find(
    (project) =>
      typeof project === 'object' && 'test' in project && project.test.name === 'storybook',
  );

  expect(stories).toHaveProperty('test.testTimeout', 20_000);
});
