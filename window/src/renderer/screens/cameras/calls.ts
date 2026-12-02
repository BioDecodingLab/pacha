/**
 * How the cameras screen reads the core: the failure texts of every operation and the name of
 * an operation's own refusal.
 *
 * Reading, retrying and wording a failure stay apart from the screen's rules, so each part of
 * the screen only says what it reads (C15 of D-1066). The state of a read and its hook come
 * from the surveys screen, which reads the core in the same way.
 */

import { CallOutcome } from '../../api/local-api.ts';
import type { FailedCall } from '../surveys/loading.ts';
import { FAILURE_TEXTS } from './texts.ts';

export { type FailedCall, type Loaded, useLoaded } from '../surveys/loading.ts';

/**
 * Words a failed call for the person.
 *
 * Each operation's own refusals of 409 carry an exception that the caller words itself; the
 * rest share one text per status, because they mean the same on every operation.
 *
 * @param result - The failed call.
 * @returns The text that the screen shows.
 */
export function failureText(result: FailedCall): string {
  switch (result.outcome) {
    case CallOutcome.CoreUnavailable:
      return FAILURE_TEXTS.noCore;
    case CallOutcome.NotSent:
      return FAILURE_TEXTS.notSent;
    case CallOutcome.Refused:
      switch (result.refusal.status) {
        case 403:
          return FAILURE_TEXTS.role;
        case 404:
          return FAILURE_TEXTS.unknown;
        case 501:
          return FAILURE_TEXTS.notBuilt;
        case 503:
          return FAILURE_TEXTS.unavailable;
        default:
          return FAILURE_TEXTS.fault;
      }
  }
}

/**
 * Gives the exception of an operation's own refusal, the 409 that its contract names.
 *
 * @param result - A failed call.
 * @returns The exception, such as «CameraIdentifierInUse», or undefined for another failure.
 */
export function exceptionOf(result: FailedCall): string | undefined {
  if (result.outcome !== CallOutcome.Refused || result.refusal.status !== 409) {
    return undefined;
  }
  const body = (result.refusal as { readonly body?: { readonly exception?: unknown } }).body;
  return typeof body?.exception === 'string' ? body.exception : undefined;
}
