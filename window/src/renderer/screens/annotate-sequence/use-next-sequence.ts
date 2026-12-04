/**
 * How the canvas reads her next sequence: when she opens it, at «Volver a intentarlo» and after
 * a save (UC-02 steps 1 and 4).
 *
 * The state holds the key of the read that gave it, so a new read shows «loading» at once and the
 * sequence that she just answered never stays on screen under a button that would save it again.
 */

import { useEffect, useEffectEvent, useState } from 'react';

import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import type { Loaded } from '../surveys/loading.ts';
import { failure } from './failure.ts';
import type { SequenceToAnswer } from './sequence-view.ts';

/** What the canvas knows of her next sequence: none when nothing is left to answer. */
export type NextSequence = Loaded<SequenceToAnswer | null>;

/** The next sequence, and the way to read it again. */
export interface NextSequenceRead {
  /** The state of the read for the current key. */
  readonly sequence: NextSequence;
  /** Reads the next sequence again, and shows «loading» until the answer comes. */
  readonly askAgain: () => void;
}

const LOADING: NextSequence = { kind: 'loading' };

/**
 * Reads the next sequence of her assignment, and reads it again on request.
 *
 * @param annotator - The person who annotates.
 * @param assignment - Her assignment on the batch.
 * @returns The state of the latest read and the way to ask again.
 */
export function useNextSequence(annotator: string, assignment: string): NextSequenceRead {
  const api = useLocalApi();
  const [attempt, setAttempt] = useState(0);
  const [read, setRead] = useState<{ key: string; state: NextSequence } | undefined>(undefined);
  const key = `${annotator}/${assignment}/${String(attempt)}`;
  const load = useEffectEvent(async (): Promise<NextSequence> => {
    const result = await api.call('/annotation/get_next_sequence', { annotator, assignment });
    return result.outcome === CallOutcome.Done
      ? { kind: 'ready', value: result.answer }
      : { kind: 'failed', message: failure(result) };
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
  return {
    sequence: read?.key === key ? read.state : LOADING,
    askAgain: () => {
      setAttempt((count) => count + 1);
    },
  };
}
