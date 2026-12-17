/**
 * The words of a failed call of the annotation screen, which the canvas and the answer panel share.
 */

import { CallOutcome, type OperationResult } from '../../api/local-api.ts';
import type { FailedCall } from '../surveys/loading.ts';
import { END_TEXTS } from './end-texts.ts';
import { CHECK_TEXTS, FAILURE_TEXTS, SAVE_TEXTS } from './texts.ts';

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

type FailedSave = Exclude<
  OperationResult<'/annotation/record_sequence_answers'>,
  { readonly outcome: typeof CallOutcome.Done }
>;

// The statuses that failure() words; a save that ends in another status is a fault of the core.
const WORDED_STATUSES: ReadonlySet<number> = new Set([403, 404, 501, 503]);

/**
 * Says why a save failed and that PACHA saved nothing, in the screen's words.
 *
 * A refusal of the contract names its cause, such as a field without an answer; the other
 * failures share the words of every call of the canvas.
 *
 * @param result - The failed call of record_sequence_answers.
 * @returns The text that the screen shows under her answer, which stays as she left it.
 */
export function saveFailure(result: FailedSave): string {
  if (result.outcome !== CallOutcome.Refused) {
    return `${SAVE_TEXTS.failed} ${failure(result)}`;
  }
  if (result.refusal.status === 409) {
    return `${SAVE_TEXTS.failed} ${SAVE_TEXTS.reasons[result.refusal.body.exception]}`;
  }
  const cause = WORDED_STATUSES.has(result.refusal.status) ? failure(result) : SAVE_TEXTS.fault;
  return `${SAVE_TEXTS.failed} ${cause}`;
}

type FailedEnd = Exclude<
  OperationResult<'/annotation/end_batch'>,
  { readonly outcome: typeof CallOutcome.Done }
>;

type FailedCheck = Exclude<
  OperationResult<'/annotation/list_rule_violations'>,
  { readonly outcome: typeof CallOutcome.Done }
>;

/**
 * Says why the end of the batch failed and that PACHA ended nothing, in the screen's words.
 *
 * Ending a batch needs the cloud store: unlike an answer, it cannot wait in the outbox (UC-02 V12
 * step 3, D-370). A store that does not answer, or refuses this computer's writes, therefore gets
 * its own text, and every other failure shares the words of the canvas.
 *
 * @param result - The failed call of end_batch.
 * @returns The text that the question shows above its buttons.
 */
export function endFailure(result: FailedEnd): string {
  if (result.outcome !== CallOutcome.Refused) {
    return `${END_TEXTS.notEnded} ${failure(result)}`;
  }
  const { refusal } = result;
  if (refusal.status === 503 && refusal.body.exception === 'CloudStoreUnavailable') {
    return END_TEXTS.needsConnection;
  }
  if (refusal.status === 507) {
    return END_TEXTS.cloudRefuses;
  }
  const cause = WORDED_STATUSES.has(refusal.status) ? failure(result) : END_TEXTS.fault;
  return `${END_TEXTS.notEnded} ${cause}`;
}

/**
 * Says why the check of her answer failed and that PACHA saved nothing, in the screen's words.
 *
 * The contract of list_rule_violations names no refusal, so every refusal shares the words of the
 * statuses that the canvas knows, and any other status is a fault of the core. The answer is not
 * saved without its check, since the check holds the rules that the core's save does not read
 * (UC-02 E5).
 *
 * @param result - The failed call of list_rule_violations.
 * @returns The text that the screen shows, which leaves her answer as she left it.
 */
export function checkFailure(result: FailedCheck): string {
  if (result.outcome === CallOutcome.Refused && !WORDED_STATUSES.has(result.refusal.status)) {
    return `${CHECK_TEXTS.failed} ${SAVE_TEXTS.fault}`;
  }
  return `${CHECK_TEXTS.failed} ${failure(result)}`;
}
