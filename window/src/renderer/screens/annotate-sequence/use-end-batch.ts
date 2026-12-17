/**
 * How the canvas reads her counts for the end question and how it ends the batch (UC-02 V12).
 *
 * The question reads three operations at once, get_answer_counts, get_assignment and
 * get_space_freed. The first two fill the question, so it opens only when both answer; the third
 * only feeds the last sentence of «Lote terminado», so a read that fails does not keep her from
 * ending the batch. The end calls end_batch and then reads get_assignment, which tells whether
 * the assignment became Complete (V12 steps 1 to 3).
 */

import { useCallback, useEffect, useEffectEvent, useRef, useState } from 'react';

import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import type { FailedCall } from '../surveys/loading.ts';
import { type AnswerCounts, type EndedBatch, isOpen } from './end-batch.ts';
import { END_TEXTS } from './end-texts.ts';
import { endFailure, failure } from './failure.ts';

/** What the question needs to say, once the core gave it. */
export interface EndFacts {
  /** Her counts of answered, flagged and blank sequences. */
  readonly counts: AnswerCounts;
  /** The batch's code, or null when the core left it unknown. */
  readonly code: string | null;
  /** The number of sequences in the batch, or null when the core left it unknown. */
  readonly size: number | null;
  /**
   * The bytes of the batch's media that this computer holds and that leave when it ends, or null
   * when the read of them failed.
   */
  readonly freed: number | null;
}

/**
 * The state of the read for the end question. `closed` means that her assignment is no longer
 * open, so the question would be wrong: the canvas then asks nothing.
 */
export type EndRead =
  | { readonly kind: 'loading' }
  | { readonly kind: 'failed'; readonly message: string }
  | { readonly kind: 'closed' }
  | { readonly kind: 'ready'; readonly facts: EndFacts };

const LOADING: EndRead = { kind: 'loading' };

function readFailed(result: FailedCall): EndRead {
  return { kind: 'failed', message: `${END_TEXTS.readFailed} ${failure(result)}` };
}

/**
 * Reads her counts, her assignment and the space that the end frees.
 *
 * The state holds the key of the read that gave it, so a read that starts shows «loading» at once
 * and the question never shows the counts of an earlier look at her answers.
 *
 * @param annotator - The person who annotates.
 * @param assignment - Her assignment on the batch.
 * @param attempt - A number that changes each time the question opens, to read again.
 * @returns The state of the latest read.
 */
export function useEndFacts(annotator: string, assignment: string, attempt: number): EndRead {
  const api = useLocalApi();
  const key = `${annotator}/${assignment}/${String(attempt)}`;
  const [read, setRead] = useState<{ key: string; state: EndRead } | undefined>(undefined);
  const load = useEffectEvent(async (): Promise<EndRead> => {
    const [counts, summary, freed] = await Promise.all([
      api.call('/annotation/get_answer_counts', { annotator, assignment }),
      api.call('/annotation/get_assignment', { holder: annotator, assignment }),
      api.call('/annotation/get_space_freed', { annotator, assignment }),
    ]);
    if (counts.outcome !== CallOutcome.Done) {
      return readFailed(counts);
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
        counts: counts.answer,
        code: summary.answer.code,
        size: summary.answer.sequence_count,
        // The figure only feeds the last sentence of «Lote terminado», so a failed read leaves
        // that sentence out and leaves her free to end the batch.
        freed: freed.outcome === CallOutcome.Done ? freed.answer : null,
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
 * @param annotator - The person who annotates.
 * @param assignment - Her assignment on the batch.
 * @param facts - What the question showed, or undefined while it shows none.
 * @param onEnded - Receives what «Lote terminado» shows, once the core ended the batch; keep it
 *   stable, since a new function makes `end` a new function.
 * @returns The state of the end and the way to start it.
 */
export function useEndAct(
  annotator: string,
  assignment: string,
  facts: EndFacts | undefined,
  onEnded: (ended: EndedBatch) => void,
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
      const result = await api.call('/annotation/end_batch', { holder: annotator, assignment });
      if (result.outcome !== CallOutcome.Done) {
        busy.current = false;
        setState({ kind: 'failed', message: endFailure(result) });
        return;
      }
      // The batch is ended, so a read that fails changes nothing about it: «Lote terminado» then
      // claims nothing about the assignment's state, which it did not see.
      const summary = await api.call('/annotation/get_assignment', {
        holder: annotator,
        assignment,
      });
      onEnded({
        counts: facts.counts,
        code: facts.code,
        completed: summary.outcome === CallOutcome.Done && summary.answer.state === 'Complete',
        freed: facts.freed,
      });
    })();
  }, [api, annotator, assignment, facts, onEnded]);
  return { state, end };
}
