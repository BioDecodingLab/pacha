import { describe, expect, it } from 'vitest';

import { CallOutcome, type OperationResult } from '../../api/local-api.ts';
import { failureText } from './calls.ts';
import { refused } from './fixtures.ts';

type Failed = Parameters<typeof failureText>[0];

const refusal = (status: number): Failed =>
  refused<'/annotation/list_observation_fields'>('Any', status) as Failed;

describe('the words of a failed call that no rule of UC-43 explains', () => {
  it.each([
    [refusal(403), 'Tu rol no permite este paso.'],
    [refusal(501), 'Esta parte de PACHA todavía no está construida.'],
    [refusal(503), 'PACHA no puede hacerlo ahora. Conéctate a internet e inténtalo de nuevo.'],
    [refusal(500), 'PACHA no pudo hacerlo. Nada cambió; inténtalo de nuevo.'],
    [
      { outcome: CallOutcome.CoreUnavailable } as OperationResult<never> as Failed,
      'PACHA todavía no responde. Inténtalo de nuevo en un momento.',
    ],
  ])('says %#', (failed, words) => {
    expect(failureText(failed)).toBe(words);
  });
});
