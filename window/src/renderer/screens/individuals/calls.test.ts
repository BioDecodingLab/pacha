import { describe, expect, it } from 'vitest';

import type { FailedCall } from '../../api/loaded.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { failureText } from './calls.ts';
import { FAILURE_TEXTS } from './texts.ts';

const refused = (status: number): FailedCall => ({
  outcome: CallOutcome.Refused,
  refusal: { status },
});

describe('failureText', () => {
  it.each([
    ['no answer of the core', { outcome: CallOutcome.CoreUnavailable }, FAILURE_TEXTS.noCore],
    ['a call not sent', { outcome: CallOutcome.NotSent }, FAILURE_TEXTS.notSent],
    ['a missing role', refused(403), FAILURE_TEXTS.role],
    ['an identifier unknown', refused(404), FAILURE_TEXTS.unknown],
    ['an operation not built', refused(501), FAILURE_TEXTS.notBuilt],
    ['a core that cannot act now', refused(503), FAILURE_TEXTS.unavailable],
    ['any other fault', refused(500), FAILURE_TEXTS.fault],
  ] as const)('says %s', (_, result, text) => {
    expect(failureText(result)).toBe(text);
  });
});
