/**
 * Keeps her answer on the open sequence after each change, so an interruption loses at most her
 * last change (UC-02 E2, D-577). The core holds the work on this computer and never records it.
 */

import { useMemo, useRef } from 'react';

import { useLocalApi } from '../../api/LocalApiContext.tsx';
import type { SequenceAnswer } from './save-answer.ts';

/** The keeping of her work on one sequence. */
export interface WorkKeeping {
  /**
   * Keeps her work if it differs from what the core holds. Until the first change of hers it only
   * notes the work, since a sequence that she did not change must not count as left open. Each act
   * of hers on the boxes keeps the work again, since it may leave the answer as it was. While
   * stopped, it holds the latest work for `resume`.
   */
  readonly keep: (work: SequenceAnswer | undefined, changed: boolean, boxActs: number) => void;
  /**
   * Stops keeping and waits for the calls under way, so none arrives after the command that ends
   * the work, such as a save or «Luego».
   */
  readonly settle: () => Promise<void>;
  /** Keeps again after that command failed, and sends what changed meanwhile. */
  readonly resume: () => void;
}

/**
 * Gives the keeping of her work on the sequence.
 *
 * @param annotator - The person who annotates.
 * @param assignment - Her assignment on the batch.
 * @param sequence - The sequence on the canvas, for which the component that calls this stands.
 * @returns The acts, which keep their identity between renders.
 */
export function useKeepWork(annotator: string, assignment: string, sequence: string): WorkKeeping {
  const api = useLocalApi();
  // Each call replaces the work that the core holds, so the calls leave one after another and a
  // late one never brings back an older answer.
  const calls = useRef(Promise.resolve());
  const held = useRef<string | undefined>(undefined);
  const stopped = useRef(false);
  // What she changes while a command runs, which goes once that command fails.
  const unsent = useRef<Parameters<WorkKeeping['keep']>>(undefined);
  return useMemo(() => {
    const keep = (work: SequenceAnswer | undefined, changed: boolean, boxActs: number): void => {
      if (work === undefined) {
        return;
      }
      if (stopped.current) {
        unsent.current = [work, changed, boxActs];
        return;
      }
      // The time runs with every look at it, so it is no change of her answer.
      const content = JSON.stringify([boxActs, { ...work, time_on_screen: '' }]);
      if (!changed) {
        held.current = content;
        return;
      }
      if (content === held.current) {
        return;
      }
      held.current = content;
      calls.current = calls.current.then(async () => {
        await api.call('/annotation/keep_partial_answer', {
          annotator,
          assignment,
          sequence,
          partial_answer: work,
        });
      });
    };
    return {
      keep,
      settle: (): Promise<void> => {
        stopped.current = true;
        return calls.current;
      },
      resume: (): void => {
        stopped.current = false;
        const waiting = unsent.current;
        unsent.current = undefined;
        if (waiting !== undefined) {
          keep(...waiting);
        }
      },
    };
  }, [api, annotator, assignment, sequence]);
}
