/**
 * How the rule page words a failed call, one case for each way that a call can fail.
 */

import { describe, expect, it } from 'vitest';

import { CallOutcome } from '../../api/local-api.ts';
import { failureText } from './calls.ts';
import { refused } from './fixtures.ts';
import { TEXTS } from './texts.ts';

describe('the words of a failed call', () => {
  it.each([
    ['no core', { outcome: CallOutcome.CoreUnavailable }, TEXTS.failures.noCore],
    ['a call that was not sent', { outcome: CallOutcome.NotSent }, TEXTS.failures.notSent],
    ['a refused role', refused(403), TEXTS.failures.role],
    ['an unknown identifier', refused(404), TEXTS.failures.unknown],
    ['an operation that is not built', refused(501), TEXTS.notBuilt],
    ['a core that cannot act now', refused(503), TEXTS.failures.unavailable],
    ['a fault', refused(500), TEXTS.failures.fault],
  ])('words %s', (_case, result, text) => {
    expect(failureText(result as Parameters<typeof failureText>[0])).toBe(text);
  });
});
