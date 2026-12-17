import { describe, expect, it } from 'vitest';

import { CallOutcome, type OperationResult } from '../../api/local-api.ts';
import { RefusalReason } from '../../../shared/bridge.ts';
import { commitmentFailure, isBlank } from './commitment.ts';
import { COMMITMENT_TEXTS } from './texts.ts';

type FailedResult = Exclude<
  OperationResult<'/synchronisation/write_confidentiality_commitment'>,
  { readonly outcome: typeof CallOutcome.Done }
>;

describe('isBlank', () => {
  it.each([
    ['', true],
    ['   ', true],
    ['\n\t \n', true],
    ['a', false],
    ['  Me comprometo.  ', false],
  ] as const)('says whether %j has no character beyond white space: %s', (text, blank) => {
    expect(isBlank(text)).toBe(blank);
  });
});

describe('commitmentFailure', () => {
  // Every row is a way that the command can end without writing the commitment, with the
  // sentence that the dialog shows for it (the contract of write_confidentiality_commitment).
  const FAILURES: readonly (readonly [string, FailedResult, string])[] = [
    [
      'a core that does not answer',
      { outcome: CallOutcome.CoreUnavailable },
      COMMITMENT_TEXTS.failure.noCore,
    ],
    [
      'a call that the window did not send',
      { outcome: CallOutcome.NotSent, reason: RefusalReason.UnknownPage },
      COMMITMENT_TEXTS.failure.noCore,
    ],
    [
      'a person outside the coordinators',
      {
        outcome: CallOutcome.Refused,
        refusal: { status: 403, body: { exception: 'ActOutsideRole' } },
      },
      COMMITMENT_TEXTS.failure.role,
    ],
    [
      'a person whom the organisation does not know',
      {
        outcome: CallOutcome.Refused,
        refusal: { status: 404, body: { exception: 'UnknownIdentifier' } },
      },
      COMMITMENT_TEXTS.failure.unknownPerson,
    ],
    [
      'a text that holds only white space',
      {
        outcome: CallOutcome.Refused,
        refusal: { status: 422, body: { exception: 'InvalidInput', problems: [] } },
      },
      COMMITMENT_TEXTS.failure.blank,
    ],
    [
      'a cloud store that does not answer',
      {
        outcome: CallOutcome.Refused,
        refusal: { status: 503, body: { exception: 'CloudStoreUnavailable' } },
      },
      COMMITMENT_TEXTS.failure.storeSilent,
    ],
    [
      'a core that does not know the trusted time',
      {
        outcome: CallOutcome.Refused,
        refusal: { status: 503, body: { exception: 'TrustedTimeUnknown' } },
      },
      COMMITMENT_TEXTS.failure.timeUnknown,
    ],
    [
      'a secure store that refuses the key',
      {
        outcome: CallOutcome.Refused,
        refusal: { status: 503, body: { exception: 'SecureStoreUnavailable' } },
      },
      COMMITMENT_TEXTS.failure.keyUnavailable,
    ],
    [
      'a core that has not started',
      {
        outcome: CallOutcome.Refused,
        refusal: { status: 503, body: { exception: 'CoreNotStarted' } },
      },
      COMMITMENT_TEXTS.failure.noCore,
    ],
    [
      'a cloud store that refuses writes',
      {
        outcome: CallOutcome.Refused,
        refusal: { status: 507, body: { exception: 'CloudNeeded', store: 'Refused' } },
      },
      COMMITMENT_TEXTS.failure.storeRefuses,
    ],
    [
      'a result that broke its type',
      {
        outcome: CallOutcome.Refused,
        refusal: { status: 500, body: { exception: 'CoreFault' } },
      },
      COMMITMENT_TEXTS.failure.fault,
    ],
    [
      'an operation that no task built',
      {
        outcome: CallOutcome.Refused,
        refusal: { status: 501, body: { exception: 'OperationNotBuilt' } },
      },
      COMMITMENT_TEXTS.failure.fault,
    ],
  ];

  it.each(FAILURES)('words %s', (_case, result, text) => {
    expect(commitmentFailure(result)).toBe(text);
  });

  it('keeps each way of failing in a sentence of its own, so that the founder can tell them apart', () => {
    const sentences = Object.values(COMMITMENT_TEXTS.failure);

    expect(new Set(sentences).size).toBe(sentences.length);
  });
});
