/**
 * A fake core for the stories and tests of the screen of the row «Anotar»: it answers the
 * operations of «Elige tu próximo lote» as `BatchesCore` does, and the operations of the canvas
 * as `AnnotationCore` does, so a person can take a batch and start to annotate it.
 *
 * Every code and person comes from the fixtures of those two screens and is invented (D-1082).
 */

import type { RecordedCall } from '../../api/fake-local-api.ts';
import {
  CallOutcome,
  type LocalApi,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import {
  MEDIA,
  SEQUENCE,
  sequenceCore,
  type AnnotationCore,
} from '../annotate-sequence/fixtures.ts';
import { BatchesCore, type CoreSetup, mainFlowSetup } from '../take-a-batch/fixtures.ts';

/** The operations of the canvas, which `AnnotationCore` answers. */
const CANVAS_OPERATIONS: ReadonlySet<OperationPath> = new Set<OperationPath>([
  '/annotation/get_next_sequence',
  '/annotation/count_sequences_left',
  '/media/get_medium',
]);

/** The sequences that a new assignment holds, which the canvas counts down from. */
const SEQUENCES = 24;

/**
 * A core that sends each call to the fake that answers it.
 *
 * `batches` keeps what the person takes, and `canvas` the sequence she answers, so a test reads
 * which operations each screen called.
 */
export class StartCore implements LocalApi {
  /** The fake of «Elige tu próximo lote», which also announces the changed lists. */
  readonly batches: BatchesCore;
  /** The fake of the canvas. */
  readonly canvas: AnnotationCore;

  /**
   * Builds the two fakes.
   *
   * @param contents - The file of each medium of the sequence, in URL-safe base64.
   * @param change - Changes the setup of the batches before the core starts.
   * @param left - The sequences left that the canvas counts, the one on view included; a new
   *   assignment has all 24 of its sequences left.
   */
  constructor(
    contents: Readonly<Record<string, string>>,
    change: (setup: CoreSetup) => void = () => undefined,
    left: number = SEQUENCES,
  ) {
    const setup = mainFlowSetup();
    change(setup);
    this.batches = new BatchesCore(setup);
    this.canvas = sequenceCore(contents, { ...SEQUENCE, sequences_left: left }).answer(
      '/annotation/count_sequences_left',
      { outcome: CallOutcome.Done, answer: left },
    );
  }

  /** The calls of both screens, the take's first and the canvas's after them. */
  get calls(): readonly RecordedCall[] {
    return [...this.batches.calls, ...this.canvas.calls];
  }

  /**
   * Answers one call from the fake that holds its operation.
   *
   * @param path - The operation's address.
   * @param input - The operation's input.
   * @returns The answer or the refusal.
   */
  call<P extends OperationPath>(path: P, input: OperationInput<P>): Promise<OperationResult<P>> {
    return CANVAS_OPERATIONS.has(path)
      ? this.canvas.call(path, input)
      : this.batches.call(path, input);
  }

  /**
   * Adds a listener of the changed lists, which `announce` of the batches' fake calls.
   *
   * @param listener - Receives each list that a test announces.
   * @returns A function that removes the listener.
   */
  onListChanged(listener: Parameters<LocalApi['onListChanged']>[0]): () => void {
    return this.batches.onListChanged(listener);
  }
}

/** Every medium of the canvas's sequence, with the same invented bytes, for the component tests. */
export const PLAIN_CONTENTS: Readonly<Record<string, string>> = Object.fromEntries(
  MEDIA.map((view) => [view.medium, 'AAEC']),
);
