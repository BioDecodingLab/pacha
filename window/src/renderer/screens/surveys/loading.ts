/**
 * How the surveys screen reads the core: one state per read, and one text per kind of failure.
 *
 * Reading, retrying and wording a failure stay apart from the screen's rules, so each part of
 * the screen only says what it reads (C15 of D-1066).
 */

import { useEffect, useEffectEvent, useState } from 'react';

import { CallOutcome } from '../../api/local-api.ts';
import { FAILURE_TEXTS } from './texts.ts';

/** A call that did not succeed, in the shape every operation's result shares. */
export type FailedCall =
  | { readonly outcome: typeof CallOutcome.CoreUnavailable }
  | { readonly outcome: typeof CallOutcome.NotSent }
  | { readonly outcome: typeof CallOutcome.Refused; readonly refusal: { readonly status: number } };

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

/** The state of one read of the core. */
export type Loaded<T> =
  | { readonly kind: 'loading' }
  | { readonly kind: 'failed'; readonly message: string }
  | { readonly kind: 'ready'; readonly value: T };

/**
 * Reads the core again whenever the key changes, and keeps the last state meanwhile.
 *
 * The key names what the read depends on, such as the survey and a revision that a save
 * raises. A read that ends after the key changed is dropped, so a slow answer never replaces a
 * newer one.
 *
 * @param load - Reads the core and gives the state; the latest one runs.
 * @param key - Changes whenever the read must run again.
 * @returns The state of the latest read that ended, or loading before the first one ends.
 */
export function useLoaded<T>(load: () => Promise<Loaded<T>>, key: string): Loaded<T> {
  const [loaded, setLoaded] = useState<Loaded<T>>({ kind: 'loading' });
  const run = useEffectEvent(load);
  useEffect(() => {
    let current = true;
    void run().then((next) => {
      if (current) {
        setLoaded(next);
      }
    });
    return () => {
      current = false;
    };
  }, [key]);
  return loaded;
}
