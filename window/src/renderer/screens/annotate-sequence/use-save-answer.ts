/**
 * How the answer panel checks and saves her answer and reads it back for the confirmation: it
 * calls list_rule_violations, then record_sequence_answers, then get_current_answer and
 * count_sequences_left, as steps 3 and 4 of UC-02 ask (UC-02 steps 3 and 4, E5, E8).
 *
 * The check comes first. An error names what she must fix and saves nothing. A warning asks for a
 * second look, and the answer saves only once she confirms it, with `second_look_confirmed`.
 * A save that fails keeps her answer where it is, since the draft lives in the panel and the
 * hook only reports the cause.
 */

import { useCallback, useEffect, useRef, useState } from 'react';

import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { errorsOf, type RuleViolation, warningsOf } from './answer-checks.ts';
import { checkFailure, saveFailure } from './failure.ts';
import type { SequenceAnswer } from './save-answer.ts';
import type { WorkKeeping } from './use-keep-work.ts';

/** Which act is saving: «Listo, siguiente» or «No hay animal». */
export type SaveAct = 'done' | 'blank';

/** What the screen shows of the check and the save. */
export type SaveState =
  | { readonly kind: 'idle' }
  | { readonly kind: 'saving'; readonly act: SaveAct }
  | { readonly kind: 'failed'; readonly message: string }
  | { readonly kind: 'broken'; readonly errors: readonly RuleViolation[] }
  | { readonly kind: 'second look' };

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
  /** The state of the latest check or save. */
  readonly state: SaveState;
  /** The sequence saved, once the core confirms it; undefined before. */
  readonly saved: SavedSequence | undefined;
  /**
   * Checks an answer and saves it when it breaks no rule; a check or a save that is under way, a
   * second look that waits and a save that is done ignore the call.
   */
  readonly save: (act: SaveAct, answer: SequenceAnswer) => void;
  /** Saves the answer that waits for a second look, as she confirmed it. */
  readonly confirm: () => void;
  /** Goes back to the answer that waits for a second look, saving nothing. */
  readonly review: () => void;
  /** Takes a failure or a broken rule off the screen, as when she changes her answer. */
  readonly dismiss: () => void;
}

/** The answer that waits for her second look, with the act that asked to save it. */
interface Waiting {
  readonly act: SaveAct;
  readonly answer: SequenceAnswer;
}

/**
 * Checks and saves her answer to one sequence.
 *
 * The component that calls it stands for one sequence, and a sequence saves once: after a
 * success the hook ignores every later call, so a double click or a held key never records two
 * answers.
 *
 * @param annotator - The person who annotates.
 * @param assignment - Her assignment on the batch.
 * @param sequence - The sequence on the canvas.
 * @param keeping - The keeping of her unsaved work, which stops before the save.
 * @returns The state, what was saved and the ways to check, confirm and go back.
 */
export function useSaveAnswer(
  annotator: string,
  assignment: string,
  sequence: string,
  keeping: Pick<WorkKeeping, 'settle' | 'resume'>,
): SaveAnswer {
  const api = useLocalApi();
  const [state, setState] = useState<SaveState>({ kind: 'idle' });
  const [saved, setSaved] = useState<SavedSequence | undefined>(undefined);
  const busy = useRef(false);
  const waiting = useRef<Waiting | undefined>(undefined);
  const mounted = useRef(false);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  const record = useCallback(
    async (act: SaveAct, answer: SequenceAnswer): Promise<void> => {
      // A keep that arrived after the save would leave her saved sequence as unsaved work.
      await keeping.settle();
      const result = await api.call('/annotation/record_sequence_answers', {
        annotator,
        assignment,
        sequence,
        answer,
      });
      if (result.outcome !== CallOutcome.Done) {
        busy.current = false;
        if (mounted.current) {
          keeping.resume();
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
    },
    [api, annotator, assignment, sequence, keeping],
  );
  const save = useCallback(
    (act: SaveAct, answer: SequenceAnswer): void => {
      if (busy.current) {
        return;
      }
      busy.current = true;
      setState({ kind: 'saving', act });
      void (async () => {
        const checked = await api.call('/annotation/list_rule_violations', {
          annotator,
          sequence,
          answer,
        });
        if (!mounted.current) {
          return;
        }
        if (checked.outcome !== CallOutcome.Done) {
          busy.current = false;
          setState({ kind: 'failed', message: checkFailure(checked) });
          return;
        }
        const errors = errorsOf(checked.answer);
        if (errors.length > 0) {
          busy.current = false;
          setState({ kind: 'broken', errors });
          return;
        }
        const warnings = warningsOf(checked.answer);
        if (warnings.length > 0) {
          // The call stays busy until she decides, so no key or click starts a second save.
          waiting.current = { act, answer };
          setState({ kind: 'second look' });
          return;
        }
        await record(act, answer);
      })();
    },
    [api, annotator, sequence, record],
  );
  const confirm = useCallback((): void => {
    const asked = waiting.current;
    if (asked === undefined) {
      return;
    }
    waiting.current = undefined;
    setState({ kind: 'saving', act: asked.act });
    void record(asked.act, { ...asked.answer, second_look_confirmed: true });
  }, [record]);
  const review = useCallback((): void => {
    if (waiting.current === undefined) {
      return;
    }
    waiting.current = undefined;
    busy.current = false;
    setState({ kind: 'idle' });
  }, []);
  const dismiss = useCallback((): void => {
    setState((now) => (now.kind === 'failed' || now.kind === 'broken' ? { kind: 'idle' } : now));
  }, []);
  return { state, saved, save, confirm, review, dismiss };
}
