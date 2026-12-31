/**
 * Whether the first sequence of a session carries work of hers that PACHA recovered (UC-02 E2).
 *
 * No query says it, so the hook compares what the sequence carries with her saved answer.
 */

import { useCallback, useEffect, useState } from 'react';

import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { carriesUnsavedWork } from './kept-work.ts';
import type { SequenceToAnswer } from './sequence-view.ts';
import type { NextSequence } from './use-next-sequence.ts';

/** What the canvas knows of the recovery. */
export interface Recovery {
  /** Whether PACHA recovered unsaved work on the sequence on the canvas. */
  readonly found: boolean;
  /**
   * Ends the recovery once she is done with the sequence, which may return at once with no line.
   * Another sequence on the canvas ends it too.
   */
  readonly forget: () => void;
}

/**
 * Looks for recovered work on the first sequence that the canvas shows.
 *
 * @param annotator - The person who annotates.
 * @param next - The read of her next sequence.
 * @returns Whether there is recovered work, and the act that ends it.
 */
export function useRecoveredWork(annotator: string, next: NextSequence): Recovery {
  const api = useLocalApi();
  // The first answer of the session, which is null when nothing was left to answer.
  const [first, setFirst] = useState<{ readonly opened: SequenceToAnswer | null }>();
  if (first === undefined && next.kind === 'ready') {
    setFirst({ opened: next.value });
  }
  const [recovered, setRecovered] = useState(false);
  const [movedOn, setMovedOn] = useState(false);
  const opened = first?.opened ?? undefined;
  // Once another sequence shows, the line is over, even if the first one returns later.
  if (
    !movedOn &&
    opened !== undefined &&
    next.kind === 'ready' &&
    next.value?.sequence !== opened.sequence
  ) {
    setMovedOn(true);
  }
  useEffect(() => {
    // A sequence that carries nothing needs no read of her saved answer.
    if (opened === undefined || !carriesUnsavedWork(opened, null)) {
      return undefined;
    }
    let current = true;
    void api
      .call('/annotation/get_current_answer', { annotator, sequence: opened.sequence })
      .then((saved) => {
        if (
          current &&
          saved.outcome === CallOutcome.Done &&
          carriesUnsavedWork(opened, saved.answer)
        ) {
          setRecovered(true);
        }
      });
    return () => {
      current = false;
    };
  }, [api, annotator, opened]);
  const forget = useCallback(() => {
    setMovedOn(true);
  }, []);
  return { found: recovered && !movedOn, forget };
}
