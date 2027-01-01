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
  '/annotation/get_answer_counts',
  '/annotation/get_assignment',
  '/annotation/get_space_freed',
  '/annotation/end_batch',
  '/media/get_medium',
  '/annotation/get_assignment_notice',
  // The view of an earlier answer reads these once the canvas is open (UC-02 V10).
  '/annotation/list_sequences_answered_in_assignment',
  '/annotation/get_current_answer',
  '/annotation/list_tracks',
  '/annotation/list_field_needs',
  '/media/list_sequence_media',
]);

// «Lote tomado» also reads these two of the canvas's operations, for its large photo, so neither
// shows that the canvas has opened.
const PHOTO_READS: ReadonlySet<OperationPath> = new Set<OperationPath>([
  '/annotation/get_next_sequence',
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
  /**
   * The fake of «Elige tu próximo lote», which also announces the changed lists. A fresh one
   * replaces it once the batch has ended, since she then holds no assignment.
   */
  batches: BatchesCore;
  /** The fake of the canvas. */
  readonly canvas: AnnotationCore;
  readonly #setup: CoreSetup;
  readonly #earlier: RecordedCall[] = [];

  /**
   * Builds the two fakes.
   *
   * @param contents - The file of each medium of the sequence, in URL-safe base64.
   * @param change - Changes the setup of the batches before the core starts.
   * @param left - The sequences left that the canvas counts, the one on view included; a new
   *   assignment has all 24 of its sequences left.
   * @param canvas - The fake of the canvas, when a test needs another, such as the one of a batch
   *   whose sequences all have an answer.
   */
  constructor(
    contents: Readonly<Record<string, string>>,
    change: (setup: CoreSetup) => void = () => undefined,
    left: number = SEQUENCES,
    canvas: AnnotationCore = sequenceCore(contents, { ...SEQUENCE, sequences_left: left }).answer(
      '/annotation/count_sequences_left',
      { outcome: CallOutcome.Done, answer: left },
    ),
  ) {
    const setup = mainFlowSetup();
    change(setup);
    this.#setup = setup;
    this.batches = new BatchesCore(setup);
    this.canvas = canvas;
  }

  /** The calls of both screens, the take's first and the canvas's after them. */
  get calls(): readonly RecordedCall[] {
    return [...this.#earlier, ...this.batches.calls, ...this.canvas.calls];
  }

  /**
   * Answers one call from the fake that holds its operation.
   *
   * @param path - The operation's address.
   * @param input - The operation's input.
   * @returns The answer or the refusal.
   */
  async call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    // Both screens read the media that wait: the take before the canvas opens, and the canvas
    // after its first call of its own.
    const canvasWaits =
      path === '/media/get_media_wait' &&
      this.canvas.calls.some((call) => !PHOTO_READS.has(call.path));
    if (!CANVAS_OPERATIONS.has(path) && !canvasWaits) {
      return this.batches.call(path, input);
    }
    const result = await this.canvas.call(path, input);
    if (path === '/annotation/end_batch' && result.outcome === CallOutcome.Done) {
      // The core holds no open assignment for her once the batch has ended, so the take screen
      // finds none and offers batches again; the earlier calls stay in the record.
      this.#earlier.push(...this.batches.calls);
      this.batches = new BatchesCore(this.#setup);
    }
    return result;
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
