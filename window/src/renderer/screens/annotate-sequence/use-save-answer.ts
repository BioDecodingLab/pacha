/**
 * How the answer panel saves her answer and reads it back for the confirmation: it calls
 * record_sequence_answers, then get_current_answer and count_sequences_left, as step 4 of UC-02
 * asks (UC-02 steps 3 and 4).
 *
 * A save that fails keeps her answer where it is, since the draft lives in the panel and the
 * hook only reports the cause.
 */

import { useCallback, useEffect, useRef, useState } from 'react';

import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { saveFailure } from './failure.ts';
import type { SequenceAnswer } from './save-answer.ts';

/** Which act is saving: «Listo, siguiente» or «No hay animal». */
export type SaveAct = 'done' | 'blank';

/** What the footer shows of the save. */
export type SaveState =
  | { readonly kind: 'idle' }
  | { readonly kind: 'saving'; readonly act: SaveAct }
  | { readonly kind: 'failed'; readonly message: string };

/** What the core says of the sequence she saved. */
export interface SavedSequence {
  /** The act that saved it. */
  readonly act: SaveAct;
  /** Her answer as the core holds it, or undefined for a blank and for a read that failed. */
  readonly answer: SequenceAnswer | undefined;
  /** The sequences left, or undefined when the read failed. */
  readonly left: number | undefined;
}

/** The state of the save, what it saved and the way to start it. */
export interface SaveAnswer {
  /** The state of the latest save. */
  readonly state: SaveState;
  /** The sequence saved, once the core confirms it; undefined before. */
  readonly saved: SavedSequence | undefined;
  /** Saves an answer; a save that is under way or done ignores the call. */
  readonly save: (act: SaveAct, answer: SequenceAnswer) => void;
  /** Takes the cause of a failed save off the screen, as when she changes her answer. */
  readonly dismiss: () => void;
}

/**
 * Saves her answer to one sequence.
 *
 * The component that calls it stands for one sequence, and a sequence saves once: after a
 * success the hook ignores every later call, so a double click or a held key never records two
 * answers.
 *
 * @param annotator - The person who annotates.
 * @param assignment - Her assignment on the batch.
 * @param sequence - The sequence on the canvas.
 * @returns The state, what was saved and the way to save.
 */
export function useSaveAnswer(annotator: string, assignment: string, sequence: string): SaveAnswer {
  const api = useLocalApi();
  const [state, setState] = useState<SaveState>({ kind: 'idle' });
  const [saved, setSaved] = useState<SavedSequence | undefined>(undefined);
  const busy = useRef(false);
  const mounted = useRef(false);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  const save = useCallback(
    (act: SaveAct, answer: SequenceAnswer): void => {
      if (busy.current) {
        return;
      }
      busy.current = true;
      setState({ kind: 'saving', act });
      void (async () => {
        const result = await api.call('/annotation/record_sequence_answers', {
          annotator,
          assignment,
          sequence,
          answer,
        });
        if (result.outcome !== CallOutcome.Done) {
          busy.current = false;
          if (mounted.current) {
            setState({ kind: 'failed', message: saveFailure(result) });
          }
          return;
        }
        // The save is done, so a read that fails changes nothing about it: the confirmation
        // then says only that the answer is saved (UC-02 step 4).
        const [current, left] = await Promise.all([
          act === 'blank'
            ? Promise.resolve(undefined)
            : api.call('/annotation/get_current_answer', { annotator, sequence }),
          api.call('/annotation/count_sequences_left', { holder: annotator, assignment }),
        ]);
        if (!mounted.current) {
          return;
        }
        setSaved({
          act,
          answer: current?.outcome === CallOutcome.Done ? (current.answer ?? undefined) : undefined,
          left: left.outcome === CallOutcome.Done ? left.answer : undefined,
        });
        setState({ kind: 'idle' });
      })();
    },
    [api, annotator, assignment, sequence],
  );
  const dismiss = useCallback((): void => {
    setState((now) => (now.kind === 'failed' ? { kind: 'idle' } : now));
  }, []);
  return { state, saved, save, dismiss };
}
