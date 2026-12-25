/**
 * The wording of a failed call and the read of the deployments, shared by the views of the screen.
 */

import { type FailedCall, type Loaded, useLoaded } from '../../api/loaded.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import type { Deployment } from './card-view.ts';
import { FAILURE_TEXTS } from './texts.ts';

const BY_STATUS: Readonly<Record<number, string>> = {
  403: FAILURE_TEXTS.role,
  404: FAILURE_TEXTS.unknown,
  409: FAILURE_TEXTS.conflict,
  422: FAILURE_TEXTS.invalid,
  501: FAILURE_TEXTS.notBuilt,
  503: FAILURE_TEXTS.unavailable,
  507: FAILURE_TEXTS.cloud,
};

/**
 * Words why a call failed.
 *
 * @param result - The result of a call that did not end in an answer.
 * @returns A Spanish sentence that says what happened.
 */
export function failureText(result: FailedCall): string {
  if (result.outcome === CallOutcome.CoreUnavailable) {
    return FAILURE_TEXTS.noCore;
  }
  if (result.outcome === CallOutcome.NotSent) {
    return FAILURE_TEXTS.notSent;
  }
  return BY_STATUS[result.refusal.status] ?? FAILURE_TEXTS.fault;
}

/** The deployments of the organisation by identifier. */
export type Deployments = ReadonlyMap<string, Deployment>;

const EVERY_DEPLOYMENT = { camera: null, period: null, purposes: [], state: null, survey: null };

/**
 * Reads every deployment, so a view can name the station and period of the one it shows.
 *
 * @param person - The person who looks.
 * @param key - A text that changes when the view must read the list again.
 * @returns The deployments by identifier, or why they could not be read.
 */
export function useDeployments(person: string, key = ''): Loaded<Deployments> {
  const api = useLocalApi();
  return useLoaded(async () => {
    const result = await api.call('/field_register/list_deployments', {
      member: person,
      filter: EVERY_DEPLOYMENT,
    });
    return result.outcome === CallOutcome.Done
      ? { kind: 'ready', value: new Map(result.answer.map((each) => [each.deployment, each])) }
      : { kind: 'failed', message: failureText(result) };
  }, `${person}:${key}`);
}
