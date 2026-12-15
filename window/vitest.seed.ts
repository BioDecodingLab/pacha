/**
 * Sets fast-check's seed before each test file of the projects `node` and `components`.
 *
 * Without it, fast-check draws a new seed on every run, and a rare seed can fail a pull request
 * that did not cause the fault (D-1119). `scripts/fast-check-seed.ts` holds the rule.
 */

import { seedFastCheck } from './scripts/fast-check-seed.ts';

seedFastCheck(process.env);
