/**
 * A fake core of the canvas that keeps her work as PACHA's core does, for the stories of «Luego»
 * and of a session that was interrupted (UC-02 V11 and E2). The values are invented (D-1082).
 */

import {
  CallOutcome,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import { AnnotationCore, NEXT_SEQUENCE, SEQUENCE, sequenceCore } from './fixtures.ts';
import type { SequenceAnswer } from './save-answer.ts';
import type { SequenceToAnswer } from './sequence-view.ts';

/** Where the browser holds the kept work, so it outlives the page, as the core's file does. */
const KEPT_STORE = 'pacha-story-kept-work';

const keptOf = (sequence: string): SequenceAnswer | undefined => {
  const text = window.localStorage.getItem(`${KEPT_STORE}/${sequence}`);
  return text === null ? undefined : (JSON.parse(text) as SequenceAnswer);
};

// The sequence as `get_next_sequence` gives it, with the work that the core kept on it.
const withKept = (sequence: SequenceToAnswer): SequenceToAnswer => {
  const kept = keptOf(sequence.sequence);
  if (kept === undefined) {
    return sequence;
  }
  return {
    ...sequence,
    tracks: sequence.tracks.map((track) => {
      const hers = kept.track_answers.find((one) => one.track === track.track);
      return hers === undefined
        ? track
        : {
            ...track,
            field_answers: hers.field_answers,
            behaviour_spans: hers.behaviour_spans,
          };
    }),
    kept: {
      comment: kept.comment,
      marked_camera_setup: kept.marked_camera_setup,
      raised_counts: kept.raised_counts,
      time_on_screen: kept.time_on_screen,
    },
  };
};

/** The fake core: two sequences, of which «Luego» sends the first behind the second. */
export class KeepingCore extends AnnotationCore {
  #order: readonly SequenceToAnswer[] = [SEQUENCE, NEXT_SEQUENCE];

  override call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    if (path === '/annotation/keep_partial_answer' || path === '/annotation/set_aside_sequence') {
      const { sequence, partial_answer } =
        input as OperationInput<'/annotation/keep_partial_answer'>;
      window.localStorage.setItem(`${KEPT_STORE}/${sequence}`, JSON.stringify(partial_answer));
    }
    if (path === '/annotation/set_aside_sequence') {
      this.#order = [...this.#order.slice(1), ...this.#order.slice(0, 1)];
    }
    const result = super.call(path, input);
    if (path !== '/annotation/get_next_sequence') {
      return result;
    }
    const [next] = this.#order;
    // The generic result type cannot name the answer of one operation, so the sequence crosses
    // through unknown, as every other answer of the fake does.
    const answer: unknown = {
      outcome: CallOutcome.Done,
      answer: next === undefined ? null : withKept(next),
    };
    return Promise.resolve(answer as OperationResult<P>);
  }
}

/**
 * Builds the fake core of a canvas whose work survives the page.
 *
 * @param contents - The content of each medium's file, in the URL-safe base64 of the local API.
 * @returns The fake.
 */
export function keepingCore(contents: Readonly<Record<string, string>>): AnnotationCore {
  return sequenceCore(contents, SEQUENCE, undefined, new KeepingCore());
}
