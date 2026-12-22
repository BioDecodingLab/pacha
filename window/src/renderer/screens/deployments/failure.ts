/**
 * How the deployments screen words a failed call: one text per kind of failure.
 *
 * Wording a failure stays apart from the screen's rules (C15 of D-1066). Each operation's own
 * refusals of 409 carry a reason that the caller words itself; the rest share one text per
 * status, because they mean the same on every operation of the contract.
 */

import type { FailedCall } from '../../api/loaded.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { FAILURE_TEXTS } from './texts.ts';

/**
 * Words a failed call for the person.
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
        case 422:
          return FAILURE_TEXTS.invalid;
        case 501:
          return FAILURE_TEXTS.notBuilt;
        case 503:
          return FAILURE_TEXTS.unavailable;
        default:
          return FAILURE_TEXTS.fault;
      }
  }
}
