import { describe, expect, it } from 'vitest';

import type { FailedCall } from '../../api/loaded.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { failureText } from './calls.ts';
import { FAILURE_TEXTS } from './texts.ts';

const refused = (status: number): FailedCall => ({
  outcome: CallOutcome.Refused,
  refusal: { status },
});

const unreadable = (file: string): FailedCall => {
  // The type of a refusal names its status alone, and the body travels beside it.
  const refusal = { status: 409, body: { exception: 'PhotoUnreadable', file } };
  return { outcome: CallOutcome.Refused, refusal };
};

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

  it.each([
    ['a Windows path', 'C:\\Fotos\\salida 3\\x.heic'],
    ['a Linux path', '/home/fotos/salida 3/x.heic'],
  ])('names the photo that does not open, without the folders of %s', (_, file) => {
    expect(failureText(unreadable(file))).toBe(
      '«x.heic» no se puede leer como imagen. No se guardó nada.',
    );
  });
});
