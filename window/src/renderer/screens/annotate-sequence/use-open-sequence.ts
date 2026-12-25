/**
 * Whether the sequence on the canvas is still hers to answer after a coordinator freed sequences
 * of her batch or restricted one of its fields (UC-02 E10 and E15).
 *
 * No query of the catalog says it. So the hook first asks for her saved answer, which keeps the
 * sequence hers. Without one, the hook keeps her open work with keep_partial_answer (UC-02 E2)
 * and reads the next sequence. The core gives first a sequence whose photos are all on this
 * computer, also ahead of the one that she left open (UC-02 E3.1 and E11.1). Another sequence
 * therefore proves her loss only while no sequence of her batch waits for its photos, and no
 * next sequence at all proves it at once. A change that closed her assignment needs no such
 * question, since she can save nothing on it anymore.
 */

import { useEffect, useEffectEvent, useState } from 'react';

import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import type { SequenceAnswer } from './save-answer.ts';

/** What the screen knows of her open sequence after a change of her batch. */
export interface OpenSequenceCheck {
  /** Whether the check of the change ended, so the screen can word its notice. */
  readonly known: boolean;
  /** Whether the sequence is no longer hers to answer. A read that fails leaves this false. */
  readonly gone: boolean;
}

/**
 * Asks the core whether her open sequence is still hers, once for each change.
 *
 * @param annotator - The person who annotates.
 * @param assignment - Her assignment on the batch.
 * @param change - The key of the change to check, or undefined while none shows.
 * @param unsaved - Gives her unsaved answer on the sequence on the canvas, or undefined while
 *   none shows.
 * @param closed - Whether the change closed her assignment.
 * @returns Whether the check ended and what it found.
 */
export function useOpenSequenceCheck(
  annotator: string,
  assignment: string,
  change: string | undefined,
  unsaved: () => SequenceAnswer | undefined,
  closed: boolean,
): OpenSequenceCheck {
  const api = useLocalApi();
  const [found, setFound] = useState<{ readonly change: string; readonly gone: boolean }>();
  const check = useEffectEvent(async (): Promise<boolean> => {
    const work = unsaved();
    if (work === undefined) {
      return false;
    }
    const { sequence } = work;
    const saved = await api.call('/annotation/get_current_answer', { annotator, sequence });
    // A saved answer stays and counts, also while she corrects it (UC-02 E10 step 1).
    if (saved.outcome !== CallOutcome.Done || saved.answer !== null) {
      return false;
    }
    // Work that she never saved is lost with her assignment, and the core would refuse to keep
    // it (UC-02 V19 and E10).
    if (closed) {
      return true;
    }
    const kept = await api.call('/annotation/keep_partial_answer', {
      annotator,
      assignment,
      sequence,
      partial_answer: work,
    });
    if (kept.outcome !== CallOutcome.Done) {
      return false;
    }
    // Read before the next sequence, so photos that arrive between the two reads never make a
    // batch that waited count as complete.
    const wait = await api.call('/media/get_media_wait', { annotator, assignment });
    const next = await api.call('/annotation/get_next_sequence', { annotator, assignment });
    if (next.outcome !== CallOutcome.Done) {
      return false;
    }
    if (next.answer === null) {
      return true;
    }
    const allHere = wait.outcome === CallOutcome.Done && wait.answer.sequences_waiting === 0;
    return allHere && next.answer.sequence !== sequence;
  });
  useEffect(() => {
    if (change === undefined) {
      return undefined;
    }
    let current = true;
    void check().then((gone) => {
      if (current) {
        setFound({ change, gone });
      }
    });
    return () => {
      current = false;
      // A later change with the same key is checked anew.
      setFound(undefined);
    };
  }, [change]);
  const mine = found !== undefined && found.change === change ? found : undefined;
  return { known: change === undefined || mine !== undefined, gone: mine?.gone === true };
}
