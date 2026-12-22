/**
 * The words of the export screen for a call that did not succeed.
 */

import { describe, expect, it } from 'vitest';

import { CallOutcome } from '../../api/local-api.ts';
import { failureText } from './calls.ts';
import { refused } from './fixtures.ts';
import { FAILURE_TEXTS } from './texts.ts';

describe('failureText', () => {
  it('says that the window did not send a call, apart from a core that does not answer', () => {
    const text = failureText({ outcome: CallOutcome.NotSent });

    expect(text).toBe(FAILURE_TEXTS.notSent);
    expect(text).not.toBe(FAILURE_TEXTS.noCore);
  });

  it('says that a part of PACHA is not built when the core answers 501', () => {
    const result = refused<'/publication/get_default_licences'>(501);
    if (result.outcome !== CallOutcome.Refused) {
      throw new Error('the fixture gives a refusal');
    }

    expect(failureText(result)).toBe(FAILURE_TEXTS.notBuilt);
  });
});
