/**
 * The words of a refused or failed call of the review screen, kept apart from the screen's rules
 * (C15 of D-1066): a read of the next field, a save of her answer and the end of the batch.
 */

import { CallOutcome, type OperationResult } from '../../api/local-api.ts';
import type { FailedCall } from '../surveys/loading.ts';
import { ANSWER_FAILURE_TEXTS, END_REVIEW_TEXTS, FAILURE_TEXTS } from './review-texts.ts';

// The statuses that `failure` words; a call that ends in another status is a fault of the core.
const WORDED_STATUSES: ReadonlySet<number> = new Set([403, 404, 501, 503]);

/**
 * Words a call that did not finish, in the terms of a read of the review.
 *
 * @param result - The failed call.
 * @returns A sentence for the person.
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

type FailedRead = Exclude<
  OperationResult<'/annotation/get_next_doubtful_field'>,
  { readonly outcome: typeof CallOutcome.Done }
>;

/**
 * Words a read of a doubtful field that failed; a closed assignment says so (UC-16 E8).
 *
 * @param result - The failed read.
 * @returns A sentence for the person.
 */
export function readFailure(result: FailedRead): string {
  if (result.outcome === CallOutcome.Refused && result.refusal.status === 409) {
    return FAILURE_TEXTS.closed;
  }
  return failure(result);
}

type FailedAnswer = Exclude<
  OperationResult<'/annotation/record_answer'>,
  { readonly outcome: typeof CallOutcome.Done }
>;

/**
 * Words an answer that did not save, with the reason that the core gave (UC-16 E7, E8, V12).
 *
 * @param result - The failed save.
 * @returns A sentence that says nothing saved and why.
 */
export function answerFailure(result: FailedAnswer): string {
  if (result.outcome !== CallOutcome.Refused) {
    return `${ANSWER_FAILURE_TEXTS.failed} ${failure(result)}`;
  }
  const { refusal } = result;
  if (refusal.status === 409) {
    return `${ANSWER_FAILURE_TEXTS.failed} ${ANSWER_FAILURE_TEXTS.reasons[refusal.body.exception]}`;
  }
  if (refusal.status === 507) {
    return `${ANSWER_FAILURE_TEXTS.failed} ${ANSWER_FAILURE_TEXTS.needsConnection}`;
  }
  const cause = WORDED_STATUSES.has(refusal.status) ? failure(result) : ANSWER_FAILURE_TEXTS.fault;
  return `${ANSWER_FAILURE_TEXTS.failed} ${cause}`;
}

type FailedCheck = Exclude<
  OperationResult<'/annotation/list_broken_consistency_rules'>,
  { readonly outcome: typeof CallOutcome.Done }
>;

/**
 * Words a check of her answer that did not finish; nothing saved yet.
 *
 * @param result - The failed check.
 * @returns A sentence that says nothing saved.
 */
export function checkFailure(result: FailedCheck): string {
  if (result.outcome === CallOutcome.Refused && !WORDED_STATUSES.has(result.refusal.status)) {
    return `${ANSWER_FAILURE_TEXTS.checkFailed} ${ANSWER_FAILURE_TEXTS.fault}`;
  }
  return `${ANSWER_FAILURE_TEXTS.checkFailed} ${failure(result)}`;
}

type FailedEnd = Exclude<
  OperationResult<'/annotation/end_batch'>,
  { readonly outcome: typeof CallOutcome.Done }
>;

/**
 * Words an end of the batch that did not happen.
 *
 * @param result - The failed end.
 * @returns A sentence that says the assignment stays open.
 */
export function endFailure(result: FailedEnd): string {
  if (result.outcome !== CallOutcome.Refused) {
    return `${END_REVIEW_TEXTS.notEnded} ${failure(result)}`;
  }
  const { refusal } = result;
  if (refusal.status === 503 && refusal.body.exception === 'CloudStoreUnavailable') {
    return END_REVIEW_TEXTS.needsConnection;
  }
  if (refusal.status === 507) {
    return END_REVIEW_TEXTS.cloudRefuses;
  }
  const cause = WORDED_STATUSES.has(refusal.status) ? failure(result) : END_REVIEW_TEXTS.fault;
  return `${END_REVIEW_TEXTS.notEnded} ${cause}`;
}

type FailedAside = Exclude<
  OperationResult<'/annotation/set_aside_field'>,
  { readonly outcome: typeof CallOutcome.Done }
>;

/**
 * Words a field that could not be set aside (UC-16 V5, E8).
 *
 * @param result - The failed call.
 * @returns A sentence that says the field stays where it is and why.
 */
export function asideFailure(result: FailedAside): string {
  if (result.outcome === CallOutcome.Refused && result.refusal.status === 409) {
    return `${ANSWER_FAILURE_TEXTS.asideFailed} ${FAILURE_TEXTS.closed}`;
  }
  return `${ANSWER_FAILURE_TEXTS.asideFailed} ${failure(result)}`;
}
