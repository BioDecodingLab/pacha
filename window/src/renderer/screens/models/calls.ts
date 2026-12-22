/**
 * How the models screen reads the core: the text of each way a read can fail.
 *
 * Reading, retrying and wording a failure stay apart from the screen's rules, so the screen only
 * says what it reads (C15 of D-1066). The state of a read and its hook come from `api/loaded.ts`,
 * which every screen that reads the core shares.
 */

import { CallOutcome, type OperationResult } from '../../api/local-api.ts';
import type { FailedCall } from '../../api/loaded.ts';
import { IMPORT_FAILURES } from './import-texts.ts';
import { FAILURE_TEXTS } from './texts.ts';

export { type FailedCall, type Loaded, useLoaded } from '../../api/loaded.ts';

/** The seven texts of a failed call: one for each status that a read gives, and the two ways in which no call reaches the core. */
export interface FailureTexts {
  /** The person's role does not admit the operation (403). */
  readonly role: string;
  /** The core does not know the person or an identifier of the call (404). */
  readonly unknown: string;
  /** No task built the operation yet (501). */
  readonly notBuilt: string;
  /** The core cannot answer now (503). */
  readonly unavailable: string;
  /** No core answers. */
  readonly noCore: string;
  /** The main process did not send the call. */
  readonly notSent: string;
  /** Any other refusal, a fault of the core. */
  readonly fault: string;
}

/**
 * Words a failed call for the person.
 *
 * Each status of a refusal has a text of its own, and so has each way in which no call reaches
 * the core.
 *
 * @param result - The failed call.
 * @param texts - The words of each failure; the models list's own by default.
 * @returns The text that the screen shows.
 */
export function failureText(result: FailedCall, texts: FailureTexts = FAILURE_TEXTS): string {
  switch (result.outcome) {
    case CallOutcome.CoreUnavailable:
      return texts.noCore;
    case CallOutcome.NotSent:
      return texts.notSent;
    case CallOutcome.Refused:
      switch (result.refusal.status) {
        case 403:
          return texts.role;
        case 404:
          return texts.unknown;
        case 501:
          return texts.notBuilt;
        case 503:
          return texts.unavailable;
        default:
          return texts.fault;
      }
  }
}

/** A call of the import that did not succeed. */
export type ImportFailure = Exclude<
  OperationResult<'/models/import_external_model'>,
  { outcome: 'done' }
>;

/**
 * Gives the exception that the body of a refusal names.
 *
 * @param body - The body of a refusal, whose shape depends on its status.
 * @returns The name, or none when the body names no exception.
 */
export function exceptionOf(body: object): string | undefined {
  return 'exception' in body && typeof body.exception === 'string' ? body.exception : undefined;
}

/**
 * Words a refused import for the person.
 *
 * The refusals of the contract that an import raises, 409, and the statuses of a bad input, 422,
 * and of a cloud store that is needed, 507, add to the statuses of a read. The refusals with a
 * dialog of their own never reach this function (UC-28 E1, E2, E6 and E7).
 *
 * @param result - The failed import.
 * @returns The text that the dialog shows.
 */
export function importFailureText(result: ImportFailure): string {
  if (result.outcome === CallOutcome.Refused) {
    switch (result.refusal.status) {
      case 409:
        return IMPORT_FAILURES.refused;
      case 422:
        return IMPORT_FAILURES.input;
      case 507:
        return IMPORT_FAILURES.cloud;
    }
  }
  return failureText(result, IMPORT_FAILURES);
}
