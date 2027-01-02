/**
 * Prepares Testing Library for each component test: adds its DOM matchers, sets the limit of a wait
 * and unmounts the test's components after it.
 */

import '@testing-library/jest-dom/vitest';

import { cleanup, configure } from '@testing-library/react';
import { afterEach } from 'vitest';

import { COMPONENT_WAIT_LIMIT_MS } from './src/renderer/testing/time-limits.ts';

configure({ asyncUtilTimeout: COMPONENT_WAIT_LIMIT_MS });

afterEach(() => {
  cleanup();
});
