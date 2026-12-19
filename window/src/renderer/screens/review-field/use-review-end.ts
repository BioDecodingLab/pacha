/**
 * How the review screen reads her counts for the end question and how it ends her batch
 * (UC-16 V6).
 *
 * The question reads get_review_progress and get_assignment at once: both fill it, so it opens
 * only when both answer. The end calls end_batch and then reads get_assignment, which tells
 * whether the assignment became Complete (V6 steps 2 and 3).
 */

import { useCallback, useEffect, useEffectEvent, useRef, useState } from 'react';

import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { isOpen } from '../annotate-sequence/end-batch.ts';
import type { FailedCall } from '../surveys/loading.ts';
import { endFailure, failure } from './review-failure.ts';
import { END_REVIEW_TEXTS } from './review-texts.ts';

/** What the question says once the core gave it. */
export interface EndFacts {
  /** The fields of her batch that she answered. */
  readonly answered: number;
  /** The fields that she handed on. */
  readonly escalated: number;
  /** The batch's code, or null when the core left it unknown. */
  readonly code: string | null;
}

/** What the screen knows once the batch has ended. */
export interface EndedReview {
  /** Her counts, as the question showed them. */
  readonly facts: EndFacts;
  /** Whether get_assignment confirmed the assignment Complete after the end. */
  readonly completed: boolean;
}

/**
 * The state of the read for the end question. `closed` means that her assignment is no longer
 * open, so the question would be wrong and the screen asks nothing.
 */
export type EndRead =
  | { readonly kind: 'loading' }
  | { readonly kind: 'failed'; readonly message: string }
  | { readonly kind: 'closed' }
  | { readonly kind: 'ready'; readonly facts: EndFacts };

const LOADING: EndRead = { kind: 'loading' };

function readFailed(result: FailedCall): EndRead {
  return { kind: 'failed', message: `${END_REVIEW_TEXTS.readFailed} ${failure(result)}` };
}

/**
 * Reads her counts and her assignment.
 *
 * The state holds the key of the read that gave it, so a read that starts shows «loading» at once
 * and the question never shows the counts of an earlier look.
 *
 * @param member - The person who reviews.
 * @param assignment - Her assignment on the batch.
 * @param attempt - A number that changes each time the question opens, to read again.
 * @returns The state of the latest read.
 */
export function useEndFacts(member: string, assignment: string, attempt: number): EndRead {
  const api = useLocalApi();
  const key = `${member}/${assignment}/${String(attempt)}`;
  const [read, setRead] = useState<{ key: string; state: EndRead } | undefined>(undefined);
  const load = useEffectEvent(async (): Promise<EndRead> => {
    const [progress, summary] = await Promise.all([
      api.call('/annotation/get_review_progress', { member, assignment }),
      api.call('/annotation/get_assignment', { holder: member, assignment }),
    ]);
    if (progress.outcome !== CallOutcome.Done) {
      return readFailed(progress);
    }
    if (summary.outcome !== CallOutcome.Done) {
      return readFailed(summary);
    }
    if (!isOpen(summary.answer.state)) {
      return { kind: 'closed' };
    }
    return {
      kind: 'ready',
      facts: {
        answered: progress.answer.answered,
        escalated: progress.answer.escalated,
        code: summary.answer.code,
      },
    };
  });
  useEffect(() => {
    let current = true;
    void load().then((state) => {
      if (current) {
        setRead({ key, state });
      }
    });
    return () => {
      current = false;
    };
  }, [key]);
  return read?.key === key ? read.state : LOADING;
}

/** What the question shows of the end. */
export type EndState =
  | { readonly kind: 'idle' }
  | { readonly kind: 'ending' }
  | { readonly kind: 'failed'; readonly message: string };

/** The state of the end and the way to start it. */
export interface EndAct {
  /** The state of the latest end. */
  readonly state: EndState;
  /** Ends the batch; a call while one end is under way or done is ignored. */
  readonly end: () => void;
}

/**
 * Ends the batch of her assignment and tells the screen what happened.
 *
 * A batch ends once: after a success the hook ignores every later call, so a double click never
 * calls end_batch twice. A failure keeps her assignment open, and the hook then takes a new try.
 *
 * @param member - The person who reviews.
 * @param assignment - Her assignment on the batch.
 * @param facts - What the question showed, or undefined while it shows none.
 * @param onEnded - Receives what «Terminaste» shows, once the core ended the batch; keep it
 *   stable, since a new function makes `end` a new function.
 * @returns The state of the end and the way to start it.
 */
export function useEndAct(
  member: string,
  assignment: string,
  facts: EndFacts | undefined,
  onEnded: (ended: EndedReview) => void,
): EndAct {
  const api = useLocalApi();
  const [state, setState] = useState<EndState>({ kind: 'idle' });
  const busy = useRef(false);
  const end = useCallback((): void => {
    if (busy.current || facts === undefined) {
      return;
    }
    busy.current = true;
    setState({ kind: 'ending' });
    void (async () => {
      const result = await api.call('/annotation/end_batch', { holder: member, assignment });
      if (result.outcome !== CallOutcome.Done) {
        busy.current = false;
        setState({ kind: 'failed', message: endFailure(result) });
        return;
      }
      // The batch is ended, so a read that fails changes nothing about it: the dialog then claims
      // nothing about the assignment's state, which it did not see.
      const summary = await api.call('/annotation/get_assignment', {
        holder: member,
        assignment,
      });
      onEnded({
        facts,
        completed: summary.outcome === CallOutcome.Done && summary.answer.state === 'Complete',
      });
    })();
  }, [api, member, assignment, facts, onEnded]);
  return { state, end };
}
