/**
 * How the export screen words a call that failed.
 *
 * Wording a failure stays apart from the screen's rules, so the screen only says what it calls
 * (C15 of D-1066). The state of a read and its hook come from `api/loaded.ts`, which every
 * screen that reads the core shares.
 */

import { CallOutcome } from '../../api/local-api.ts';
import type { FailedCall } from '../../api/loaded.ts';
import { FAILURE_TEXTS } from './texts.ts';

export { type FailedCall, type Loaded, useLoaded } from '../../api/loaded.ts';

/**
 * Words a failed call for the person.
 *
 * Each status of a refusal has a text of its own, and so has each way in which no call reaches
 * the core.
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
