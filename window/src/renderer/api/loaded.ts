/**
 * The state of one read of the core, and the hook that keeps it.
 *
 * Every screen that lists what the core holds reads it the same way: one state per read, a
 * read again when its key changes, and a late answer dropped. The rule lives here, apart from
 * any screen, so that no screen depends on another to read the core (C14 of D-1066).
 */

import { useEffect, useEffectEvent, useState } from 'react';

import type { CallOutcome } from './local-api.ts';

/** A call that did not succeed, in the shape every operation's result shares. */
export type FailedCall =
  | { readonly outcome: typeof CallOutcome.CoreUnavailable }
  | { readonly outcome: typeof CallOutcome.NotSent }
  | { readonly outcome: typeof CallOutcome.Refused; readonly refusal: { readonly status: number } };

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

/**
 * Reads the core as `useLoaded` does, and gives an answer only to the question that asked it.
 *
 * `useLoaded` keeps its last answer while it reads again. The question travels with each answer,
 * so an answer about another field or another person reads as still loading.
 *
 * @param question - Names everything that the read depends on.
 * @param load - Reads the core and gives the state; the latest one runs.
 * @param revision - A new number asks the same question again, and its last answer stays meanwhile.
 * @returns The state of the read of this question.
 */
export function useAnswerTo<T>(
  question: string,
  load: () => Promise<Loaded<T>>,
  revision = 0,
): Loaded<T> {
  const last = useLoaded<{ readonly question: string; readonly read: Loaded<T> }>(
    async () => ({ kind: 'ready', value: { question, read: await load() } }),
    `${question} ${String(revision)}`,
  );
  return last.kind === 'ready' && last.value.question === question
    ? last.value.read
    : { kind: 'loading' };
}
