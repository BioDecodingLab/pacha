/**
 * The words of a failed call of the annotation screen, which the canvas and the answer panel share.
 */

import { CallOutcome } from '../../api/local-api.ts';
import type { FailedCall } from '../surveys/loading.ts';
import { FAILURE_TEXTS } from './texts.ts';

/**
 * Says why a call of the canvas failed, in the screen's words.
 *
 * @param result - The failed call.
 * @returns The text that the screen shows.
 */
export function failure(result: FailedCall): string {
  if (result.outcome === CallOutcome.CoreUnavailable) {
    return FAILURE_TEXTS.noCore;
  }
  if (result.outcome === CallOutcome.NotSent) {
    return FAILURE_TEXTS.notSent;
  }
  const byStatus: Readonly<Record<number, string>> = {
    403: FAILURE_TEXTS.role,
    404: FAILURE_TEXTS.unknown,
    501: FAILURE_TEXTS.notBuilt,
    503: FAILURE_TEXTS.unavailable,
  };
  return byStatus[result.refusal.status] ?? FAILURE_TEXTS.fault;
}
