/** How the tab words a failed call, apart from its rules (C15 of D-1066). */

import { CallOutcome } from '../../api/local-api.ts';
import type { FailedCall } from '../../api/loaded.ts';
import { TEXTS } from './texts.ts';

/** The filter of `list_deployments` that leaves no deployment out. */
export const EVERY_DEPLOYMENT = {
  camera: null,
  period: null,
  purposes: [],
  state: null,
  survey: null,
};

// The state of the store that a 507 names, which says whether she must free space.
function storeOf(refusal: object): keyof typeof TEXTS.failures.cloud {
  const { body } = refusal as { readonly body?: { readonly store?: string } };
  const states = Object.keys(TEXTS.failures.cloud) as (keyof typeof TEXTS.failures.cloud)[];
  return states.find((state) => state === body?.store) ?? 'Accepted';
}

/**
 * Words a failed call for the person.
 *
 * @param result - The failed call.
 * @returns The text that the screen shows.
 */
export function failureText(result: FailedCall): string {
  if (result.outcome !== CallOutcome.Refused) {
    return TEXTS.failures.noCore;
  }
  switch (result.refusal.status) {
    case 403:
      return TEXTS.failures.role;
    case 503:
      return TEXTS.failures.unavailable;
    case 507:
      return TEXTS.failures.cloud[storeOf(result.refusal)];
    default:
      return TEXTS.failures.fault;
  }
}

/**
 * Says whether the core could not reach a service it needs, such as Epicollect (UC-13 E9).
 *
 * @param result - The failed call.
 * @returns True for a 503.
 */
export function isUnreachable(result: FailedCall): boolean {
  return result.outcome === CallOutcome.Refused && result.refusal.status === 503;
}

/**
 * Says whether the core stopped on a fault, which is how it refuses a file or a form it cannot
 * read (QFR4-6).
 *
 * @param result - The failed call.
 * @returns True for a fault of the core.
 */
export function isFault(result: FailedCall): boolean {
  return result.outcome === CallOutcome.Refused && result.refusal.status === 500;
}

/**
 * Says whether the core refused the input, such as visit changes that it cannot apply. Every
 * cause carries this one status, so the caller words what can cause it.
 *
 * @param result - The failed call.
 * @returns True for a 422.
 */
export function isRefusedInput(result: FailedCall): boolean {
  return result.outcome === CallOutcome.Refused && result.refusal.status === 422;
}
