/**
 * How the surveys screen words a failed read of the core: one text per kind of failure.
 *
 * Reading, retrying and wording a failure stay apart from the screen's rules, so each part of
 * the screen only says what it reads (C15 of D-1066). The state of a read and its hook live in
 * `api/loaded.ts`, and this file hands them on to the screens that still import them from here.
 */

import type { FailedCall } from '../../api/loaded.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { FAILURE_TEXTS } from './texts.ts';

/**
 * Words a failed call for the person.
 *
 * Each operation's own refusals of 409 carry a reason that the caller words itself; the rest
 * share one text per status, because they mean the same on every operation of the contract.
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

export { type FailedCall, type Loaded, useLoaded } from '../../api/loaded.ts';
